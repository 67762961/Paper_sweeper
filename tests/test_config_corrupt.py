# -*- coding: utf-8 -*-
"""配置文件损坏时的容错行为。

配置是用户可以手改的普通文本，写盘中断、编辑器崩溃、手动编辑出错都会留下坏 YAML。
这些路径在真机上很难复现，但一旦踩到，旧行为是「GUI 启动即崩」或「历史记录被静默清空」。

本文件守住两条底线：
1. 读配置失败不能抛异常（read_config 返回 {}，GUI 仍能启动）；
2. 重置损坏配置前必须备份原文件（不能静默清空用户的历史）。
"""

import os

import pytest

from libs import Basic_Lib, Task_Lib
from app import main


# --------------------------------------------------------- read_config 容错

BROKEN_YAML = "master:\n  邮件领取: [未闭合\n"


def test_read_config_missing_file_returns_empty(tmp_config_dir):
    assert Basic_Lib.read_config("./config/不存在.yml") == {}


def test_read_config_broken_yaml_returns_empty(tmp_config_dir):
    """坏 YAML 不能让 GUI 启动崩溃，应返回空字典"""
    (tmp_config_dir / "Setting.yml").write_text(BROKEN_YAML, encoding="utf-8")
    assert Basic_Lib.read_config("./config/Setting.yml") == {}


def test_read_config_empty_file_returns_empty(tmp_config_dir):
    """空文件解析结果是 None，必须归一成 {}，否则调用方会对 None 取键"""
    (tmp_config_dir / "Last_times.yml").write_text("", encoding="utf-8")
    assert Basic_Lib.read_config("./state/Last_times.yml") == {}


def test_read_config_invalid_utf8_returns_empty(tmp_config_dir):
    """非法 UTF-8 字节（比如被别的编码覆盖）也不能抛异常"""
    (tmp_config_dir / "Setting.yml").write_bytes(b"\xff\xfe\x00broken")
    assert Basic_Lib.read_config("./config/Setting.yml") == {}


def test_read_config_valid_content_still_works(tmp_config_dir):
    Basic_Lib.write_config("./config/Setting.yml", {"键": {"子键": 1}})
    assert Basic_Lib.read_config("./config/Setting.yml")["键"]["子键"] == 1


def test_read_config_logs_reason(tmp_config_dir, capsys):
    """失败时必须留下可追溯的日志，而不是悄悄返回空字典"""
    (tmp_config_dir / "Setting.yml").write_text(BROKEN_YAML, encoding="utf-8")
    Basic_Lib.read_config("./config/Setting.yml")
    output = capsys.readouterr().out
    assert "INFO -----" in output
    assert "配置文件无法解析" in output
    assert "Setting.yml" in output


# ------------------------------------------- 上层调用方不再因坏配置崩溃


def test_read_completions_survives_broken_config(tmp_config_dir):
    """GUI 启动会调它来渲染左侧状态；坏配置不能让它抛异常"""
    (tmp_config_dir / "Last_times.yml").write_text(BROKEN_YAML, encoding="utf-8")
    assert main.read_completions() == {}


@pytest.mark.parametrize(
    "content",
    ["[]\n", "- master\n- slaves\n", "坏根\n", "123\n", "true\n"],
)
def test_read_completions_survives_non_mapping_root(
    tmp_config_dir, tmp_state_dir, content
):
    """合法 YAML 但根节点不是映射时，只读刷新按空历史处理且不碰文件"""
    Basic_Lib.write_config(
        "./config/Setting.yml",
        {"启动项": {"master": {"启动命令": "a.exe"}}},
    )
    state_file = tmp_state_dir / "Last_times.yml"
    state_file.write_text(content, encoding="utf-8")
    original = state_file.read_bytes()

    assert main.read_completions() == {}
    assert main.latest_completion(main.get_task("digui")) is None
    assert main.entry_done_today(main.get_task("digui")) is False
    assert state_file.read_bytes() == original
    assert list(tmp_state_dir.glob("Last_times.yml.corrupt-*.bak")) == []

    # 只读刷新不修文件；真正执行任务时仍由 check_lasttime 先备份再重置。
    moment = Task_Lib.check_lasttime("master", "每日一签")
    assert moment.year == 2000
    backups = list(tmp_state_dir.glob("Last_times.yml.corrupt-*.bak"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == original
    assert "每日一签" in Basic_Lib.read_config("./state/Last_times.yml")["master"]


def test_read_task_switches_survives_broken_config(tmp_config_dir):
    (tmp_config_dir / "Gui_state.yml").write_text("任务开关: [坏\n", encoding="utf-8")
    switches = main.read_task_switches()
    assert set(switches) == {task.key for task in main.TASK_REGISTRY}
    assert all(switches.values()), "坏配置应按默认全开处理"


def test_read_accounts_survives_broken_last_times(tmp_config_dir):
    Basic_Lib.write_config("./config/Setting.yml", {"启动项": {"master": {"启动命令": "a.exe"}}})
    (tmp_config_dir / "Last_times.yml").write_text(BROKEN_YAML, encoding="utf-8")
    assert Task_Lib.read_accounts() == ["master"]


def test_entry_done_today_survives_broken_config(tmp_config_dir):
    Basic_Lib.write_config("./config/Setting.yml", {"启动项": {"master": {"启动命令": "a.exe"}}})
    (tmp_config_dir / "Last_times.yml").write_text(BROKEN_YAML, encoding="utf-8")
    assert main.entry_done_today(main.get_task("digui")) is False
