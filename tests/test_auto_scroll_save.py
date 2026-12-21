# -*- coding: utf-8 -*-
"""日志区自动滚动开关：写盘失败必须回滚，不能开关与磁盘各说各话。

覆盖开→关、关→开两个方向：

1. 写盘成功：磁盘、内存态与开关控件同步；
2. 写盘失败：三者回到旧值，只弹一次「保存失败」，且回滚不再触发保存。
"""

import json
import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PyQt6")
pytest.importorskip("qfluentwidgets")

from PyQt6.QtWidgets import QApplication  # noqa: E402

from ui import prefs as ui_prefs  # noqa: E402

_APP = QApplication.instance() or QApplication(sys.argv)


def _read_disk():
    with open(ui_prefs.PREFS_PATH, "r", encoding="utf-8") as handle:
        return json.load(handle)


def _seed_auto_scroll(value):
    """在构造面板前把偏好写到临时目录，作为开关的初始状态。"""
    prefs = ui_prefs.load_prefs()
    prefs["log_auto_scroll"] = value
    assert ui_prefs.save_prefs(prefs)


class _Recorder:
    """记录 InfoBar.error 的调用"""

    def __init__(self):
        self.calls = []

    def error(self, title, content, **kwargs):
        self.calls.append(("error", title, content))


@pytest.fixture()
def make_panel(tmp_config_dir):
    """按需构造真实 RightPanel（不显示），结束后统一回收"""
    created = []

    def _make():
        from ui.panels import RightPanel

        widget = RightPanel()
        created.append(widget)
        return widget

    yield _make
    for widget in created:
        widget.setParent(None)
        widget.deleteLater()
    _APP.processEvents()


@pytest.mark.parametrize("initial,new", [(True, False), (False, True)])
def test_自动滚动成功写盘并同步(make_panel, monkeypatch, initial, new):
    _seed_auto_scroll(initial)
    recorder = _Recorder()
    monkeypatch.setattr("ui.panels.InfoBar", recorder)
    panel = make_panel()

    assert panel.auto_scroll is initial
    assert panel.auto_scroll_switch.isChecked() is initial

    panel.auto_scroll_switch.setChecked(new)
    _APP.processEvents()

    assert panel.auto_scroll is new
    assert panel.auto_scroll_switch.isChecked() is new
    assert _read_disk()["log_auto_scroll"] is new
    assert recorder.calls == []


@pytest.mark.parametrize("initial,new", [(True, False), (False, True)])
def test_自动滚动写盘失败回滚并只提示一次(make_panel, monkeypatch, initial, new):
    _seed_auto_scroll(initial)
    before = _read_disk()
    panel = make_panel()
    recorder = _Recorder()
    monkeypatch.setattr("ui.panels.InfoBar", recorder)
    attempts = []

    def _fail(values):
        attempts.append(dict(values))
        return False

    monkeypatch.setattr("ui.panels.ui_prefs.save_prefs", _fail)

    panel.auto_scroll_switch.setChecked(new)
    _APP.processEvents()

    assert len(attempts) == 1
    assert attempts[0]["log_auto_scroll"] is new
    assert panel.auto_scroll is initial
    assert panel.auto_scroll_switch.isChecked() is initial
    assert recorder.calls == [
        ("error", "保存失败", "无法写入 state/gui.json，请检查目录是否可写"),
    ]
    assert _read_disk() == before
