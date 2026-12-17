# -*- coding: utf-8 -*-
"""Task_Lib 账号任务状态流的回归用例。

重点覆盖 Last_times.yml 损坏或格式陈旧时的恢复、初始化与写回，全部在临时目录运行，
不读取也不修改真实 state/。
"""

from libs import Basic_Lib, Task_Lib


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
