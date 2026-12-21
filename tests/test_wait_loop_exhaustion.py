# -*- coding: utf-8 -*-
"""等待循环耗尽必须退出状态机、回庭院并返回失败，不能反复重进等待轮。"""

import pytest

from app import Task_Digui, Task_JiejieFight, Task_Shouliezhan, Task_Thirty
from libs import Log_Lib


@pytest.fixture(autouse=True)
def _silence_logs(monkeypatch):
    """只验证控制流，屏蔽日志输出，避免依赖任务/账号日志上下文。"""
    for module in (Task_Digui, Task_JiejieFight, Task_Shouliezhan, Task_Thirty):
        for name in ("log_info", "log_step", "log_wait", "log_task", "log_acct"):
            if hasattr(module, name):
                monkeypatch.setattr(module, name, lambda *args, **kwargs: None)


def test_jiejie_fight_wait_exhausted_cleans_and_returns_zero(monkeypatch):
    checks = 0
    host_calls = []

    def find_match(hwnd, path, *args, **kwargs):
        nonlocal checks
        if path.endswith("目标结界.png"):
            return ([0, 0, 1, 1], 0.99)
        if path.endswith("结束奖励.png"):
            checks += 1
        return (None, 0.1)

    monkeypatch.setattr(
        Task_JiejieFight,
        "read_config",
        lambda path: {"结界突破": {"主号": {"退出次数": 0, "开打勋章": 1}}},
    )
    monkeypatch.setattr(Task_JiejieFight, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_JiejieFight, "team_preset", lambda *args: None)
    monkeypatch.setattr(Task_JiejieFight, "itface_explore", lambda *args: None)
    monkeypatch.setattr(Task_JiejieFight, "find_and_click_window", lambda *args: True)
    monkeypatch.setattr(
        Task_JiejieFight,
        "find_multiple_matches_in_window",
        lambda *args: (1, None, 0.99),
    )
    monkeypatch.setattr(Task_JiejieFight, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_JiejieFight, "move_to_range", lambda *args: None)
    monkeypatch.setattr(Task_JiejieFight, "click", lambda *args: None)
    monkeypatch.setattr(Task_JiejieFight, "itface_host", lambda hwnd: host_calls.append(hwnd))

    result = Task_JiejieFight.JiejieFight("hwnd", "主号")

    assert result == 0
    assert checks == 60
    assert host_calls == ["hwnd"]


def _assert_shouliezhan_timeout(monkeypatch, task):
    checks = 0
    host_calls = []

    def find_match(hwnd, path, *args, **kwargs):
        nonlocal checks
        if path.endswith("胜利太鼓.png"):
            checks += 1
        return (None, 0.1)

    monkeypatch.setattr(Task_Shouliezhan, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Shouliezhan, "team_preset", lambda *args: None)
    monkeypatch.setattr(Task_Shouliezhan, "itface_daily", lambda *args: None)
    monkeypatch.setattr(Task_Shouliezhan, "scroll_wheel", lambda *args: None)
    monkeypatch.setattr(Task_Shouliezhan, "find_and_click_window", lambda *args: True)
    monkeypatch.setattr(Task_Shouliezhan, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_Shouliezhan, "itface_host", lambda hwnd: host_calls.append(hwnd))

    result = task("hwnd", "主号")

    assert result == 0
    assert checks == 120
    assert host_calls == ["hwnd"]


def test_qilin_wait_exhausted_cleans_and_returns_zero(monkeypatch):
    _assert_shouliezhan_timeout(monkeypatch, Task_Shouliezhan.Task_Qilin)


def test_yingjiezhimen_wait_exhausted_cleans_and_returns_zero(monkeypatch):
    _assert_shouliezhan_timeout(monkeypatch, Task_Shouliezhan.Task_Yingjiezhimen)


def test_digui_wait_exhausted_cleans_and_returns_zero(monkeypatch):
    checks = 0
    host_calls = []

    def find_click(hwnd, path, *args, **kwargs):
        nonlocal checks
        if path.endswith("胜利.png"):
            checks += 1
            return False
        return True

    monkeypatch.setattr(Task_Digui, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Digui, "team_preset", lambda *args: None)
    monkeypatch.setattr(Task_Digui, "itface_explore", lambda *args: None)
    monkeypatch.setattr(Task_Digui, "find_and_click_window", find_click)
    monkeypatch.setattr(Task_Digui, "find_match_in_window", lambda *args: (None, 0.1))
    monkeypatch.setattr(Task_Digui, "itface_host", lambda hwnd: host_calls.append(hwnd))

    result = Task_Digui.Diyuguiwang("探索界面", "hwnd")

    assert result == 0
    assert checks == 60
    assert host_calls == ["hwnd"]


def test_real_snake_wait_exhausted_cleans_and_returns_zero(monkeypatch):
    reward_checks = 0
    confirm_checks = 0
    host_calls = []

    def find_match(hwnd, path, *args, **kwargs):
        nonlocal reward_checks, confirm_checks
        if path.endswith("真蛇图标.png"):
            return ([0, 0, 1, 1], 0.99)
        if path.endswith("战斗奖励.png"):
            reward_checks += 1
        if path.endswith("真蛇确定.png"):
            confirm_checks += 1
        return (None, 0.1)

    monkeypatch.setattr(Task_Thirty, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "team_preset", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "itface_scroll", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "itface_explore", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "find_and_click_window", lambda *args: True)
    monkeypatch.setattr(Task_Thirty, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_Thirty, "click", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "itface_host", lambda hwnd: host_calls.append(hwnd))

    with Log_Lib.log_context(task="真蛇"):
        result = Task_Thirty.Real_Snake("御魂装配", ["h0", "h1"], ["主号", "副号"])

    assert result == 0
    assert reward_checks == 20
    assert confirm_checks == 20
    assert host_calls == ["h1", "h0", "h1"]
