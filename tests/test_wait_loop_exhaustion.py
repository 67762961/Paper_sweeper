# -*- coding: utf-8 -*-
"""等待循环耗尽必须退出状态机、回庭院并返回失败，不能反复重进等待轮。"""

import pytest

from app import (
    Task_Digui,
    Task_Fengmo,
    Task_JiejieFight,
    Task_Jiejieyangcheng,
    Task_Shouliezhan,
    Task_SignIn,
    Task_Thirty,
)
from app.Task_Jiejieyangcheng import Outcome, Result
from libs import Log_Lib


@pytest.fixture(autouse=True)
def _silence_logs(monkeypatch):
    """只验证控制流，屏蔽日志输出，避免依赖任务/账号日志上下文。"""
    for module in (
        Task_Digui,
        Task_Fengmo,
        Task_JiejieFight,
        Task_Jiejieyangcheng,
        Task_Shouliezhan,
        Task_SignIn,
        Task_Thirty,
    ):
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


def test_jiejie_fight_last_wait_hit_breaks_to_end_state(monkeypatch):
    checks = 0

    class _Hit(Exception):
        pass

    def find_match(hwnd, path, *args, **kwargs):
        nonlocal checks
        if path.endswith("目标结界.png"):
            return ([0, 0, 1, 1], 0.99)
        if path.endswith("结束奖励.png"):
            checks += 1
            if checks == 60:
                return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    def log_step(message, *args, **kwargs):
        if message == "跳转战斗结束界面":
            raise _Hit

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
    monkeypatch.setattr(Task_JiejieFight, "log_step", log_step)

    with pytest.raises(_Hit):
        Task_JiejieFight.JiejieFight("hwnd", "主号")

    assert checks == 60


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


@pytest.mark.parametrize(
    "task", [Task_Shouliezhan.Task_Qilin, Task_Shouliezhan.Task_Yingjiezhimen]
)
def test_shouliezhan_last_wait_hit_succeeds(monkeypatch, task):
    checks = 0
    host_calls = []

    def find_match(hwnd, path, *args, **kwargs):
        nonlocal checks
        if path.endswith("胜利太鼓.png"):
            checks += 1
            if checks == 120:
                return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    monkeypatch.setattr(Task_Shouliezhan, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Shouliezhan, "team_preset", lambda *args: None)
    monkeypatch.setattr(Task_Shouliezhan, "itface_daily", lambda *args: None)
    monkeypatch.setattr(Task_Shouliezhan, "scroll_wheel", lambda *args: None)
    monkeypatch.setattr(Task_Shouliezhan, "find_and_click_window", lambda *args: True)
    monkeypatch.setattr(Task_Shouliezhan, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_Shouliezhan, "itface_host", lambda hwnd: host_calls.append(hwnd))

    assert task("hwnd", "主号") == 1
    assert checks == 120
    assert host_calls == ["hwnd"]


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


def test_digui_last_wait_hit_breaks_to_reward(monkeypatch):
    checks = 0

    class _Hit(Exception):
        pass

    def find_click(hwnd, path, *args, **kwargs):
        nonlocal checks
        if path.endswith("/胜利.png"):
            checks += 1
            return checks == 60
        return True

    def log_step(message, *args, **kwargs):
        if message == "跳转地鬼界面":
            raise _Hit

    monkeypatch.setattr(Task_Digui, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Digui, "team_preset", lambda *args: None)
    monkeypatch.setattr(Task_Digui, "itface_explore", lambda *args: None)
    monkeypatch.setattr(Task_Digui, "find_and_click_window", find_click)
    monkeypatch.setattr(Task_Digui, "press_esc", lambda *args: None)
    monkeypatch.setattr(Task_Digui, "log_step", log_step)

    with pytest.raises(_Hit):
        Task_Digui.Diyuguiwang("战斗阶段", "hwnd")

    assert checks == 60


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


def test_real_snake_last_wait_hit_returns_success(monkeypatch):
    reward_checks = 0
    host_calls = []

    def find_match(hwnd, path, *args, **kwargs):
        nonlocal reward_checks
        if path.endswith("战斗奖励.png"):
            reward_checks += 1
            if reward_checks == 20:
                return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    monkeypatch.setattr(Task_Thirty, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "find_and_click_window", lambda *args: True)
    monkeypatch.setattr(Task_Thirty, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_Thirty, "itface_host", lambda hwnd: host_calls.append(hwnd))

    with Log_Lib.log_context(task="真蛇"):
        result = Task_Thirty.Real_Snake(
            "战斗阶段", ["h0", "h1"], ["主号", "副号"]
        )

    assert result == 1
    assert reward_checks == 20
    assert host_calls == ["h0", "h1"]


def _patch_yuhun(monkeypatch, find_match):
    """把御魂副本的界面操作全部桩掉，只保留等待循环和状态机控制流。"""
    host_calls = []
    monkeypatch.setattr(Task_Thirty, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "team_preset", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "itface_scroll", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "find_and_click_window", lambda *args: True)
    monkeypatch.setattr(Task_Thirty, "find_match_in_window", find_match)
    monkeypatch.setattr(
        Task_Thirty,
        "find_match_in_window_range",
        lambda *args: ([0, 0, 1, 1], 0.99),
    )
    monkeypatch.setattr(Task_Thirty, "click", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "move_to_range", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "scroll_wheel", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "press_esc", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "itface_host", lambda hwnd: host_calls.append(hwnd))
    return host_calls


def test_yuhun_wait_exhausted_cleans_and_returns_zero(monkeypatch):
    cancel_h0 = 0
    cancel_h1 = 0

    def find_match(hwnd, path, *args, **kwargs):
        nonlocal cancel_h0, cancel_h1
        if path.endswith("取消图标.png"):
            if hwnd == "h0":
                cancel_h0 += 1
            else:
                cancel_h1 += 1
            return (None, 0.1)
        return ([0, 0, 1, 1], 0.99)

    host_calls = _patch_yuhun(monkeypatch, find_match)

    with Log_Lib.log_context(task="寮三十"):
        result = Task_Thirty.Yuhun("h0", "h1", ["主号", "副号"], "魂虚", 1)

    assert result == 0
    # 自动挑战阶段两个窗口各查 1 次；战斗等待只查主窗口 120 次。
    assert cancel_h0 == 121
    assert cancel_h1 == 1
    assert host_calls == ["h0", "h0", "h1"]


def test_yuhun_last_wait_hit_returns_success(monkeypatch):
    cancel_checks = 0

    def find_match(hwnd, path, *args, **kwargs):
        nonlocal cancel_checks
        if path.endswith("取消图标.png"):
            cancel_checks += 1
            if cancel_checks == 122:
                return ([0, 0, 1, 1], 0.99)
            return (None, 0.1)
        return ([0, 0, 1, 1], 0.99)

    _patch_yuhun(monkeypatch, find_match)

    with Log_Lib.log_context(task="寮三十"):
        result = Task_Thirty.Yuhun("h0", "h1", ["主号", "副号"], "魂虚", 1)

    assert result == 1
    assert cancel_checks == 122


def test_jiejieka_entry_wait_exhausted_returns_failed(monkeypatch):
    attempts = 0
    running_checks = 0

    def find_click(hwnd, path, *args, **kwargs):
        nonlocal attempts
        if path.endswith("/结界卡.png"):
            attempts += 1
            return False
        return True

    def find_match(hwnd, path, *args, **kwargs):
        nonlocal running_checks
        if path.endswith("/结界卡运行中.png"):
            running_checks += 1
            return (None, 0.1)
        raise AssertionError("入口等待耗尽后不应继续后面的放置流程")

    def unexpected(*args, **kwargs):
        raise AssertionError("进入结界卡界面超时后不应继续后面的放置流程")

    monkeypatch.setattr(Task_Jiejieyangcheng, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_and_click_window", find_click)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "press_esc", unexpected)

    result = Task_Jiejieyangcheng.Jiejieka("hwnd", ("太鼓",))

    assert result.outcome is Outcome.FAILED
    assert attempts == 10
    assert running_checks == 1


def test_jiejieka_entry_last_attempt_hit_continues_success(monkeypatch):
    attempts = 0

    def find_click(hwnd, path, *args, **kwargs):
        nonlocal attempts
        if path.endswith("/结界卡.png"):
            attempts += 1
            return attempts == 10
        return True

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith(("结界卡槽.png", "邀请.png")):
            return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    monkeypatch.setattr(Task_Jiejieyangcheng, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_and_click_window", find_click)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "press_esc", lambda *args: None)

    result = Task_Jiejieyangcheng.Jiejieka("hwnd", ("太鼓",))

    assert result.outcome is Outcome.DONE
    assert attempts == 10


def test_jiejieka_running_at_entry_returns_skip_without_entering(monkeypatch):
    waits = []

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("/结界卡运行中.png"):
            return ([0, 0, 1, 1], 0.99)
        raise AssertionError(path)

    monkeypatch.setattr(
        Task_Jiejieyangcheng, "wait_and_dismiss", lambda seconds: waits.append(seconds)
    )
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_match_in_window", find_match)
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "find_and_click_window",
        lambda *args, **kwargs: pytest.fail("运行中不应点击进入结界卡界面"),
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "press_esc",
        lambda *args, **kwargs: pytest.fail("运行中不应退出界面"),
    )

    result = Task_Jiejieyangcheng.Jiejieka("hwnd", ("太鼓",))

    assert result.outcome is Outcome.SKIP
    assert waits == [1]


def test_jiejieka_slot_not_empty_returns_skip(monkeypatch):
    def find_click(hwnd, path, *args, **kwargs):
        return path.endswith("/结界卡.png")

    monkeypatch.setattr(Task_Jiejieyangcheng, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_and_click_window", find_click)
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "find_match_in_window", lambda *args, **kwargs: (None, 0.1)
    )
    monkeypatch.setattr(Task_Jiejieyangcheng, "press_esc", lambda *args: None)

    result = Task_Jiejieyangcheng.Jiejieka("hwnd", ("太鼓",))

    assert result.outcome is Outcome.SKIP


@pytest.mark.parametrize(
    "mode, expected, expected_detail",
    [
        ("reward", Outcome.DONE, "结界卡奖励领取成功"),
        ("running", Outcome.DONE, "已点击结界卡运行中"),
        ("none", Outcome.SKIP, "未检测到结界卡奖励入口"),
    ],
)
def test_jiejiekajiangli_outcomes(monkeypatch, mode, expected, expected_detail):
    """两种可点状态点到哪个都算 DONE，不再用「获得奖励」做确认；都没看到才 SKIP。"""
    clicked = []
    matched = []

    def find_click(hwnd, path, *args, **kwargs):
        clicked.append(path)
        if path.endswith("/结界卡奖励.png"):
            return mode == "reward"
        if path.endswith("/结界卡运行中.png"):
            return mode == "running"
        return False

    def find_match(hwnd, path, *args, **kwargs):
        matched.append(path)
        return (None, 0.1)

    monkeypatch.setattr(Task_Jiejieyangcheng, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_and_click_window", find_click)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_match_in_window", find_match)

    result = Task_Jiejieyangcheng.Jiejiekajiangli("hwnd")

    assert result.outcome is expected
    assert result.detail == expected_detail
    assert matched == []  # 不再等「获得奖励」确认
    assert clicked[0].endswith("/结界卡奖励.png")
    if mode == "reward":
        assert len(clicked) == 1
    if mode in ("running", "none"):
        assert clicked[-1].endswith("/结界卡运行中.png")
    if mode == "none":
        assert len(clicked) == 2


def _patch_jiyangjiangli_scene(
    monkeypatch,
    *,
    clicked=True,
    rewarded=False,
    in_jiejie=False,
    jiejie_after_esc=False,
):
    """把 Jiyangjiangli 的底层原语换成可编排的假画面，返回 trace。"""
    state = {"in_jiejie": in_jiejie}
    trace = {"esc": 0, "logs": [], "match": []}

    def find_click(hwnd, path, *args, **kwargs):
        return clicked and path.endswith("寄养经验.png")

    def find_match(hwnd, path, *args, **kwargs):
        name = path.rsplit("/", 1)[-1]
        trace["match"].append(name)
        if name == "获得奖励.png":
            return ([0, 0, 1, 1], 0.01) if rewarded else (None, 0.3)
        if name == "式神育成.png":
            return ([0, 0, 1, 1], 0.01) if state["in_jiejie"] else (None, 0.3)
        return (None, 0.3)

    def press_esc(hwnd):
        trace["esc"] += 1
        state["in_jiejie"] = jiejie_after_esc

    monkeypatch.setattr(Task_Jiejieyangcheng, "find_and_click_window", find_click)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "press_esc", press_esc)
    monkeypatch.setattr(Task_Jiejieyangcheng, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "log_info",
        lambda message, **kwargs: trace["logs"].append(message),
    )
    return trace


def test_jiyangjiangli_entry_missing_returns_skip(monkeypatch):
    trace = _patch_jiyangjiangli_scene(monkeypatch, clicked=False)

    result = Task_Jiejieyangcheng.Jiyangjiangli("hwnd")

    assert result.outcome is Outcome.SKIP
    assert result.detail == "未检测到寄养奖励"
    assert trace["match"] == []
    assert trace["esc"] == 0


def test_jiyangjiangli_reward_seen_returns_done(monkeypatch):
    trace = _patch_jiyangjiangli_scene(monkeypatch, rewarded=True)

    result = Task_Jiejieyangcheng.Jiyangjiangli("hwnd")

    assert result.outcome is Outcome.DONE
    assert result.detail == "寄养奖励领取成功"
    assert trace["logs"] == ["寄养奖励领取成功"]
    assert trace["match"] == ["获得奖励.png"]
    assert trace["esc"] == 1


def test_jiyangjiangli_reward_missing_in_jiejie_fails_without_esc(monkeypatch):
    trace = _patch_jiyangjiangli_scene(monkeypatch, in_jiejie=True)

    result = Task_Jiejieyangcheng.Jiyangjiangli("hwnd")

    assert result.outcome is Outcome.FAILED
    assert result.detail == "寄养奖励领取失败"
    assert trace["logs"] == ["寄养奖励领取失败"]
    assert trace["match"] == ["获得奖励.png", "式神育成.png"]
    assert trace["esc"] == 0


def test_jiyangjiangli_reward_missing_recovers_by_esc(monkeypatch):
    trace = _patch_jiyangjiangli_scene(monkeypatch, jiejie_after_esc=True)

    result = Task_Jiejieyangcheng.Jiyangjiangli("hwnd")

    assert result.outcome is Outcome.FAILED
    assert result.detail == "寄养奖励领取失败"
    assert trace["match"] == ["获得奖励.png", "式神育成.png", "式神育成.png"]
    assert trace["esc"] == 1


def test_jiyangjiangli_reward_missing_recovery_failure_says_so(monkeypatch):
    trace = _patch_jiyangjiangli_scene(monkeypatch)

    result = Task_Jiejieyangcheng.Jiyangjiangli("hwnd")

    assert result.outcome is Outcome.FAILED
    assert "未能回到结界界面" in result.detail
    assert trace["match"] == ["获得奖励.png", "式神育成.png", "式神育成.png"]
    assert trace["esc"] == 1


@pytest.mark.parametrize(
    "mode, expected",
    [
        ("skip", Outcome.SKIP),
        ("done", Outcome.DONE),
        ("failed", Outcome.FAILED),
    ],
)
def test_tilishihe_outcomes(monkeypatch, mode, expected):
    def find_click(hwnd, path, *args, **kwargs):
        if path.endswith("体力食盒.png"):
            return mode != "skip"
        return path.endswith("取出.png")

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("获得奖励.png") and mode == "done":
            return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    monkeypatch.setattr(Task_Jiejieyangcheng, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_and_click_window", find_click)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "press_esc", lambda *args: None)

    result = Task_Jiejieyangcheng.Tilishihe("hwnd")

    assert result.outcome is expected


def _patch_tilishihe_scene(
    monkeypatch,
    *,
    box=True,
    take=True,
    reward=False,
    in_jiejie=False,
    jiejie_after_esc=False,
):
    """把 Tilishihe 的底层原语换成可编排的假画面，返回 trace。"""
    state = {"in_jiejie": in_jiejie}
    trace = {"esc": 0, "match": []}

    def find_click(hwnd, path, *args, **kwargs):
        if path.endswith("体力食盒.png"):
            return box
        if path.endswith("取出.png"):
            return take
        return False

    def find_match(hwnd, path, *args, **kwargs):
        name = path.rsplit("/", 1)[-1]
        trace["match"].append(name)
        if name == "获得奖励.png":
            return ([0, 0, 1, 1], 0.01) if reward else (None, 0.3)
        if name == "式神育成.png":
            return ([0, 0, 1, 1], 0.01) if state["in_jiejie"] else (None, 0.3)
        return (None, 0.3)

    def press_esc(hwnd):
        trace["esc"] += 1
        state["in_jiejie"] = jiejie_after_esc

    monkeypatch.setattr(Task_Jiejieyangcheng, "find_and_click_window", find_click)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "press_esc", press_esc)
    monkeypatch.setattr(Task_Jiejieyangcheng, "wait_and_dismiss", lambda *args: None)
    return trace


def test_tilishihe_take_click_missing_returns_failed(monkeypatch):
    trace = _patch_tilishihe_scene(monkeypatch, take=False, in_jiejie=True)

    result = Task_Jiejieyangcheng.Tilishihe("hwnd")

    assert result.outcome is Outcome.FAILED
    assert result.detail == "取出体力食盒异常"
    assert trace["match"] == ["式神育成.png"]
    assert trace["esc"] == 0


def test_tilishihe_take_click_missing_recovers_by_esc(monkeypatch):
    trace = _patch_tilishihe_scene(monkeypatch, take=False, jiejie_after_esc=True)

    result = Task_Jiejieyangcheng.Tilishihe("hwnd")

    assert result.outcome is Outcome.FAILED
    assert result.detail == "取出体力食盒异常"
    assert trace["match"] == ["式神育成.png", "式神育成.png"]
    assert trace["esc"] == 1


def test_tilishihe_take_click_missing_recovery_failure_says_so(monkeypatch):
    trace = _patch_tilishihe_scene(monkeypatch, take=False)

    result = Task_Jiejieyangcheng.Tilishihe("hwnd")

    assert result.outcome is Outcome.FAILED
    assert "未能回到结界界面" in result.detail
    assert trace["esc"] == 1


def test_tilishihe_reward_missing_recovers_by_esc(monkeypatch):
    trace = _patch_tilishihe_scene(monkeypatch, jiejie_after_esc=True)

    result = Task_Jiejieyangcheng.Tilishihe("hwnd")

    assert result.outcome is Outcome.FAILED
    assert result.detail == "体力食盒领取失败"
    assert trace["match"] == ["获得奖励.png", "式神育成.png", "式神育成.png"]
    assert trace["esc"] == 1


def test_tilishihe_reward_missing_recovery_failure_says_so(monkeypatch):
    trace = _patch_tilishihe_scene(monkeypatch)

    result = Task_Jiejieyangcheng.Tilishihe("hwnd")

    assert result.outcome is Outcome.FAILED
    assert "未能回到结界界面" in result.detail
    assert trace["match"] == ["获得奖励.png", "式神育成.png", "式神育成.png"]
    assert trace["esc"] == 1


@pytest.mark.parametrize(
    "mode, expected, expected_detail",
    [
        ("cap", Outcome.SKIP, "经验酒壶提取上限"),
        ("done", Outcome.DONE, "经验酒壶提取流程完成"),
        ("no_jug", Outcome.SKIP, "未检测到经验酒壶"),
        ("no_extract", Outcome.FAILED, "未检测到提取按钮"),
    ],
)
def test_jinyanjiuhu_outcomes(monkeypatch, mode, expected, expected_detail):
    extract_matches = {"count": 0}
    esc_calls = []

    def find_click(hwnd, path, *args, **kwargs):
        if path.endswith("经验酒壶满.png"):
            return mode == "cap"
        if path.endswith("经验酒壶.png"):
            return mode in ("done", "no_extract")
        return path.endswith(("提取.png", "确定.png"))

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("提取.png"):
            extract_matches["count"] += 1
            if mode == "cap":
                return ([0, 0, 1, 1], 0.99)
            if mode == "done" and extract_matches["count"] == 1:
                return ([0, 0, 1, 1], 0.99)
            return (None, 0.1)
        return (None, 0.1)

    monkeypatch.setattr(Task_Jiejieyangcheng, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_and_click_window", find_click)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_match_in_window", find_match)
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "press_esc", lambda *args: esc_calls.append("esc")
    )

    result = Task_Jiejieyangcheng.Jinyanjiuhu("hwnd")

    assert result.outcome is expected
    assert result.detail == expected_detail
    # 上限和「没看到提取按钮」都要按 Esc 离开酒壶页；其余分支不需要
    assert len(esc_calls) == (1 if mode in ("cap", "no_extract") else 0)


def _patch_worksalary_scene(
    monkeypatch,
    *,
    gold_entry=True,
    claim_button=True,
    gold_reward=False,
    stamina_entry=False,
    stamina_reward=False,
    in_guild=False,
    guild_after_esc=False,
    itface_guild_ok=False,
):
    """把 Work_Salary 的底层原语换成可编排的假画面，返回 trace。"""
    state = {"in_guild": in_guild}
    trace = {"clicked": [], "esc": 0, "itface_guild": 0, "logs": []}

    def find_click(hwnd, path, *args, **kwargs):
        name = path.rsplit("/", 1)[-1]
        trace["clicked"].append(name)
        if name == "金币工资.png":
            return gold_entry
        if name == "领取.png":
            return claim_button
        if name == "体力工资.png":
            return stamina_entry
        return False

    def find_match(hwnd, path, *args, **kwargs):
        name = path.rsplit("/", 1)[-1]
        if name == "结界.png":
            return ([0, 0, 1, 1], 0.01) if state["in_guild"] else (None, 0.3)
        if name == "获得奖励.png":
            if trace["clicked"][-1] == "领取.png":
                return ([0, 0, 1, 1], 0.01) if gold_reward else (None, 0.3)
            if trace["clicked"][-1] == "体力工资.png":
                return ([0, 0, 1, 1], 0.01) if stamina_reward else (None, 0.3)
        return (None, 0.3)

    def press_esc(hwnd):
        trace["esc"] += 1
        state["in_guild"] = guild_after_esc

    def itface_guild(hwnd):
        trace["itface_guild"] += 1
        state["in_guild"] = bool(itface_guild_ok)
        return 1 if itface_guild_ok else 0

    monkeypatch.setattr(Task_Jiejieyangcheng, "find_and_click_window", find_click)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "press_esc", press_esc)
    monkeypatch.setattr(Task_Jiejieyangcheng, "itface_guild", itface_guild)
    monkeypatch.setattr(Task_Jiejieyangcheng, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "log_info",
        lambda message, **kwargs: trace["logs"].append(message),
    )
    return trace


def test_work_salary_both_skip_returns_skip(monkeypatch):
    trace = _patch_worksalary_scene(monkeypatch, gold_entry=False, stamina_entry=False)

    result = Task_Jiejieyangcheng.Work_Salary("hwnd")

    assert result.outcome is Outcome.SKIP
    assert trace["clicked"] == ["金币工资.png", "体力工资.png"]
    assert trace["esc"] == 0
    assert trace["itface_guild"] == 0


def test_work_salary_both_done_logs_gold_success(monkeypatch):
    trace = _patch_worksalary_scene(
        monkeypatch,
        gold_reward=True,
        stamina_entry=True,
        stamina_reward=True,
    )

    result = Task_Jiejieyangcheng.Work_Salary("hwnd")

    assert result.outcome is Outcome.DONE
    assert trace["logs"] == ["领取金币工资成功", "领取体力工资成功"]
    assert trace["esc"] == 2
    assert trace["itface_guild"] == 0


def test_work_salary_gold_done_stamina_skip_returns_done(monkeypatch):
    trace = _patch_worksalary_scene(monkeypatch, gold_reward=True)

    result = Task_Jiejieyangcheng.Work_Salary("hwnd")

    assert result.outcome is Outcome.DONE
    assert trace["logs"] == ["领取金币工资成功"]


def test_work_salary_gold_claim_missing_fails_from_guild(monkeypatch):
    trace = _patch_worksalary_scene(monkeypatch, claim_button=False, in_guild=True)

    result = Task_Jiejieyangcheng.Work_Salary("hwnd")

    assert result.outcome is Outcome.FAILED
    assert trace["clicked"] == ["金币工资.png", "领取.png", "体力工资.png"]
    assert trace["esc"] == 0
    assert trace["itface_guild"] == 0


def test_work_salary_gold_reward_missing_keeps_claiming_stamina(monkeypatch):
    trace = _patch_worksalary_scene(
        monkeypatch,
        gold_reward=False,
        stamina_entry=True,
        stamina_reward=True,
        in_guild=True,
    )

    result = Task_Jiejieyangcheng.Work_Salary("hwnd")

    assert result.outcome is Outcome.FAILED
    assert trace["logs"] == ["领取体力工资成功"]
    assert trace["esc"] == 1
    assert trace["itface_guild"] == 0


def test_work_salary_recover_by_esc_then_continue(monkeypatch):
    trace = _patch_worksalary_scene(monkeypatch, gold_reward=False, guild_after_esc=True)

    result = Task_Jiejieyangcheng.Work_Salary("hwnd")

    assert result.outcome is Outcome.FAILED
    assert trace["clicked"] == ["金币工资.png", "领取.png", "体力工资.png"]
    assert trace["esc"] == 1
    assert trace["itface_guild"] == 0


def test_work_salary_recover_by_itface_guild_then_continue(monkeypatch):
    trace = _patch_worksalary_scene(
        monkeypatch,
        gold_reward=False,
        stamina_entry=True,
        stamina_reward=True,
        itface_guild_ok=True,
    )

    result = Task_Jiejieyangcheng.Work_Salary("hwnd")

    assert result.outcome is Outcome.FAILED
    assert trace["logs"] == ["领取体力工资成功"]
    assert trace["esc"] == 2
    assert trace["itface_guild"] == 1


def test_work_salary_recovery_failure_stops_before_stamina(monkeypatch):
    trace = _patch_worksalary_scene(
        monkeypatch, gold_reward=False, stamina_entry=True, stamina_reward=True
    )

    result = Task_Jiejieyangcheng.Work_Salary("hwnd")

    assert result.outcome is Outcome.FAILED
    assert "未能回到寮界面" in result.detail
    assert trace["clicked"] == ["金币工资.png", "领取.png"]
    assert trace["esc"] == 1
    assert trace["itface_guild"] == 1


def test_work_salary_stamina_reward_missing_fails(monkeypatch):
    trace = _patch_worksalary_scene(
        monkeypatch,
        gold_reward=True,
        stamina_entry=True,
        stamina_reward=False,
        guild_after_esc=True,
    )

    result = Task_Jiejieyangcheng.Work_Salary("hwnd")

    assert result.outcome is Outcome.FAILED
    assert trace["esc"] == 1
    assert trace["itface_guild"] == 0


def test_yucheng_last_fuwei_hit_continues_without_else(monkeypatch):
    fuwei_checks = 0
    hit = False

    def find_click(hwnd, path, *args, **kwargs):
        if path.endswith("满级达摩.png"):
            return False
        if path.endswith("寄养入口.png"):
            return False
        return True

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("放入式神.png") and hit:
            return (None, 0.1)
        return ([0, 0, 1, 1], 0.99)

    def pick(hwnd):
        nonlocal fuwei_checks, hit
        fuwei_checks += 1
        if fuwei_checks == 10:
            hit = True
            return ([[0, 0], [1, 1]], {"stars": 2})
        return (None, None)

    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_damo_candidate", pick)

    result = Task_Jiejieyangcheng.Yucheng("育成界面", "hwnd", ())

    assert result.outcome is Outcome.DONE
    assert fuwei_checks == 10


def test_yucheng_entry_timeout_returns_failed(monkeypatch):
    checks = 0

    def find_match(hwnd, path, *args, **kwargs):
        nonlocal checks
        if path.endswith("式神育成.png"):
            checks += 1
        return (None, 0.1)

    monkeypatch.setattr(Task_Jiejieyangcheng, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_and_click_window", lambda *args: False)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_match_in_window", find_match)

    result = Task_Jiejieyangcheng.Yucheng("结界界面", "hwnd", ())

    assert result.outcome is Outcome.FAILED
    assert checks == 10


def test_yucheng_entry_confirmed_by_all_button(monkeypatch):
    """点了式神育成后认到「全部」按钮，才算确认进入了育成界面。"""
    seen = []

    def find_match(hwnd, path, *args, **kwargs):
        seen.append(path)
        if path.endswith(("式神育成.png", "全部.png")):
            return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    monkeypatch.setattr(Task_Jiejieyangcheng, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_and_click_window", lambda *args: False)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "move_to_range", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "click", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "press_esc", lambda *args: None)

    result = Task_Jiejieyangcheng.Yucheng("结界界面", "hwnd", ())

    assert result.outcome is Outcome.DONE
    assert any(path.endswith("全部.png") for path in seen)


def test_yucheng_entry_click_not_confirmed_returns_failed(monkeypatch):
    """点了式神育成但认不到「全部」按钮，不算进入育成界面，等满 10 次后 FAILED。"""
    checks = 0
    all_checks = 0

    def find_match(hwnd, path, *args, **kwargs):
        nonlocal checks, all_checks
        if path.endswith("式神育成.png"):
            checks += 1
            return ([0, 0, 1, 1], 0.99)
        if path.endswith("全部.png"):
            all_checks += 1
        return (None, 0.1)

    monkeypatch.setattr(Task_Jiejieyangcheng, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_and_click_window", lambda *args: False)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "move_to_range", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "click", lambda *args: None)

    result = Task_Jiejieyangcheng.Yucheng("结界界面", "hwnd", ())

    assert result.outcome is Outcome.FAILED
    assert result.detail == "进入育成界面超时"
    assert checks == 10
    assert all_checks == 10


def test_jiyang_last_fuwei_hit_continues_same_loop(monkeypatch):
    fuwei_checks = 0

    def find_click(hwnd, path, *args, **kwargs):
        return not path.endswith("寄养入口.png")

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith(("翻页锚点.png", "有寄养位.png")):
            return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    def pick(hwnd):
        nonlocal fuwei_checks
        fuwei_checks += 1
        if fuwei_checks == 10:
            return ([[0, 0], [1, 1]], {"stars": 2})
        return (None, None)

    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_damo_candidate", pick)
    real_jiyang = Task_Jiejieyangcheng.Jiyang
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Jiyang", lambda *args: pytest.fail("不应递归调用 Jiyang")
    )

    result = real_jiyang("寄养结界", "hwnd", ())
    assert result.outcome is Outcome.DONE
    assert result.detail == "寄养任务完成"
    assert fuwei_checks == 10


def _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match):
    """只保留主流程的结果分支和异常退出清理，其余界面操作桩掉并记录调用。"""
    host_calls = []
    calls = []

    def record(name, result):
        def stub(*args, **kwargs):
            calls.append(name)
            return result

        return stub

    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "load_jiejie_settings",
        lambda account: {"warnings": [], "card": "太鼓", "priority": None},
    )
    monkeypatch.setattr(Task_Jiejieyangcheng, "jiejie_card_order", lambda card: ("太鼓",))
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "Jiyangjiangli",
        record("Jiyangjiangli", Result(Outcome.SKIP)),
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "Jiejiekajiangli",
        record("Jiejiekajiangli", Result(Outcome.DONE)),
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Tilishihe", record("Tilishihe", Result(Outcome.SKIP))
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Jinyanjiuhu", record("Jinyanjiuhu", Result(Outcome.SKIP))
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Jiejieka", record("Jiejieka", Result(Outcome.DONE))
    )
    monkeypatch.setattr(Task_Jiejieyangcheng, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "press_esc", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "move_to_range", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "scroll_wheel", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "click", lambda *args: None)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_and_click_window", find_click)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_match_in_window", find_match)
    # 奉为达摩 10 轮没找到会走 N 卡兜底；这里默认兜底也找不到，个别用例自己再覆盖
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_ncard_fallback", lambda hwnd: (None, None))
    def fake_host(hwnd):
        host_calls.append(hwnd)
        return 1

    monkeypatch.setattr(Task_Jiejieyangcheng, "itface_host", fake_host)
    return {"host_calls": host_calls, "calls": calls}


def test_yucheng_fuwei_wait_exhausted_goes_through_main_cleanup(monkeypatch):
    fuwei_checks = 0

    def find_match(hwnd, path, *args, **kwargs):
        return ([0, 0, 1, 1], 0.99)

    def pick(hwnd):
        nonlocal fuwei_checks
        fuwei_checks += 1
        return (None, None)

    trace = _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: True, find_match
    )
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_damo_candidate", pick)

    result = Task_Jiejieyangcheng.Jiejieyangcheng("结界界面", "hwnd", None)

    assert result == 0
    assert fuwei_checks == 10
    assert trace["host_calls"] == ["hwnd"]
    assert not ({"Tilishihe", "Jinyanjiuhu", "Jiejieka"} & set(trace["calls"]))


def test_jiyang_fuwei_wait_exhausted_goes_through_main_cleanup(monkeypatch):
    fuwei_checks = 0

    def find_click(hwnd, path, *args, **kwargs):
        if path.endswith(("满级达摩.png", "放入式神.png")):
            return False
        return True

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith(("式神育成.png", "全部.png", "翻页锚点.png", "有寄养位.png")):
            return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    def pick(hwnd):
        nonlocal fuwei_checks
        fuwei_checks += 1
        return (None, None)

    trace = _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_damo_candidate", pick)
    real_jiyang = Task_Jiejieyangcheng.Jiyang
    jiyang_states = []

    def jiyang_from_shelter(state, hwnd, priority_items, Ncard_Mode=False):
        jiyang_states.append(state)
        return real_jiyang("寄养结界", hwnd, priority_items, Ncard_Mode)

    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang", jiyang_from_shelter)

    result = Task_Jiejieyangcheng.Jiejieyangcheng("结界界面", "hwnd", None)

    assert result == 0
    assert fuwei_checks == 10
    assert jiyang_states == ["寄养列表"]
    assert trace["host_calls"] == ["hwnd"]
    assert not ({"Tilishihe", "Jinyanjiuhu", "Jiejieka"} & set(trace["calls"]))


def test_yucheng_clicks_picked_damo_box(monkeypatch):
    """育成选素材：pick_damo_candidate 返回哪张卡，就点那张卡的框。"""
    picked_box = [[10, 20], [170, 165]]
    clicks = []
    state = {"placed": False}

    def find_click(hwnd, path, *args, **kwargs):
        if path.endswith("满级达摩.png"):
            return False
        if path.endswith("寄养入口.png"):
            return False
        return True

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("放入式神.png") and state["placed"]:
            return (None, 0.1)
        return ([0, 0, 1, 1], 0.99)

    def pick(hwnd):
        state["placed"] = True
        return (picked_box, {"stars": 3})

    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_damo_candidate", pick)
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "click", lambda hwnd, loc, wait: clicks.append(loc) or 1
    )

    result = Task_Jiejieyangcheng.Yucheng("育成界面", "hwnd", ())

    assert result.outcome is Outcome.DONE
    assert clicks == [picked_box]


def test_yucheng_empty_slot_icon_checked_without_click(monkeypatch):
    """放入式神.png 只检测不点击：命中后不经过 find_and_click_window，没素材才失败。"""
    find_click_paths = []
    clicks = []

    def find_click(hwnd, path, *args, **kwargs):
        find_click_paths.append(path)
        return False

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("放入式神.png"):
            return ([100, 100, 140, 140], 0.01)
        return (None, 0.1)

    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_damo_candidate", lambda hwnd: (None, None))
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "click", lambda hwnd, loc, wait: clicks.append(loc) or 1
    )

    result = Task_Jiejieyangcheng.Yucheng("育成界面", "hwnd", ())

    assert result.outcome is Outcome.FAILED
    assert "./pic/guild/放入式神.png" not in find_click_paths
    assert clicks == []


def test_yucheng_ncard_fallback_clicks_ncard_box_after_ten_damo_misses(monkeypatch):
    """育成：奉为达摩 10 轮没合格 → 走 N 卡兜底，点的是 N 卡锚点框。"""
    ncard_box = [[30, 700], [92, 738]]
    clicks = []
    state = {"placed": False}
    damo_calls = 0
    fallback_calls = 0

    def find_click(hwnd, path, *args, **kwargs):
        if path.endswith("满级达摩.png"):
            return False
        if path.endswith("寄养入口.png"):
            return False
        return True

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("放入式神.png") and state["placed"]:
            return (None, 0.1)
        return ([0, 0, 1, 1], 0.99)

    def pick_damo(hwnd):
        nonlocal damo_calls
        damo_calls += 1
        return (None, None)

    def pick_ncard(hwnd):
        nonlocal fallback_calls
        fallback_calls += 1
        state["placed"] = True
        return (ncard_box, {"stars": 2})

    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_damo_candidate", pick_damo)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_ncard_fallback", pick_ncard)
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "click", lambda hwnd, loc, wait: clicks.append(loc) or 1
    )

    result = Task_Jiejieyangcheng.Yucheng("育成界面", "hwnd", ())

    assert result.outcome is Outcome.DONE
    assert damo_calls == 10
    assert fallback_calls == 1
    assert clicks == [ncard_box]


def test_yucheng_ncard_protection_skips_damo_and_rescans_ncard_list(monkeypatch):
    """育成：进了 N 卡保护后又有空位 → 不再找奉为达摩，直接扫当前 N 卡列表。"""
    ncard_box = [[30, 700], [92, 738]]
    clicks = []
    state = {"placed": 0}
    damo_calls = 0
    fallback_calls = 0
    scan_calls = 0

    def find_click(hwnd, path, *args, **kwargs):
        if path.endswith("满级达摩.png"):
            return False
        if path.endswith("寄养入口.png"):
            return False
        return True

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("放入式神.png") and state["placed"] >= 2:
            return (None, 0.1)
        return ([0, 0, 1, 1], 0.99)

    def pick_damo(hwnd):
        nonlocal damo_calls
        damo_calls += 1
        return (None, None)

    def pick_ncard(hwnd):
        nonlocal fallback_calls
        fallback_calls += 1
        state["placed"] += 1
        return (ncard_box, {"stars": 2})

    def scan_ncard(hwnd):
        nonlocal scan_calls
        scan_calls += 1
        state["placed"] += 1
        return (ncard_box, {"stars": 2})

    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_damo_candidate", pick_damo)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_ncard_fallback", pick_ncard)
    monkeypatch.setattr(Task_Jiejieyangcheng, "scan_ncard_list", scan_ncard)
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "click", lambda hwnd, loc, wait: clicks.append(loc) or 1
    )
    ncard_state = Task_Jiejieyangcheng.NcardState()

    result = Task_Jiejieyangcheng.Yucheng("育成界面", "hwnd", (), ncard_state)

    assert result.outcome is Outcome.DONE
    assert damo_calls == 10  # 只在第一次空位找过达摩
    assert fallback_calls == 1  # 只在第一次从素材切到 N 卡
    assert scan_calls == 1  # 第二个空位直接扫 N 卡列表
    assert clicks == [ncard_box, ncard_box]
    assert ncard_state.enabled is True


def test_yucheng_accepts_shared_ncard_state_already_enabled(monkeypatch):
    """已开启共享 N 卡状态时从「全部」筛选切到 N 卡；同轮第二个空位直接扫当前列表。"""
    ncard_box = [[30, 700], [92, 738]]
    clicks = []
    clicked_paths = []
    state = {"placed": 0}
    damo_calls = 0
    scan_calls = 0

    def find_click(hwnd, path, *args, **kwargs):
        if path.endswith(("满级达摩.png", "寄养入口.png")):
            return False
        clicked_paths.append(path)
        return True

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("放入式神.png") and state["placed"] >= 2:
            return (None, 0.1)
        if path.endswith("素材按钮.png"):
            return (None, 0.343)
        return ([0, 0, 1, 1], 0.99)

    def pick_damo(hwnd):
        nonlocal damo_calls
        damo_calls += 1
        return (None, None)

    def pick_ncard(hwnd):
        nonlocal scan_calls
        scan_calls += 1
        state["placed"] += 1
        return (ncard_box, {"stars": 2})

    real_fallback = Task_Jiejieyangcheng.pick_ncard_fallback
    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_damo_candidate", pick_damo)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_ncard_fallback", real_fallback)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_ncard_candidate", pick_ncard)
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "click", lambda hwnd, loc, wait: clicks.append(loc) or 1
    )
    ncard_state = Task_Jiejieyangcheng.NcardState(enabled=True)

    result = Task_Jiejieyangcheng.Yucheng("育成界面", "hwnd", (), ncard_state)

    assert result.outcome is Outcome.DONE
    assert damo_calls == 0
    assert scan_calls == 2
    assert clicks == [ncard_box, ncard_box]
    assert clicked_paths == ["./pic/guild/全部.png", Task_Jiejieyangcheng.NCARD_ICON_PIC]
    assert ncard_state.enabled is True


def test_yucheng_ncard_fallback_failure_returns_timeout(monkeypatch):
    """育成：奉为达摩没有，N 卡兜底也没有 → FAILED「奉为达摩和N卡都找不到」。"""
    clicks = []

    def find_click(hwnd, path, *args, **kwargs):
        return not path.endswith("满级达摩.png")

    _patch_jiejieyangcheng_main(
        monkeypatch, find_click, lambda *args, **kwargs: ([0, 0, 1, 1], 0.99)
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "pick_damo_candidate", lambda hwnd: (None, None)
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "click", lambda hwnd, loc, wait: clicks.append(loc) or 1
    )

    result = Task_Jiejieyangcheng.Yucheng("育成界面", "hwnd", ())

    assert result.outcome is Outcome.FAILED
    assert result.detail == "奉为达摩和N卡都找不到"
    assert clicks == []


def test_yucheng_ncard_mode_fallback_failure_reports_ncard_timeout(monkeypatch):
    """育成：共享状态已开启 N 卡模式时不再找奉为达摩，N 卡找不到只报「N卡列表查找超时」。"""
    damo_calls = 0

    def find_click(hwnd, path, *args, **kwargs):
        return not path.endswith("满级达摩.png")

    _patch_jiejieyangcheng_main(
        monkeypatch, find_click, lambda *args, **kwargs: ([0, 0, 1, 1], 0.99)
    )

    def pick_damo(hwnd):
        nonlocal damo_calls
        damo_calls += 1
        return (None, None)

    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_damo_candidate", pick_damo)
    ncard_state = Task_Jiejieyangcheng.NcardState(enabled=True)

    result = Task_Jiejieyangcheng.Yucheng("育成界面", "hwnd", (), ncard_state)

    assert result.outcome is Outcome.FAILED
    assert result.detail == "N卡列表查找超时"
    assert damo_calls == 0


def test_yucheng_ncard_list_rescan_failure_reports_ncard_timeout(monkeypatch):
    """育成：已切到 N 卡列表后，后续空位直扫 scan_ncard_list 失败报「N卡列表查找超时」。"""
    ncard_box = [[30, 700], [92, 738]]
    state = {"placed": 0}
    scan_calls = 0

    def find_click(hwnd, path, *args, **kwargs):
        return not path.endswith("满级达摩.png")

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("放入式神.png") and state["placed"] >= 2:
            return (None, 0.1)
        return ([0, 0, 1, 1], 0.99)

    def pick_ncard(hwnd):
        state["placed"] += 1
        return (ncard_box, {"stars": 2})

    def scan_ncard(hwnd):
        nonlocal scan_calls
        scan_calls += 1
        return (None, None)

    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "pick_damo_candidate", lambda hwnd: (None, None)
    )
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_ncard_fallback", pick_ncard)
    monkeypatch.setattr(Task_Jiejieyangcheng, "scan_ncard_list", scan_ncard)
    monkeypatch.setattr(Task_Jiejieyangcheng, "click", lambda hwnd, loc, wait: 1)

    result = Task_Jiejieyangcheng.Yucheng("育成界面", "hwnd", ())

    assert result.outcome is Outcome.FAILED
    assert result.detail == "N卡列表查找超时"
    assert scan_calls == 1


def test_jiyang_ncard_fallback_clicks_ncard_box_after_ten_damo_misses(monkeypatch):
    """寄养结界：奉为达摩 10 轮没合格 → 走 N 卡兜底，点的是 N 卡锚点框。"""
    ncard_box = [[30, 700], [92, 738]]
    clicks = []
    damo_calls = 0
    fallback_calls = 0

    def find_click(hwnd, path, *args, **kwargs):
        return not path.endswith("寄养入口.png")

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith(("翻页锚点.png", "有寄养位.png")):
            return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    def pick_damo(hwnd):
        nonlocal damo_calls
        damo_calls += 1
        return (None, None)

    def pick_ncard(hwnd):
        nonlocal fallback_calls
        fallback_calls += 1
        return (ncard_box, {"stars": 2})

    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_damo_candidate", pick_damo)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_ncard_fallback", pick_ncard)
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "click", lambda hwnd, loc, wait: clicks.append(loc) or 1
    )
    real_jiyang = Task_Jiejieyangcheng.Jiyang
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Jiyang", lambda *args: pytest.fail("不应递归调用 Jiyang")
    )
    ncard_state = Task_Jiejieyangcheng.NcardState()

    result = real_jiyang("寄养结界", "hwnd", (), ncard_state)
    assert result.outcome is Outcome.DONE
    assert result.detail == "寄养任务完成"
    assert damo_calls == 10
    assert fallback_calls == 1
    assert clicks == [ncard_box]
    assert ncard_state.enabled is True


def test_jiyang_ncard_fallback_failure_returns_failed_result(monkeypatch):
    """寄养结界：奉为达摩没有，N 卡兜底也没有 → 返回失败结果。"""
    clicks = []

    _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: True, lambda *args, **kwargs: ([0, 0, 1, 1], 0.99)
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "pick_damo_candidate", lambda hwnd: (None, None)
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "click", lambda hwnd, loc, wait: clicks.append(loc) or 1
    )
    real_jiyang = Task_Jiejieyangcheng.Jiyang
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang", lambda *args: "不该走到这")

    result = real_jiyang("寄养结界", "hwnd", ())
    assert result.outcome is Outcome.FAILED
    assert result.detail == "奉为达摩和N卡都找不到"
    assert clicks == []


def test_jiyang_has_shelter_slot_icon_checked_without_click(monkeypatch):
    """有寄养位.png 只检测不点击：命中后不经过 find_and_click_window，直接进入素材列表。"""
    clicks = []
    find_click_paths = []

    def find_click(hwnd, path, *args, **kwargs):
        find_click_paths.append(path)
        return path.endswith("式神育成.png")

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("有寄养位.png"):
            return ([100, 100, 140, 140], 0.01)
        return (None, 0.1)

    def pick_damo(hwnd):
        return ([[0, 0], [1, 1]], {"stars": 3})

    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_damo_candidate", pick_damo)
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "click", lambda hwnd, loc, wait: clicks.append((loc, wait)) or 1
    )
    real_jiyang = Task_Jiejieyangcheng.Jiyang
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Jiyang", lambda *args: pytest.fail("不应递归调用 Jiyang")
    )

    result = real_jiyang("寄养结界", "hwnd", ())
    assert result.outcome is Outcome.DONE
    assert result.detail == "寄养任务完成"
    assert "./pic/guild/有寄养位.png" not in find_click_paths
    assert clicks == [([[0, 0], [1, 1]], 1)]


def test_jiyang_missing_shelter_slot_icon_continues_loop_with_ncard_flag(monkeypatch):
    """有寄养位没检测到 → 回结界界面继续同一循环，Ncard_Mode 不会丢。"""
    find_click_paths = []
    shelter_checks = 0
    scan_list_calls = 0
    scan_ncard_calls = 0
    damo_calls = 0

    def find_click(hwnd, path, *args, **kwargs):
        find_click_paths.append(path)
        return True

    def find_match(hwnd, path, *args, **kwargs):
        nonlocal shelter_checks
        if path.endswith("有寄养位.png"):
            shelter_checks += 1
            if shelter_checks == 1:
                return (None, 0.1)
            return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    def scan_list(hwnd, priority_items, retry_budget=None):
        nonlocal scan_list_calls
        scan_list_calls += 1
        return {"name": "六星太鼓", "value": "67"}

    def scan_ncard(hwnd):
        nonlocal scan_ncard_calls
        scan_ncard_calls += 1
        return (None, None)

    def pick_damo(hwnd):
        nonlocal damo_calls
        damo_calls += 1
        return (None, None)

    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang_scan_list", scan_list)
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang_goto", lambda *args: True)
    monkeypatch.setattr(Task_Jiejieyangcheng, "scan_ncard_list", scan_ncard)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_damo_candidate", pick_damo)
    real_jiyang = Task_Jiejieyangcheng.Jiyang
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Jiyang", lambda *args: pytest.fail("不应递归调用 Jiyang")
    )

    result = real_jiyang("寄养结界", "hwnd", (), True)
    assert result.outcome is Outcome.FAILED
    assert result.detail == "N卡列表查找超时"
    assert find_click_paths == [
        "./pic/guild/式神育成.png",
        "./pic/guild/寄养入口.png",
        "./pic/guild/进入结界.png",
        "./pic/guild/全部.png",
        "./pic/guild/N卡.png",
    ]
    assert shelter_checks == 2
    assert scan_list_calls == 1
    assert scan_ncard_calls == 1
    assert damo_calls == 0


def test_jiyang_loop_uses_single_thirty_round_budget_across_state_transitions(monkeypatch):
    """寄养中途回结界界面不重开 30 轮：整趟共享同一个循环预算。"""
    waits = []
    shelter_checks = 0
    scan_list_calls = 0

    def find_click(hwnd, path, *args, **kwargs):
        return True

    def find_match(hwnd, path, *args, **kwargs):
        nonlocal shelter_checks
        shelter_checks += 1
        return (None, 0.1)

    def scan_list(hwnd, priority_items, retry_budget=None):
        nonlocal scan_list_calls
        scan_list_calls += 1
        return {"name": "六星太鼓", "value": "67"}

    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang_scan_list", scan_list)
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang_goto", lambda *args: True)
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "wait_and_dismiss", lambda seconds: waits.append(seconds)
    )
    real_jiyang = Task_Jiejieyangcheng.Jiyang
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Jiyang", lambda *args: pytest.fail("不应递归调用 Jiyang")
    )

    result = real_jiyang("寄养结界", "hwnd", ())
    assert result.outcome is Outcome.FAILED
    assert result.detail == "状态机轮次耗尽"
    assert waits.count(1) == 30
    assert shelter_checks == 8
    assert scan_list_calls == 7


def test_yucheng_passes_ncard_flag_to_jiyang_after_damo_search_failed(monkeypatch):
    """育成第一次空位 10 轮没找到奉为达摩 → 共享 NcardState 已开启并传给 Jiyang。"""
    ncard_box = [[30, 700], [92, 738]]
    clicks = []
    state = {"placed": 0}
    damo_calls = 0
    jiyang_calls = []

    def find_click(hwnd, path, *args, **kwargs):
        if path.endswith("满级达摩.png"):
            return False
        if path.endswith("寄养入口.png"):
            return True
        return True

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("放入式神.png") and state["placed"] >= 1:
            return (None, 0.1)
        return ([0, 0, 1, 1], 0.99)

    def pick_damo(hwnd):
        nonlocal damo_calls
        damo_calls += 1
        return (None, None)

    def pick_ncard(hwnd):
        state["placed"] += 1
        return (ncard_box, {"stars": 2})

    def fake_jiyang(*args):
        jiyang_calls.append(args)
        return Result(Outcome.DONE, "寄养任务完成")

    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_damo_candidate", pick_damo)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_ncard_fallback", pick_ncard)
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang", fake_jiyang)
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "click", lambda hwnd, loc, wait: clicks.append(loc) or 1
    )

    result = Task_Jiejieyangcheng.Yucheng("育成界面", "hwnd", ())

    assert result.outcome is Outcome.DONE
    assert damo_calls == 10
    assert clicks == [ncard_box]
    assert len(jiyang_calls) == 1
    assert jiyang_calls[0][0] == "寄养列表"
    assert isinstance(jiyang_calls[0][3], Task_Jiejieyangcheng.NcardState)
    assert jiyang_calls[0][3].enabled is True


def test_jiyang_ncard_flag_skips_damo_and_keeps_flag_in_loop(monkeypatch):
    """寄养结界带 Ncard_Mode=True：不找奉为达摩，直接 全部 → N卡 → 扫 N 卡列表；放好后继续同一循环。"""
    ncard_box = [[30, 700], [92, 738]]
    clicks = []
    click_paths = []
    damo_calls = 0
    fallback_calls = 0
    scan_calls = 0

    def find_click(hwnd, path, *args, **kwargs):
        click_paths.append(path)
        return not path.endswith("寄养入口.png")

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("有寄养位.png"):
            return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    def pick_damo(hwnd):
        nonlocal damo_calls
        damo_calls += 1
        return (ncard_box, {"stars": 2})

    def pick_ncard(hwnd):
        nonlocal fallback_calls
        fallback_calls += 1
        return (ncard_box, {"stars": 2})

    def scan_ncard(hwnd):
        nonlocal scan_calls
        scan_calls += 1
        return (ncard_box, {"stars": 2})

    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_damo_candidate", pick_damo)
    monkeypatch.setattr(Task_Jiejieyangcheng, "pick_ncard_fallback", pick_ncard)
    monkeypatch.setattr(Task_Jiejieyangcheng, "scan_ncard_list", scan_ncard)
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "click", lambda hwnd, loc, wait: clicks.append(loc) or 1
    )
    real_jiyang = Task_Jiejieyangcheng.Jiyang
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Jiyang", lambda *args: pytest.fail("不应递归调用 Jiyang")
    )

    result = real_jiyang("寄养结界", "hwnd", (), True)
    assert result.outcome is Outcome.DONE
    assert result.detail == "寄养任务完成"
    assert damo_calls == 0
    assert fallback_calls == 0
    assert scan_calls == 1
    assert clicks == [ncard_box]
    # 直接 全部 → N卡，不再经素材.png / 素材按钮.png；放好后正常点确定并回到结界界面
    assert click_paths == [
        "./pic/guild/全部.png",
        "./pic/guild/N卡.png",
        "./pic/guild/确定.png",
        "./pic/guild/式神育成.png",
        "./pic/guild/寄养入口.png",
    ]


def test_jiyang_ncard_flag_filter_button_missing_logs_real_reason(monkeypatch):
    """Ncard_Mode=True 寄养结界：看不到筛选按钮 → 报真实原因，不点 N 卡也不搜 N 卡列表。"""
    steps = []
    click_paths = []
    scan_calls = 0
    jiyang_calls = []

    def find_click(hwnd, path, *args, **kwargs):
        click_paths.append(path)
        return False

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("有寄养位.png"):
            return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    def scan_ncard(hwnd):
        nonlocal scan_calls
        scan_calls += 1
        return ([[0, 0], [1, 1]], {"stars": 2})

    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "scan_ncard_list", scan_ncard)
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "log_step",
        lambda message, *args, **kwargs: steps.append(message),
    )
    real_jiyang = Task_Jiejieyangcheng.Jiyang
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Jiyang", lambda *args: jiyang_calls.append(args) or "不该走到这"
    )

    result = real_jiyang("寄养结界", "hwnd", (), True)
    assert result.outcome is Outcome.FAILED
    assert result.detail == "未检测到筛选按钮"
    assert click_paths == ["./pic/guild/全部.png"]
    assert scan_calls == 0
    assert jiyang_calls == []
    assert steps == ["从寄养结界开始寄养任务", "未检测到筛选按钮 跳转异常退出界面"]


def test_jiyang_ncard_flag_n_icon_missing_logs_real_reason(monkeypatch):
    """Ncard_Mode=True 寄养结界：找不到 N 卡图标 → 报真实原因，不搜 N 卡列表。"""
    steps = []
    click_paths = []
    scan_calls = 0
    jiyang_calls = []

    def find_click(hwnd, path, *args, **kwargs):
        click_paths.append(path)
        return not path.endswith("N卡.png")

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("有寄养位.png"):
            return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    def scan_ncard(hwnd):
        nonlocal scan_calls
        scan_calls += 1
        return ([[0, 0], [1, 1]], {"stars": 2})

    _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)
    monkeypatch.setattr(Task_Jiejieyangcheng, "scan_ncard_list", scan_ncard)
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "log_step",
        lambda message, *args, **kwargs: steps.append(message),
    )
    real_jiyang = Task_Jiejieyangcheng.Jiyang
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Jiyang", lambda *args: jiyang_calls.append(args) or "不该走到这"
    )

    result = real_jiyang("寄养结界", "hwnd", (), True)
    assert result.outcome is Outcome.FAILED
    assert result.detail == "未检测到N卡图标"
    assert click_paths == ["./pic/guild/全部.png", "./pic/guild/N卡.png"]
    assert scan_calls == 0
    assert jiyang_calls == []
    assert steps == ["从寄养结界开始寄养任务", "未检测到N卡图标 跳转异常退出界面"]


def test_jiyang_logs_ncard_protection_only_when_flag_passed(monkeypatch):
    """Jiyang 带 Ncard_Mode=True 调用 → 入口打一条 N 卡保护日志；False 不打。"""
    logs = []
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "log_info",
        lambda message, *args, **kwargs: logs.append(message),
    )
    _patch_jiejieyangcheng_main(
        monkeypatch,
        lambda hwnd, path, *args, **kwargs: not path.endswith("寄养入口.png"),
        lambda *args: (None, 0.1),
    )
    real_jiyang = Task_Jiejieyangcheng.Jiyang
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Jiyang", lambda *args: pytest.fail("不应递归调用 Jiyang")
    )

    result = real_jiyang("寄养结界", "hwnd", (), True)
    assert result.outcome is Outcome.DONE
    assert result.detail == "寄养任务完成"
    assert logs.count("N卡保护已开启 跳过奉为达摩直接找N卡") == 1

    logs.clear()
    result = real_jiyang("寄养结界", "hwnd", ())
    assert result.outcome is Outcome.DONE
    assert result.detail == "寄养任务完成"
    assert not any("N卡保护" in message for message in logs)


def test_jiejieyangcheng_first_yucheng_timeout_does_not_call_followups(monkeypatch):
    trace = _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: True, lambda *args: (None, 0.1)
    )
    yucheng_calls = 0

    def fake_yucheng(*args, **kwargs):
        nonlocal yucheng_calls
        yucheng_calls += 1
        return Result(Outcome.FAILED if yucheng_calls == 1 else Outcome.DONE)

    def jinyanjiuhu(hwnd):
        trace["calls"].append("Jinyanjiuhu")
        return Result(Outcome.DONE)

    monkeypatch.setattr(Task_Jiejieyangcheng, "Yucheng", fake_yucheng)
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jinyanjiuhu", jinyanjiuhu)

    result = Task_Jiejieyangcheng.Jiejieyangcheng("结界界面", "hwnd", None)

    assert result == 0
    assert yucheng_calls == 1
    assert trace["host_calls"] == ["hwnd"]
    assert not ({"Tilishihe", "Jinyanjiuhu", "Jiejieka"} & set(trace["calls"]))


def test_jiejieyangcheng_second_yucheng_timeout_stops_immediately(monkeypatch):
    trace = _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: True, lambda *args: (None, 0.1)
    )
    yucheng_calls = 0

    def fake_yucheng(*args, **kwargs):
        nonlocal yucheng_calls
        yucheng_calls += 1
        return Result(Outcome.DONE if yucheng_calls == 1 else Outcome.FAILED)

    def jinyanjiuhu(hwnd):
        trace["calls"].append("Jinyanjiuhu")
        return Result(Outcome.DONE)

    monkeypatch.setattr(Task_Jiejieyangcheng, "Yucheng", fake_yucheng)
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jinyanjiuhu", jinyanjiuhu)

    result = Task_Jiejieyangcheng.Jiejieyangcheng("结界界面", "hwnd", None)

    assert result == 0
    assert yucheng_calls == 2
    assert trace["calls"].count("Tilishihe") == 1
    assert trace["calls"].count("Jinyanjiuhu") == 1
    assert "Jiejieka" not in trace["calls"]
    assert trace["host_calls"] == ["hwnd"]


def test_jiejieyangcheng_shares_ncard_state_between_two_yucheng_calls(monkeypatch):
    """同一次结界养成两次 Yucheng 共用 N 卡状态；再次运行重新从关闭开始。"""
    _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: True, lambda *args: (None, 0.1)
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Jinyanjiuhu", lambda hwnd: Result(Outcome.DONE)
    )
    states = []

    def fake_yucheng(*args):
        state = args[3]
        states.append(state)
        if len(states) == 1:
            assert state.enabled is False
            state.enabled = True
        else:
            assert state.enabled is True
        return Result(Outcome.DONE)

    monkeypatch.setattr(Task_Jiejieyangcheng, "Yucheng", fake_yucheng)

    result = Task_Jiejieyangcheng.Jiejieyangcheng("结界界面", "hwnd", None)

    assert result == 1
    assert len(states) == 2
    assert isinstance(states[0], Task_Jiejieyangcheng.NcardState)
    assert states[0] is states[1]
    assert states[0].enabled is True

    first_state = states[0]
    states.clear()
    result = Task_Jiejieyangcheng.Jiejieyangcheng("结界界面", "hwnd", None)

    assert result == 1
    assert len(states) == 2
    assert states[0] is states[1]
    assert states[0] is not first_state


@pytest.mark.parametrize(
    "jieka_outcome",
    [Outcome.DONE, Outcome.SKIP, Outcome.FAILED],
)
def test_jiejieyangcheng_calls_jiejieka_after_reward_and_finishes_normally(
    monkeypatch, jieka_outcome
):
    """第 1 步已领到奖励后第 7 步仍要放卡；放卡是最后一步，DONE/SKIP/FAILED 都走结束回庭院。"""
    trace = _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: True, lambda *args: (None, 0.1)
    )

    def record_done(name, outcome=Outcome.DONE):
        def stub(*args, **kwargs):
            trace["calls"].append(name)
            return Result(outcome)

        return stub

    monkeypatch.setattr(Task_Jiejieyangcheng, "Yucheng", record_done("Yucheng"))
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jinyanjiuhu", record_done("Jinyanjiuhu"))
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Jiejieka", record_done("Jiejieka", jieka_outcome)
    )

    result = Task_Jiejieyangcheng.Jiejieyangcheng("结界界面", "hwnd", None)

    assert result == 1
    assert trace["calls"] == [
        "Jiyangjiangli",
        "Jiejiekajiangli",
        "Yucheng",
        "Tilishihe",
        "Jinyanjiuhu",
        "Yucheng",
        "Tilishihe",
        "Jiejieka",
    ]
    assert trace["host_calls"] == ["hwnd"]


@pytest.mark.parametrize(
    "outcomes, expected_result, expected_runs",
    [([1], True, 1), ([0, 1], True, 2), ([0, 0], False, 2)],
)
def test_maintask_jiejieyangcheng_retries_once_on_failure(
    monkeypatch, outcomes, expected_result, expected_runs
):
    """整体失败一次就从庭院重新再跑一次；首次成功不重试，第二次仍失败才判失败。"""
    starts = []
    steps = []
    results = iter(outcomes)

    def fake_jiejie(current_state, hwnd, account):
        starts.append((current_state, hwnd, account))
        return next(results)

    work_results = []

    def fake_run_accounts_task(name, ready, work, window=None, write_back=True):
        assert name == "结界养成"
        work_results.append(work("master"))

    monkeypatch.setattr(
        Task_Jiejieyangcheng, "run_accounts_task", fake_run_accounts_task
    )
    monkeypatch.setattr(Task_Jiejieyangcheng, "ensure_window", lambda account: "hwnd")
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiejieyangcheng", fake_jiejie)
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "log_step", lambda text, *args, **kwargs: steps.append(text)
    )

    Task_Jiejieyangcheng.MainTask_Jiejieyangcheng()
    assert work_results == [expected_result]
    assert starts == [("庭院界面", "hwnd", "master")] * expected_runs
    retry_logs = [text for text in steps if "从庭院重新再跑一次" in text]
    assert len(retry_logs) == (1 if expected_runs == 2 else 0)


def test_jiejieyangcheng_courtyard_enters_guild_and_jiejie(monkeypatch):
    """庭院经 itface_guild 到寮界面，领工资后点结界并等待式神育成。"""
    click_paths = []

    def find_click(hwnd, path, *args, **kwargs):
        click_paths.append(path)
        return True

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("式神育成.png"):
            return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    trace = _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)

    def fake_guild(hwnd):
        trace["calls"].append("itface_guild")
        return 1

    def fake_salary(hwnd):
        trace["calls"].append("Work_Salary")

    def fake_yucheng(*args, **kwargs):
        trace["calls"].append("Yucheng")
        return Result(Outcome.DONE)

    monkeypatch.setattr(Task_Jiejieyangcheng, "itface_guild", fake_guild)
    monkeypatch.setattr(Task_Jiejieyangcheng, "Work_Salary", fake_salary)
    monkeypatch.setattr(Task_Jiejieyangcheng, "Yucheng", fake_yucheng)

    assert Task_Jiejieyangcheng.Jiejieyangcheng("庭院界面", "hwnd", None) == 1
    assert trace["calls"] == [
        "itface_guild",
        "Work_Salary",
        "Jiyangjiangli",
        "Jiejiekajiangli",
        "Yucheng",
        "Tilishihe",
        "Jinyanjiuhu",
        "Tilishihe",
        "Jiejieka",
    ]
    assert click_paths == ["./pic/guild/结界.png"]
    assert trace["host_calls"] == ["hwnd"]


def test_jiejieyangcheng_worksalary_failed_does_not_block_flow(monkeypatch):
    """工资 FAILED 不阻塞主流程：调用点不读返回值，照常点结界进结界界面。"""

    def find_click(hwnd, path, *args, **kwargs):
        return path.endswith("结界.png")

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("式神育成.png"):
            return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    trace = _patch_jiejieyangcheng_main(monkeypatch, find_click, find_match)

    def fake_guild(hwnd):
        trace["calls"].append("itface_guild")
        return 1

    monkeypatch.setattr(Task_Jiejieyangcheng, "itface_guild", fake_guild)

    def fake_salary(hwnd):
        trace["calls"].append("Work_Salary")
        return Result(Outcome.FAILED, "金币工资领取失败")

    monkeypatch.setattr(Task_Jiejieyangcheng, "Work_Salary", fake_salary)
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "Yucheng",
        lambda *args, **kwargs: trace["calls"].append("Yucheng") or Result(Outcome.DONE),
    )

    assert Task_Jiejieyangcheng.Jiejieyangcheng("庭院界面", "hwnd", None) == 1
    assert trace["calls"] == [
        "itface_guild",
        "Work_Salary",
        "Jiyangjiangli",
        "Jiejiekajiangli",
        "Yucheng",
        "Tilishihe",
        "Jinyanjiuhu",
        "Tilishihe",
        "Jiejieka",
    ]


def test_jiejieyangcheng_courtyard_guild_failure_exits_through_host(monkeypatch):
    trace = _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: True, lambda *args: (None, 0.1)
    )
    waits = []
    presses = []
    clicks = []
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "itface_guild",
        lambda hwnd: trace["calls"].append("itface_guild") or 0,
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Work_Salary", lambda hwnd: pytest.fail("不应领工资")
    )
    monkeypatch.setattr(Task_Jiejieyangcheng, "wait_and_dismiss", waits.append)
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "press_esc", lambda *args: presses.append(args)
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "find_and_click_window",
        lambda hwnd, path, *args: clicks.append(path) or True,
    )

    assert Task_Jiejieyangcheng.Jiejieyangcheng("庭院界面", "hwnd", None) == 0
    assert trace["calls"] == ["itface_guild"]
    assert trace["host_calls"] == ["hwnd"]
    assert waits == []
    assert presses == []
    assert clicks == []


def test_jiejieyangcheng_guild_wait_exhausted_exits_through_host(monkeypatch):
    trace = _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: True, lambda *args: (None, 0.1)
    )
    click_paths = []
    match_paths = []
    waits = []
    presses = []

    def find_click(hwnd, path, *args, **kwargs):
        click_paths.append(path)
        return True

    def find_match(hwnd, path, *args, **kwargs):
        match_paths.append(path)
        return (None, 0.1)

    monkeypatch.setattr(Task_Jiejieyangcheng, "find_and_click_window", find_click)
    monkeypatch.setattr(Task_Jiejieyangcheng, "find_match_in_window", find_match)
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "Work_Salary",
        lambda hwnd: trace["calls"].append("Work_Salary"),
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "Yucheng",
        lambda *args: trace["calls"].append("Yucheng") or Result(Outcome.DONE),
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "wait_and_dismiss", lambda seconds: waits.append(seconds)
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "press_esc", lambda *args: presses.append(args)
    )

    assert Task_Jiejieyangcheng.Jiejieyangcheng("寮界面", "hwnd", None) == 0
    assert click_paths == ["./pic/guild/结界.png"]
    assert match_paths == ["./pic/guild/式神育成.png"] * 10
    assert waits == [2] + [1] * 10
    assert trace["calls"] == ["Work_Salary"]
    assert trace["host_calls"] == ["hwnd"]
    assert presses == []


def test_jiejieyangcheng_abnormal_exit_only_calls_itface_host(monkeypatch):
    trace = _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: True, lambda *args: (None, 0.1)
    )
    clicks = []
    waits = []
    presses = []
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "find_and_click_window",
        lambda *args: clicks.append(args) or True,
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "wait_and_dismiss", lambda seconds: waits.append(seconds)
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "press_esc", lambda *args: presses.append(args)
    )

    assert Task_Jiejieyangcheng.Jiejieyangcheng("异常退出", "hwnd", None) == 0
    assert trace["host_calls"] == ["hwnd"]
    assert clicks == []
    assert waits == []
    assert presses == []
    assert trace["calls"] == []


@pytest.mark.parametrize("host_result", [0, 1])
def test_jiejieyangcheng_end_returns_itface_host_result(monkeypatch, host_result):
    trace = _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: True, lambda *args: (None, 0.1)
    )

    def fake_host(hwnd):
        trace["host_calls"].append(hwnd)
        return host_result

    monkeypatch.setattr(Task_Jiejieyangcheng, "itface_host", fake_host)

    assert (
        Task_Jiejieyangcheng.Jiejieyangcheng("结束", "hwnd", None) == host_result
    )
    assert trace["host_calls"] == ["hwnd"]
    assert trace["calls"] == []


def test_fengmo_initial_location_wait_exhausted_returns_false(monkeypatch):
    paths = []

    def find_match(hwnd, path, *args, **kwargs):
        paths.append(path)
        return (None, 0.1)

    monkeypatch.setattr(Task_Fengmo, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_Fengmo, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(
        Task_Fengmo,
        "find_and_click_window",
        lambda *args, **kwargs: pytest.fail("定位失败后不应继续点击"),
    )

    assert Task_Fengmo.meirifengmo("hwnd") is False
    assert len(paths) == 3
    assert all(path.endswith("/定位.png") for path in paths)


def test_fengmo_click_loop_exhausted_returns_false(monkeypatch):
    click_count = 0
    count_checks = 0

    def find_match(hwnd, path, *args, **kwargs):
        nonlocal count_checks
        if path.endswith("/定位.png"):
            return ([0, 0, 1, 1], 0.99)
        if path.endswith("/逢魔次数.png"):
            count_checks += 1
            return ([0, 0, 1, 1], 0.99)
        raise AssertionError(path)

    def find_click(hwnd, path, *args, **kwargs):
        nonlocal click_count
        if path.endswith("/现世逢魔.png"):
            click_count += 1
            return True
        raise AssertionError(path)

    monkeypatch.setattr(Task_Fengmo, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_Fengmo, "find_and_click_window", find_click)
    monkeypatch.setattr(Task_Fengmo, "wait_and_dismiss", lambda *args: None)

    assert Task_Fengmo.meirifengmo("hwnd") is False
    assert click_count == 50
    assert count_checks == 51


def test_fengmo_last_click_clears_counter_and_returns_true(monkeypatch):
    click_count = 0
    count_checks = 0

    def find_match(hwnd, path, *args, **kwargs):
        nonlocal count_checks
        if path.endswith("/定位.png"):
            return ([0, 0, 1, 1], 0.99)
        if path.endswith("/逢魔次数.png"):
            count_checks += 1
            if count_checks <= 50:
                return ([0, 0, 1, 1], 0.99)
            return (None, 0.1)
        if path.endswith("/获得奖励.png"):
            return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    def find_click(hwnd, path, *args, **kwargs):
        nonlocal click_count
        if path.endswith("/现世逢魔.png"):
            click_count += 1
            return True
        return True

    monkeypatch.setattr(Task_Fengmo, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_Fengmo, "find_and_click_window", find_click)
    monkeypatch.setattr(Task_Fengmo, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Fengmo, "press_esc", lambda *args: None)

    assert Task_Fengmo.meirifengmo("hwnd") is True
    assert click_count == 50
    assert count_checks == 51


def test_task_fengmo_timeout_cleans_and_returns_zero(monkeypatch):
    calls = []

    monkeypatch.setattr(Task_Fengmo, "itface_daily", lambda *args: None)
    monkeypatch.setattr(Task_Fengmo, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_Fengmo, "find_and_click_window", lambda *args: True)
    monkeypatch.setattr(Task_Fengmo, "meirifengmo", lambda hwnd: False)
    monkeypatch.setattr(
        Task_Fengmo,
        "fengmoboss",
        lambda hwnd: pytest.fail("超时后不应进入 Boss 流程"),
    )
    monkeypatch.setattr(Task_Fengmo, "itface_host", lambda hwnd: calls.append(hwnd))

    assert Task_Fengmo.Task_Fengmo("hwnd", "主号") == 0
    assert calls == ["hwnd"]


def _patch_work_mail_no_reward(monkeypatch, message_click, message_after_limit):
    state = {"message_clicks": 0, "message_rechecks": 0}
    host_calls = []

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("/消息邮件.png"):
            state["message_rechecks"] += 1
            return message_after_limit
        return (None, 0.1)

    def find_click(hwnd, path, *args, **kwargs):
        if path.endswith("/消息邮件.png"):
            state["message_clicks"] += 1
            return message_click(state["message_clicks"])
        return True

    monkeypatch.setattr(Task_SignIn, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_SignIn, "find_and_click_window", find_click)
    monkeypatch.setattr(Task_SignIn, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task_SignIn, "press_esc", lambda *args: None)
    monkeypatch.setattr(Task_SignIn, "itface_host", lambda hwnd: host_calls.append(hwnd))
    return state, host_calls


def test_mail_message_loop_exhausted_cleans_and_returns_zero(monkeypatch):
    state, host_calls = _patch_work_mail_no_reward(
        monkeypatch, lambda n: True, ([0, 0, 1, 1], 0.99)
    )

    assert Task_SignIn.Work_Mail("hwnd", "主号") == 0
    assert state == {"message_clicks": 10, "message_rechecks": 1}
    assert host_calls == ["hwnd", "hwnd"]


def test_mail_last_click_clears_message_and_returns_one(monkeypatch):
    state, host_calls = _patch_work_mail_no_reward(
        monkeypatch, lambda n: True, (None, 0.1)
    )

    assert Task_SignIn.Work_Mail("hwnd", "主号") == 1
    assert state == {"message_clicks": 10, "message_rechecks": 1}
    assert host_calls == ["hwnd", "hwnd"]


def test_mail_message_loop_breaks_early_without_recheck(monkeypatch):
    state, host_calls = _patch_work_mail_no_reward(
        monkeypatch, lambda n: n < 3, ([0, 0, 1, 1], 0.99)
    )

    assert Task_SignIn.Work_Mail("hwnd", "主号") == 1
    assert state == {"message_clicks": 3, "message_rechecks": 0}
    assert host_calls == ["hwnd", "hwnd"]


def _patch_work_mail_with_reward(monkeypatch, message_click, message_after_limit):
    state = {"message_clicks": 0, "message_rechecks": 0, "waits": []}
    host_calls = []

    def find_match(hwnd, path, *args, **kwargs):
        if path.endswith("/消息邮件.png"):
            state["message_rechecks"] += 1
            return message_after_limit
        if path.endswith(
            (
                "/全部领取.png",
                "/全部领取界面.png",
                "/获得奖励.png",
                "/万华牌跳过.png",
            )
        ):
            return ([0, 0, 1, 1], 0.99)
        return (None, 0.1)

    def find_click(hwnd, path, *args, **kwargs):
        if path.endswith("/消息邮件.png"):
            state["message_clicks"] += 1
            return message_click(state["message_clicks"])
        return True

    monkeypatch.setattr(Task_SignIn, "find_match_in_window", find_match)
    monkeypatch.setattr(Task_SignIn, "find_and_click_window", find_click)
    monkeypatch.setattr(
        Task_SignIn, "wait_and_dismiss", lambda seconds: state["waits"].append(seconds)
    )
    monkeypatch.setattr(Task_SignIn, "press_esc", lambda *args: None)
    monkeypatch.setattr(Task_SignIn, "click", lambda *args, **kwargs: None)
    monkeypatch.setattr(Task_SignIn, "itface_host", lambda hwnd: host_calls.append(hwnd))
    return state, host_calls


def test_mail_reward_message_loop_exhausted_cleans_and_returns_zero(monkeypatch):
    state, host_calls = _patch_work_mail_with_reward(
        monkeypatch, lambda n: True, ([0, 0, 1, 1], 0.99)
    )

    assert Task_SignIn.Work_Mail("hwnd", "主号") == 0
    assert state["message_clicks"] == 10
    assert state["message_rechecks"] == 1
    assert state["waits"] == [2, 2, 1]
    assert host_calls == ["hwnd", "hwnd"]


def test_mail_reward_last_click_clears_message_and_returns_one(monkeypatch):
    state, host_calls = _patch_work_mail_with_reward(
        monkeypatch, lambda n: True, (None, 0.1)
    )

    assert Task_SignIn.Work_Mail("hwnd", "主号") == 1
    assert state["message_clicks"] == 10
    assert state["message_rechecks"] == 1
    assert state["waits"] == [2, 2]
    assert host_calls == ["hwnd", "hwnd"]


_OUTER_UNKNOWN_STATE = "__测试_不存在的状态__"


def _record_outer_exhaustion(monkeypatch, module, host_calls, waits, steps):
    """记录外层状态机耗尽路径的清理调用和日志。"""
    monkeypatch.setattr(module, "wait_and_dismiss", lambda *args: waits.append(args))
    monkeypatch.setattr(module, "itface_host", lambda hwnd: host_calls.append(hwnd))
    monkeypatch.setattr(
        module, "log_step", lambda message, *args, **kwargs: steps.append(message)
    )


def _run_digui_outer_exhausted(monkeypatch):
    host_calls, waits, steps = [], [], []
    _record_outer_exhaustion(monkeypatch, Task_Digui, host_calls, waits, steps)
    monkeypatch.setattr(Task_Digui, "team_preset", lambda *args: None)
    monkeypatch.setattr(Task_Digui, "itface_explore", lambda *args: None)
    result = Task_Digui.Diyuguiwang(_OUTER_UNKNOWN_STATE, "hwnd")
    return result, host_calls, waits, steps


def _run_jiejieyangcheng_outer_exhausted(monkeypatch):
    host_calls, waits, steps = [], [], []
    _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: True, lambda *args: (None, 0.1)
    )
    _record_outer_exhaustion(
        monkeypatch, Task_Jiejieyangcheng, host_calls, waits, steps
    )
    result = Task_Jiejieyangcheng.Jiejieyangcheng(_OUTER_UNKNOWN_STATE, "hwnd", None)
    return result, host_calls, waits, steps


def _run_yucheng_outer_exhausted(monkeypatch):
    host_calls, waits, steps = [], [], []
    _record_outer_exhaustion(
        monkeypatch, Task_Jiejieyangcheng, host_calls, waits, steps
    )
    result = Task_Jiejieyangcheng.Yucheng(_OUTER_UNKNOWN_STATE, "hwnd", ())
    return result, host_calls, waits, steps


def _run_jiyang_outer_exhausted(monkeypatch):
    host_calls, waits, steps = [], [], []
    _record_outer_exhaustion(
        monkeypatch, Task_Jiejieyangcheng, host_calls, waits, steps
    )
    result = Task_Jiejieyangcheng.Jiyang(_OUTER_UNKNOWN_STATE, "hwnd", ())
    return result, host_calls, waits, steps


def _run_real_snake_outer_exhausted(monkeypatch):
    host_calls, waits, steps = [], [], []
    _record_outer_exhaustion(monkeypatch, Task_Thirty, host_calls, waits, steps)
    result = Task_Thirty.Real_Snake(
        _OUTER_UNKNOWN_STATE, ["h0", "h1"], ["主号", "副号"]
    )
    return result, host_calls, waits, steps


@pytest.mark.parametrize(
    "runner, expected_hosts, expected_wait_count",
    [
        pytest.param(_run_digui_outer_exhausted, ["hwnd"], 30, id="digui"),
        pytest.param(
            _run_jiejieyangcheng_outer_exhausted, ["hwnd"], 0, id="jiejieyangcheng"
        ),
        pytest.param(_run_jiyang_outer_exhausted, [], 30, id="jiyang"),
        pytest.param(
            _run_real_snake_outer_exhausted, ["h0", "h1"], 30, id="real_snake"
        ),
    ],
)
def test_outer_state_machine_exhausted_with_unknown_state(
    monkeypatch, runner, expected_hosts, expected_wait_count
):
    result, host_calls, waits, steps = runner(monkeypatch)

    if isinstance(result, Result):
        assert result.outcome is Outcome.FAILED
    else:
        assert result == 0
    assert host_calls == expected_hosts
    assert len(waits) == expected_wait_count
    assert steps[-1] == "状态机轮次耗尽"


def test_yucheng_unknown_state_returns_failed_without_exhausting(monkeypatch):
    """Yucheng 遇到不认识的状态直接 FAILED，不再空转 30 轮报「轮次耗尽」。"""
    result, host_calls, waits, steps = _run_yucheng_outer_exhausted(monkeypatch)

    assert isinstance(result, Result)
    assert result.outcome is Outcome.FAILED
    assert "未知状态" in result.detail
    assert host_calls == []
    assert len(waits) == 1
    assert steps[-1] == "未知状态 " + _OUTER_UNKNOWN_STATE


def _patch_single_outer_step(monkeypatch, module):
    """让写死初始状态的外层状态机只跑一轮，第一轮后直接落到尾部收尾。"""
    monkeypatch.setattr(module, "range", lambda _stop: (0,), raising=False)


def _run_jiejie_fight_outer_exhausted(monkeypatch):
    host_calls, waits, steps = [], [], []
    _record_outer_exhaustion(monkeypatch, Task_JiejieFight, host_calls, waits, steps)
    monkeypatch.setattr(
        Task_JiejieFight,
        "read_config",
        lambda path: {"结界突破": {"主号": {"退出次数": 0, "开打勋章": 1}}},
    )
    monkeypatch.setattr(Task_JiejieFight, "team_preset", lambda *args: None)
    _patch_single_outer_step(monkeypatch, Task_JiejieFight)
    result = Task_JiejieFight.JiejieFight("hwnd", "主号")
    return result, host_calls, waits, steps


def _run_qilin_outer_exhausted(monkeypatch):
    host_calls, waits, steps = [], [], []
    _record_outer_exhaustion(monkeypatch, Task_Shouliezhan, host_calls, waits, steps)
    monkeypatch.setattr(Task_Shouliezhan, "team_preset", lambda *args: None)
    _patch_single_outer_step(monkeypatch, Task_Shouliezhan)
    result = Task_Shouliezhan.Task_Qilin("hwnd", "主号")
    return result, host_calls, waits, steps


def _run_yingjiezhimen_outer_exhausted(monkeypatch):
    host_calls, waits, steps = [], [], []
    _record_outer_exhaustion(monkeypatch, Task_Shouliezhan, host_calls, waits, steps)
    monkeypatch.setattr(Task_Shouliezhan, "team_preset", lambda *args: None)
    _patch_single_outer_step(monkeypatch, Task_Shouliezhan)
    result = Task_Shouliezhan.Task_Yingjiezhimen("hwnd", "主号")
    return result, host_calls, waits, steps


def _run_yuhun_outer_exhausted(monkeypatch):
    host_calls, waits, steps = [], [], []
    _record_outer_exhaustion(monkeypatch, Task_Thirty, host_calls, waits, steps)
    monkeypatch.setattr(Task_Thirty, "team_preset", lambda *args: None)
    monkeypatch.setattr(Task_Thirty, "itface_scroll", lambda *args: None)
    _patch_single_outer_step(monkeypatch, Task_Thirty)
    with Log_Lib.log_context(task="寮三十"):
        result = Task_Thirty.Yuhun("h0", "h1", ["主号", "副号"], "魂虚", 1)
    return result, host_calls, waits, steps


@pytest.mark.parametrize(
    "runner, expected_hosts, expected_wait_count",
    [
        pytest.param(_run_jiejie_fight_outer_exhausted, ["hwnd"], 1, id="jiejie_fight"),
        pytest.param(_run_qilin_outer_exhausted, ["hwnd"], 1, id="qilin"),
        pytest.param(
            _run_yingjiezhimen_outer_exhausted, ["hwnd"], 1, id="yingjiezhimen"
        ),
        pytest.param(_run_yuhun_outer_exhausted, ["h0", "h1"], 1, id="yuhun"),
    ],
)
def test_outer_state_machine_exhausted_after_one_step(
    monkeypatch, runner, expected_hosts, expected_wait_count
):
    result, host_calls, waits, steps = runner(monkeypatch)

    assert result == 0
    assert host_calls == expected_hosts
    assert len(waits) == expected_wait_count
    assert steps[-1] == "状态机轮次耗尽"


def test_jiyang_entry_timeout_returns_failed_result(monkeypatch):
    """寄养结界：进入育成界面等待耗尽 → 返回带原因的失败结果。"""
    _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: False, lambda *args: (None, 0.1)
    )
    real_jiyang = Task_Jiejieyangcheng.Jiyang
    monkeypatch.setattr(
        Task_Jiejieyangcheng, "Jiyang", lambda *args: pytest.fail("不应递归调用 Jiyang")
    )

    result = real_jiyang("结界界面", "hwnd", ())

    assert result.outcome is Outcome.FAILED
    assert result.detail == "进入育成界面超时"


def test_jiyang_no_available_card_returns_failed_result(monkeypatch):
    """寄养列表没有符合优先级的结界卡 → 返回失败结果。"""
    _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: True, lambda *args: (None, 0.1)
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "Jiyang_scan_list",
        lambda hwnd, priority_items, retry_budget=None: None,
    )

    result = Task_Jiejieyangcheng.Jiyang("育成界面", "hwnd", ())

    assert result.outcome is Outcome.FAILED
    assert result.detail == "当前寄养顺序没有可用结界卡"


def test_jiyang_refresh_failure_returns_failed_result(monkeypatch):
    """寄养列表回滚复核失败且刷新失败 → 返回失败结果。"""
    _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: True, lambda *args: (None, 0.1)
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "Jiyang_scan_list",
        lambda hwnd, priority_items, retry_budget=None: {
            "name": "六星太鼓",
            "value": "67",
        },
    )
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang_goto", lambda *args: False)
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang_refresh", lambda *args: False)

    result = Task_Jiejieyangcheng.Jiyang("寄养列表", "hwnd", ())

    assert result.outcome is Outcome.FAILED
    assert result.detail == "刷新列表失败，放弃本次寄养"


def test_jiyang_rescan_no_card_returns_failed_result(monkeypatch):
    """寄养列表刷新重扫后仍没有可用结界卡 → 返回失败结果。"""
    _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: True, lambda *args: (None, 0.1)
    )
    scan_calls = 0

    def scan(hwnd, priority_items, retry_budget=None):
        nonlocal scan_calls
        scan_calls += 1
        if scan_calls == 1:
            return {"name": "六星太鼓", "value": "67"}
        return None

    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang_scan_list", scan)
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang_goto", lambda *args: False)
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang_refresh", lambda *args: True)

    result = Task_Jiejieyangcheng.Jiyang("寄养列表", "hwnd", ())

    assert result.outcome is Outcome.FAILED
    assert result.detail == "重扫后仍没有可用结界卡"
    assert scan_calls == 2


def test_jiyang_rescan_unlocatable_returns_failed_result(monkeypatch):
    """寄养列表刷新重扫后仍无法定位 → 返回失败结果。"""
    _patch_jiejieyangcheng_main(
        monkeypatch, lambda *args: True, lambda *args: (None, 0.1)
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "Jiyang_scan_list",
        lambda hwnd, priority_items, retry_budget=None: {
            "name": "六星太鼓",
            "value": "67",
        },
    )
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang_goto", lambda *args: False)
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang_refresh", lambda *args: True)

    result = Task_Jiejieyangcheng.Jiyang("寄养列表", "hwnd", ())

    assert result.outcome is Outcome.FAILED
    assert result.detail == "重扫后仍无法定位，放弃本次寄养"


def test_jiyang_enter_shelter_click_failure_returns_failed_result(monkeypatch):
    """寄养列表点击进入结界失败 → 返回失败结果。"""
    _patch_jiejieyangcheng_main(
        monkeypatch,
        lambda hwnd, path, *args, **kwargs: not path.endswith("进入结界.png"),
        lambda *args: (None, 0.1),
    )
    monkeypatch.setattr(
        Task_Jiejieyangcheng,
        "Jiyang_scan_list",
        lambda hwnd, priority_items, retry_budget=None: {
            "name": "六星太鼓",
            "value": "67",
        },
    )
    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang_goto", lambda *args: True)

    result = Task_Jiejieyangcheng.Jiyang("寄养列表", "hwnd", ())

    assert result.outcome is Outcome.FAILED
    assert result.detail == "点击进入结界失败"


@pytest.mark.parametrize(
    "jiyang_detail, expected_detail",
    [
        ("进入育成界面超时", "寄养失败：进入育成界面超时"),
        ("", "寄养失败：未知原因"),
    ],
)
def test_yucheng_jiyang_failure_propagates_detail(
    monkeypatch, jiyang_detail, expected_detail
):
    """育成收到寄养失败结果 → 保留真实失败原因，空原因时给默认说明。"""

    def find_click(hwnd, path, *args, **kwargs):
        return not path.endswith("满级达摩.png")

    _patch_jiejieyangcheng_main(monkeypatch, find_click, lambda *args: (None, 0.1))
    jiyang_calls = []

    def fake_jiyang(*args):
        jiyang_calls.append(args)
        return Result(Outcome.FAILED, jiyang_detail)

    monkeypatch.setattr(Task_Jiejieyangcheng, "Jiyang", fake_jiyang)

    result = Task_Jiejieyangcheng.Yucheng("育成界面", "hwnd", ())

    assert result.outcome is Outcome.FAILED
    assert result.detail == expected_detail
    assert len(jiyang_calls) == 1
