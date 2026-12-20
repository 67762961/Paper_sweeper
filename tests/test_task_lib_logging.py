# -*- coding: utf-8 -*-
"""Task_Lib 模板日志的上下文归属与恢复回归。"""

import pytest

from conftest import FROZEN_NOW
from libs import Basic_Lib, Device_Lib, Log_Lib, Task_Lib


def _write_launch_items(*accounts):
    Basic_Lib.write_config(
        "./config/Setting.yml",
        {"启动项": {account: {"启动命令": f"{account}.exe"} for account in accounts}},
    )


def test_run_accounts_task_sets_task_and_account_context(tmp_config_dir, capsys):
    """单账号任务：循环外设 task，循环内每账号设 account，结束后恢复。"""
    _write_launch_items("master", "slaves")
    seen = []

    def work(account):
        context = Log_Lib.current_context()
        seen.append((account, context.task, context.account))
        return True

    Task_Lib.run_accounts_task("邮件领取", None, work)

    assert seen == [
        ("master", "邮件领取", "master"),
        ("slaves", "邮件领取", "slaves"),
    ]
    assert Log_Lib.current_context() == Log_Lib.LogContext()
    output = capsys.readouterr().out
    assert "ACCT ----- 邮件领取 主 切换到 master 账号" in output
    assert "ACCT ----- 邮件领取 副 切换到 slaves 账号" in output
    assert "TASK ----- 开始邮件领取任务" in output
    assert "TASK ----- 邮件领取任务结束" in output
    assert "TASK- " not in output


def test_run_shared_task_work_defaults_to_primary_account_context(tmp_config_dir, capsys):
    """共享任务 work(Pair) 默认带主账号；业务内显式切号后可回到主账号。"""
    _write_launch_items("master", "slaves")
    seen = []

    def work(pair):
        seen.append(Log_Lib.current_context())
        Log_Lib.log_info("共享步骤")
        Device_Lib.wait_and_dismiss(0)
        with Log_Lib.log_context(account="slaves"):
            Log_Lib.log_info("副账号步骤")
        Log_Lib.log_info("回到主账号")
        return True

    Task_Lib.run_shared_task(
        "寮三十", lambda: {0: "master", 1: "slaves"}, work
    )

    assert seen == [Log_Lib.LogContext(task="寮三十", account="master")]
    assert Log_Lib.current_context() == Log_Lib.LogContext()
    output = capsys.readouterr().out
    assert "INFO ----- 寮三十\u3000 主 共享步骤" in output
    assert "WAIT ----- 寮三十\u3000 主 等待0秒钟" in output
    assert "INFO ----- 寮三十\u3000 副 副账号步骤" in output
    assert "INFO ----- 寮三十\u3000 主 回到主账号" in output
    assert output.index("副账号步骤") < output.index("回到主账号")
    assert "TIME ----- 寮三十\u3000 主 读取上次账号 master 完成寮三十任务时间" in output
    assert "TIME ----- 寮三十\u3000 副 读取上次账号 slaves 完成寮三十任务时间" in output


def test_run_shared_task_skip_logs_use_each_account_context(
    tmp_config_dir, capsys, frozen_clock
):
    frozen_clock(Task_Lib)
    _write_launch_items("master", "slaves")
    today = FROZEN_NOW.strftime("%Y-%m-%d 00:00:00")
    Basic_Lib.write_config(
        "./state/Last_times.yml",
        {"master": {"寮三十": today}, "slaves": {"寮三十": today}},
    )

    Task_Lib.run_shared_task(
        "寮三十", lambda: {0: "master", 1: "slaves"}, lambda pair: True
    )

    output = capsys.readouterr().out
    assert "SKIP ----- 寮三十\u3000 主 今日账号 master 已完成寮三十任务 跳过" in output
    assert "SKIP ----- 寮三十\u3000 副 今日账号 slaves 已完成寮三十任务 跳过" in output
    assert "TASK- " not in output


def test_run_accounts_task_restores_context_when_work_raises(tmp_config_dir):
    _write_launch_items("master")

    def boom(_account):
        raise RuntimeError("测试中断")

    outer = Log_Lib.LogContext(task="外层", account="outer")
    with Log_Lib.log_context(task=outer.task, account=outer.account):
        with pytest.raises(RuntimeError, match="测试中断"):
            Task_Lib.run_accounts_task("邮件领取", None, boom)
        assert Log_Lib.current_context() == outer
    assert Log_Lib.current_context() == Log_Lib.LogContext()


def test_run_shared_task_restores_context_when_work_raises(tmp_config_dir):
    _write_launch_items("master", "slaves")

    def boom(_pair):
        raise RuntimeError("共享任务中断")

    outer = Log_Lib.LogContext(task="外层", account="outer")
    with Log_Lib.log_context(task=outer.task, account=outer.account):
        with pytest.raises(RuntimeError, match="共享任务中断"):
            Task_Lib.run_shared_task(
                "寮三十", lambda: {0: "master", 1: "slaves"}, boom
            )
        assert Log_Lib.current_context() == outer
    assert Log_Lib.current_context() == Log_Lib.LogContext()


def test_skip_text_returns_plain_message_without_old_prefix():
    assert Task_Lib.skip_text("邮件领取", Task_Lib.ready_daily) == (
        "今日已完成邮件领取任务 跳过"
    )
    assert Task_Lib.skip_text("寮三十", Task_Lib.ready_weekly) == (
        "本周已完成寮三十任务 跳过"
    )
    assert Task_Lib.skip_text("结界养成", Task_Lib.ready_after(6)) == (
        "结界养成任务时间间隔未满六小时 跳过"
    )
