# -*- coding: utf-8 -*-
"""寮三十/真蛇的日志上下文归属：真蛇 task 槽、账号切换不串、共享汇总仍为 0 级。"""

import pytest

from conftest import FROZEN_NOW
from app import Task_Thirty
from libs import Basic_Lib, Log_Lib, Step_Lib, Task_Lib


OLD_TIME = "2000-01-03 00:00:00"


def _setting():
    return {
        "启动项": {
            "副号": {"启动命令": "副号.exe"},
            "主号": {"启动命令": "主号.exe"},
        },
        "寮三十": {"主账号": "主号", "副账号": "副号"},
    }


def test_real_snake_logs_use_task_slot_and_account_switch(tmp_config_dir, monkeypatch, capsys):
    Basic_Lib.write_config("./config/Setting.yml", _setting())
    Basic_Lib.write_config(
        "./state/Last_times.yml",
        {"主号": {"真蛇": OLD_TIME}, "副号": {"真蛇": OLD_TIME}},
    )
    contexts = []

    def fake_real_snake(state, hwnd, accounts):
        contexts.append(Log_Lib.current_context())
        return True

    monkeypatch.setattr(Task_Thirty, "ensure_window", lambda account: f"hwnd:{account}")
    monkeypatch.setattr(Task_Thirty, "Real_Snake", fake_real_snake)

    Task_Thirty.MainTask_Real_Snake()

    assert contexts == [
        Log_Lib.LogContext(task="真蛇", account="主号"),
        Log_Lib.LogContext(task="真蛇", account="副号"),
    ]
    assert Log_Lib.current_context() == Log_Lib.LogContext()
    out = capsys.readouterr().out
    flat = " ".join(out.split())
    assert "ACCT ----- 真蛇\u3000\u3000 主 切换到 主号 账号" in out
    assert "ACCT ----- 真蛇\u3000\u3000 副 切换到 副号 账号" in out
    assert "主 本周未完成真蛇任务 开始执行真蛇任务" in flat


def test_real_snake_missing_window_logs_under_task_and_account(
    tmp_config_dir, monkeypatch, capsys, frozen_clock
):
    """窗口初始化缺上下文时，ensure_window 的兜底日志必须已带 task 与当前账号。"""
    frozen_clock(Task_Thirty)
    Basic_Lib.write_config("./config/Setting.yml", _setting())
    today = FROZEN_NOW.strftime("%Y-%m-%d %H:%M:%S")
    Basic_Lib.write_config(
        "./state/Last_times.yml",
        {"主号": {"真蛇": today}, "副号": {"真蛇": today}},
    )
    monkeypatch.setattr(Step_Lib, "find_window", lambda title: None)
    launched = []

    def fake_log_in(title):
        launched.append(title)
        Log_Lib.log_info(f"{title} 模拟启动")

    monkeypatch.setattr(Step_Lib, "log_in", fake_log_in)

    Task_Thirty.MainTask_Real_Snake()

    assert launched == ["主号", "主号", "主号", "副号", "副号", "副号"]
    assert Log_Lib.current_context() == Log_Lib.LogContext()
    out = capsys.readouterr().out
    assert "INFO ----- 真蛇\u3000\u3000 主 未检测到窗口 主号 正在尝试启动游戏" in out
    assert "INFO ----- 真蛇\u3000\u3000 主 主号 模拟启动" in out
    assert "INFO ----- 真蛇\u3000\u3000 副 未检测到窗口 副号 正在尝试启动游戏" in out
    assert "INFO ----- 真蛇\u3000\u3000 副 副号 模拟启动" in out


def test_thirty_work_ensure_window_logs_actual_account(tmp_config_dir, monkeypatch, capsys):
    """寮三十两个窗口初始化分别带自己的账号上下文，不串成主账号。"""
    Basic_Lib.write_config("./config/Setting.yml", _setting())
    Basic_Lib.write_config(
        "./state/Last_times.yml",
        {"主号": {"寮三十": OLD_TIME}, "副号": {"寮三十": OLD_TIME}},
    )
    seen = []

    def fake_ensure_window(title):
        seen.append((title, Log_Lib.current_context()))
        Log_Lib.log_info(f"{title} 检查窗口")
        return f"hwnd:{title}"

    monkeypatch.setattr(Task_Thirty, "ensure_window", fake_ensure_window)
    monkeypatch.setattr(Task_Thirty, "Task_Liao_30", lambda *args: True)

    Task_Thirty.MainTask_Thirty()

    assert [title for title, _ in seen] == ["主号", "副号"]
    assert seen[0][1] == Log_Lib.LogContext(task="寮三十", account="主号")
    assert seen[1][1] == Log_Lib.LogContext(task="寮三十", account="副号")
    assert Log_Lib.current_context() == Log_Lib.LogContext()
    out = capsys.readouterr().out
    assert "INFO ----- 寮三十\u3000 主 主号 检查窗口" in out
    assert "INFO ----- 寮三十\u3000 副 副号 检查窗口" in out


def test_real_snake_state_machine_switches_account_without_leaking(monkeypatch, capsys):
    monkeypatch.setattr(Task_Thirty, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "team_preset", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "itface_scroll", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "itface_explore", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "find_match_in_window", lambda *args: (None, 0.42))

    with Log_Lib.log_context(task="真蛇"):
        result = Task_Thirty.Real_Snake("御魂装配", ["hwnd:主号", "hwnd:副号"], ["主号", "副号"])
        assert Log_Lib.current_context() == Log_Lib.LogContext(task="真蛇")

    assert result == 0
    assert Log_Lib.current_context() == Log_Lib.LogContext()
    out = capsys.readouterr().out
    assert "INFO ----- 真蛇\u3000\u3000 主 主号 装配 真蛇编队" in out
    assert "INFO ----- 真蛇\u3000\u3000 副 副号 装配 真蛇编队" in out
    assert "INFO ----- 真蛇\u3000\u3000 主 副号 装配" not in out
    assert "STEP ----- 跳转探索界面" in out
    assert "ACCT ----- 真蛇\u3000\u3000 主 切换到 主号 账号" in out
    assert "INFO 0.420 真蛇\u3000\u3000 主 未检测到真蛇副本图标 跳过真蛇任务" in out


def test_real_snake_restores_outer_context_when_state_raises(monkeypatch):
    monkeypatch.setattr(Task_Thirty, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "team_preset", lambda *args: (_ for _ in ()).throw(RuntimeError("装配失败")))

    outer = Log_Lib.LogContext(task="外层", account="outer")
    with Log_Lib.log_context(task=outer.task, account=outer.account):
        with pytest.raises(RuntimeError, match="装配失败"):
            Task_Thirty.Real_Snake("御魂装配", ["hwnd:主号", "hwnd:副号"], ["主号", "副号"])
        assert Log_Lib.current_context() == outer
    assert Log_Lib.current_context() == Log_Lib.LogContext()


def test_shared_task_summary_logs_are_level_zero(tmp_config_dir, capsys):
    Basic_Lib.write_config("./config/Setting.yml", _setting())

    Task_Lib.run_shared_task(
        "寮三十", lambda: {0: "主号", 1: "副号"}, lambda pair: True
    )

    out = capsys.readouterr().out
    assert "TASK ----- 开始寮三十任务" in out
    assert "TASK ----- 开始执行寮三十任务" in out
    assert "TASK ----- 寮三十任务完成" in out
    assert "TASK ----- 寮三十任务结束" in out
    assert Log_Lib.current_context() == Log_Lib.LogContext()


def test_thirty_generic_logs_do_not_need_account_context(tmp_config_dir, capsys):
    Basic_Lib.write_config(
        "./config/Setting.yml",
        {"寮三十": {"副本": ["魂虚"] * 7, "次数": [0] * 7}},
    )

    with Log_Lib.log_context(task="寮三十"):
        assert Task_Thirty.Task_Liao_30("h1", "h2", {0: "主号", 1: "副号"}) == 0
        assert Log_Lib.current_context() == Log_Lib.LogContext(task="寮三十")

    out = capsys.readouterr().out
    assert "TIME ----- 今天是 " in out
    assert "INFO ----- 副本次数为 0 次 无需执行寮三十任务" in out
    assert Log_Lib.current_context() == Log_Lib.LogContext()
