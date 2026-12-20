# -*- coding: utf-8 -*-
"""窗口保障（ensure_window）与登录（log_in）的纯逻辑用例（不碰真实窗口）。

守住拍板的拆分：
1. ensure_window 先只找窗口（find_window），找到就直接返回，不启动游戏；
2. 找不到才 log_in，最多 attempts 轮，耗尽返回 None（不再无限递归）；
3. log_in 内部只调 find_window，不能调 ensure_window（否则会重复启动）。
"""

import pytest

from libs import Step_Lib
from libs.Log_Lib import log_context


@pytest.fixture(autouse=True)
def _window_log_context():
    with log_context(task="窗口测试", account="master"):
        yield


def test_ensure_window_找到窗口就直接返回不启动(monkeypatch):
    monkeypatch.setattr(Step_Lib, "find_window", lambda title: 1234)

    def forbidden(title):
        raise AssertionError("窗口已存在，不该启动游戏")

    monkeypatch.setattr(Step_Lib, "log_in", forbidden)
    assert Step_Lib.ensure_window("master") == 1234


def test_ensure_window_找不到时最多启动_attempts_轮(monkeypatch):
    calls = []
    monkeypatch.setattr(Step_Lib, "find_window", lambda title: calls.append(("find", title)))
    monkeypatch.setattr(Step_Lib, "log_in", lambda title: calls.append(("log_in", title)))

    assert Step_Lib.ensure_window("master", attempts=2) is None
    assert calls == [
        ("find", "master"),
        ("log_in", "master"),
        ("find", "master"),
        ("log_in", "master"),
        ("find", "master"),
    ]


def test_log_in_启动后只找窗口不递归调用_ensure_window(monkeypatch):
    calls = []
    monkeypatch.setattr(
        Step_Lib, "read_config", lambda path: {"启动项": {"master": {"启动命令": "a.exe -v 0"}}}
    )
    monkeypatch.setattr(Step_Lib.subprocess, "Popen", lambda cmd, shell=True: calls.append("popen"))
    monkeypatch.setattr(Step_Lib, "_sleep_with_stop", lambda seconds: None)
    monkeypatch.setattr(Step_Lib, "find_window", lambda title: calls.append(("find", title)))

    def forbidden(*args, **kwargs):
        raise AssertionError("log_in 不能调 ensure_window，否则会重复启动")

    monkeypatch.setattr(Step_Lib, "ensure_window", forbidden)
    assert Step_Lib.log_in("master") is None
    assert calls == ["popen", ("find", "master")]
