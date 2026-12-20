# -*- coding: utf-8 -*-
"""app.main 生命周期日志的新格式回归：全部 0 级、无旧尾饰。"""

import re
from contextlib import contextmanager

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


@contextmanager
def _fake_log_stream(*args, **kwargs):
    yield


def _install_full_operation(monkeypatch, task, switches=None):
    monkeypatch.setattr(main, "TASK_REGISTRY", (task,))
    monkeypatch.setattr(main, "read_task_switches", lambda: switches or {})
    monkeypatch.setattr(main, "check_stop", lambda: None)
    monkeypatch.setattr(main, "_log_stream", _fake_log_stream)


def _assert_zero_level(line):
    assert re.match(r"^\d{4}-\d{2}:\d{2}:\d{2}\.\d{2} [A-Z]{4} ----- ", line)
    assert Log_Lib.display_width(line) == Log_Lib.LOG_WIDTH


def test_full_operation使用零级新格式(monkeypatch, capsys):
    task = DummyTask()
    _install_full_operation(monkeypatch, task)
    result = main.Full_operation()

    assert result == {"stopped": False, "executed": 1, "skipped": 0}
    assert task.calls == 1
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 2
    assert "完整运行流程开始" in lines[0]
    assert "完整运行流程结束" in lines[1]
    for line in lines:
        _assert_zero_level(line)
        assert "=====" not in line


def test_full_operation跳过和中断日志(monkeypatch, capsys):
    _install_full_operation(monkeypatch, DummyTask(), switches={"dummy": False})
    skipped = main.Full_operation()
    assert skipped == {"stopped": False, "executed": 0, "skipped": 1}
    out = capsys.readouterr().out
    assert "SKIP ----- 任务 测试任务 已在左侧关闭 跳过" in out
    assert "SKIP ----- 所有任务均已在左侧关闭 本次完整运行没有执行任何任务" in out
    assert all(Log_Lib.display_width(line) == 85 for line in out.splitlines())

    _install_full_operation(monkeypatch, DummyTask(main.TaskStopped()))
    stopped = main.Full_operation()
    assert stopped == {"stopped": True, "executed": 0, "skipped": 0}
    out = capsys.readouterr().out
    assert "QUIT ----- 收到中断指令 已停止当前任务 回到待机" in out
    assert "MAIN ----- 完整运行被中断 已完成 0 项" in out
    assert all(Log_Lib.display_width(line) == 85 for line in out.splitlines())


def test_single_operation使用零级新格式(monkeypatch, capsys):
    task = DummyTask()
    monkeypatch.setattr(main, "get_task", lambda key: task)
    monkeypatch.setattr(main, "_log_stream", _fake_log_stream)

    result = main.Single_operation("dummy")
    assert result == {"key": "dummy", "ok": True, "reason": None, "stopped": False}
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 2
    assert "MAIN ----- 单任务运行开始：测试任务" in lines[0]
    assert "MAIN ----- 单任务运行结束：测试任务" in lines[1]
    for line in lines:
        _assert_zero_level(line)
        assert "=====" not in line

    monkeypatch.setattr(main, "get_task", lambda key: None)
    result = main.Single_operation("missing")
    assert result == {"key": "missing", "ok": False, "reason": "unknown_task", "stopped": False}
    line = capsys.readouterr().out.strip()
    assert " TASK ----- 未登记的任务 missing 已忽略" in line
    _assert_zero_level(line)
