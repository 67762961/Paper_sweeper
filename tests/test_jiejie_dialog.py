# -*- coding: utf-8 -*-
"""「结界养成设置」弹窗：12 项顺序预览、预设/自定义切换、自定义弹窗与落盘。

用法与 ``test_thirty_dialog.py`` 一致：``MessageBoxBase`` 必须传非 None 的 parent。
"""

import os
import sys

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PyQt6")
pytest.importorskip("qfluentwidgets")

from PyQt6.QtWidgets import QApplication, QWidget  # noqa: E402

from libs import Task_Lib  # noqa: E402

_APP = QApplication.instance() or QApplication(sys.argv)

TAIKO = list(Task_Lib.JIEJIE_DEFAULT_PRIORITY)
DOUYU = list(Task_Lib.JIEJIE_PRIORITY_PRESETS["斗鱼优先"])
CUSTOM = [
    "斗鱼151", "太鼓76", "斗鱼143", "太鼓67", "斗鱼134", "太鼓59",
    "斗鱼126", "太鼓50", "斗鱼118", "太鼓42", "斗鱼109", "斗鱼101",
]


def _flow(items):
    return "[" + ", ".join(items) + "]"


SETTING = f"""启动项:
  "master":
    启动命令: "a.exe -v 0"
  "slaves":
    启动命令: "a.exe -v 1"

寮三十:
  主账号: "master"
  副账号: "slaves"
  副本: ["魂虚", "魂虚", "魂虚", "魂虚", "魂虚", "魂海", "日蚀"]
  次数: [30, 30, 30, 30, 30, 30, 30]

结界养成:
  "master":
    优先结界卡: "太鼓"
    寄养优先级: {_flow(TAIKO)}
  "slaves":
    优先结界卡: "斗鱼"
    寄养优先级: {_flow(DOUYU)}
"""


def _write_setting(text=SETTING):
    import paths

    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    with open(paths.SETTING, "w", encoding="utf-8") as handle:
        handle.write(text)


def _make_dialog():
    from ui.jiejie_dialog import JiejieSettingsDialog

    host = QWidget()
    widget = JiejieSettingsDialog(host)
    return widget, host


def _make_order_dialog(order):
    from ui.jiejie_dialog import JiejieOrderDialog

    host = QWidget()
    widget = JiejieOrderDialog(order, host)
    return widget, host


def _drop(widget, host):
    widget.setParent(None)
    widget.deleteLater()
    host.setParent(None)
    host.deleteLater()
    _APP.processEvents()


@pytest.fixture()
def dialog(tmp_config_dir):
    """真实构造的 JiejieSettingsDialog；工作目录已由夹具切到临时目录"""
    _write_setting()
    widget, host = _make_dialog()
    yield widget
    _drop(widget, host)


# ------------------------------------------------------------ 布局与初值


def test_每个账号一张卡片且标题带主副角色(dialog):
    assert [card.account for card in dialog.cards] == ["master", "slaves"]
    assert [card.headerLabel.text() for card in dialog.cards] == [
        "master（主）", "slaves（副）",
    ]


def test_没有寮三十段时标题只有账号名(tmp_config_dir):
    _write_setting('启动项:\n  "master":\n    启动命令: "a.exe -v 0"\n')
    widget, host = _make_dialog()
    try:
        assert widget.cards[0].headerLabel.text() == "master"
    finally:
        _drop(widget, host)


def test_每张卡片有放置下拉预设下拉和十二项预览(dialog):
    for card in dialog.cards:
        assert [card.card_combo.itemText(i) for i in range(card.card_combo.count())] == ["太鼓", "斗鱼"]
        assert [
            card.priority_combo.itemText(i) for i in range(card.priority_combo.count())
        ] == ["太鼓优先", "斗鱼优先", "自定义顺序…"]
        assert len(card.order_preview.pills) == 12
        assert len(card.order_preview.order) == 12


def test_下拉尺寸按布局契约(dialog):
    from ui.jiejie_dialog import CARD_LABEL_WIDTH, COMBO_HEIGHT, COMBO_WIDTH, PRESET_COMBO_WIDTH

    for card in dialog.cards:
        assert (card.card_combo.width(), card.card_combo.height()) == (COMBO_WIDTH, COMBO_HEIGHT)
        assert (
            card.priority_combo.width(), card.priority_combo.height()
        ) == (PRESET_COMBO_WIDTH, COMBO_HEIGHT)
    assert CARD_LABEL_WIDTH == 108


def test_初值与预览来自配置且按账号独立(dialog):
    assert dialog.cards[0].priority_combo.currentText() == "太鼓优先"
    assert dialog.cards[1].priority_combo.currentText() == "斗鱼优先"
    assert dialog.cards[0].order_preview.order == TAIKO
    assert dialog.cards[1].order_preview.order == DOUYU
    assert [pill.text() for pill in dialog.cards[0].order_preview.pills] == TAIKO
    assert dialog.values() == {
        "master": {"card": "太鼓", "priority": TAIKO},
        "slaves": {"card": "斗鱼", "priority": DOUYU},
    }


def test_自定义配置打开后显示自定义顺序(tmp_config_dir):
    text = SETTING.replace(_flow(TAIKO), _flow(CUSTOM))
    _write_setting(text)
    widget, host = _make_dialog()
    try:
        assert widget.cards[0].priority_combo.currentText() == "自定义顺序…"
        assert widget.cards[0].values()["priority"] == CUSTOM
        assert widget.cards[1].priority_combo.currentText() == "斗鱼优先"
    finally:
        _drop(widget, host)


def test_旧四档配置打开时显示迁移提示(tmp_config_dir):
    _write_setting(
        '启动项:\n  "master":\n    启动命令: "a.exe -v 0"\n\n结界养成:\n  "master":\n'
        "    寄养优先级: [六星斗鱼, 六星太鼓, 五星斗鱼, 五星太鼓]\n"
    )
    widget, host = _make_dialog()
    try:
        assert widget.cards[0].priority_combo.currentText() == "斗鱼优先"
        assert widget.cards[0].values()["priority"] == DOUYU
        assert hasattr(widget, "warning_label")
    finally:
        _drop(widget, host)


# ------------------------------------------------------------ 预设与自定义切换


def test_切换预设会同步预览和取值(dialog):
    from ui.jiejie_dialog import _PreviewToken

    card = dialog.cards[0]
    card.priority_combo.setCurrentText("斗鱼优先")
    _APP.processEvents()

    assert card.values()["priority"] == DOUYU
    assert card.order_preview.order == DOUYU
    assert [pill.text() for pill in card.order_preview.pills] == DOUYU
    assert len(card.order_preview.flow_host.findChildren(_PreviewToken)) == 12

    card.priority_combo.setCurrentText("太鼓优先")
    _APP.processEvents()
    assert card.values()["priority"] == TAIKO
    assert len(card.order_preview.flow_host.findChildren(_PreviewToken)) == 12


def test_选择自定义顺序会打开编辑弹窗(dialog, monkeypatch):
    card = dialog.cards[0]
    called = []
    monkeypatch.setattr(card, "_open_custom_dialog", lambda: called.append(True))

    card.priority_combo.setCurrentText("自定义顺序…")
    _APP.processEvents()

    assert called == [True]


def test_自定义弹窗确定后应用顺序(dialog, monkeypatch):
    from ui import jiejie_dialog as module

    parents = []

    class FakeOrderDialog:
        def __init__(self, order, parent=None):
            self.order = list(order)
            parents.append(parent)

        def exec(self):
            return 1

        def values(self):
            return list(CUSTOM)

    monkeypatch.setattr(module, "JiejieOrderDialog", FakeOrderDialog)
    card = dialog.cards[0]
    card.priority_combo.setCurrentText("自定义顺序…")
    _APP.processEvents()

    assert card.priority_combo.currentText() == "自定义顺序…"
    assert card.values()["priority"] == CUSTOM
    assert card.order_preview.order == CUSTOM
    assert [pill.text() for pill in card.order_preview.pills] == CUSTOM
    assert parents == [dialog.window()]
    assert parents[0] is not card


def test_自定义弹窗取消后恢复原预设与顺序(dialog, monkeypatch):
    from ui import jiejie_dialog as module

    class CancelOrderDialog:
        def __init__(self, order, parent=None):
            pass

        def exec(self):
            return 0

        def values(self):
            return list(CUSTOM)

    monkeypatch.setattr(module, "JiejieOrderDialog", CancelOrderDialog)
    card = dialog.cards[1]
    card.priority_combo.setCurrentText("自定义顺序…")
    _APP.processEvents()

    assert card.priority_combo.currentText() == "斗鱼优先"
    assert card.values()["priority"] == DOUYU
    assert card.order_preview.order == DOUYU


def test_切换账号配置互不影响(dialog):
    dialog.cards[0].priority_combo.setCurrentText("斗鱼优先")
    _APP.processEvents()
    assert dialog.cards[0].values()["priority"] == DOUYU
    assert dialog.cards[1].values()["priority"] == DOUYU
    assert dialog.values()["master"]["priority"] == DOUYU


# ------------------------------------------------------------ 自定义顺序弹窗


def test_自定义弹窗列出十二行且首尾按钮禁用():
    widget, host = _make_order_dialog(DOUYU)
    try:
        assert len(widget.rows) == 12
        assert widget.values() == DOUYU
        assert not widget.rows[0].up_button.isEnabled()
        assert widget.rows[0].down_button.isEnabled()
        assert widget.rows[-1].up_button.isEnabled()
        assert not widget.rows[-1].down_button.isEnabled()
        assert widget.rows[0].name_label.text() == "斗鱼 151"
        assert widget.rows[-1].name_label.text() == "太鼓 42"
    finally:
        _drop(widget, host)


def test_自定义弹窗在最小主窗口下十二行不重叠():
    from ui.jiejie_dialog import JiejieOrderDialog

    host = QWidget()
    host.resize(1100, 620)
    host.show()
    widget = JiejieOrderDialog(TAIKO, host)
    widget.show()
    _APP.processEvents()
    # 等 showEvent 的淡入动画结束，避免清理后动画回调访问已销毁的弹窗。
    from PyQt6.QtTest import QTest

    QTest.qWait(250)
    try:
        assert len(widget.rows) == 12
        for upper, lower in zip(widget.rows, widget.rows[1:]):
            assert upper.geometry().bottom() < lower.geometry().top()
        assert widget.rows[-1].geometry().bottom() < widget.widget.height()
        assert widget.buttonGroup.geometry().bottom() <= widget.widget.height()
    finally:
        _drop(widget, host)


def test_自定义弹窗上下移动与边界不动():
    widget, host = _make_order_dialog(TAIKO)
    try:
        widget.rows[0].down_button.click()
        _APP.processEvents()
        assert widget.values()[:2] == [TAIKO[1], TAIKO[0]]
        assert widget.rows[0].name_label.text() == "太鼓 67"
        assert widget.rows[1].name_label.text() == "太鼓 76"

        widget.rows[1].up_button.click()
        _APP.processEvents()
        assert widget.values() == TAIKO

        widget.rows[-1].down_button.click()
        _APP.processEvents()
        assert widget.values() == TAIKO
    finally:
        _drop(widget, host)


def test_自定义弹窗恢复默认():
    widget, host = _make_order_dialog(DOUYU)
    try:
        widget.reset_button.click()
        _APP.processEvents()
        assert widget.values() == TAIKO
        assert len(widget.rows) == 12
    finally:
        _drop(widget, host)


def test_自定义弹窗校验完整且不重复(monkeypatch):
    from ui import jiejie_dialog as module

    widget, host = _make_order_dialog(TAIKO)
    try:
        assert widget.validate() is True
        warnings = []
        monkeypatch.setattr(module.QMessageBox, "warning", lambda *a, **k: warnings.append(a))
        widget._order = TAIKO[:11]
        assert widget.validate() is False
        assert warnings
    finally:
        _drop(widget, host)


# ------------------------------------------------------------ 取值与落盘


def test_validate成功时写盘且其它段不变(dialog):
    import paths
    import ruamel.yaml

    with open(paths.SETTING, "r", encoding="utf-8") as handle:
        yaml = ruamel.yaml.YAML()
        yaml.preserve_quotes = True
        before = yaml.load(handle)

    dialog.cards[0].card_combo.setCurrentText("斗鱼")
    dialog.cards[0]._apply_order(CUSTOM)
    dialog.cards[1].priority_combo.setCurrentText("太鼓优先")
    _APP.processEvents()

    assert dialog.validate() is True

    with open(paths.SETTING, "r", encoding="utf-8") as handle:
        text = handle.read()
    assert '优先结界卡: "斗鱼"' in text
    assert f"寄养优先级: {_flow(CUSTOM)}" in text
    assert f"寄养优先级: {_flow(TAIKO)}" in text

    with open(paths.SETTING, "r", encoding="utf-8") as handle:
        after = ruamel.yaml.YAML()
        after.preserve_quotes = True
        loaded = after.load(handle)
    assert dict(loaded["启动项"]) == dict(before["启动项"])
    assert dict(loaded["寮三十"]) == dict(before["寮三十"])
    assert loaded["结界养成"]["master"]["优先结界卡"] == "斗鱼"


def test_validate失败时返回False(dialog, monkeypatch):
    """写盘失败不能让弹窗关闭，否则用户以为保存成功了"""
    from ui import jiejie_settings

    monkeypatch.setattr(jiejie_settings, "save_jiejie_settings", lambda *a, **k: False)
    monkeypatch.setattr("ui.jiejie_dialog.QMessageBox.warning", lambda *a, **k: None)

    assert dialog.validate() is False


def test_保存提示由弹窗自己给出():
    """主窗口不再写死寮三十文案，改从弹窗类取"""
    from ui.jiejie_dialog import JiejieSettingsDialog

    assert "结界养成" in JiejieSettingsDialog.SAVED_MESSAGE
    assert "寮三十" not in JiejieSettingsDialog.SAVED_MESSAGE


def test_每个已登记弹窗都有自己的保存提示():
    """漏写 SAVED_MESSAGE 会静默退化成通用文案（寮三十那次就漏了）"""
    from ui.window import CONFIG_DIALOGS

    for key, dialog_class in CONFIG_DIALOGS.items():
        message = getattr(dialog_class, "SAVED_MESSAGE", None)
        assert message, f"{key} 的弹窗没有 SAVED_MESSAGE"
        # 不能串台：别的任务的提示里不该出现本任务的专有词
        for other_key, other_class in CONFIG_DIALOGS.items():
            if other_key == key:
                continue
            other_word = getattr(other_class, "SAVED_MESSAGE", "").split("设置")[0]
            assert other_word not in message, f"{key} 的提示串到了 {other_key}"


def test_寮三十的保存提示没被改坏():
    from ui.thirty_dialog import ThirtySettingsDialog

    assert "寮三十" in ThirtySettingsDialog.SAVED_MESSAGE
    assert "结界" not in ThirtySettingsDialog.SAVED_MESSAGE


# ------------------------------------------------------------ 齿轮登记


def test_齿轮已登记到弹窗表():
    from ui.jiejie_dialog import JiejieSettingsDialog
    from ui.window import CONFIG_DIALOGS

    assert CONFIG_DIALOGS.get("jiejieyangcheng") is JiejieSettingsDialog


def test_齿轮提示语按任务区分():
    """接入新任务后提示语不能再一律说成寮三十，也不能还写「暂未开放」"""
    from ui.widgets import CONFIG_READY_KEYS, config_tooltip

    assert "jiejieyangcheng" in CONFIG_READY_KEYS
    text = config_tooltip("jiejieyangcheng")
    assert "结界" in text
    assert "寮三十" not in text
    assert "暂未开放" not in text
    # 已有任务的话术不受影响
    assert config_tooltip("thirty") == "配置寮三十副本/次数与主副账号"
    assert "暂未开放" in config_tooltip("signin")


def test_提示语表覆盖全部就绪任务():
    from ui.widgets import CONFIG_READY_KEYS, CONFIG_TOOLTIPS

    assert set(CONFIG_TOOLTIPS) == set(CONFIG_READY_KEYS)
