# -*- coding: utf-8 -*-
"""调试截图保存的测试。

这一版的重点是「每次匹配判定都出一张图」这条主线的几个硬约束：

1. 默认档位（off）完全零开销，不建目录、不写盘；
2. `miss` 只存未命中，`all` 逐张全存，同一帧连调 5 次就是 5 张图（不做去重）；
3. 图片明细只落 `index.tsv`，控制台不许出现逐张 SHOT 明细；
4. 写盘出错不影响匹配结果，但连续失败 3 次要熔断；
5. `TaskStopped` 不能被 `_record_shot` 的兜底 except 吃掉。

全部用合成图，不碰游戏窗口，也不依赖真实截图。
"""

import os

import cv2
import numpy as np
import pytest

from libs import Basic_Lib
from libs.Log_Lib import log_context
from tools.render_shots import parse_new_log_lines

# 真正的偏好读取函数：autouse 夹具会把它换成「永远没有配置」的替身，
# 需要验真实读盘逻辑的用例从这里取回原件（模块导入时抓一次，之后不受 setattr 影响）。
_REAL_READ_SHOT_PREF = Basic_Lib._read_shot_pref


@pytest.fixture(autouse=True)
def _reset_shot_state(monkeypatch):
    """每个用例前后都把截图状态清干净，避免用例之间互相影响。

    还必须**掐掉 state/gui.json 这一档偏好**：`begin_shots()` 的优先级是
    参数 > gui.json > off，只要这个仓库当前的 gui.json 里 debug_shots 是 all
    （用户在设置弹窗里点过），所有「默认应为 off」的用例就会假失败。
    用例不能依赖「跑测试时工作目录里碰巧没有 gui.json」这种外部条件。
    """
    # 把偏好读取固定成「没有配置」，与真实读盘解耦
    monkeypatch.setattr(Basic_Lib, "_read_shot_pref", lambda: None)
    Basic_Lib._SHOT_MODE = "off"
    Basic_Lib._SHOT_DIR = None
    Basic_Lib._SHOT_SEQ = 0
    Basic_Lib._SHOT_SAVED = 0
    Basic_Lib._SHOT_BYTES = 0
    Basic_Lib._SHOT_FAILS = 0
    Basic_Lib._SHOT_INDEX = None
    Basic_Lib._SHOT_LIMIT = 8000
    yield
    if Basic_Lib._SHOT_INDEX is not None:
        Basic_Lib._SHOT_INDEX.close()
        Basic_Lib._SHOT_INDEX = None
    Basic_Lib._SHOT_MODE = "off"


@pytest.fixture(autouse=True)
def _shot_log_context():
    with log_context(task="截图测试", account="master"):
        yield


def _frame(width=160, height=120):
    """造一张有纹理的三通道图，避免纯色被 JPEG 压成同样大小的文件"""
    rng = np.random.default_rng(7)
    return rng.integers(0, 255, size=(height, width, 3), dtype=np.uint8)


def _log_path(tmp_path):
    """造一个形如 <prefix>_<YYYY-MM-DD_HH-MM-SS>.log 的假日志路径"""
    return str(tmp_path / "console_output_2026-11-05_10-30-00.log")


def _start(tmp_path, mode, log_path=None):
    Basic_Lib.begin_shots(log_path or _log_path(tmp_path), mode=mode)
    return Basic_Lib._SHOT_DIR


# --------------------------------------------------------------- 档位开关


def test_默认档位不产生目录(tmp_path):
    """mode 缺省且没有环境变量、没有 gui.json 时，应保持 off 且不建任何目录"""
    Basic_Lib.begin_shots(_log_path(tmp_path))
    assert Basic_Lib._SHOT_MODE == "off"
    assert Basic_Lib._SHOT_DIR is None
    assert os.listdir(tmp_path) == []


def test_非法档位一律回落off(tmp_path):
    _start(tmp_path, "随便写的值")
    assert Basic_Lib._SHOT_MODE == "off"
    assert Basic_Lib._SHOT_DIR is None


def test_off档调用record_shot不写盘(tmp_path):
    frame = _frame()
    Basic_Lib.begin_shots(_log_path(tmp_path))  # 不传 mode ⇒ off
    Basic_Lib._record_shot(frame, "match_model", "./pic/common/确定.png", 0.3, 0.05, True,
                     left_up=(10, 10), right_down=(50, 50))
    assert Basic_Lib._SHOT_SAVED == 0
    assert os.listdir(tmp_path) == []


def test_显式参数优先于gui_json(tmp_path, monkeypatch):
    """begin_shots(mode=...) 是单次运行的临时覆盖，要压过 gui.json"""
    monkeypatch.setattr(Basic_Lib, "_read_shot_pref", lambda: "all")
    Basic_Lib.begin_shots(_log_path(tmp_path), mode="off")
    assert Basic_Lib._SHOT_MODE == "off"


def test_不再读PAPER_SHOTS环境变量(tmp_path, monkeypatch):
    """PAPER_SHOTS 已废弃：即使进程环境里有，也不能改变档位。

    这是「设置里关着、实际却在存图」那次事故的回归防线——
    环境变量曾排在 gui.json 前面，且不给任何提示，用户无从察觉。
    """
    monkeypatch.setenv("PAPER_SHOTS", "all")
    monkeypatch.setattr(Basic_Lib, "_read_shot_pref", lambda: "off")
    Basic_Lib.begin_shots(_log_path(tmp_path))
    assert Basic_Lib._SHOT_MODE == "off"
    assert Basic_Lib._SHOT_DIR is None


def test_gui_json可以开档(tmp_path, monkeypatch):
    """没有显式参数时，读 state/gui.json 的 debug_shots"""
    monkeypatch.setattr(Basic_Lib, "_read_shot_pref", lambda: "all")
    Basic_Lib.begin_shots(_log_path(tmp_path))
    assert Basic_Lib._SHOT_MODE == "all"
    assert os.path.isdir(Basic_Lib._SHOT_DIR)


def test_gui_json的非法档位回落off(tmp_path, monkeypatch):
    """写坏了也不该开截图——gui.json 是用户能手改的"""
    monkeypatch.setattr(Basic_Lib, "_read_shot_pref", lambda: "随便写的值")
    Basic_Lib.begin_shots(_log_path(tmp_path))
    assert Basic_Lib._SHOT_MODE == "off"
    assert Basic_Lib._SHOT_DIR is None


def test_gui_json坏掉时静默回落off(tmp_path, monkeypatch):
    """gui.json 是用户能手改的，写坏了不能让 begin_shots 崩，也不能误开截图。

    这里用真实的 `_read_shot_pref`（不是替身），验的是它自己的 try/except。
    """
    monkeypatch.setattr(Basic_Lib, "_read_shot_pref", _REAL_READ_SHOT_PREF)
    monkeypatch.chdir(tmp_path)
    os.makedirs("state", exist_ok=True)
    with open(os.path.join("state", "gui.json"), "w", encoding="utf-8") as handle:
        handle.write('{"debug_shots": ')

    Basic_Lib.begin_shots(_log_path(tmp_path))
    assert Basic_Lib._SHOT_MODE == "off"
    assert Basic_Lib._SHOT_DIR is None


def test_真实gui_json能把档位带进来(tmp_path, monkeypatch):
    """走真实的 _read_shot_pref：临时目录里写一份 gui.json，确认能读到。

    这条与上面几条不同——它不替换 _read_shot_pref，直接验路径拼接与 JSON 解析。
    """
    monkeypatch.setattr(Basic_Lib, "_read_shot_pref", _REAL_READ_SHOT_PREF)
    monkeypatch.chdir(tmp_path)
    os.makedirs("state", exist_ok=True)
    with open(os.path.join("state", "gui.json"), "w", encoding="utf-8") as handle:
        handle.write('{"debug_shots": "all"}')

    Basic_Lib.begin_shots(_log_path(tmp_path))
    assert Basic_Lib._SHOT_MODE == "all"
    assert os.path.isdir(Basic_Lib._SHOT_DIR)


# ----------------------------------------------------------- miss / all 语义


def test_miss档只存未命中(tmp_path):
    frame = _frame()
    _start(tmp_path, "miss")
    Basic_Lib._record_shot(frame, "match_model", "./pic/common/确定.png", 0.300, 0.05, True,
                     left_up=(10, 10), right_down=(50, 50))
    assert Basic_Lib._SHOT_SAVED == 0, "命中不该存档"
    Basic_Lib._record_shot(frame, "match_model", "./pic/common/确定.png", 0.900, 0.05, False,
                     left_up=(10, 10), right_down=(50, 50))
    assert Basic_Lib._SHOT_SAVED == 1
    files = [n for n in os.listdir(Basic_Lib._SHOT_DIR) if n.endswith(".jpg")]
    assert len(files) == 1
    assert "_miss_" in files[0]


def test_all档每次匹配都出一张(tmp_path):
    """同一帧连调 5 次 ⇒ 5 个文件 + index.tsv 6 行（含表头），序号连续 1~5"""
    frame = _frame()
    _start(tmp_path, "all")
    for _ in range(5):
        Basic_Lib._record_shot(frame, "match_model", "./pic/common/确定.png", 0.300, 0.05, True,
                         left_up=(10, 10), right_down=(50, 50))

    assert Basic_Lib._SHOT_SAVED == 5, "不做去重，5 次调用必须留 5 张"
    jpgs = sorted(n for n in os.listdir(Basic_Lib._SHOT_DIR) if n.endswith(".jpg"))
    assert len(jpgs) == 5
    assert [n[:6] for n in jpgs] == ["000001", "000002", "000003", "000004", "000005"]

    lines = open(os.path.join(Basic_Lib._SHOT_DIR, "index.tsv"), encoding="utf-8").read().splitlines()
    assert len(lines) == 6
    assert lines[0].split("\t")[0] == "序号"
    assert [line.split("\t")[0] for line in lines[1:]] == ["1", "2", "3", "4", "5"]


def test_不留每张图的log行(tmp_path, capsys):
    """控制台不许出现逐张 SHOT 明细；收尾只有汇总与指路两条"""
    frame = _frame()
    _start(tmp_path, "all")
    for _ in range(3):
        Basic_Lib._record_shot(frame, "match_model", "./pic/common/确定.png", 0.300, 0.05, True,
                         left_up=(10, 10), right_down=(50, 50))
    Basic_Lib.end_shots()

    out = capsys.readouterr().out
    assert all(not record.text.startswith("#") for record in parse_new_log_lines(out.splitlines())), (
        "逐张明细行已取消，图片清单只落 index.tsv"
    )
    records = [record for record in parse_new_log_lines(out.splitlines()) if record.tag == "SHOT"]
    main_records = [record for record in records if not record.is_continuation]
    assert len(main_records) == 2, f"收尾应只有汇总与指路两条，实际 {main_records}"
    assert "本次共保存 3 张" in main_records[0].text
    assert "图文对照已生成" in main_records[1].text
    # 两条主行都顶格，与 TASK 同级
    assert all(record.level == 0 for record in main_records)


def test_达到上限后停止(tmp_path, monkeypatch):
    frame = _frame()
    _start(tmp_path, "all")
    Basic_Lib._SHOT_LIMIT = 3
    for _ in range(6):
        Basic_Lib._record_shot(frame, "match_model", "./pic/common/确定.png", 0.300, 0.05, True,
                         left_up=(10, 10), right_down=(50, 50))
    assert Basic_Lib._SHOT_SAVED == 3
    assert len([n for n in os.listdir(Basic_Lib._SHOT_DIR) if n.endswith(".jpg")]) == 3


# --------------------------------------------------------------- 命名与写盘


def test_模板名里的非法字符被替换(tmp_path):
    name = Basic_Lib._shot_name("match_model", './pic/common/寄养/入:口?*.png', 0.312, False)
    assert name.endswith("_miss_.jpg") or "_miss_" in name
    for bad in '\\/:*?"<>|':
        assert bad not in name


def test_index_tsv列数与时间格式(tmp_path):
    frame = _frame(320, 240)
    _start(tmp_path, "all")
    Basic_Lib._record_shot(frame, "models_rows", "./pic/team/确定.png", 0.123, 0.05, True,
                     left_up=None, offset=(100, 50))

    line = open(os.path.join(Basic_Lib._SHOT_DIR, "index.tsv"), encoding="utf-8").read().splitlines()[1]
    cols = line.split("\t")
    assert len(cols) == 10, "列数与表头必须一致"
    assert cols[0] == "1"
    assert len(cols[1]) == 12 and cols[1][2] == ":" and cols[1][5] == ":", "时间形如 HH:MM:SS.mmm"
    assert cols[2] == "hit"
    assert cols[3] == "models_rows"
    assert cols[5] == "0.123"
    assert cols[7] == "320x240"
    assert cols[8] == "100,50", "裁剪偏移要写进 index.tsv 供对坐标"
    assert cols[9].endswith(".jpg")


def test_裁剪偏移缺省写短横(tmp_path):
    _start(tmp_path, "all")
    Basic_Lib._record_shot(_frame(), "match_model", "./pic/common/确定.png", 0.300, 0.05, True,
                     left_up=(10, 10), right_down=(50, 50))
    line = open(os.path.join(Basic_Lib._SHOT_DIR, "index.tsv"), encoding="utf-8").read().splitlines()[1]
    assert line.split("\t")[8] == "-"


def test_不画框时原图不被修改(tmp_path):
    """Left_up=None 时直接把原图交给写盘，绝不能顺手在上面画东西"""
    frame = _frame()
    before = frame.copy()
    _start(tmp_path, "all")
    Basic_Lib._record_shot(frame, "models_rows", "./pic/team/确定.png", 0.300, 0.05, True,
                     left_up=None, offset=(0, 0))
    assert np.array_equal(frame, before)


def test_有框时会画在副本上(tmp_path):
    frame = _frame()
    before = frame.copy()
    _start(tmp_path, "all")
    Basic_Lib._record_shot(frame, "match_model", "./pic/common/确定.png", 0.300, 0.05, True,
                     left_up=(10, 10), right_down=(50, 50))
    assert np.array_equal(frame, before), "画框必须画在副本上"


def test_中文路径能真的写盘(tmp_path):
    """cv2.imwrite 遇中文路径会静默返回 False，这里验证走的是 imencode+tofile"""
    target = tmp_path / "中文目录" / "截图.jpg"
    target.parent.mkdir()
    assert Basic_Lib.write_image(str(target), _frame()) is True
    assert target.exists() and target.stat().st_size > 0


def test_写盘内容能被读回(tmp_path):
    frame = _frame(200, 100)
    _start(tmp_path, "all")
    Basic_Lib._record_shot(frame, "match_model", "./pic/common/确定.png", 0.300, 0.05, True,
                     left_up=(10, 10), right_down=(50, 50))
    jpg = os.path.join(Basic_Lib._SHOT_DIR, [n for n in os.listdir(Basic_Lib._SHOT_DIR) if n.endswith(".jpg")][0])
    back = Basic_Lib.read_image(jpg)
    assert back is not None
    assert back.shape == frame.shape


# ------------------------------------------------------------------- 健壮性


def test_连续写盘失败三次熔断(tmp_path, monkeypatch):
    _start(tmp_path, "all")
    monkeypatch.setattr(Basic_Lib, "write_image", lambda *a, **k: False)
    for _ in range(4):
        Basic_Lib._record_shot(_frame(), "match_model", "./pic/common/确定.png", 0.300, 0.05, True,
                         left_up=(10, 10), right_down=(50, 50))
    assert Basic_Lib._SHOT_MODE == "off", "连续失败 3 次后必须自关"
    assert Basic_Lib._SHOT_SAVED == 0


def test_成功一次就清零失败计数(tmp_path, monkeypatch):
    """熔断只针对「连续」失败，中间成功过一次就不该被累计"""
    _start(tmp_path, "all")
    calls = {"n": 0}
    real = Basic_Lib.write_image

    def flaky(path, img, quality=80):
        calls["n"] += 1
        if calls["n"] % 2 == 1:
            return False
        return real(path, img, quality)

    monkeypatch.setattr(Basic_Lib, "write_image", flaky)
    for _ in range(6):
        Basic_Lib._record_shot(_frame(), "match_model", "./pic/common/确定.png", 0.300, 0.05, True,
                         left_up=(10, 10), right_down=(50, 50))
    assert Basic_Lib._SHOT_MODE == "all", "隔次失败不该熔断"
    assert Basic_Lib._SHOT_SAVED == 3


def test_TaskStopped不被吃掉(tmp_path, monkeypatch):
    """中断必须一路抛到 app/main.py，不能被兜底 except 吞掉"""
    _start(tmp_path, "all")

    def boom(*a, **k):
        raise Basic_Lib.TaskStopped()

    monkeypatch.setattr(Basic_Lib, "_draw_boxes", boom)
    with pytest.raises(Basic_Lib.TaskStopped):
        Basic_Lib._record_shot(_frame(), "match_model", "./pic/common/确定.png", 0.300, 0.05, True,
                         left_up=(10, 10), right_down=(50, 50))


def test_普通异常不影响匹配结果(tmp_path, monkeypatch):
    _start(tmp_path, "all")

    def boom(*a, **k):
        raise RuntimeError("磁盘炸了")

    monkeypatch.setattr(Basic_Lib, "_draw_boxes", boom)
    # 不抛异常 = 匹配流程不会被截图拖垮
    Basic_Lib._record_shot(_frame(), "match_model", "./pic/common/确定.png", 0.300, 0.05, True,
                     left_up=(10, 10), right_down=(50, 50))
    assert Basic_Lib._SHOT_SAVED == 0
    assert Basic_Lib._SHOT_FAILS == 1


def test_必然miss的探测也照存(tmp_path):
    """不给自己开后门：连「点完看它还在不在」这种必然 miss 的探测也留图"""
    _start(tmp_path, "all")
    Basic_Lib._record_shot(_frame(), "match_model", "./pic/common/拒绝协作.png", 0.900, 0.01, False,
                     left_up=(10, 10), right_down=(50, 50))
    assert Basic_Lib._SHOT_SAVED == 1


# -------------------------------------------------------------- 与 log 的绑定


def test_截图目录名沿用日志时间戳(tmp_path):
    log_path = str(tmp_path / "console_output_2026-11-05_10-30-00.log")
    Basic_Lib.begin_shots(log_path, mode="all")
    assert os.path.basename(Basic_Lib._SHOT_DIR) == "shots_2026-11-05_10-30-00"
    assert os.path.dirname(Basic_Lib._SHOT_DIR) == str(tmp_path)


def test_end_shots可重复调用(tmp_path):
    _start(tmp_path, "all")
    Basic_Lib._record_shot(_frame(), "match_model", "./pic/common/确定.png", 0.300, 0.05, True,
                     left_up=(10, 10), right_down=(50, 50))
    Basic_Lib.end_shots()
    Basic_Lib.end_shots()  # 再调一次不该炸，也不该重复打汇总
    assert Basic_Lib._SHOT_MODE == "off"
    assert Basic_Lib._SHOT_INDEX is None


# ------------------------------------------------ 收尾自动生成图文对照


def test_收尾自动生成index_md(tmp_path):
    """开了截图又存到了图，收尾就把 index.md 摆好，不用再手敲命令"""
    frame = _frame()
    _start(tmp_path, "all")
    for _ in range(2):
        Basic_Lib._record_shot(frame, "match_model", "./pic/common/确定.png", 0.300, 0.05, True,
                         left_up=(10, 10), right_down=(50, 50))
    Basic_Lib.end_shots()

    index_md = os.path.join(Basic_Lib._SHOT_DIR, "index.md")
    assert os.path.isfile(index_md), "收尾应自动生成 index.md"
    content = open(index_md, encoding="utf-8").read()
    assert "![](" in content, "要有图片引用"
    assert "## #0001" in content and "## #0002" in content


def test_一张图都没存时不生成index_md(tmp_path, capsys):
    """开了档位却一张没存（比如任务直接跳过），不该留下空文档"""
    _start(tmp_path, "all")
    Basic_Lib.end_shots()
    assert not os.path.exists(os.path.join(Basic_Lib._SHOT_DIR, "index.md"))
    out = capsys.readouterr().out
    assert "图文对照已生成" not in out


def test_收尾打两行SHOT提示(tmp_path, capsys):
    """收尾只多两行 SHOT：一行汇总、一行指路；路径另起缩进行"""
    _start(tmp_path, "all")
    Basic_Lib._record_shot(_frame(), "match_model", "./pic/common/确定.png", 0.300, 0.05, True,
                     left_up=(10, 10), right_down=(50, 50))
    Basic_Lib.end_shots()

    out = capsys.readouterr().out
    # 注意别用「图文对照」当过滤词：tmp_path 目录名本身就含这几个字
    records = [record for record in parse_new_log_lines(out.splitlines()) if record.tag == "SHOT"]
    main_records = [record for record in records if not record.is_continuation]
    hint_records = [record for record in main_records if "图文对照已生成" in record.text]
    assert len(hint_records) == 1, f"只该有一行指路，实际 {hint_records}"
    assert "index.md" not in hint_records[0].text, "路径另起一行缩进，不挤在标题里"
    assert any(record.is_continuation for record in records), "路径应走续行缩进"
    assert f"-> {os.path.join(Basic_Lib._SHOT_DIR, 'index.md')}" in "".join(
        record.text for record in records
    )


def test_渲染失败不影响收尾(tmp_path, capsys, monkeypatch):
    """排查工具坏了也不能把任务收尾搞崩，汇总行照打"""
    _start(tmp_path, "all")
    Basic_Lib._record_shot(_frame(), "match_model", "./pic/common/确定.png", 0.300, 0.05, True,
                     left_up=(10, 10), right_down=(50, 50))

    import tools.render_shots as render_shots

    def boom(*args, **kwargs):
        raise RuntimeError("渲染器炸了")

    monkeypatch.setattr(render_shots, "render_run", boom)
    Basic_Lib.end_shots()  # 不该抛

    out = capsys.readouterr().out
    assert "本次共保存 1 张" in out, "汇总行必须照打"
    assert "图文对照生成失败" in out, "失败要如实提示，且不改变档位状态"
    assert Basic_Lib._SHOT_MODE == "off"


def test_目录建不出来时自关(tmp_path, monkeypatch):
    """建目录失败不能让整场运行挂掉，只需关掉截图继续跑"""
    monkeypatch.setattr(Basic_Lib.os, "makedirs", lambda *a, **k: (_ for _ in ()).throw(OSError("没权限")))
    Basic_Lib.begin_shots(_log_path(tmp_path), mode="all")
    assert Basic_Lib._SHOT_MODE == "off"


# ------------------------------------------------- 四个匹配原语的钩子真的挂着


@pytest.fixture()
def scene_and_template(tmp_path):
    """造一张场景图，外加两个模板：

    - `确定.png` 是场景里的原样裁片，得分 0.000，必定命中；
    - `接近.png` 由裁片压暗 40 得到，得分约 0.072，在阈值 0.05 下是**差一点点的未命中**——
      这正是用户最想复盘的那种「为什么没认出来」。
    """
    rng = np.random.default_rng(3)
    scene = rng.integers(0, 60, size=(240, 320, 3), dtype=np.uint8)
    cv2.rectangle(scene, (40, 50), (90, 90), (200, 180, 120), -1)
    patch = scene[50:90, 40:90].copy()

    hit_path = tmp_path / "确定.png"
    ok, buf = cv2.imencode(".png", patch)
    assert ok
    hit_path.write_bytes(buf.tobytes())

    dimmed = np.clip(patch.astype(int) - 40, 0, 255).astype(np.uint8)
    miss_path = tmp_path / "接近.png"
    ok, buf = cv2.imencode(".png", dimmed)
    assert ok
    miss_path.write_bytes(buf.tobytes())

    Basic_Lib.clear_template_cache()
    return scene, str(hit_path), str(miss_path)


def test_钩子_match_model_命中与未命中各一张(tmp_path, scene_and_template):
    scene, hit, miss = scene_and_template
    _start(tmp_path, "all")

    Basic_Lib.match_model(scene, hit, 0.05, False)
    Basic_Lib.match_model(scene, miss, 0.05, False)

    rows = open(os.path.join(Basic_Lib._SHOT_DIR, "index.tsv"), encoding="utf-8").read().splitlines()[1:]
    assert len(rows) == 2, "两次判定必须两张图"
    assert [r.split("\t")[2] for r in rows] == ["hit", "miss"]
    assert all(r.split("\t")[3] == "match_model" for r in rows)
    assert all(r.split("\t")[6] == "0.05" for r in rows)
    assert float(rows[1].split("\t")[5]) > 0.05, "未命中那张的得分必须真高过阈值"


def test_钩子_models_in_image_未命中记最像的分数(tmp_path, scene_and_template):
    """未命中时也要知道「最像的那张差多少」，否则不知道为什么没认出来"""
    scene, _hit, miss = scene_and_template
    _start(tmp_path, "all")

    assert Basic_Lib.match_models_in_image(scene, [("确定", miss)], 0.05) == []

    cols = open(os.path.join(Basic_Lib._SHOT_DIR, "index.tsv"), encoding="utf-8").read().splitlines()[1].split("\t")
    assert cols[2] == "miss"
    assert cols[3] == "models_in_image"
    assert cols[4] == "确定"
    assert 0.05 < float(cols[5]) < 1.0, "应记下最像那张的真实分数，而不是兜底值"


def test_钩子_models_all_未命中记最像的分数(tmp_path, scene_and_template):
    scene, _hit, miss = scene_and_template
    _start(tmp_path, "all")

    assert Basic_Lib.match_models_in_image_all(scene, miss, 0.05) == []

    cols = open(os.path.join(Basic_Lib._SHOT_DIR, "index.tsv"), encoding="utf-8").read().splitlines()[1].split("\t")
    assert cols[2] == "miss"
    assert cols[3] == "models_all"
    assert 0.05 < float(cols[5]) < 1.0


def test_钩子_models_rows_未命中记最像的分数(tmp_path, scene_and_template):
    scene, _hit, miss = scene_and_template
    _start(tmp_path, "all")

    assert Basic_Lib.match_models_rows(scene, [("确定", miss)], 0.05) == []

    cols = open(os.path.join(Basic_Lib._SHOT_DIR, "index.tsv"), encoding="utf-8").read().splitlines()[1].split("\t")
    assert cols[2] == "miss"
    assert cols[3] == "models_rows"
    assert 0.05 < float(cols[5]) < 1.0


def test_钩子_命中时记的是命中那次的分数(tmp_path, scene_and_template):
    """命中时不能糊一个 0.000 上去，要记真正的相似度"""
    scene, _hit, near = scene_and_template
    _start(tmp_path, "all")

    # 用一个偏松的阈值把它变成命中：约 0.072 的那张在 0.2 下算命中
    assert Basic_Lib.match_models_in_image(scene, [("接近", near)], 0.2) != []

    cols = open(os.path.join(Basic_Lib._SHOT_DIR, "index.tsv"), encoding="utf-8").read().splitlines()[1].split("\t")
    assert cols[2] == "hit"
    assert 0.05 < float(cols[5]) < 0.2, "命中的分数应是真实相似度"


def test_钩子_一次调用一张图(tmp_path, scene_and_template):
    """一次原语调用 = 一张图，不是「一张模板一张图」"""
    scene, hit, _miss = scene_and_template
    _start(tmp_path, "all")

    Basic_Lib.match_models_in_image(scene, [("A", hit), ("B", hit)], 0.05)
    assert Basic_Lib._SHOT_SAVED == 1, "models_in_image 一次调用只出一张"


def test_钩子_models_rows_把所有命中行画在一起(tmp_path, scene_and_template):
    """一帧多行时，所有行都要出现在同一张图上"""
    scene, hit, _miss = scene_and_template
    # 同一张卡再复制一份到下面一行
    scene = scene.copy()
    scene[150:190, 40:90] = scene[50:90, 40:90]
    _start(tmp_path, "all")

    results = Basic_Lib.match_models_rows(scene, [("确定", hit)], 0.05)
    assert len(results) >= 2, "同一帧应能找出两个位置"

    jpg = [n for n in os.listdir(Basic_Lib._SHOT_DIR) if n.endswith(".jpg")][0]
    shot = Basic_Lib.read_image(os.path.join(Basic_Lib._SHOT_DIR, jpg))
    # 两处都画了红框 ⇒ 上下两个 y 区间都应出现纯红像素
    red = ((shot[:, :, 2] > 200) & (shot[:, :, 0] < 60) & (shot[:, :, 1] < 60))
    ys = np.where(red.any(axis=1))[0]
    assert len(ys) > 0
    assert ys.min() < 120 and ys.max() > 120, "上下两行的框都要画上"


def test_钩子_models_all_存的是没涂黑的原始帧(tmp_path, scene_and_template):
    """models_all 内部把已匹配区涂黑，存档必须用原始 Img，否则看不出当时屏幕什么样"""
    scene, hit, _miss = scene_and_template
    scene = scene.copy()
    scene[150:190, 40:90] = scene[50:90, 40:90]
    _start(tmp_path, "all")

    Basic_Lib.match_models_in_image_all(scene, hit, 0.05)
    jpg = [n for n in os.listdir(Basic_Lib._SHOT_DIR) if n.endswith(".jpg")][0]
    shot = Basic_Lib.read_image(os.path.join(Basic_Lib._SHOT_DIR, jpg))

    # 涂黑块是 (0,0,0) 的实心矩形，原始帧里那块亮色不该消失
    assert shot[70, 65].max() > 100, "命中区域不该是黑的"
    assert shot[170, 65].max() > 100, "第二个命中区域同样不该被涂黑"


def test_钩子_models_rows_记下裁剪偏移(tmp_path, scene_and_template):
    """models_rows 收到的常是裁切块，index.tsv 要能看出它在整屏的哪里"""
    scene, hit, _miss = scene_and_template
    _start(tmp_path, "all")

    Basic_Lib.match_models_rows(scene[40:140, 30:150], [("确定", hit)], 0.05,
                          origin_offset=(30, 40))

    cols = open(os.path.join(Basic_Lib._SHOT_DIR, "index.tsv"), encoding="utf-8").read().splitlines()[1].split("\t")
    assert cols[8] == "30,40", "裁剪偏移要落进 index.tsv 第 9 列"

    jpg = [n for n in os.listdir(Basic_Lib._SHOT_DIR) if n.endswith(".jpg")][0]
    shot = Basic_Lib.read_image(os.path.join(Basic_Lib._SHOT_DIR, jpg))
    assert shot.shape[0:2] == (100, 120), "存下来的应是这一帧（裁切块），坐标才配得上偏移列"


def test_钩子_models_rows_不传偏移时记横线(tmp_path, scene_and_template):
    scene, hit, _miss = scene_and_template
    _start(tmp_path, "all")

    Basic_Lib.match_models_rows(scene, [("确定", hit)], 0.05)

    cols = open(os.path.join(Basic_Lib._SHOT_DIR, "index.tsv"), encoding="utf-8").read().splitlines()[1].split("\t")
    assert cols[8] == "-"


def test_钩子_关闭时一次都不写(tmp_path, scene_and_template):
    scene, hit, _miss = scene_and_template
    before = sorted(os.listdir(tmp_path))
    Basic_Lib.begin_shots(_log_path(tmp_path))  # off
    Basic_Lib.match_model(scene, hit, 0.05, False)
    Basic_Lib.match_models_in_image(scene, [("确定", hit)], 0.05)
    Basic_Lib.match_models_in_image_all(scene, hit, 0.05)
    Basic_Lib.match_models_rows(scene, [("确定", hit)], 0.05)

    assert Basic_Lib._SHOT_SAVED == 0
    assert sorted(os.listdir(tmp_path)) == before, "off 档不许落下任何截图目录或文件"
