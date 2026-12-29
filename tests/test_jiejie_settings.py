# -*- coding: utf-8 -*-
"""结界养成配置：12 项收益顺序、6 张精确星级模板、旧四档迁移与按账号读写。"""

import os

import pytest
import ruamel.yaml

from libs import Task_Lib
import paths
from tools.render_shots import parse_new_log_lines


TAIKO = list(Task_Lib.JIEJIE_DEFAULT_PRIORITY)
DOUYU = list(Task_Lib.JIEJIE_PRIORITY_PRESETS["斗鱼优先"])
CUSTOM = [
    "斗鱼151", "太鼓76", "斗鱼143", "太鼓67", "斗鱼134", "太鼓59",
    "斗鱼126", "太鼓50", "斗鱼118", "太鼓42", "斗鱼109", "斗鱼101",
]


def _flow(items):
    return "[" + ", ".join(items) + "]"


def _write_setting(text):
    os.makedirs(paths.CONFIG_DIR, exist_ok=True)
    with open(paths.SETTING, "w", encoding="utf-8") as handle:
        handle.write(text)
    return paths.SETTING


# ------------------------------------------------------------ 常量与数据模型


def test_六种精确星级模板与十二项收益():
    assert Task_Lib.JIEJIE_TEMPLATES == (
        "六星太鼓", "五星太鼓", "四星太鼓", "三星太鼓", "六星斗鱼", "五星斗鱼",
    )
    assert Task_Lib.JIEJIE_PRIORITY_COUNT == 12
    assert Task_Lib.JIEJIE_YIELD_OPTIONS == (
        "太鼓76", "太鼓67", "太鼓59", "太鼓50", "太鼓42",
        "斗鱼151", "斗鱼143", "斗鱼134", "斗鱼126", "斗鱼118", "斗鱼109", "斗鱼101",
    )
    for name in Task_Lib.JIEJIE_TEMPLATES:
        assert Task_Lib.JIEJIE_TEMPLATE_PICS[name] == f"./pic/guild/{name}.png"


def test_模板允许收益与收益项反查():
    assert Task_Lib.jiejie_card_yields("六星斗鱼") == (151, 143, 134, 126, 118)
    assert Task_Lib.jiejie_card_yields("五星斗鱼") == (134, 126, 118, 109, 101)
    assert Task_Lib.jiejie_card_yields("四星太鼓") == (59, 50)
    assert Task_Lib.jiejie_card_type("三星太鼓") == "太鼓"
    assert Task_Lib.jiejie_card_yields("不存在") == ()
    assert Task_Lib.jiejie_item_templates("斗鱼134") == ("六星斗鱼", "五星斗鱼")
    assert Task_Lib.jiejie_item_templates("太鼓76") == ("六星太鼓",)
    assert Task_Lib.jiejie_item_type("斗鱼143") == "斗鱼"
    assert Task_Lib.jiejie_item_value("斗鱼143") == 143
    assert Task_Lib.jiejie_item_value("非法") is None


def test_两个预设与默认值():
    assert Task_Lib.JIEJIE_DEFAULT_CARD == "太鼓"
    assert TAIKO == [
        "太鼓76", "太鼓67", "太鼓59", "太鼓50", "太鼓42",
        "斗鱼151", "斗鱼143", "斗鱼134", "斗鱼126", "斗鱼118", "斗鱼109", "斗鱼101",
    ]
    assert DOUYU == [
        "斗鱼151", "斗鱼143", "斗鱼134", "斗鱼126", "斗鱼118", "斗鱼109", "斗鱼101",
        "太鼓76", "太鼓67", "太鼓59", "太鼓50", "太鼓42",
    ]
    assert Task_Lib.jiejie_priority_preset(TAIKO) == "太鼓优先"
    assert Task_Lib.jiejie_priority_preset(DOUYU) == "斗鱼优先"
    assert Task_Lib.jiejie_priority_preset(CUSTOM) is None


def test_结界卡池页签覆盖全部放置选项():
    assert set(Task_Lib.JIEJIE_CARD_LIST_PICS) == set(Task_Lib.JIEJIE_CARD_OPTIONS)


# ------------------------------------------------------------ 归一化


def test_优先结界卡只认太鼓和斗鱼():
    assert Task_Lib.normalize_jiejie_card("太鼓") == "太鼓"
    assert Task_Lib.normalize_jiejie_card("斗鱼") == "斗鱼"
    warnings = []
    assert Task_Lib.normalize_jiejie_card(None, warnings) == "太鼓"
    assert warnings == []
    assert Task_Lib.normalize_jiejie_card("不放置", warnings) == "太鼓"
    assert warnings


def test_卡序按优先结界卡调换():
    assert Task_Lib.jiejie_card_order("太鼓") == ("太鼓", "斗鱼")
    assert Task_Lib.jiejie_card_order("斗鱼") == ("斗鱼", "太鼓")


def test_缺省时默认太鼓优先():
    assert Task_Lib.normalize_jiejie_priority(None) == TAIKO


def test_合法自定义顺序原样保留():
    assert Task_Lib.normalize_jiejie_priority(CUSTOM) == CUSTOM


@pytest.mark.parametrize(
    "legacy, expected",
    [
        (["六星太鼓", "六星斗鱼", "五星太鼓", "五星斗鱼"], "太鼓优先"),
        (["五星斗鱼", "五星太鼓", "六星斗鱼", "六星太鼓"], "斗鱼优先"),
        (["六星斗鱼", "六星太鼓", "五星斗鱼", "五星太鼓"], "斗鱼优先"),
    ],
)
def test_旧四档列表按首项类型迁移并提示(legacy, expected):
    warnings = []
    result = Task_Lib.normalize_jiejie_priority(legacy, warnings)
    assert result == list(Task_Lib.JIEJIE_PRIORITY_PRESETS[expected])
    assert warnings and "迁移" in warnings[0]


def test_重复与非法项丢弃后补全为十二项排列():
    raw = ["斗鱼151", "斗鱼151", "不存在", "太鼓76", "斗鱼151"]
    warnings = []
    result = Task_Lib.normalize_jiejie_priority(raw, warnings)
    assert len(result) == 12 and len(set(result)) == 12
    assert set(result) == set(Task_Lib.JIEJIE_YIELD_OPTIONS)
    assert result[:2] == ["斗鱼151", "太鼓76"]
    assert warnings


@pytest.mark.parametrize("value", [123, {"a": 1}, "太鼓76", []])
def test_非列表或空列表回落默认并提示(value):
    warnings = []
    assert Task_Lib.normalize_jiejie_priority(value, warnings) == TAIKO
    assert warnings


# ------------------------------------------------------------ Task_Lib 读取


def test_读取缺失配置给默认值(tmp_config_dir):
    settings = Task_Lib.load_jiejie_settings("master")
    assert settings["card"] == "太鼓"
    assert settings["priority"] == TAIKO


def test_读取新配置按账号独立(tmp_config_dir):
    _write_setting(
        "启动项:\n  \"master\": {}\n  \"slaves\": {}\n\n结界养成:\n"
        "  \"master\":\n    优先结界卡: \"斗鱼\"\n"
        f"    寄养优先级: {_flow(CUSTOM)}\n"
        "  \"slaves\":\n    优先结界卡: \"太鼓\"\n"
        f"    寄养优先级: {_flow(DOUYU)}\n"
    )
    master = Task_Lib.load_jiejie_settings("master")
    slaves = Task_Lib.load_jiejie_settings("slaves")
    assert master["card"] == "斗鱼" and master["priority"] == CUSTOM
    assert slaves["card"] == "太鼓" and slaves["priority"] == DOUYU


def test_读取旧四档配置迁移并保留警告(tmp_config_dir):
    _write_setting(
        "启动项:\n  \"master\": {}\n\n结界养成:\n  \"master\":\n"
        "    寄养优先级: [六星斗鱼, 六星太鼓, 五星斗鱼, 五星太鼓]\n"
    )
    settings = Task_Lib.load_jiejie_settings("master")
    assert settings["priority"] == DOUYU
    assert settings["warnings"]


def test_读取损坏配置回落默认不抛(tmp_config_dir):
    _write_setting("结界养成: [这不是: 合法\n  - yaml")
    settings = Task_Lib.load_jiejie_settings("master")
    assert settings["card"] == "太鼓"
    assert settings["priority"] == TAIKO


# ------------------------------------------------------------ UI 读写层

from ui import jiejie_settings as js  # noqa: E402


def test_界面层枚举与Lib一致():
    assert js.CARD_OPTIONS == Task_Lib.JIEJIE_CARD_OPTIONS
    assert js.PRIORITY_OPTIONS == Task_Lib.JIEJIE_YIELD_OPTIONS
    assert js.PRIORITY_COUNT == Task_Lib.JIEJIE_PRIORITY_COUNT
    assert js.DEFAULT_CARD == Task_Lib.JIEJIE_DEFAULT_CARD
    assert js.DEFAULT_PRIORITY == TAIKO
    assert js.PRESET_OPTIONS == ("太鼓优先", "斗鱼优先")


def test_界面读取与任务层一致(tmp_config_dir):
    _write_setting(
        "启动项:\n  \"master\": {}\n  \"slaves\": {}\n\n结界养成:\n"
        "  \"master\":\n"
        f"    寄养优先级: {_flow(CUSTOM)}\n"
    )
    ui_data = js.load_jiejie_settings()
    for account in ui_data["accounts"]:
        task_data = Task_Lib.load_jiejie_settings(account)
        assert ui_data["settings"][account] == {
            "card": task_data["card"], "priority": task_data["priority"],
        }


def test_界面读取损坏配置按零级记录日志(tmp_config_dir, capsys):
    _write_setting("结界养成: [这不是: 合法\n  - yaml")
    data = js.load_jiejie_settings()
    assert data["settings"]["master"]["priority"] == TAIKO
    records = parse_new_log_lines(capsys.readouterr().out.splitlines())
    assert records and all(record.level == 0 and record.tag == "INFO" for record in records)
    assert "结界养成配置无法解析" in "".join(record.text for record in records)


def test_保存自定义顺序并保持单行格式(tmp_config_dir):
    _write_setting(
        "# 用户手写注释\n启动项:\n  \"master\": {}\n  \"slaves\": {}\n\n"
        "结界突破:\n  \"master\":\n    退出次数: 3\n"
    )
    ok = js.save_jiejie_settings(
        {
            "master": {"card": "斗鱼", "priority": CUSTOM},
            "slaves": {"card": "太鼓", "priority": DOUYU},
        }
    )
    assert ok is True
    with open(paths.SETTING, "r", encoding="utf-8") as handle:
        text = handle.read()
    assert "# 用户手写注释" in text
    assert "退出次数: 3" in text
    assert f"寄养优先级: {_flow(CUSTOM)}" in text
    assert f"寄养优先级: {_flow(DOUYU)}" in text
    data = js.load_jiejie_settings()
    assert data["settings"]["master"]["priority"] == CUSTOM
    assert data["settings"]["slaves"]["priority"] == DOUYU


def test_保存拒绝不完整重复或非法顺序(tmp_config_dir):
    _write_setting("启动项:\n  \"master\": {}\n")
    assert js.save_jiejie_settings({"master": {"card": "太鼓", "priority": TAIKO[:11]}}) is False
    bad = TAIKO[:11] + [TAIKO[0]]
    assert js.save_jiejie_settings({"master": {"card": "太鼓", "priority": bad}}) is False
    assert js.save_jiejie_settings(
        {"master": {"card": "太鼓", "priority": TAIKO[:11] + ["六星太鼓"]}}
    ) is False


def test_保存空账号映射返回False(tmp_config_dir):
    _write_setting("启动项:\n  \"master\": {}\n")
    assert js.save_jiejie_settings({}) is False
