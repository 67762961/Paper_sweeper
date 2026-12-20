# -*- coding: utf-8 -*-
"""app.main 生命周期日志的新格式回归：0 级格式，日志与元数据落入运行包。"""

import json
import re

from app import main
from libs import Log_Lib


class DummyTask:
    key = "dummy"
    title = "测试任务"

    def __init__(self, error=None):
        self.error = error
        self.calls = 0

    def entry(self):
        self.calls += 1
        if self.error is not None:
            raise self.error


def _install_full_operation(monkeypatch, task, switches=None):
    monkeypatch.setattr(main, "TASK_REGISTRY", (task,))
    monkeypatch.setattr(main, "read_task_switches", lambda: switches or {})
    monkeypatch.setattr(main, "check_stop", lambda: None)


def _latest_meta(tmp_path):
    metas = list((tmp_path / "logs").rglob("run.json"))
    assert metas
    return json.loads(max(metas, key=lambda p: p.stat().st_mtime_ns).read_text(encoding="utf-8"))


def _assert_zero_level(line):
    assert re.match(r"^\d{4}-\d{2}:\d{2}:\d{2}\.\d{2} [A-Z]{4} ----- ", line)
    assert Log_Lib.display_width(line) == Log_Lib.LOG_WIDTH


def _unwrap_zero_level(lines):
    """拼回被折行的 0 级日志，便于断言摘要里的完整路径。"""
    continuation = " " * Log_Lib.LEVEL0_PREFIX + Log_Lib.CONTINUATION_MARKER
    pieces = []
    for line in lines:
        if line.startswith(continuation):
            pieces.append(line[len(continuation):])
        else:
            pieces.append(line)
    unwrapped = []
    for piece in pieces:
        if Log_Lib.LEVEL0_PADDING_MARKER in piece:
            piece = piece[:piece.rfind(Log_Lib.LEVEL0_PADDING_MARKER)]
        else:
            piece = piece.rstrip("-")
        unwrapped.append(piece)
    return "".join(unwrapped)


def _assert_shot_summary(lines, tmp_path):
    assert len(lines) >= 5
    summary = _unwrap_zero_level(lines[4:])
    assert " SHOT ----- 本次截图 0 张，报告：" in summary
    assert str(tmp_path) in summary
    assert summary.rstrip().endswith("index.md")


def test_full_operation使用零级新格式(monkeypatch, capsys, tmp_path):
    monkeypatch.chdir(tmp_path)
    task = DummyTask()
    _install_full_operation(monkeypatch, task)
    result = main.Full_operation()

    assert result == {"stopped": False, "executed": 1, "skipped": 0}
    assert task.calls == 1
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) >= 5
    assert "运行开始：full" in lines[0]
    assert "完整运行流程开始" in lines[1]
    assert "完整运行流程结束" in lines[2]
    assert "运行结束：completed" in lines[3]
    for line in lines[:4] + lines[4:5]:
        _assert_zero_level(line)
    for line in lines:
        assert "=====" not in line
        assert Log_Lib.display_width(line) == Log_Lib.LOG_WIDTH
    _assert_shot_summary(lines, tmp_path)

    meta = _latest_meta(tmp_path)
    assert (meta["kind"], meta["name"], meta["outcome"]) == ("gui", "full", "completed")
    assert meta["checks"] == []
    assert meta["shot_count"] == 0
    assert not list((tmp_path / "logs").rglob("*.jpg"))


def test_full_operation跳过和中断日志(monkeypatch, capsys, tmp_path):
    monkeypatch.chdir(tmp_path)
    _install_full_operation(monkeypatch, DummyTask(), switches={"dummy": False})
    skipped = main.Full_operation()
    assert skipped == {"stopped": False, "executed": 0, "skipped": 1}
    out = capsys.readouterr().out
    assert "SKIP ----- 任务 测试任务 已在左侧关闭 跳过" in out
    assert "SKIP ----- 所有任务均已在左侧关闭 本次完整运行没有执行任何任务" in out
    assert all(Log_Lib.display_width(line) == 85 for line in out.splitlines())
    assert _latest_meta(tmp_path)["outcome"] == "completed"

    _install_full_operation(monkeypatch, DummyTask(main.TaskStopped()))
    stopped = main.Full_operation()
    assert stopped == {"stopped": True, "executed": 0, "skipped": 0}
    out = capsys.readouterr().out
    assert "QUIT ----- 收到中断指令 已停止当前任务 回到待机" in out
    assert "MAIN ----- 完整运行被中断 已完成 0 项" in out
    assert "运行结束：stopped" not in out  # 中断走 QUIT 行
    assert all(Log_Lib.display_width(line) == 85 for line in out.splitlines())
    assert _latest_meta(tmp_path)["outcome"] == "stopped"


def test_single_operation使用零级新格式(monkeypatch, capsys, tmp_path):
    monkeypatch.chdir(tmp_path)
    task = DummyTask()
    monkeypatch.setattr(main, "get_task", lambda key: task)

    result = main.Single_operation("dummy")
    assert result == {"key": "dummy", "ok": True, "reason": None, "stopped": False}
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) >= 5
    assert "运行开始：dummy" in lines[0]
    assert "MAIN ----- 单任务运行开始：测试任务" in lines[1]
    assert "MAIN ----- 单任务运行结束：测试任务" in lines[2]
    assert "运行结束：completed" in lines[3]
    for line in lines[:4] + lines[4:5]:
        _assert_zero_level(line)
    for line in lines:
        assert "=====" not in line
        assert Log_Lib.display_width(line) == Log_Lib.LOG_WIDTH
    _assert_shot_summary(lines, tmp_path)
    meta = _latest_meta(tmp_path)
    assert (meta["kind"], meta["name"], meta["outcome"]) == ("gui", "dummy", "completed")

    before = len(list((tmp_path / "logs").rglob("run.json")))
    monkeypatch.setattr(main, "get_task", lambda key: None)
    result = main.Single_operation("missing")
    assert result == {"key": "missing", "ok": False, "reason": "unknown_task", "stopped": False}
    line = capsys.readouterr().out.strip()
    assert " TASK ----- 未登记的任务 missing 已忽略" in line
    _assert_zero_level(line)
    assert len(list((tmp_path / "logs").rglob("run.json"))) == before, "未知任务不应创建运行包"


def test_main_old_log_stream_is_gone():
    assert not hasattr(main, "_log_stream")
    assert not hasattr(main, "Tee")
