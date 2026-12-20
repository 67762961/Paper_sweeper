# -*- coding: utf-8 -*-
"""Task_Lib 账号任务状态流的回归用例。

重点覆盖 Last_times.yml 损坏或格式陈旧时的恢复、初始化与写回，全部在临时目录运行，
不读取也不修改真实 state/。
"""

from datetime import datetime

import pytest

from conftest import FROZEN_NOW
from libs import Basic_Lib, Task_Lib


def _write_launch_items(*accounts):
    Basic_Lib.write_config(
        "./config/Setting.yml",
        {"启动项": {account: {"启动命令": f"{account}.exe"} for account in accounts}},
    )


def test_run_accounts_task_without_accounts_logs_hint(tmp_config_dir, capsys):
    calls = []

    Task_Lib.run_accounts_task(
        "邮件领取", Task_Lib.ready_daily, lambda account: calls.append(account) or True
    )

    output = capsys.readouterr().out
    assert calls == []
    assert "未配置账号" in output
    assert "启动项" in output


def test_corrupt_last_times_still_runs_single_account(
    tmp_config_dir, tmp_state_dir, capsys
):
    """Last_times 损坏时账号仍来自启动项，任务能进入 work 并留下损坏备份"""
    Basic_Lib.write_config(
        "./config/Setting.yml",
        {"启动项": {"master": {"启动命令": "a.exe"}}},
    )
    broken = "master:\n  邮件领取: [未闭合\n"
    (tmp_state_dir / "Last_times.yml").write_text(broken, encoding="utf-8")
    calls = []

    Task_Lib.run_accounts_task(
        "邮件领取", Task_Lib.ready_daily, lambda account: calls.append(account) or True
    )

    output = capsys.readouterr().out
    assert calls == ["master"]
    assert "配置文件格式错误" in output
    backups = list(tmp_state_dir.glob("Last_times.yml.corrupt-*.bak"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == broken
    loaded = Basic_Lib.read_config("./state/Last_times.yml")
    assert "master" in loaded
    assert "邮件领取" in loaded["master"]


def test_check_lasttime_persists_scalar_node_as_mapping(
    tmp_config_dir, tmp_state_dir
):
    """旧标量节点即使时间有效，也要在第一次读取时落盘为任务映射"""
    state_file = tmp_state_dir / "Last_times.yml"
    state_file.write_text(
        "master: '2026-10-19 08:30:00'\nslaves:\n  每日一签: '2026-10-19 09:00:00'\n",
        encoding="utf-8",
    )

    moment = Task_Lib.check_lasttime("master", "邮件领取")

    assert moment == datetime(2026, 10, 19, 8, 30)
    loaded = Basic_Lib.read_config("./state/Last_times.yml")
    assert loaded["master"] == {"邮件领取": "2026-10-19 08:30:00"}
    assert loaded["slaves"] == {"每日一签": "2026-10-19 09:00:00"}
    raw = state_file.read_text(encoding="utf-8")
    assert "'2026-10-19 08:30:00'" in raw, "迁移时应保留旧时间的单引号"


def test_scalar_node_can_be_written_back_after_check(tmp_config_dir, tmp_state_dir):
    state_file = tmp_state_dir / "Last_times.yml"
    state_file.write_text("master: '2026-10-19 08:30:00'\n", encoding="utf-8")
    Task_Lib.check_lasttime("master", "邮件领取")

    written = Task_Lib.write_task_time("master", "邮件领取")

    loaded = Basic_Lib.read_config("./state/Last_times.yml")
    assert loaded["master"]["邮件领取"] == written
    datetime.fromisoformat(written)


def test_check_lasttime_normalizes_scalar_with_invalid_time(
    tmp_config_dir, tmp_state_dir
):
    state_file = tmp_state_dir / "Last_times.yml"
    state_file.write_text("master: '不是时间'\n", encoding="utf-8")

    moment = Task_Lib.check_lasttime("master", "邮件领取")

    assert moment == datetime(2000, 1, 1)
    loaded = Basic_Lib.read_config("./state/Last_times.yml")
    assert loaded["master"] == {"邮件领取": "2000-01-01T00:00:00"}


@pytest.mark.parametrize(
    "initial",
    [
        {},
        {"master": {}},
        {"master": {"其它任务": "2026-10-19 08:30:00"}},
        {"master": "旧标量"},
    ],
)
def test_write_task_time_initializes_missing_or_invalid_nodes(
    tmp_config_dir, initial
):
    Basic_Lib.write_config("./state/Last_times.yml", initial)

    written = Task_Lib.write_task_time("master", "邮件领取")

    loaded = Basic_Lib.read_config("./state/Last_times.yml")
    assert loaded["master"]["邮件领取"] == written


def test_write_task_time_pair_initializes_missing_nodes(tmp_config_dir):
    Basic_Lib.write_config("./state/Last_times.yml", {"master": {}})

    written = Task_Lib.write_task_time_pair({0: "master", 1: "slaves"}, "寮三十")

    loaded = Basic_Lib.read_config("./state/Last_times.yml")
    assert loaded["master"]["寮三十"] == written
    assert loaded["slaves"]["寮三十"] == written


def test_hard_run_without_last_time_nodes_writes_back(tmp_config_dir):
    """ready=None 不先走 check_lasttime，写回也要能自动建立账号与任务节点"""
    Basic_Lib.write_config(
        "./config/Setting.yml",
        {"启动项": {"master": {"启动命令": "a.exe"}}},
    )
    calls = []

    Task_Lib.run_accounts_task(
        "邮件领取", None, lambda account: calls.append(account) or True
    )

    assert calls == ["master"]
    loaded = Basic_Lib.read_config("./state/Last_times.yml")
    assert "邮件领取" in loaded["master"]


@pytest.mark.parametrize("registered", [[], ["master"]])
def test_shared_task_requires_registered_pair_accounts(
    tmp_config_dir, registered, capsys
):
    _write_launch_items(*registered)
    calls = []

    Task_Lib.run_shared_task(
        "寮三十",
        lambda: {0: "master", 1: "slaves"},
        lambda pair: calls.append(pair) or True,
    )

    output = capsys.readouterr().out
    assert calls == []
    assert "主副账号" in output
    assert "启动项" in output


@pytest.mark.parametrize(
    "pair_result",
    [
        None,
        {},
        {0: "master", 1: "master"},
    ],
)
def test_shared_task_rejects_invalid_pair(tmp_config_dir, pair_result, capsys):
    _write_launch_items("master", "slaves")
    calls = []

    Task_Lib.run_shared_task(
        "寮三十",
        lambda: pair_result,
        lambda pair: calls.append(pair) or True,
    )

    output = capsys.readouterr().out
    assert calls == []
    assert "主副账号" in output


def test_shared_task_uses_configured_pair_when_launch_order_differs(
    tmp_config_dir, frozen_clock
):
    frozen_clock(Task_Lib)
    _write_launch_items("extra", "slaves", "master")
    today = FROZEN_NOW.strftime("%Y-%m-%d")
    old = "2026-01-01 00:00:00"
    Basic_Lib.write_config(
        "./state/Last_times.yml",
        {
            "extra": {"寮三十": f"{today} 00:00:00"},
            "slaves": {"寮三十": f"{today} 00:00:00"},
            "master": {"寮三十": old},
        },
    )
    calls = []

    Task_Lib.run_shared_task(
        "寮三十",
        lambda: {0: "master", 1: "slaves"},
        lambda pair: calls.append(dict(pair)) or True,
    )

    assert calls == [{0: "master", 1: "slaves"}]
    loaded = Basic_Lib.read_config("./state/Last_times.yml")
    assert loaded["master"]["寮三十"].startswith(today)
    assert loaded["slaves"]["寮三十"].startswith(today)
    assert loaded["extra"]["寮三十"] == f"{today} 00:00:00"


def test_shared_task_skips_when_configured_pair_already_done(tmp_config_dir, frozen_clock):
    frozen_clock(Task_Lib)
    _write_launch_items("extra", "master", "slaves")
    today = FROZEN_NOW.strftime("%Y-%m-%d")
    old = "2026-01-01 00:00:00"
    Basic_Lib.write_config(
        "./state/Last_times.yml",
        {
            "extra": {"寮三十": old},
            "master": {"寮三十": f"{today} 00:00:00"},
            "slaves": {"寮三十": f"{today} 00:00:00"},
        },
    )
    calls = []

    Task_Lib.run_shared_task(
        "寮三十",
        lambda: {0: "master", 1: "slaves"},
        lambda pair: calls.append(pair) or True,
    )

    assert calls == []
    loaded = Basic_Lib.read_config("./state/Last_times.yml")
    assert loaded["extra"]["寮三十"] == old
