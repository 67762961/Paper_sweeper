# -*- coding: utf-8 -*-
"""日志区按新格式 TAG 着色与续行继承的回归测试。"""

import os
import sys
from datetime import datetime

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PyQt6")
pytest.importorskip("qfluentwidgets")

from PyQt6.QtGui import QColor  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402

from libs import Log_Lib  # noqa: E402
from ui import theme  # noqa: E402
from ui.panels import RightPanel  # noqa: E402

# 用例间共享一个 QApplication，重复创建会崩
_APP = QApplication.instance() or QApplication(sys.argv)
WHEN = datetime(2026, 12, 19, 20, 18, 13, 120000)


def _lines(tag, text, *, level=1, score=None, task="邮件领取", account="master"):
    return Log_Lib.format_lines(
        tag, text, level=level, score=score,
        task=task if level else None, account=account if level else None,
        when=WHEN,
    )


@pytest.fixture()
def panel(tmp_config_dir):
    widget = RightPanel()
    widget.setParent(None)
    yield widget
    widget.setParent(None)
    widget.deleteLater()
    _APP.processEvents()


def test_color_for按新TAG着色(monkeypatch):
    monkeypatch.setattr(theme, "color", lambda token: token)

    assert RightPanel.color_for(_lines("EROR", "出错了")[0]) == "COLOR_LOG_ERROR"
    assert RightPanel.color_for(_lines("SKIP", "跳过")[0]) == "COLOR_LOG_SKIP"
    assert RightPanel.color_for(_lines("TASK", "开始任务")[0]) == "COLOR_LOG_TASK"
    assert RightPanel.color_for(_lines("MAIN", "开始运行", level=0)[0]) == "COLOR_LOG_TASK"
    assert RightPanel.color_for(_lines("INFO", "普通消息")[0]) is None


def test_color_for不再按旧子串误着色():
    assert RightPanel.color_for("        INFO- 0.012 TASK- 旧格式") is None
    assert RightPanel.color_for(_lines("INFO", "正文里有 TASK- 和 ERROR")[0]) is None


def test_color_for续行继承上一条颜色():
    lines = _lines("TASK", "长" * 40)
    assert len(lines) == 2
    assert lines[1].startswith(" " * 44)
    assert RightPanel.color_for(lines[1], "#123456") == "#123456"
    assert RightPanel.color_for(lines[1]) is None


def test_update_console续行继承主行颜色(panel):
    lines = _lines("TASK", "长" * 40)
    assert len(lines) == 2
    panel.update_console("\n".join(lines) + "\n")

    blocks = []
    block = panel.textbox.document().begin()
    while block.isValid():
        if block.text():
            blocks.append(block)
        block = block.next()
    assert [item.text() for item in blocks[:2]] == lines

    expected = QColor(theme.color("COLOR_LOG_TASK")).name().lower()
    for block in blocks[:2]:
        fragment = block.begin().fragment()
        assert fragment.charFormat().foreground().color().name().lower() == expected


def test_update_console续行跨调用继承主行颜色(panel):
    """Tee 每次写物理行都会单独调用 update_console，续行仍要继承上一条主行颜色。"""
    lines = _lines("TASK", "长" * 40)
    assert len(lines) == 2
    panel.update_console(lines[0] + "\n")
    panel.update_console(lines[1] + "\n")

    blocks = []
    block = panel.textbox.document().begin()
    while block.isValid():
        if block.text():
            blocks.append(block)
        block = block.next()
    assert [item.text() for item in blocks] == lines

    expected = QColor(theme.color("COLOR_LOG_TASK")).name().lower()
    for block in blocks:
        fragment = block.begin().fragment()
        assert fragment.charFormat().foreground().color().name().lower() == expected
