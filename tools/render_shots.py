# -*- coding: utf-8 -*-
"""运行包的事后渲染器：把截图与日志拼成一份能直接看的图文对照。

用法：
    python tools/render_shots.py                       # 渲染 logs 下最近一次运行
    python tools/render_shots.py --log <日志路径>       # 指定某次运行（也可以给运行目录）
    python tools/render_shots.py --all                 # 渲染 logs 下所有还没渲染过的运行
    python tools/render_shots.py --miss-only           # 只看未命中
    python tools/render_shots.py --by-template         # 按模板分组
    python tools/render_shots.py --no-fold             # 轮询连拍段不折叠

做的事：
1. 新运行包读 run_*/index.tsv、run.json 和同目录的 run.log；
2. 旧 shots_<stamp>/ 目录仍按同 stamp 的 .log 反推，10 列索引照常读；
3. 输出 index.md：**一张图 → 它之后那段日志 → 下一张图**；
4. 新运行包顶部给运行结果、检查清单与失败截图链接，旧目录仍给原截图汇总。

图与日志怎么对上：每条匹配结果几乎都会把得分打进日志，而 index.tsv 的「得分」列
是同一份数字（Basic_Lib 的得分是 float，旧日志与 index.tsv 可能写 0.3 这样的短小数）。
新格式日志的分数固定占 5 列，按行结构读取；旧格式没有时间戳，只认行首 TAG 后的
固定分数槽，正文里的 `0.xxx` 不算得分。两种日志都把「帧序号有序」与「日志行号有序」同时满足的配对整体求最长
公共子序列（LCS，用 Hunt-Szymanski + 二分 LIS），把「这一帧的判定之后、下一帧的判定
之前」的日志行归给这一帧。找不到得分的帧（调用方压根没打印）记为未对齐，不编造上下文。
新格式的毫秒只保留两位，旧日志又没有时间戳，所以对齐仍以得分为准，不按时间猜测。

为什么不用「往后找第一处同分行」的贪心：同一次运行里同一个得分会反复出现
（实测一次 379 帧的运行里 `0.011` 出现 19 次、`0.012` 出现 15 次），贪心会先把
后面才对得上的行消耗掉，越走越偏——同一份数据贪心只对上 18 帧，LCS 能对上 192 帧。

只用标准库：markdown 内嵌图片不需要读图片尺寸，也不需要解码。
"""

import argparse
import bisect
import datetime
import glob
import json
import math
import os
import re
import sys
from dataclasses import dataclass, replace

# 项目根目录 = 本文件的上上级
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGS_DIR = os.path.join(PROJECT_ROOT, "logs")
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from libs import Log_Lib  # noqa: E402
from libs.Log_Lib import display_width as _display_width  # noqa: E402

SHOT_PREFIX = "shots_"
RUN_PREFIX = "run_"
INDEX_NAME = "index.tsv"
OUTPUT_NAME = "index.md"
RUN_META_NAME = "run.json"
RUN_LOG_NAME = "run.log"

# 旧格式的得分只认行首 TAG- 后的固定分数槽：index.tsv 的得分列就是同一份数字
# （Basic_Lib 里 round(float(min_val), 3)，所以可能是 0.3、0.05、0.300）。
# 后面不能接数字，避免把 0.0115 这类更长的小数误认成 0.011；不认 1.000 的兜底值。
_OLD_LOG_SCORE_RE = re.compile(r"^\s*[A-Z]{4}- (?P<score>0\.\d{1,3})(?!\d)")

# 连续这么多次「同模板 + 同结果」就折叠（轮询场景动辄上百张几乎一样的画面）
FOLD_MIN = 4

# 开头那段没有任何帧可归属的日志行，超过这个行数就折起来
LEAD_MAX_LINES = 12

# 新格式日志的固定列宽（与 libs/Log_Lib.py 的规范一致）
NEW_LOG_WIDTH = 85
NEW_LEVEL0_PREFIX = 28
NEW_LEVEL1_PREFIX = 44
NEW_TIMESTAMP_WIDTH = 16
_NEW_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}:\d{2}:\d{2}\.\d{2}$")
_NEW_TAG_RE = re.compile(r"^[A-Z]{4}$")
_NEW_SCORE_FIELD_RE = re.compile(r"^(?:-----|\d\.\d{3})$")


@dataclass(frozen=True)
class LogRecord:
    """新格式日志的一行：主行带完整字段，续行继承所属主行的字段。"""

    line_no: int
    level: int
    timestamp: str
    tag: str
    score: str | None
    task: str | None
    account: str | None
    text: str
    is_continuation: bool = False


def _take_columns(text, width):
    """从 text 头部取恰好 width 显示列的字段，返回 (字段, 剩余文本)；不够返回 (None, text)。"""
    used = 0
    for index, ch in enumerate(text):
        used += Log_Lib._char_width(ch)
        if used == width:
            return text[:index + 1], text[index + 1:]
        if used > width:
            return None, text
    return None, text


def _strip_level0_padding(line, payload):
    """去掉 0 级行尾补位；正文以 - 结尾时只切到零宽标记前。"""
    if Log_Lib.LEVEL0_PADDING_MARKER in payload:
        return payload.split(Log_Lib.LEVEL0_PADDING_MARKER, 1)[0]
    return payload.rstrip("-") if _display_width(line) == NEW_LOG_WIDTH else payload


def _strip_continuation_marker(payload):
    """去掉续行缩进后的零宽标记；无标记时原样返回（兼容旧日志）。"""
    if payload.startswith(Log_Lib.CONTINUATION_MARKER):
        return payload[len(Log_Lib.CONTINUATION_MARKER):]
    return payload


def parse_new_log_line(line, line_no=0):
    """把一条新格式主行解析成 LogRecord；不是主行时返回 None（旧格式行也返回 None）。

    0 级行尾的 `-` 是补位，解析出的 text 会去掉它；1 级的 task/account 槽按显示列切，
    task 保留完整名称（去掉全角补位空格），account 保留两位简称。ACCT 也是普通 1 级行。
    """
    if len(line) < NEW_LEVEL0_PREFIX:
        return None
    timestamp = line[:NEW_TIMESTAMP_WIDTH]
    if not _NEW_TIMESTAMP_RE.match(timestamp) or line[NEW_TIMESTAMP_WIDTH] != " ":
        return None
    rest = line[NEW_TIMESTAMP_WIDTH + 1:]
    level = 0
    if rest.startswith("    "):
        level = 1
        rest = rest[4:]
    if len(rest) < 11:
        return None
    tag = rest[:4]
    score_field = rest[5:10]
    if (not _NEW_TAG_RE.match(tag) or rest[4] != " " or rest[10] != " "
            or not _NEW_SCORE_FIELD_RE.match(score_field)):
        return None
    payload = rest[11:]
    score = None if score_field == "-----" else score_field
    if level == 0:
        text = _strip_level0_padding(line, payload)
        return LogRecord(line_no, 0, timestamp, tag, score, None, None, text)

    task_field, after_task = _take_columns(payload, 8)
    if task_field is None or not after_task.startswith(" "):
        return None
    account_field, after_account = _take_columns(after_task[1:], 2)
    if account_field is None or not after_account.startswith(" "):
        return None
    return LogRecord(
        line_no, 1, timestamp, tag, score,
        task_field.rstrip(" 　"), account_field.rstrip(" "), after_account[1:],
    )


def parse_new_log_lines(lines):
    """逐行解析新格式日志，返回按行号排列的 LogRecord（含续行）。

    续行不带时间戳/标签/分数，按 28（0 级）或 44（1 级）个前导空格识别，去掉缩进后的
    零宽续行标记并继承上一条主行；无标记的新格式旧日志仍按空格兜底。0 级续行末尾同样
    会去掉 `-` 补位。旧格式行原样跳过（返回列表中不出现）。
    """
    records = []
    current = None
    for line_no, line in enumerate(lines):
        record = parse_new_log_line(line, line_no)
        if record is not None:
            records.append(record)
            current = record
            continue
        if not line.strip():
            continue
        if current is not None and current.level == 0 and line.startswith(" " * NEW_LEVEL0_PREFIX):
            payload = _strip_continuation_marker(line[NEW_LEVEL0_PREFIX:])
            text = _strip_level0_padding(line, payload)
            if not text.strip():
                continue
            records.append(replace(current, line_no=line_no, text=text, is_continuation=True))
            continue
        if current is not None and current.level == 1 and line.startswith(" " * NEW_LEVEL1_PREFIX):
            text = _strip_continuation_marker(line[NEW_LEVEL1_PREFIX:])
            if not text.strip():
                continue
            records.append(replace(
                current, line_no=line_no, text=text, is_continuation=True,
            ))
            continue
        current = None
    return records


def _score_key(token):
    """把得分 token 归一成 3 位小数字符串，供新旧格式与 index.tsv 互相比较。"""
    if not token:
        return None
    try:
        value = float(token)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value):
        return None
    return f"{value:.3f}"


# ----------------------------------------------------------------- 读文件


def parse_index(shot_dir):
    """读 index.tsv，返回按序号排列的行字典列表。缺文件或只有表头时返回空列表。

    旧版 10 列：序号 时间 结果 来源 模板 得分 阈值 尺寸 裁剪偏移 文件。
    新版在末尾追加「类别」「标签」两列；旧文件按 match/空标签补齐。
    """
    path = os.path.join(shot_dir, INDEX_NAME)
    if not os.path.isfile(path):
        return []
    rows = []
    with open(path, "r", encoding="utf-8") as handle:
        header = handle.readline()
        if not header.strip():
            return []
        for line in handle:
            line = line.rstrip("\r\n")
            if not line.strip():
                continue
            cells = line.split("\t")
            if len(cells) < 12:
                cells = cells + [""] * (12 - len(cells))
            rows.append({
                "序号": cells[0],
                "时间": cells[1],
                "结果": cells[2],
                "来源": cells[3],
                "模板": cells[4],
                "得分": cells[5],
                "阈值": cells[6],
                "尺寸": cells[7],
                "偏移": cells[8],
                "文件": cells[9],
                "类别": cells[10] or "match",
                "标签": cells[11],
            })
    return rows


def row_category(row):
    """返回图片类别；旧索引行没有该字段时视为 match。"""
    return (row.get("类别") or "match").strip() or "match"


def row_label(row):
    return (row.get("标签") or "").strip()


def load_run_meta(shot_dir):
    """读 run.json；没有或内容不是对象时返回 None（旧 shots_* 目录走旧报告）。"""
    path = os.path.join(shot_dir, RUN_META_NAME)
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "r", encoding="utf-8") as handle:
            meta = json.load(handle)
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) else None


def find_log(shot_dir):
    """找运行目录对应的日志。

    新运行包固定是目录内的 run.log；旧 shots_<stamp> 仍由 stamp 反推同 stamp 的
    <prefix>_<stamp>.log。stamp 里带 `:` 之外的分隔符全是 `-`，不会与日志前缀冲突。

    新运行包的 RunSession 固定把日志放进目录内的 run.log；
    老目录的 .log 则仍在截图目录内或与截图目录同级——两处都找，先看目录内。
    """
    run_log = os.path.join(shot_dir, RUN_LOG_NAME)
    if os.path.isfile(run_log):
        return run_log
    name = os.path.basename(shot_dir.rstrip("\\/"))
    if not name.startswith(SHOT_PREFIX):
        return None
    stamp = name[len(SHOT_PREFIX):]
    pattern = "*_" + stamp + ".log"
    for folder in (shot_dir, os.path.dirname(shot_dir)):
        hits = sorted(glob.glob(os.path.join(folder, pattern)))
        if hits:
            return hits[0]
    return None


def read_log(path):
    """按行读日志，去掉行尾。文件不存在时返回空列表并提示。"""
    if not path or not os.path.isfile(path):
        return []
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return [line.rstrip("\r\n") for line in handle]


def iter_shot_dirs(root=LOGS_DIR):
    """列出 logs 下所有新 run_* 与旧 shots_* 目录，按路径（含日期与时间）升序。"""
    if not os.path.isdir(root):
        return []
    found = []
    for month in sorted(os.listdir(root)):
        month_dir = os.path.join(root, month)
        if not os.path.isdir(month_dir):
            continue
        for day in sorted(os.listdir(month_dir)):
            day_dir = os.path.join(month_dir, day)
            if not os.path.isdir(day_dir):
                continue
            for entry in sorted(os.listdir(day_dir)):
                full = os.path.join(day_dir, entry)
                if not os.path.isdir(full):
                    continue
                if entry.startswith(SHOT_PREFIX) or entry.startswith(RUN_PREFIX):
                    found.append(full)
    return found


# ----------------------------------------------------------------- 对齐


def align_rows(rows, lines):
    """给每一行找它在日志里的位置，返回与 rows 等长的位置列表（找不到为 None）。

    求的是「帧序与行号同时递增」的最长公共子序列（LCS）：帧的顺序与日志顺序天然一致，
    但同一得分在一次运行里会反复出现（实测 379 帧的运行里 `0.011` 出现 19 次），
    「往后找第一处同分行」的贪心会先把后面才对得上的行消耗掉，越走越偏——
    同一份数据贪心只对上 18 帧，LCS 能对上 192 帧。

    实现用 Hunt-Szymanski：按帧顺序展开候选 (行号, 帧号)，同一帧内的候选按行号倒序
    （保证一帧最多贡献一个配对），再用二分对行号序列求严格递增的最长上升子序列。
    规模上 379 帧 × 192 条得分行不到 0.1 秒，几千帧也没问题。
    """
    positions = [None] * len(rows)

    # 得分 -> 出现它的日志行号（一次扫描建索引，避免逐帧重扫日志）
    line_numbers = {}
    new_records = {record.line_no: record for record in parse_new_log_lines(lines)}
    for index, line in enumerate(lines):
        record = new_records.get(index)
        if record is not None:
            # 新格式按结构取分数：续行、消息正文里的数字都不算得分。
            tokens = [] if record.is_continuation or record.score is None else [record.score]
        else:
            # 旧格式只从行首 TAG- 后的固定分数槽取分，正文里的数字不是得分。
            match = _OLD_LOG_SCORE_RE.match(line)
            tokens = [match.group("score")] if match else []
        for token in tokens:
            key = _score_key(token)
            if key is not None:
                line_numbers.setdefault(key, []).append(index)

    tails = []        # tails[k]：长度为 k+1 的上升子序列的末尾行号
    nodes = []        # 只追加：nodes[i] = (帧号, 行号, 父节点下标)
    slot_node = []    # slot_node[k]：tails[k] 对应的节点下标

    for frame, row in enumerate(rows):
        # 手动截图和检查失败截图没有判定得分，不参加得分 LCS。
        if row_category(row) != "match":
            continue
        score = _score_key((row["得分"] or "").strip())
        candidates = line_numbers.get(score) if score is not None else None
        if not candidates:
            continue
        for line_no in reversed(candidates):
            slot = bisect.bisect_left(tails, line_no)
            if slot < len(tails) and tails[slot] == line_no:
                # 这一行已经被更早的帧用掉了，换成当前帧不会让子序列更长
                continue
            parent = slot_node[slot - 1] if slot > 0 else -1
            nodes.append((frame, line_no, parent))
            index = len(nodes) - 1
            if slot == len(tails):
                tails.append(line_no)
                slot_node.append(index)
            else:
                tails[slot] = line_no
                slot_node[slot] = index

    # 从最优末尾回溯出所有配对
    if slot_node:
        current = slot_node[-1]
        while current >= 0:
            frame, line_no, parent = nodes[current]
            positions[frame] = line_no
            current = parent
    return positions


def _clock_seconds(moment):
    """把 time/datetime 转成当天秒数；只看时分秒，日期另由调用方处理跨天。"""
    return moment.hour * 3600 + moment.minute * 60 + moment.second + moment.microsecond / 1_000_000


def _new_log_anchor_times(lines):
    """返回新格式日志主行的 [(秒数, 行号)]，按行号升序，并处理跨午夜。"""
    anchors = []
    previous = None
    day_offset = 0
    for record in parse_new_log_lines(lines):
        if record.is_continuation:
            continue
        try:
            moment = datetime.datetime.strptime(record.timestamp, "%m%d-%H:%M:%S.%f")
        except (TypeError, ValueError):
            continue
        seconds = _clock_seconds(moment) + day_offset
        if previous is not None and seconds < previous - 12 * 3600:
            day_offset += 24 * 3600
            seconds += 24 * 3600
        anchors.append((seconds, record.line_no))
        previous = seconds
    return anchors


def _manual_row_position(seconds, anchors, total_lines):
    """按时间找日志插入点：第一条不早于截图时间的日志行；都更早则放在文件尾。"""
    if seconds is None or not anchors:
        return None
    keys = [item[0] for item in anchors]
    index = bisect.bisect_left(keys, seconds)
    if index >= len(anchors):
        return total_lines
    return anchors[index][1]


def align_run_rows(rows, lines):
    """运行包的对齐：match 用得分 LCS，capture/check_fail 只用时间锚点插入。

    两类结果共用一个位置列表，后续按图序切区间时不会互相吞日志。时间锚点不参与
    得分匹配，也不为找不到时间的帧编造位置。手动帧只能落在相邻已对齐 match
    位置之间；时间与得分顺序矛盾时不强行配对，按未对齐处理。
    """
    positions = align_rows(rows, lines)
    anchors = _new_log_anchor_times(lines)
    if not anchors:
        return positions
    # 跨午夜基准必须从日志首条锚点起步：午夜前如果全是 match 行，手动行里
    # 看不到午夜前的时刻，不能等第一条手动行才建立基准。
    previous_seconds = anchors[0][0]
    day_offset = 0
    manual_positions = []
    for index, row in enumerate(rows):
        if row_category(row) == "match":
            continue
        moment = parse_time(row.get("时间") or "")
        if moment is None:
            continue
        seconds = _clock_seconds(moment) + day_offset
        if previous_seconds is not None and seconds < previous_seconds - 12 * 3600:
            day_offset += 24 * 3600
            seconds += 24 * 3600
        previous_seconds = seconds
        manual_positions.append((index, _manual_row_position(seconds, anchors, len(lines))))

    # 可信边界来自已对齐的 match 行；手动锚点超出前后边界说明时间与得分顺序
    # 矛盾，宁可标未对齐，也不能覆盖 match 的 LCS 位置。
    aligned_matches = [
        (index, position) for index, position in enumerate(positions)
        if row_category(rows[index]) == "match" and position is not None
    ]
    match_frames = [item[0] for item in aligned_matches]
    for index, candidate in manual_positions:
        if candidate is None:
            continue
        slot = bisect.bisect_left(match_frames, index)
        previous_position = aligned_matches[slot - 1][1] if slot > 0 else None
        next_position = aligned_matches[slot][1] if slot < len(aligned_matches) else None
        if previous_position is not None and candidate < previous_position:
            candidate = None
        if next_position is not None and candidate > next_position:
            candidate = None
        positions[index] = candidate

    # 边界检查后仍可能出现同一区间内多张手动帧的锚点倒退；只淘汰倒退的手动
    # 位置，不触碰 match。
    last_position = None
    for index, position in enumerate(positions):
        if position is None:
            continue
        if row_category(rows[index]) == "match":
            last_position = position
            continue
        if last_position is not None and position < last_position:
            positions[index] = None
            continue
        last_position = position
    return positions


def section_ranges(positions, total_lines):
    """把「每帧的日志区间」算出来：从本帧的判定行到下一帧出现位置之前。

    返回与 positions 等长的 [(start, end)]；未对齐的帧拿到 (None, None)。
    倒序区间同样按未对齐处理，不能扩到文件尾把同一段日志再收一遍。
    """
    # 先算「下一个有位置的行」在哪，避免多帧连续未对齐时区间断开
    next_pos = [None] * len(positions)
    upcoming = None
    for index in range(len(positions) - 1, -1, -1):
        next_pos[index] = upcoming
        if positions[index] is not None:
            upcoming = positions[index]
    ranges = []
    for index, start in enumerate(positions):
        if start is None:
            ranges.append((None, None))
            continue
        end = next_pos[index]
        if end is None:
            end = total_lines
        ranges.append((None, None) if end < start else (start, end))
    return ranges


# ----------------------------------------------------------------- 格式化


def human_size(count):
    """字节数转人话，与 tools/clean_logs.py 的口径保持一致。"""
    if count < 1024:
        return "%d B" % count
    if count < 1024 * 1024:
        return "%.1f KB" % (count / 1024.0)
    if count < 1024 * 1024 * 1024:
        return "%.1f MB" % (count / 1024.0 / 1024.0)
    return "%.2f GB" % (count / 1024.0 / 1024.0 / 1024.0)


def human_span(seconds):
    """秒数转「1 分 12 秒」这种，超过一小时给小时。"""
    seconds = int(round(seconds))
    if seconds < 0:
        seconds += 24 * 3600
    if seconds < 60:
        return "%d 秒" % seconds
    if seconds < 3600:
        return "%d 分 %d 秒" % (seconds // 60, seconds % 60)
    return "%d 小时 %d 分" % (seconds // 3600, seconds % 3600 // 60)


def parse_time(text):
    """解析 index.tsv 的 HH:MM:SS.mmm，失败返回 None。"""
    try:
        return datetime.datetime.strptime(text, "%H:%M:%S.%f")
    except (TypeError, ValueError):
        return None


def shot_dir_size(shot_dir):
    """目录里所有文件的总字节数（不含 index.md 本身）。"""
    total = 0
    for entry in os.listdir(shot_dir):
        if entry == OUTPUT_NAME:
            continue
        path = os.path.join(shot_dir, entry)
        if os.path.isfile(path):
            try:
                total += os.path.getsize(path)
            except OSError:
                pass
    return total


# ----------------------------------------------------------------- 渲染


def template_stats_lines(rows):
    """按模板统计的 markdown 行；旧报告与新运行包共用。"""
    stats = {}
    for row in rows:
        if row_category(row) != "match":
            continue
        key = row["模板"] or "未知"
        item = stats.setdefault(key, {"count": 0, "hit": 0, "best": None, "worst": None})
        item["count"] += 1
        if row["结果"] == "hit":
            item["hit"] += 1
        value = parse_float(row["得分"])
        if value is not None:
            if item["best"] is None or value < item["best"]:
                item["best"] = value
            if item["worst"] is None or value > item["worst"]:
                item["worst"] = value

    out = []
    if stats:
        out.append("按模板：")
        out.append("")
        out.append("| 模板 | 次数 | 命中 | 未命中 | 最好 | 最差 |")
        out.append("|---|---|---|---|---|---|")
        ordered = sorted(stats.items(), key=lambda pair: (-pair[1]["count"], pair[0]))
        for name, item in ordered:
            out.append("| %s | %d | %d | %d | %s | %s |" % (
                name, item["count"], item["hit"], item["count"] - item["hit"],
                fmt_score(item["best"]), fmt_score(item["worst"]),
            ))
        out.append("")
    return out


def build_summary(run_name, rows, lines, log_name, log_lines, shot_dir):
    """顶部汇总：张数、命中率、体积、跨度、按模板统计、未对齐数量。"""
    total = len(rows)
    missed = [row for row in rows if row["结果"] != "hit"]
    hits = total - len(missed)
    rate = (hits * 100.0 / total) if total else 0.0

    times = [parse_time(row["时间"]) for row in rows]
    times = [value for value in times if value is not None]
    if len(times) >= 2:
        span = human_span((times[-1] - times[0]).total_seconds())
        span_text = "%s ~ %s（%s）" % (rows[0]["时间"], rows[-1]["时间"], span)
    elif times:
        span_text = rows[0]["时间"]
    else:
        span_text = "未知"

    out = []
    out.append("# 调试截图 · %s" % run_name)
    out.append("")
    out.append("- 总张数：**%d**（hit %d / miss %d）· 命中率 %.1f%%" % (total, hits, len(missed), rate))
    out.append("- 体积：%s" % human_size(shot_dir_size(shot_dir)))
    out.append("- 跨度：%s" % span_text)
    if log_name:
        out.append("- 日志：`%s`（%d 行）" % (log_name, log_lines))
    else:
        out.append("- 日志：**没有找到同名 .log**，只有图片明细")
    unaligned = sum(1 for row in rows if row["_区间"][0] is None)
    if unaligned:
        out.append("- 未对齐的帧：%d 张（这几次判定调用方没有打印得分，不编造上下文）" % unaligned)
    out.append("")

    # 按模板统计（次数多的排前面，同次数按名字，保证多次渲染结果一致）
    out.extend(template_stats_lines(rows))
    return out


def _md_cell(value):
    """把任意值压成单行 markdown 表格单元格。"""
    text = str(value if value is not None else "")
    return text.replace("\r", " ").replace("\n", " ").replace("|", "\\|")


def shot_anchor(sequence):
    text = str(sequence)
    return "shot-%s" % (text.zfill(4) if text.isdigit() else text)


def build_run_summary(run_dir, meta, rows, lines, log_name, log_lines):
    """新运行包顶部：运行元数据、outcome、失败检查、完整检查清单和图片统计。"""
    meta = meta or {}
    name = meta.get("name") or os.path.basename(run_dir.rstrip("\\/"))
    out = ["# 运行报告 · %s" % name, ""]
    kind = meta.get("kind") or "未知"
    out.append("- 类型：`%s` · 名称：`%s`" % (kind, name))
    out.append("- 结果：**%s**" % (meta.get("outcome") or "未知"))
    started = meta.get("started_at") or "未知"
    ended = meta.get("ended_at") or "未知"
    duration = meta.get("duration_ms")
    duration_text = human_span(duration / 1000.0) if isinstance(duration, (int, float)) else "未知"
    out.append("- 时间：%s ~ %s（%s）" % (started, ended, duration_text))
    if log_name:
        out.append("- 日志：[`%s`](%s)（%d 行）" % (log_name, log_name, log_lines))
    else:
        out.append("- 日志：**没有找到 run.log**")

    checks = meta.get("checks") if isinstance(meta.get("checks"), list) else []
    failed = [item for item in checks if isinstance(item, dict) and not item.get("ok")]
    passed = [item for item in checks if isinstance(item, dict) and item.get("ok")]
    if checks:
        out.append("- 检查：%d 项 · 通过 %d · 失败 %d" % (len(checks), len(passed), len(failed)))
    else:
        out.append("- 检查：没有检查项")

    counts = {}
    for row in rows:
        counts[row_category(row)] = counts.get(row_category(row), 0) + 1
    match_rows = [row for row in rows if row_category(row) == "match"]
    hits = sum(1 for row in match_rows if row["结果"] == "hit")
    out.append("- 图片：**%d** 张（match %d：hit %d / miss %d；capture %d；check_fail %d）" % (
        len(rows), len(match_rows), hits, len(match_rows) - hits,
        counts.get("capture", 0), counts.get("check_fail", 0),
    ))
    unaligned = sum(1 for row in rows if row.get("_区间", (None, None))[0] is None)
    if unaligned:
        out.append("- 未对齐的帧：%d 张（找不到对应日志，不编造上下文）" % unaligned)
    error = meta.get("error")
    if error:
        if isinstance(error, dict):
            out.append("- 异常：`%s`: %s" % (
                error.get("type") or "Error", _md_cell(error.get("message") or ""),
            ))
        else:
            out.append("- 异常：%s" % _md_cell(error))
    out.append("")

    if failed:
        out.append("## 失败检查")
        out.append("")
        for item in failed:
            check_id = _md_cell(item.get("id") or "未命名")
            detail = _md_cell(item.get("detail") or "")
            shot = item.get("shot")
            line = "- **`%s`**：%s" % (check_id, detail or "（无详情）")
            if shot is not None:
                line += " · [查看截图](#%s)" % shot_anchor(shot)
            out.append(line)
        out.append("")

    out.append("## 检查清单")
    out.append("")
    if checks:
        out.append("| 状态 | 检查项 | 详情 | 截图 |")
        out.append("|---|---|---|---|")
        for item in checks:
            if not isinstance(item, dict):
                continue
            ok = bool(item.get("ok"))
            shot = item.get("shot")
            link = "[#%s](#%s)" % (str(shot).zfill(4), shot_anchor(shot)) if shot is not None else "-"
            out.append("| %s | `%s` | %s | %s |" % (
                "通过" if ok else "失败", _md_cell(item.get("id") or ""),
                _md_cell(item.get("detail") or ""), link,
            ))
    else:
        out.append("本次没有检查项。")
    out.append("")

    out.extend(template_stats_lines(rows))
    return out


def parse_float(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def fmt_score(value):
    return "-" if value is None else "%.3f" % value


def render_frame(row, lines, section, shot_dir):
    """渲染单帧：标题 + 图 + 一行元信息 + 这帧之后的日志。"""
    start, end = section
    category = row_category(row)
    sequence = row["序号"].zfill(4)
    out = []
    out.append('<a id="%s"></a>' % shot_anchor(row["序号"]))
    out.append("")
    if category == "match":
        marker = "hit" if row["结果"] == "hit" else "miss"
        out.append("## #%s %s · %s · %s（阈值 %s）· %s" % (
            sequence, marker, row["模板"] or "未知",
            row["得分"] or "-", row["阈值"] or "-", row["时间"] or "-",
        ))
    else:
        marker = "检查失败" if category == "check_fail" else category
        out.append("## #%s %s · %s · %s" % (
            sequence, marker, row_label(row) or "未命名", row["时间"] or "-",
        ))
    out.append("")

    image_path = os.path.join(shot_dir, row["文件"])
    if row["文件"] and os.path.isfile(image_path):
        out.append("![](%s)" % row["文件"])
    else:
        out.append("> 图片缺失：`%s`" % (row["文件"] or "(空)"))
    out.append("")

    if category == "match":
        meta = ["来源 `%s`" % (row["来源"] or "-"), "尺寸 %s" % (row["尺寸"] or "-")]
        if row["偏移"] and row["偏移"] != "-":
            meta.append("裁剪偏移 %s（坐标是相对这块裁剪的）" % row["偏移"])
        out.append("*%s*" % " · ".join(meta))
        out.append("")

    if start is not None and end is not None and end > start:
        body = lines[start:end]
        if body:
            out.append("```text")
            out.extend(body)
            out.append("```")
            out.append("")
    return out


def fold_key(row):
    """折叠用的键：同模板 + 同结果，认为是一轮轮询里的同一件事。"""
    category = row_category(row)
    if category != "match":
        return (category, row_label(row))
    return (row["结果"], row["模板"])


def group_runs(rows):
    """把连续同 fold_key 的行切成段，返回 [(key, [rows...])]。"""
    groups = []
    for row in rows:
        key = fold_key(row)
        if groups and groups[-1][0] == key:
            groups[-1][1].append(row)
        else:
            groups.append((key, [row]))
    return groups


def render_run(shot_dir, miss_only=False, by_template=False, fold=True):
    """渲染一次运行，返回 index.md 的文本行列表。"""
    rows = parse_index(shot_dir)
    log_path = find_log(shot_dir)
    lines = read_log(log_path)
    meta = load_run_meta(shot_dir)
    run_name = os.path.basename(shot_dir.rstrip("\\/"))
    is_new_run = meta is not None or run_name.startswith(RUN_PREFIX)

    positions = align_run_rows(rows, lines) if is_new_run else align_rows(rows, lines)
    ranges = section_ranges(positions, len(lines))
    for row, section in zip(rows, ranges):
        row["_区间"] = section

    if run_name.startswith(SHOT_PREFIX):
        run_name = run_name[len(SHOT_PREFIX):]
    log_name = os.path.basename(log_path) if log_path else None

    out = []
    if not rows:
        if is_new_run:
            out.extend(build_run_summary(shot_dir, meta, rows, lines, log_name, len(lines)))
            out.append("## 图片")
            out.append("")
            out.append("本次运行没有保存图片。")
            out.append("")
        else:
            out.append("# 调试截图 · %s" % run_name)
            out.append("")
            out.append("> 没有可渲染的记录：`%s` 不存在或只有表头。" % INDEX_NAME)
            out.append("")
            out.append("这通常说明这次运行开了截图档位但一次匹配都没发生（或早就退出了）。")
        return out

    if is_new_run:
        out.extend(build_run_summary(shot_dir, meta, rows, lines, log_name, len(lines)))
    else:
        out.extend(build_summary(run_name, rows, lines, log_name, len(lines), shot_dir))

    # 第一帧之前的日志，是这次运行的开头（任务开始、账号切换、跳过说明之类）
    first_start = next((row["_区间"][0] for row in rows if row["_区间"][0] is not None), None)
    if first_start:
        leading = lines[:first_start]
        if leading:
            out.append("## 开头的日志（第 1~%d 行，还没有任何匹配判定）" % first_start)
            out.append("")
            if fold and len(leading) > LEAD_MAX_LINES:
                out.append("<details><summary>展开 %d 行</summary>" % len(leading))
                out.append("")
                out.append("```text")
                out.extend(leading)
                out.append("```")
                out.append("")
                out.append("</details>")
            else:
                out.append("```text")
                out.extend(leading)
                out.append("```")
            out.append("")

    shown = [
        row for row in rows
        if not (miss_only and row_category(row) == "match" and row["结果"] == "hit")
    ]

    if by_template:
        out.extend(render_by_template(shown, lines, shot_dir, fold))
    else:
        out.extend(render_chronological(shown, lines, shot_dir, fold))

    return out


def render_chronological(rows, lines, shot_dir, fold):
    out = []
    if not rows:
        out.append("> 按当前筛选条件（`--miss-only`）没有任何帧可显示。")
        out.append("")
        return out
    for _key, chunk in group_runs(rows) if fold else [(None, [row]) for row in rows]:
        if len(chunk) < FOLD_MIN:
            for row in chunk:
                out.extend(render_frame(row, lines, row["_区间"], shot_dir))
                out.append("---")
                out.append("")
            continue
        # 连拍段：第一张正常显示，其余折进 details，避免 120 张几乎一样的画面刷屏
        head = chunk[0]
        rest = chunk[1:]
        out.extend(render_frame(head, lines, head["_区间"], shot_dir))
        if row_category(head) == "match":
            result_text = "命中" if head["结果"] == "hit" else "未命中"
        elif row_category(head) == "check_fail":
            result_text = "检查失败"
        else:
            result_text = "手动截图"
        out.append("<details><summary>此处还有 %d 张相同画面（#%s ~ #%s，%s · %s）</summary>" % (
            len(rest), rest[0]["序号"].zfill(4), rest[-1]["序号"].zfill(4),
            row_label(head) or head["模板"] or "未知", result_text,
        ))
        out.append("")
        for row in rest:
            out.extend(render_frame(row, lines, row["_区间"], shot_dir))
        out.append("</details>")
        out.append("")
        out.append("---")
        out.append("")
    return out


def render_by_template(rows, lines, shot_dir, fold):
    """按模板分组：同一模板的帧集中在一起，方便回答「这个模板到底认不认得出」。"""
    out = []
    if not rows:
        out.append("> 按当前筛选条件（`--miss-only`）没有任何帧可显示。")
        out.append("")
        return out
    buckets = {}
    order = []
    for row in rows:
        category = row_category(row)
        if category == "capture":
            key = "手动截图"
        elif category == "check_fail":
            key = "检查失败截图"
        elif category != "match":
            key = category
        else:
            key = row["模板"] or "未知"
        if key not in buckets:
            buckets[key] = []
            order.append(key)
        buckets[key].append(row)
    # 出现次数多的模板排前面
    order.sort(key=lambda name: (-len(buckets[name]), name))
    for name in order:
        chunk = buckets[name]
        miss = sum(1 for row in chunk if row_category(row) == "match" and row["结果"] != "hit")
        out.append("## 模板：%s（%d 次，未命中 %d）" % (name, len(chunk), miss))
        out.append("")
        for row in chunk:
            out.extend(render_frame(row, lines, row["_区间"], shot_dir))
            out.append("---")
            out.append("")
    return out


def write_index(shot_dir, text_lines):
    """写 index.md（UTF-8，换行用 \\n：markdown 渲染器都认，不必跟仓库的 CRLF 走）。"""
    path = os.path.join(shot_dir, OUTPUT_NAME)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(text_lines).rstrip("\n") + "\n")
    return path


# ----------------------------------------------------------------- 入口


def resolve_targets(args):
    """按参数决定要渲染哪些 shots 目录。返回 (目录列表, 错误信息)。"""
    explicit = args.log
    if explicit:
        path = explicit if os.path.isabs(explicit) else os.path.join(PROJECT_ROOT, explicit)
        if os.path.isdir(path):
            return [path], None
        if os.path.isfile(path):
            if os.path.basename(path) == RUN_LOG_NAME:
                return [os.path.dirname(path)], None
            # 给了 .log：按同 stamp 反推 shots 目录
            stem = os.path.splitext(os.path.basename(path))[0]
            shot_dir = os.path.join(os.path.dirname(path), SHOT_PREFIX + stem[-19:])
            if os.path.isdir(shot_dir):
                return [shot_dir], None
            return [], "这个日志没有对应的截图目录：%s" % shot_dir
        return [], "路径不存在：%s" % path

    found = iter_shot_dirs()
    if not found:
        return [], "logs 下还没有任何运行目录（先运行一次，或检查 logs 路径）"
    if args.all:
        return found, None
    return [found[-1]], None


def main():
    parser = argparse.ArgumentParser(description="把运行包与日志渲染成可读的图文对照（index.md）")
    parser.add_argument("--log", help="指定某次运行：run_* 目录、run.log 或旧 .log/shots_* 目录")
    parser.add_argument("--all", action="store_true", help="渲染 logs 下所有 run_* 与 shots_* 目录")
    parser.add_argument("--miss-only", action="store_true", help="只输出未命中的帧")
    parser.add_argument("--by-template", action="store_true", help="按模板分组而不是按时间顺序")
    parser.add_argument("--no-fold", action="store_true", help="轮询连拍段也全部展开")
    args = parser.parse_args()

    targets, error = resolve_targets(args)
    if error:
        print(error)
        return 1

    for shot_dir in targets:
        text_lines = render_run(
            shot_dir,
            miss_only=args.miss_only,
            by_template=args.by_template,
            fold=not args.no_fold,
        )
        path = write_index(shot_dir, text_lines)
        rows = parse_index(shot_dir)
        matched = [row for row in rows if row_category(row) == "match"]
        missed = sum(1 for row in matched if row["结果"] != "hit")
        print("%s  (%d 张，match %d，未命中 %d)  ->  %s" % (
            os.path.basename(shot_dir.rstrip("\\/")), len(rows), len(matched), missed,
            os.path.relpath(path, PROJECT_ROOT),
        ))
    return 0


if __name__ == "__main__":
    sys.exit(main())
