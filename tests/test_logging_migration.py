# -*- coding: utf-8 -*-
"""UI/GUI 的 logging.* 与异常路径迁到新日志格式后的回归测试。"""

import ast
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6")
pytest.importorskip("qfluentwidgets")

from PyQt6.QtWidgets import QApplication  # noqa: E402

import GUI as gui  # noqa: E402
from libs import Log_Lib  # noqa: E402
from tools.render_shots import parse_new_log_lines  # noqa: E402
from ui import panels, prefs, settings_dialog, window  # noqa: E402

_APP = QApplication.instance() or QApplication(sys.argv)


@pytest.fixture(autouse=True)
def _isolate_crash_log(tmp_path, monkeypatch):
    """界面侧异常会直接落盘；测试统一改到 tmp_path，避免污染工作区 logs/。"""
    monkeypatch.setattr(Log_Lib, "CRASH_LOG_PATH", str(tmp_path / "app_crash.log"))


def _records(capsys):
    return parse_new_log_lines(capsys.readouterr().out.splitlines())


def _has(records, text):
    return any(text in record.text for record in records)


def _crash_text():
    path = Path(Log_Lib.CRASH_LOG_PATH)
    return path.read_text(encoding="utf-8") if path.exists() else ""


# ------------------------------------------------------------ prefs


def test_prefs_load_failure_logs_level0_without_context(tmp_path, capsys):
    assert prefs.load_prefs(str(tmp_path)) == prefs.DEFAULT_PREFS
    records = _records(capsys)
    assert records and all(record.level == 0 and record.tag == "EROR" for record in records)
    assert _has(records, "读取界面偏好失败")
    assert "读取界面偏好失败" in _crash_text()


def test_prefs_save_failure_logs_level0_without_context(tmp_path, capsys):
    blocker = tmp_path / "blocker"
    blocker.write_text("不是目录", encoding="utf-8")
    assert prefs.save_prefs({"theme": "light"}, str(blocker / "gui.json")) is False
    records = _records(capsys)
    assert records and all(record.level == 0 and record.tag == "EROR" for record in records)
    assert _has(records, "保存界面偏好失败")
    assert "保存界面偏好失败" in _crash_text()


# ------------------------------------------------------------ settings_dialog


def test_open_path_unsupported_platform_logs_level0(monkeypatch, capsys):
    monkeypatch.delattr(os, "startfile", raising=False)
    settings_dialog.open_path("logs")
    records = _records(capsys)
    assert records and all(record.level == 0 and record.tag == "EROR" for record in records)
    assert _has(records, "当前平台不支持直接打开路径")
    assert "当前平台不支持直接打开路径" in _crash_text()


# ------------------------------------------------------------ panels


def test_left_panel_switch_read_failure_logs_level0(monkeypatch, capsys):
    def boom():
        raise RuntimeError("开关文件坏了")

    monkeypatch.setattr(panels, "read_task_switches", boom)
    stub = SimpleNamespace(
        rows={},
        task_run_clicked=lambda *args: None,
        task_config_clicked=lambda *args: None,
        task_toggled=lambda *args: None,
    )
    panels.LeftPanel.create_scroll_area(stub)
    records = _records(capsys)
    assert records and all(record.level == 0 and record.tag == "EROR" for record in records)
    assert _has(records, "读取任务开关失败，按全部开启处理")
    assert "读取任务开关失败，按全部开启处理" in _crash_text()


def test_left_panel_refresh_failures_log_level0(monkeypatch, capsys):
    class DummyRow:
        def __init__(self):
            self.done = None

        def set_last_time(self, value):
            self.last_time = value

        def set_today_done(self, value):
            self.done = value

    def boom(*args):
        raise RuntimeError("状态文件坏了")

    row = DummyRow()
    key = panels.TASK_REGISTRY[0].key
    stub = SimpleNamespace(rows={key: row})
    monkeypatch.setattr(panels, "read_completions", boom)
    monkeypatch.setattr(panels, "entry_done_today", boom)
    panels.LeftPanel.refresh(stub)
    records = _records(capsys)
    assert records and all(record.level == 0 and record.tag == "EROR" for record in records)
    assert _has(records, "读取任务完成时间失败")
    assert _has(records, f"判定任务 {key} 今日状态失败")
    crash = _crash_text()
    assert "读取任务完成时间失败" in crash
    assert f"判定任务 {key} 今日状态失败" in crash
    assert row.done is False


# ------------------------------------------------------------ window


class _Signal:
    def __init__(self):
        self.payloads = []

    def emit(self, payload):
        self.payloads.append(payload)


def test_worker_thread_exception_logs_traceback_and_task_line(monkeypatch, capsys):
    def boom(*args, **kwargs):
        raise RuntimeError("任务线程炸了")

    monkeypatch.setattr(window, "Full_operation", boom)
    signal = _Signal()
    stub = SimpleNamespace(
        task_key=None, task_finished=signal, console_output=[], shot_mode="off"
    )
    window.WorkerThread.run(stub)
    assert signal.payloads == [{"key": None, "ok": False, "error": "任务线程炸了", "stopped": False}]

    records = _records(capsys)
    assert records and all(record.level == 0 for record in records)
    assert any(record.tag == "EROR" and "任务线程异常" in record.text for record in records)
    assert any(record.tag == "TASK" and "任务执行出现未捕获异常" in record.text for record in records)
    joined = "".join(record.text for record in records)
    assert "logs/app_crash.log" in joined
    assert "Traceback" not in joined and "RuntimeError: 任务线程炸了" not in joined
    crash = _crash_text()
    assert "任务线程异常: 任务线程炸了" in crash
    assert "Traceback (most recent call last)" in crash
    assert "RuntimeError: 任务线程炸了" in crash
    assert '    raise RuntimeError("任务线程炸了")' in crash


@pytest.mark.parametrize(
    ("task_key", "entry_name"),
    [(None, "Full_operation"), ("dummy", "Single_operation")],
)
def test_worker_thread_passes_shot_mode(monkeypatch, task_key, entry_name):
    calls = {}

    def fake(*args, shot_mode="off"):
        calls["args"] = args
        calls["shot_mode"] = shot_mode
        return {"stopped": False}

    monkeypatch.setattr(window, entry_name, fake)
    signal = _Signal()
    console = []
    stub = SimpleNamespace(
        task_key=task_key, task_finished=signal, console_output=console, shot_mode="all"
    )
    window.WorkerThread.run(stub)

    expected_args = (console,) if task_key is None else (task_key, console)
    assert calls == {"args": expected_args, "shot_mode": "all"}
    assert signal.payloads == [{"key": task_key, "ok": True, "error": None, "stopped": False}]


def test_start_job_reads_debug_shot_pref(monkeypatch):
    class Connector:
        def connect(self, slot):
            pass

    class FakeWorkerThread:
        instances = []

        def __init__(self, task_key=None, shot_mode="off"):
            self.task_key = task_key
            self.shot_mode = shot_mode
            self.console_output = Connector()
            self.task_finished = Connector()
            self.finished = Connector()
            self.started = False
            self.__class__.instances.append(self)

        def start(self):
            self.started = True

    class NoopPanel:
        def __getattr__(self, name):
            return lambda *args, **kwargs: None

    monkeypatch.setattr(window, "WorkerThread", FakeWorkerThread)
    monkeypatch.setattr(window, "TASK_REGISTRY", ())
    monkeypatch.setattr(window, "read_task_switches", lambda: {})
    monkeypatch.setattr(window, "completion_snapshot", lambda: {})
    monkeypatch.setattr(window, "reset_stop", lambda: None)
    monkeypatch.setattr(window.ui_prefs, "load_prefs", lambda: {"debug_shots": "miss"})
    fake_window = SimpleNamespace(
        busy=False,
        left_panel=NoopPanel(),
        right_panel=NoopPanel(),
        on_job_finished=lambda *args: None,
        on_thread_finished=lambda: None,
    )

    window.MainWindow.start_job(fake_window, None)

    thread = FakeWorkerThread.instances[-1]
    assert (thread.task_key, thread.shot_mode, thread.started) == (None, "miss", True)
    assert fake_window.thread is thread
    assert fake_window.busy is True


def test_close_emulator_thread_exception_logs_level0(monkeypatch, capsys):
    def boom():
        raise OSError("模拟器拒绝关闭")

    monkeypatch.setattr(window.Device_Lib, "close_emulators", boom)
    signal = _Signal()
    stub = SimpleNamespace(close_finished=signal)
    window.CloseEmulatorThread.run(stub)
    assert signal.payloads == [{"result": None, "error": "模拟器拒绝关闭"}]
    records = _records(capsys)
    assert records and all(record.level == 0 and record.tag == "EROR" for record in records)
    assert _has(records, "关闭模拟器失败")
    assert "关闭模拟器失败" in _crash_text()


def test_run_after_actions_prefs_error_logs_level0(monkeypatch, capsys):
    def boom():
        raise RuntimeError("读设置失败")

    monkeypatch.setattr(window.ui_prefs, "load_prefs", boom)
    stub = SimpleNamespace(_pending_after_run=True)
    window.MainWindow._run_after_actions(stub)
    assert stub._pending_after_run is False
    records = _records(capsys)
    assert records and all(record.level == 0 and record.tag == "EROR" for record in records)
    assert _has(records, "读取完成动作设置失败")
    assert "读取完成动作设置失败" in _crash_text()


def test_on_job_finished_snapshot_error_logs_level0(monkeypatch, capsys):
    class DummyPanel:
        def __init__(self):
            self.calls = []

        def clear_running(self):
            self.calls.append("clear_running")

        def refresh(self):
            self.calls.append("refresh")

        def set_busy(self, busy):
            self.calls.append(("set_busy", busy))

        def set_running(self, running):
            self.calls.append(("set_running", running))

        def append_separator(self, text):
            self.calls.append(("append_separator", text))

    def boom():
        raise RuntimeError("快照失败")

    monkeypatch.setattr(window, "completion_snapshot", boom)
    left = DummyPanel()
    right = DummyPanel()
    errors = []
    stub = SimpleNamespace(
        busy=True,
        before_snapshot=object(),
        left_panel=left,
        right_panel=right,
        show_error_bar=lambda *args: errors.append(args),
    )
    window.MainWindow.on_job_finished(stub, {"ok": False, "error": "任务失败"})
    assert stub.busy is False
    assert errors == [("任务执行异常", "任务失败")]
    records = _records(capsys)
    assert records and all(record.level == 0 and record.tag == "EROR" for record in records)
    assert _has(records, "任务完成后刷新状态失败")
    assert "任务完成后刷新状态失败" in _crash_text()


# ------------------------------------------------------------ GUI


def test_gui_handle_exception_writes_crash_log_and_level0_log(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(gui, "LOG_DIR", str(tmp_path))
    crash_log = tmp_path / "app_crash.log"
    monkeypatch.setattr(gui, "CRASH_LOG_PATH", str(crash_log))

    try:
        raise ValueError("崩溃测试")
    except ValueError:
        exc_type, exc_value, exc_traceback = sys.exc_info()
        gui.handle_exception(exc_type, exc_value, exc_traceback)

    records = _records(capsys)
    assert records and all(record.level == 0 and record.tag == "EROR" for record in records)
    joined = "".join(record.text for record in records)
    assert "未捕获的异常" in joined
    assert "ValueError: 崩溃测试" in joined

    written = crash_log.read_text(encoding="utf-8")
    assert "CRITICAL - 未捕获的异常" in written
    assert "Traceback (most recent call last)" in written
    assert "ValueError: 崩溃测试" in written


# ------------------------------------------------------------ 直接写控制台的旧格式


class _FakeConfigDialog:
    SAVED_MESSAGE = "测试任务设置已保存到 config/Setting.yml"

    def __init__(self, parent):
        self.parent = parent

    def exec(self):
        return True


def test_on_task_config_saved_logs_level0(monkeypatch, capsys):
    """空闲时保存配置反馈必须进日志区（stdout 不是 Tee），且行格式仍是 0 级新格式。"""
    monkeypatch.setitem(window.CONFIG_DIALOGS, "dummy", _FakeConfigDialog)
    calls = []
    stub = SimpleNamespace(right_panel=SimpleNamespace(update_console=calls.append))
    window.MainWindow.on_task_config(stub, "dummy")
    assert len(calls) == 1
    # 不再往 stdout 写：空闲时它进不了日志区也进不了日志文件
    assert capsys.readouterr().out == ""
    records = parse_new_log_lines(calls[0].splitlines())
    assert len(records) == 1
    assert records[0].level == 0 and records[0].tag == "INFO"
    assert records[0].text == _FakeConfigDialog.SAVED_MESSAGE
    assert calls[0].startswith(records[0].timestamp + " INFO ----- ")


@pytest.mark.parametrize(("enabled", "state_text"), [(True, "参与"), (False, "不参与")])
def test_on_task_toggled_success_logs_level0(monkeypatch, capsys, enabled, state_text):
    """任务开关保存反馈同样走日志区，不再写旧 INFO- 文本，也不再只走 stdout。"""
    monkeypatch.setattr(window, "set_task_switch", lambda task_key, enabled: True)
    calls = []
    stub = SimpleNamespace(
        right_panel=SimpleNamespace(update_console=calls.append),
        _task_title=lambda task_key: "测试任务",
    )
    window.MainWindow.on_task_toggled(stub, "dummy", enabled)
    assert len(calls) == 1
    assert capsys.readouterr().out == ""
    records = parse_new_log_lines(calls[0].splitlines())
    assert len(records) == 1
    assert records[0].level == 0 and records[0].tag == "INFO"
    assert records[0].text == f"任务「测试任务」已设置为{state_text}「完整运行」"
    assert calls[0].startswith(records[0].timestamp + " INFO ----- ")


# ------------------------------------------------------------ 全量 AST 守卫


def _runtime_source_files():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    files = [os.path.join(root, "GUI.py"), os.path.join(root, "paths.py")]
    for folder in ("app", "libs", "ui"):
        for base, dirs, names in os.walk(os.path.join(root, folder)):
            dirs[:] = [name for name in dirs if name != "__pycache__"]
            files.extend(os.path.join(base, name) for name in names if name.endswith(".py"))
    return sorted(files)


def test_runtime_sources_have_no_print_or_logging():
    """运行时目录不再允许裸 print 或 logging.*，全部统一走 Log_Lib。"""
    offenders = []
    for path in _runtime_source_files():
        with open(path, encoding="utf-8") as handle:
            tree = ast.parse(handle.read(), filename=path)
        rel = os.path.relpath(path, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name) and func.id == "print":
                    offenders.append(f"{rel}:{node.lineno}: print()")
                if (
                    isinstance(func, ast.Attribute)
                    and isinstance(func.value, ast.Name)
                    and func.value.id == "logging"
                ):
                    offenders.append(f"{rel}:{node.lineno}: logging.{func.attr}")
            if isinstance(node, ast.Import) and any(
                alias.name.split(".")[0] == "logging" for alias in node.names
            ):
                offenders.append(f"{rel}:{node.lineno}: import logging")
            if (
                isinstance(node, ast.ImportFrom)
                and (node.module or "").split(".")[0] == "logging"
            ):
                offenders.append(f"{rel}:{node.lineno}: from logging import")
    assert offenders == []
