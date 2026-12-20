# -*- coding: utf-8 -*-
"""统一运行会话（RunSession）与 Tee 的独立单测，不碰真实游戏窗口。"""

from __future__ import annotations

import io
import json
import os
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pytest

from libs import Basic_Lib, Log_Lib, Run_Lib
from libs.Basic_Lib import TaskStopped
from libs.Run_Lib import RunSession, Tee


def _session(tmp_path, **overrides):
    options = {
        "kind": "script",
        "name": "测试运行",
        "logs_root": str(tmp_path / "logs"),
        "task": "实机测试",
        "account": "测试账号",
    }
    options.update(overrides)
    return RunSession(**options)


def _meta(run):
    return json.loads(Path(run.meta_path).read_text(encoding="utf-8"))


def _image(width=24, height=12):
    return np.zeros((height, width, 3), dtype=np.uint8)


def _index_rows(run):
    text = Path(run.index_path).read_text(encoding="utf-8")
    return [line.split("\t") for line in text.splitlines()[1:] if line]


def _unwrap_log(text):
    """去掉 0 级日志的折行前缀和行尾填充，便于断言被折开的完整路径。"""
    continuation = " " * Log_Lib.LEVEL0_PREFIX + Log_Lib.CONTINUATION_MARKER
    padding = Log_Lib.LEVEL0_PADDING_MARKER
    pieces = []
    for line in text.replace("\r\n", "\n").split("\n"):
        if line.startswith(continuation):
            pieces.append(line[len(continuation):])
        else:
            pieces.append(line)
    unwrapped = []
    for piece in pieces:
        if padding in piece:
            # 正文以 '-' 结尾时，行尾会有零宽标记，后面才是补位用的 '-'。
            piece = piece[:piece.rfind(padding)]
        else:
            # 普通行尾的 '-' 全是补位。
            piece = piece.rstrip("-")
        unwrapped.append(piece)
    return "\n".join(unwrapped)


def test_tee_line_buffering_flush_signal_and_none_stream():
    output = io.StringIO()
    emitted = []
    tee = Tee(output, None, text_signal=emitted.append)

    tee.write("第一")
    tee.write("行\n第二")
    assert output.getvalue() == "第一行\n第二"
    assert emitted == ["第一行\n"]

    tee.flush()
    assert emitted == ["第一行\n", "第二\n"]
    assert tee.buffer == ""

    tee.write("末尾\n")
    tee.flush()
    assert emitted == ["第一行\n", "第二\n", "末尾\n"]


def test_run_directory_initial_and_completed_meta_and_report(tmp_path):
    original_stdout = sys.stdout
    session = _session(tmp_path, name="首次运行")
    with session as run:
        assert Path(run.run_dir).is_dir()
        assert Path(run.run_dir).name.startswith("run_")
        assert run.log_path == os.path.join(run.run_dir, "run.log")
        assert run.index_path == os.path.join(run.run_dir, "index.tsv")
        assert run.report_path == os.path.join(run.run_dir, "index.md")
        assert sys.stdout is not original_stdout
        assert _meta(run)["outcome"] == "running"
        assert _meta(run)["ended_at"] is None
        assert _meta(run)["duration_ms"] is None
        assert _meta(run)["checks"] == []

    assert sys.stdout is original_stdout
    meta = _meta(run)
    assert meta["schema"] == 1
    assert meta["run_id"] == Path(run.run_dir).name
    assert meta["kind"] == "script"
    assert meta["name"] == "首次运行"
    assert meta["outcome"] == "completed"
    assert meta["started_at"] and meta["ended_at"]
    assert isinstance(meta["duration_ms"], int) and meta["duration_ms"] >= 0
    assert meta["log_file"] == "run.log"
    assert meta["index_file"] == "index.tsv"
    assert meta["report_file"] == "index.md"
    assert meta["checks"] == []
    assert meta["shot_count"] == 0
    assert meta["error"] is None
    assert not list(Path(run.run_dir).glob("*.tmp"))
    report = Path(run.report_path).read_text(encoding="utf-8")
    assert "# 运行报告 · 首次运行" in report
    assert "**completed**" in report
    assert "本次运行没有保存图片。" in report
    assert "[`run.log`](run.log)" in report


def test_name_and_kind_are_cleaned_into_safe_directory(tmp_path):
    with _session(tmp_path, kind="My Run!", name="../../危险/名称") as run:
        name = Path(run.run_dir).name
        assert ".." not in name
        assert "/" not in name and "\\" not in name
        assert name.endswith("_my_run_危险_名称")
        assert Path(run.run_dir).resolve().is_relative_to((tmp_path / "logs").resolve())


def test_same_second_directory_collision_gets_suffix(tmp_path, monkeypatch):
    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):
            base = cls(2026, 12, 20, 10, 30, 45)
            return base if tz is None else base.replace(tzinfo=tz)

    monkeypatch.setattr(Run_Lib, "datetime", FixedDateTime)
    with _session(tmp_path, name="同一秒") as first:
        first_id = first.run_id
    with _session(tmp_path, name="同一秒") as second:
        second_id = second.run_id
    assert first_id.endswith("run_20261220-103045_script_同一秒")
    assert second_id == first_id + "_2"
    assert Path(first.run_dir).is_dir() and Path(second.run_dir).is_dir()


def test_check_passed_detail_and_logs(tmp_path):
    with _session(tmp_path) as run:
        assert run.check("fish", True, detail="匹配结果=0.987") is True
        assert run.check("count", 2 == 2) is True
        assert len(run.checks) == 2
        assert run.checks[0]["id"] == "fish"
        assert run.checks[0]["ok"] is True
        assert run.checks[0]["detail"] == "匹配结果=0.987"
        assert run.checks[0]["shot"] is None
        assert run.checks[0]["at"].endswith("+08:00") or "T" in run.checks[0]["at"]
        # 通过检查不自动截图，也不额外调截图函数。
        assert run.shot_count == 0
        live = _meta(run)
        assert live["outcome"] == "running"
        assert [item["id"] for item in live["checks"]] == ["fish", "count"]

    meta = _meta(run)
    assert meta["outcome"] == "passed"
    assert [item["id"] for item in meta["checks"]] == ["fish", "count"]
    text = Path(run.log_path).read_text(encoding="utf-8")
    assert "INFO" in text and "检查通过 fish" in text
    report = Path(run.report_path).read_text(encoding="utf-8")
    assert "检查：2 项 · 通过 2 · 失败 0" in report
    assert "匹配结果=0.987" in report


def test_check_duplicate_id_raises_without_overwrite(tmp_path):
    with _session(tmp_path) as run:
        run.check("same", True, "第一次")
        with pytest.raises(ValueError, match="检查 id 重复"):
            run.check("same", False, "第二次")
        assert len(run.checks) == 1
        assert run.checks[0]["ok"] is True
        assert run.checks[0]["detail"] == "第一次"
    assert _meta(run)["outcome"] == "passed"


def test_check_failure_auto_capture_detail_and_report_link(tmp_path, monkeypatch):
    monkeypatch.setattr(Basic_Lib, "screenshot_window", lambda hwnd: _image())
    with _session(tmp_path) as run:
        assert run.check("bad_fish", False, "匹配结果=0.123", hwnd=12345) is False
        assert run.shot_count == 1
        check = run.checks[0]
        assert check["id"] == "bad_fish"
        assert check["ok"] is False
        assert check["detail"] == "匹配结果=0.123"
        assert check["shot"] == 1

    meta = _meta(run)
    assert meta["outcome"] == "failed"
    assert meta["shot_count"] == 1
    assert meta["checks"][0]["shot"] == 1
    rows = _index_rows(run)
    assert len(rows) == 1 and len(rows[0]) == 12
    assert rows[0][0] == "1"
    assert rows[0][2] == "check_fail"
    assert rows[0][9] == "000001_check_fail_bad_fish.jpg"
    assert rows[0][10] == "check_fail"
    assert rows[0][11] == "bad_fish"
    assert Path(run.run_dir, rows[0][9]).is_file()
    report = Path(run.report_path).read_text(encoding="utf-8")
    assert "## 失败检查" in report
    assert "**`bad_fish`**：匹配结果=0.123" in report
    assert "[查看截图](#shot-0001)" in report
    assert "**failed**" in report
    text = Path(run.log_path).read_text(encoding="utf-8")
    assert "EROR" in text and "检查失败 bad_fish" in text


def test_check_false_survives_screenshot_error_and_warns(tmp_path, monkeypatch):
    def fail(hwnd):
        raise RuntimeError("截图炸了")

    monkeypatch.setattr(Basic_Lib, "screenshot_window", fail)
    with _session(tmp_path) as run:
        assert run.check("bad", False, "detail", hwnd=1) is False
        assert run.checks[0]["shot"] is None
        assert run.shot_count == 0
        text = Path(run.log_path).read_text(encoding="utf-8")
        assert "check_fail 截图失败：截图炸了" in text
    assert _meta(run)["outcome"] == "failed"


def test_check_screenshot_task_stopped_is_not_swallowed(tmp_path, monkeypatch):
    def stopped(hwnd):
        raise TaskStopped("停止")

    monkeypatch.setattr(Basic_Lib, "screenshot_window", stopped)
    run = _session(tmp_path)
    with pytest.raises(TaskStopped):
        with run:
            run.check("bad", False, hwnd=1)
    assert _meta(run)["outcome"] == "stopped"


def test_capture_works_when_shot_mode_off_and_cleans_label(tmp_path, monkeypatch):
    monkeypatch.setattr(Basic_Lib, "screenshot_window", lambda hwnd: _image())
    with _session(tmp_path, shot_mode="off") as run:
        assert run.capture("当前/界面: 一", hwnd=9) == 1
        assert run.shot_count == 1
    rows = _index_rows(run)
    assert rows[0][0] == "1"
    assert rows[0][2] == "capture"
    assert rows[0][3] == "manual"
    assert rows[0][10] == "capture"
    assert rows[0][11] == "当前/界面: 一"
    filename = rows[0][9]
    assert filename == "000001_capture_当前_界面_ 一.jpg"
    assert "/" not in filename and ":" not in filename
    assert Path(run.run_dir, filename).is_file()
    assert _meta(run)["outcome"] == "completed"


def test_index_tsv_sanitizes_control_whitespace_but_keeps_check_id(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(Basic_Lib, "screenshot_window", lambda hwnd: _image())
    label = "战前\t\t准备\r\n 第二行"
    check_id = "检查\t一\r\n二"
    with _session(tmp_path, name="TSV清洗") as run:
        assert run.capture(label, hwnd=1) == 1
        assert run.check(check_id, False, hwnd=1) is False
        assert run.checks[0]["id"] == check_id

    lines = Path(run.index_path).read_text(encoding="utf-8").splitlines()
    assert len(lines) == 3
    rows = [line.split("\t") for line in lines[1:]]
    assert [len(row) for row in rows] == [12, 12]
    assert [row[10] for row in rows] == ["capture", "check_fail"]
    assert [row[11] for row in rows] == ["战前 准备 第二行", "检查 一 二"]

    from tools.render_shots import parse_index

    parsed = parse_index(run.run_dir)
    assert [row["标签"] for row in parsed] == ["战前 准备 第二行", "检查 一 二"]
    assert [row["类别"] for row in parsed] == ["capture", "check_fail"]
    meta = _meta(run)
    assert meta["checks"][0]["id"] == check_id
    assert meta["outcome"] == "failed"


def test_capture_failure_does_not_consume_number_or_overwrite(tmp_path, monkeypatch):
    monkeypatch.setattr(Basic_Lib, "screenshot_window", lambda hwnd: _image())
    with _session(tmp_path) as run:
        real_write = Basic_Lib.write_image

        def fail_once(path, img, quality=80):
            fail_once.calls += 1
            if fail_once.calls == 1:
                return False
            return real_write(path, img, quality=quality)

        fail_once.calls = 0
        monkeypatch.setattr(Basic_Lib, "write_image", fail_once)
        assert run.capture("同名", hwnd=1) is None
        assert run.shot_count == 0
        assert run.capture("同名", hwnd=1) == 1
        assert run.shot_count == 1
        rows = _index_rows(run)
        assert len(rows) == 1
        assert rows[0][9] == "000001_capture_同名.jpg"
        assert "截图保存失败：capture" in Path(run.log_path).read_text(encoding="utf-8")
    assert _meta(run)["shot_count"] == 1


def test_auto_match_off_does_not_touch_screenshot_or_disk(tmp_path, monkeypatch):
    def unexpected(hwnd):
        raise AssertionError("shot_mode=off 不应截图")

    monkeypatch.setattr(Basic_Lib, "screenshot_window", unexpected)
    with _session(tmp_path, shot_mode="off") as run:
        Basic_Lib._report_shot(_image(), "match_model", "pic/common/鱼.png", 0.91, 0.8, True)
        assert run.shot_count == 0
        assert _index_rows(run) == []
    assert _meta(run)["shot_count"] == 0
    assert list(Path(run.run_dir).glob("*.jpg")) == []


def test_auto_match_miss_mode_saves_only_misses(tmp_path):
    with _session(tmp_path, shot_mode="miss") as run:
        Basic_Lib._report_shot(_image(), "match_model", "pic/common/鱼.png", 0.95, 0.8, True)
        assert run.shot_count == 0
        Basic_Lib._report_shot(
            _image(), "models_in_image", r"pic\common\水.png", 0.12, 0.8, False,
            left_up=(0, 0), right_down=(3, 3), search_range=((0, 0), (24, 12)), offset=(2, 3),
        )
        assert run.shot_count == 1
    row = _index_rows(run)[0]
    assert row[0] == "1"
    assert row[2] == "miss"
    assert row[3] == "models_in_image"
    assert row[4] == "水"
    assert row[5] == "0.12"
    assert row[6] == "0.8"
    assert row[7] == "24x12"
    assert row[8] == "2,3"
    assert row[9] == "000001_miss_水_0.120.jpg"
    assert row[10] == "match"
    assert row[11] == "水"
    assert Path(run.run_dir, row[9]).is_file()
    report = Path(run.report_path).read_text(encoding="utf-8")
    assert "## #0001 miss · 水" in report


def test_auto_match_all_mode_shares_sequence_with_manual_and_check(tmp_path, monkeypatch):
    monkeypatch.setattr(Basic_Lib, "screenshot_window", lambda hwnd: _image())
    with _session(tmp_path, shot_mode="all") as run:
        Basic_Lib._report_shot(_image(), "match_model", "pic/common/甲.png", 0.9, 0.8, True)
        assert run.capture("手图", hwnd=1) == 2
        assert run.check("bad", False, "detail", hwnd=1) is False
        assert run.shot_count == 3
    rows = _index_rows(run)
    assert [row[0] for row in rows] == ["1", "2", "3"]
    assert [row[10] for row in rows] == ["match", "capture", "check_fail"]
    assert rows[0][9].startswith("000001_hit_甲_")
    assert rows[1][9] == "000002_capture_手图.jpg"
    assert rows[2][9] == "000003_check_fail_bad.jpg"
    assert _meta(run)["shot_count"] == 3


def test_auto_shot_limit_does_not_limit_capture(tmp_path, monkeypatch):
    monkeypatch.setattr(Run_Lib, "AUTO_SHOT_LIMIT", 1)
    monkeypatch.setattr(Basic_Lib, "screenshot_window", lambda hwnd: _image())
    with _session(tmp_path, shot_mode="all") as run:
        Basic_Lib._report_shot(_image(), "match_model", "pic/common/甲.png", 0.9, 0.8, True)
        Basic_Lib._report_shot(_image(), "match_model", "pic/common/乙.png", 0.9, 0.8, True)
        assert run.shot_count == 1
        assert run.capture("手图", hwnd=1) == 2
        assert run.shot_count == 2
    assert [row[10] for row in _index_rows(run)] == ["match", "capture"]


def test_auto_shot_other_error_is_swallowed_and_does_not_consume_number(tmp_path, monkeypatch):
    with _session(tmp_path, shot_mode="all") as run:
        real_write = Basic_Lib.write_image

        def broken(path, img, quality=80):
            raise RuntimeError("磁盘满了")

        monkeypatch.setattr(Basic_Lib, "write_image", broken)
        Basic_Lib._report_shot(_image(), "match_model", "pic/common/甲.png", 0.9, 0.8, True)
        assert run.shot_count == 0
        monkeypatch.setattr(Basic_Lib, "write_image", real_write)
        Basic_Lib._report_shot(_image(), "match_model", "pic/common/甲.png", 0.9, 0.8, True)
        assert run.shot_count == 1
    assert _index_rows(run)[0][9].startswith("000001_hit_甲_")
    assert "截图保存异常：磁盘满了" in Path(run.log_path).read_text(encoding="utf-8")


def test_task_stopped_from_capture_or_write_is_not_swallowed(tmp_path, monkeypatch):
    monkeypatch.setattr(Basic_Lib, "screenshot_window", lambda hwnd: _image())
    monkeypatch.setattr(
        Basic_Lib, "write_image",
        lambda path, img, quality=80: (_ for _ in ()).throw(TaskStopped("停止写图")),
    )
    run = _session(tmp_path)
    with pytest.raises(TaskStopped):
        with run:
            run.capture("图", hwnd=1)
    assert _meta(run)["outcome"] == "stopped"


def test_outcomes_stopped_and_error_and_original_exception(tmp_path):
    stopped = _session(tmp_path, name="中断")
    with pytest.raises(TaskStopped):
        with stopped:
            raise TaskStopped("协作停止")
    assert _meta(stopped)["outcome"] == "stopped"

    marked = _session(tmp_path, name="入口标记停止")
    with marked as run:
        run.check("bad", False)
        run.mark_stopped()
    assert _meta(marked)["outcome"] == "stopped"

    failed = _session(tmp_path, name="异常")
    with pytest.raises(ValueError, match="原样抛"):
        with failed:
            raise ValueError("原样抛")
    meta = _meta(failed)
    assert meta["outcome"] == "error"
    assert "ValueError: 原样抛" in meta["error"]
    assert "原样抛" in Path(failed.report_path).read_text(encoding="utf-8")


def test_exit_cleanup_restores_globals_when_decide_outcome_raises(tmp_path, monkeypatch, capsys):
    original_stdout = sys.stdout
    sentinel = object()
    previous_sink = Basic_Lib.set_shot_sink(sentinel)
    try:
        run = _session(tmp_path, name="判定失败")

        def broken(_exc_value):
            raise RuntimeError("判定异常")

        monkeypatch.setattr(run, "_decide_outcome", broken)
        with pytest.raises(RuntimeError, match="判定异常"):
            with run:
                pass
        assert sys.stdout is original_stdout
        assert Basic_Lib.get_shot_sink() is sentinel
        assert run._open is False and run._entered is False
        assert run._log_handle is None and run._index_handle is None
        assert Run_Lib._ACTIVE_SESSION is None
        assert not Path(run.report_path).exists()
        assert "运行收尾失败：判定异常" in capsys.readouterr().out

        follow = _session(tmp_path, name="后续")
        with follow as next_run:
            next_run.check("ok", True)
        assert _meta(follow)["outcome"] == "passed"
        assert sys.stdout is original_stdout
        assert Basic_Lib.get_shot_sink() is sentinel
    finally:
        Basic_Lib.set_shot_sink(previous_sink)


def test_exit_failure_does_not_mask_original_body_exception(tmp_path, monkeypatch, capsys):
    original_stdout = sys.stdout
    run = _session(tmp_path, name="原异常优先")

    def broken(_exc_value):
        raise RuntimeError("判定异常")

    monkeypatch.setattr(run, "_decide_outcome", broken)
    with pytest.raises(ValueError, match="业务异常"):
        with run:
            raise ValueError("业务异常")
    assert sys.stdout is original_stdout
    assert Basic_Lib.get_shot_sink() is None
    assert run._open is False and run._entered is False
    assert Run_Lib._ACTIVE_SESSION is None
    assert not Path(run.report_path).exists()
    assert "运行收尾失败：判定异常" in Path(run.log_path).read_text(encoding="utf-8")
    assert "运行收尾失败：判定异常" in capsys.readouterr().out


@pytest.mark.parametrize("with_shot", [False, True])
def test_exit_logs_shot_summary_to_log_stdout_and_callback(
    tmp_path, monkeypatch, capsys, with_shot
):
    emitted = []
    if with_shot:
        monkeypatch.setattr(Basic_Lib, "screenshot_window", lambda hwnd: _image())
    with _session(tmp_path, name=f"摘要{with_shot}", text_callback=emitted.append) as run:
        if with_shot:
            run.capture("当前界面", hwnd=1)
        run.check("ok", True)

    assert run.shot_count == (1 if with_shot else 0)
    expected = "".join(
        f"本次截图 {run.shot_count} 张，报告：{run.report_path}".split()
    )
    texts = [
        Path(run.log_path).read_text(encoding="utf-8"),
        capsys.readouterr().out,
        "".join(emitted),
    ]
    for text in texts:
        assert expected in "".join(_unwrap_log(text).split())
        shot_lines = [line for line in text.splitlines() if " SHOT " in line]
        assert any(line[16:22] == " SHOT " for line in shot_lines)
    assert Path(run.report_path).is_file()
    assert _meta(run)["outcome"] == "passed"


def test_shot_summary_failure_warns_but_keeps_cleanup_and_report(
    tmp_path, monkeypatch, capsys
):
    original_stdout = sys.stdout
    real_log_shot = Run_Lib.log_shot

    def broken_summary(text, **kwargs):
        if text.startswith("本次截图 "):
            raise RuntimeError("摘要炸了")
        return real_log_shot(text, **kwargs)

    monkeypatch.setattr(Run_Lib, "log_shot", broken_summary)
    with _session(tmp_path, name="摘要异常") as run:
        run.check("ok", True)

    assert sys.stdout is original_stdout
    assert Basic_Lib.get_shot_sink() is None
    assert run._open is False and run._entered is False
    assert run._log_handle is None and run._index_handle is None
    assert _meta(run)["outcome"] == "passed"
    assert Path(run.report_path).is_file()
    text = Path(run.log_path).read_text(encoding="utf-8")
    assert "运行结束：passed" in text
    assert "写入截图摘要失败：摘要炸了" in text
    assert "写入截图摘要失败：摘要炸了" in capsys.readouterr().out


def test_report_runs_after_log_is_flushed_and_closed_and_stdout_restored(tmp_path, monkeypatch):
    original_stdout = sys.stdout
    seen = {}
    import tools.render_shots as render_shots

    def fake_render(run_dir):
        seen["stdout"] = sys.stdout
        seen["log"] = Path(run_dir, "run.log").read_text(encoding="utf-8")
        seen["handle"] = run._log_handle
        seen["outcome"] = run.outcome
        return ["# 假报告", "", "ok"]

    monkeypatch.setattr(render_shots, "render_run", fake_render)
    with _session(tmp_path) as run:
        print("普通 stdout 行")
        run.check("ok", True)
    assert seen["stdout"] is original_stdout
    assert seen["handle"] is None
    assert "运行结束：passed" in seen["log"]
    assert "普通 stdout 行" in seen["log"]
    assert seen["outcome"] == "passed"
    assert Path(run.report_path).read_text(encoding="utf-8") == "# 假报告\n\nok\n"


def test_report_failure_does_not_mask_original_exception(tmp_path, monkeypatch, capsys):
    import tools.render_shots as render_shots

    def broken(run_dir):
        raise RuntimeError("渲染炸了")

    monkeypatch.setattr(render_shots, "render_run", broken)
    run = _session(tmp_path)
    with pytest.raises(ValueError, match="原始错误"):
        with run:
            raise ValueError("原始错误")
    assert _meta(run)["outcome"] == "error"
    assert sys.stdout is not run._tee
    captured = capsys.readouterr()
    assert "生成运行报告失败：渲染炸了" in captured.out


def test_report_failure_on_normal_exit_keeps_outcome(tmp_path, monkeypatch):
    import tools.render_shots as render_shots
    monkeypatch.setattr(render_shots, "render_run", lambda run_dir: (_ for _ in ()).throw(RuntimeError("坏了")))
    with _session(tmp_path) as run:
        run.check("ok", True)
    assert _meta(run)["outcome"] == "passed"
    assert not Path(run.report_path).exists()


def test_stdout_none_and_text_callback_and_tail_flush(tmp_path, monkeypatch):
    original_stdout = sys.stdout
    got = []
    monkeypatch.setattr(sys, "stdout", None)
    with _session(tmp_path, text_callback=got.append) as run:
        assert sys.stdout is not None
        sys.stdout.write("甲\n乙")
        assert any("运行开始：测试运行" in line for line in got)
        assert got[-1] == "甲\n"
    assert sys.stdout is None
    assert "乙\n" in got
    assert any("运行结束：completed" in line for line in got)
    assert "甲" in Path(run.log_path).read_text(encoding="utf-8")
    monkeypatch.setattr(sys, "stdout", original_stdout)


def test_nested_session_raises_without_damaging_outer(tmp_path):
    outer = _session(tmp_path, name="外层")
    inner = _session(tmp_path, name="内层")
    with outer as run:
        old_stdout = sys.stdout
        old_sink = Basic_Lib.get_shot_sink()
        with pytest.raises(RuntimeError, match="已有活动"):
            with inner:
                pass
        assert sys.stdout is old_stdout
        assert Basic_Lib.get_shot_sink() is old_sink
        assert not inner._entered
        assert run.check("still_works", True) is True
    assert _meta(outer)["outcome"] == "passed"
    assert Basic_Lib.get_shot_sink() is None
    assert inner.run_dir is None


def test_session_can_start_again_after_exception(tmp_path):
    first = _session(tmp_path, name="一")
    with pytest.raises(RuntimeError):
        with first:
            raise RuntimeError("结束")
    second = _session(tmp_path, name="二")
    with second as run:
        run.check("ok", True)
    assert _meta(second)["outcome"] == "passed"


def test_restores_previous_sink_on_exit(tmp_path):
    sentinel = object()
    previous = Basic_Lib.set_shot_sink(sentinel)
    try:
        with _session(tmp_path):
            assert Basic_Lib.get_shot_sink() is not None
            assert Basic_Lib.get_shot_sink() is not sentinel
        assert Basic_Lib.get_shot_sink() is sentinel
    finally:
        Basic_Lib.set_shot_sink(previous)
