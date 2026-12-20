# -*- coding: utf-8 -*-
"""顶栏主题快捷切换：写盘失败不能假成功。

守住三件事：

1. 写盘成功才调用 setTheme / setThemeColor，并返回实际生效的模式；
2. 写盘失败返回 None，不改变运行态（不调用主题应用）；
3. 主窗口只有成功才提示「主题已切换」，失败只提示「保存失败」。
"""

import json
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PyQt6")
pytest.importorskip("qfluentwidgets")

from PyQt6.QtWidgets import QApplication  # noqa: E402
from qfluentwidgets import Theme  # noqa: E402

from ui import prefs as ui_prefs  # noqa: E402
from ui import theme_manager  # noqa: E402

_APP = QApplication.instance() or QApplication(sys.argv)


def _read_disk():
    with open(ui_prefs.PREFS_PATH, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _record_theme_calls(monkeypatch):
    calls = []
    monkeypatch.setattr(theme_manager, "setTheme", lambda mode: calls.append(("theme", mode)))
    monkeypatch.setattr(theme_manager, "setThemeColor", lambda color: calls.append(("color", color)))
    return calls


class _Recorder:
    """记录 InfoBar.success / InfoBar.error 的调用"""

    def __init__(self):
        self.calls = []

    def success(self, title, content, **kwargs):
        self.calls.append(("success", title, content))

    def error(self, title, content, **kwargs):
        self.calls.append(("error", title, content))


@pytest.fixture()
def window(tmp_config_dir):
    """真实构造的 MainWindow（不显示）；工作目录已由夹具切到临时目录"""
    from ui.window import MainWindow

    widget = MainWindow()
    yield widget
    widget.setParent(None)
    widget.deleteLater()
    _APP.processEvents()


def test_apply_theme成功先落盘再应用(tmp_config_dir, monkeypatch):
    events = []
    real_save = ui_prefs.save_prefs

    def _save(values):
        events.append("save")
        return real_save(values)

    monkeypatch.setattr(ui_prefs, "save_prefs", _save)
    monkeypatch.setattr(theme_manager, "setTheme", lambda mode: events.append("theme"))
    monkeypatch.setattr(theme_manager, "setThemeColor", lambda color: events.append("color"))

    assert theme_manager.apply_theme("dark") == "dark"
    assert events == ["save", "theme", "color"]
    assert _read_disk()["theme"] == "dark"


def test_apply_theme写盘失败不应用(tmp_config_dir, monkeypatch):
    calls = _record_theme_calls(monkeypatch)
    monkeypatch.setattr(theme_manager.prefs, "save_prefs", lambda values: False)

    assert theme_manager.apply_theme("dark") is None
    assert calls == []
    assert theme_manager.current_mode() == "light"
    assert not os.path.exists(ui_prefs.PREFS_PATH)


def test_toggle_theme成功写盘并应用(tmp_config_dir, monkeypatch):
    calls = _record_theme_calls(monkeypatch)

    assert theme_manager.toggle_theme() == "dark"
    assert _read_disk()["theme"] == "dark"
    assert calls[0] == ("theme", Theme.DARK)
    assert calls[1][0] == "color"

    assert theme_manager.toggle_theme() == "light"
    assert _read_disk()["theme"] == "light"
    assert calls[2] == ("theme", Theme.LIGHT)


def test_toggle_theme写盘失败不切主题(tmp_config_dir, monkeypatch):
    calls = _record_theme_calls(monkeypatch)
    monkeypatch.setattr(theme_manager.prefs, "save_prefs", lambda values: False)

    assert theme_manager.toggle_theme() is None
    assert calls == []
    assert theme_manager.current_mode() == "light"
    assert not os.path.exists(ui_prefs.PREFS_PATH)


def test_窗口主题切换成功提示主题已切换(window, monkeypatch):
    recorder = _Recorder()
    calls = _record_theme_calls(monkeypatch)
    monkeypatch.setattr("ui.window.InfoBar", recorder)

    window.toggle_theme()

    assert _read_disk()["theme"] == "dark"
    assert recorder.calls == [("success", "主题已切换", "深色")]
    assert calls[0] == ("theme", Theme.DARK)
    assert calls[1][0] == "color"


def test_窗口主题切换写盘失败只提示保存失败(window, monkeypatch):
    recorder = _Recorder()
    calls = _record_theme_calls(monkeypatch)
    monkeypatch.setattr("ui.window.InfoBar", recorder)
    monkeypatch.setattr("ui.window.ui_prefs.save_prefs", lambda values: False)

    window.toggle_theme()

    assert recorder.calls == [
        ("error", "保存失败", "无法写入 state/gui.json，请检查目录是否可写"),
    ]
    assert calls == []
    assert theme_manager.current_mode() == "light"
    assert not os.path.exists(ui_prefs.PREFS_PATH)
