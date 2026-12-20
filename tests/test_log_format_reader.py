# -*- coding: utf-8 -*-
"""新格式日志读取端回归：坏行拒绝、旧格式兼容、混合日志对齐。"""

import os
import sys
from datetime import datetime

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS_DIR = os.path.join(PROJECT_ROOT, "tools")
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import render_shots  # noqa: E402
from libs import Log_Lib  # noqa: E402

WHEN = datetime(2026, 12, 19, 20, 18, 13, 120000)


def new_line(text, *, tag="INFO", level=1, score=None, task="邮件领取", account="master"):
    return Log_Lib.format_lines(
        tag, text, level=level, score=score,
        task=task if level else None, account=account if level else None,
        when=WHEN,
    )


def old_line(score, text):
    return "        INFO- %s %s" % (score, text)


def test_parse_new_log_line拒绝旧格式和残缺行():
    assert render_shots.parse_new_log_line(old_line("0.123", "旧格式")) is None
    assert render_shots.parse_new_log_line("2026-12-19 20:18:13.120 INFO 旧版候选格式") is None

    valid = new_line("检测到进入庭院")[0]
    assert render_shots.parse_new_log_line(valid[:20]) is None
    assert render_shots.parse_new_log_line(valid.replace("INFO ", "info ")) is None
    # 截到 account 槽末尾（少掉后面的分隔空格）仍是残缺行。
    assert render_shots.parse_new_log_line(valid[:valid.index("检测") - 1]) is None


def test_parse_new_log_lines混合新旧跳过旧行并保留行号():
    old = old_line("0.456", "旧格式行")
    lines = [
        old,
        new_line("长" * 40, score=0.123)[0],
        new_line("长" * 40, score=0.123)[1],
        "        TASK- 旧分隔线",
        new_line("检测到进入庭院", score=0.789)[0],
    ]
    records = render_shots.parse_new_log_lines(lines)
    assert [record.line_no for record in records] == [1, 2, 4]
    assert records[0].text + records[1].text == "长" * 40
    assert records[0].is_continuation is False
    assert records[1].is_continuation is True
    assert records[2].score == "0.789"


def test_align_rows混合新旧格式():
    lines = [
        old_line("0.456", "旧格式行"),
        new_line("检测到进入庭院", score=0.123)[0],
        "        正文里的 0.999 不算分",
        new_line("未找到太鼓", score=0.789)[0],
    ]
    rows = [{"得分": "0.456"}, {"得分": "0.123"}, {"得分": "0.789"}]
    assert render_shots.align_rows(rows, lines) == [0, 1, 3]


def test_续行显式标记与无标记旧日志兼容():
    lines = new_line("a" * 42, score=0.321)
    assert len(lines) == 2
    assert lines[1] == " " * 44 + Log_Lib.CONTINUATION_MARKER + "a"
    assert Log_Lib.display_width(lines[1]) == 45

    records = render_shots.parse_new_log_lines(lines)
    assert len(records) == 2
    assert records[1].is_continuation is True
    assert records[1].text == "a"
    assert Log_Lib.CONTINUATION_MARKER not in records[1].text

    legacy = [lines[0], lines[1].replace(Log_Lib.CONTINUATION_MARKER, "", 1)]
    legacy_records = render_shots.parse_new_log_lines(legacy)
    assert legacy_records[1].is_continuation is True
    assert legacy_records[1].text == records[1].text


def test_续行正文伪TAG与前导空格不另起主行():
    lines = new_line("a" * 41 + "\n  TASK 0.999 伪主行", score=0.321)
    assert len(lines) == 2
    records = render_shots.parse_new_log_lines(lines)
    assert [record.is_continuation for record in records] == [False, True]
    assert records[1].text == "  TASK 0.999 伪主行"
    assert (records[1].tag, records[1].score) == ("INFO", "0.321")


def test_续行之后的主行仍按主行解析():
    lines = new_line("a" * 42, score=0.321)
    lines.append(new_line("检测到进入庭院", score=0.456)[0])
    records = render_shots.parse_new_log_lines(lines)
    assert [record.is_continuation for record in records] == [False, True, False]
    assert (records[2].tag, records[2].score, records[2].text) == ("INFO", "0.456", "检测到进入庭院")


def test_异常正文换行后的伪EROR仍是续行():
    lines = new_line("前文\nEROR ----- 后续", tag="EROR", level=0)
    assert len(lines) == 2
    records = render_shots.parse_new_log_lines(lines)
    assert len(records) == 2
    assert records[1].is_continuation is True
    assert (records[1].tag, records[1].text) == ("EROR", "EROR ----- 后续")

    records = render_shots.parse_new_log_lines(lines + [new_line("检测到进入庭院", score=0.456)[0]])
    assert records[-1].is_continuation is False
    assert records[-1].text == "检测到进入庭院"


def test_续行正文的28或44前导空格保留为内容():
    zero_lines = new_line("前文\n" + " " * 28 + "空格开头", tag="INFO", level=0)
    zero_records = render_shots.parse_new_log_lines(zero_lines)
    assert zero_records[-1].is_continuation is True
    assert zero_records[-1].text == " " * 28 + "空格开头"

    lines = new_line("a" * 42)
    manual = " " * 44 + Log_Lib.CONTINUATION_MARKER + " " * 44 + "x"
    records = render_shots.parse_new_log_lines([lines[0], manual])
    assert records[-1].is_continuation is True
    assert records[-1].text == " " * 44 + "x"


def test_续行含连续空行时跳过空行且保留上下文():
    lines = new_line("前文\n\n\n后文", score=0.321)
    assert len(lines) == 4
    records = render_shots.parse_new_log_lines(lines)
    assert [record.text for record in records] == ["前文", "后文"]
    assert records[1].is_continuation is True
    assert records[1].line_no == 3
    assert records[1].score == "0.321"

    zero_lines = new_line("前文\n\n后文", level=0)
    zero_records = render_shots.parse_new_log_lines(zero_lines)
    assert [record.text for record in zero_records] == ["前文", "后文"]
