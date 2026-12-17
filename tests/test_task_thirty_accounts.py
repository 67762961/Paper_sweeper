# -*- coding: utf-8 -*-
"""真蛇必须和寮三十使用同一份配置主副账号，而不是 Last_times.yml 的 key。"""

from datetime import datetime, time

import pytest

from app import Task_Thirty
from libs import Basic_Lib


OLD_TIME = "2000-01-03 00:00:00"


class _FixedDatetime(datetime):
    """把真蛇的「现在」固定在 2027-01-04（ISO 2027-W01）周一 12:00"""

    @classmethod
    def now(cls, tz=None):
        return cls(2027, 1, 4, 12, 0, 0)


def _setting():
    return {
        "启动项": {
            "额外": {"启动命令": "额外.exe"},
            "副号": {"启动命令": "副号.exe"},
            "主号": {"启动命令": "主号.exe"},
        },
        "寮三十": {"主账号": "主号", "副账号": "副号"},
    }


def _install_snake_fakes(monkeypatch):
    windows = []
    calls = []

    def fake_ensure_window(account):
        windows.append(account)
        return f"hwnd:{account}"

    def fake_real_snake(state, hwnd, accounts):
        calls.append((state, tuple(hwnd), tuple(accounts)))
        return True

    monkeypatch.setattr(Task_Thirty, "ensure_window", fake_ensure_window)
    monkeypatch.setattr(Task_Thirty, "Real_Snake", fake_real_snake)
    return windows, calls


def test_real_snake_uses_configured_pair_not_last_times_order(tmp_config_dir, monkeypatch):
    Basic_Lib.write_config("./config/Setting.yml", _setting())
    Basic_Lib.write_config(
        "./state/Last_times.yml",
        {
            "孤立": {"真蛇": OLD_TIME},
            "额外": {"真蛇": OLD_TIME},
            "副号": {"真蛇": OLD_TIME},
            "主号": {"真蛇": OLD_TIME},
        },
    )
    windows, calls = _install_snake_fakes(monkeypatch)

    Task_Thirty.MainTask_Real_Snake()

    assert windows == ["主号", "副号"]
    assert calls == [
        ("御魂装配", ("hwnd:主号", "hwnd:副号"), ("主号", "副号")),
        ("御魂装配", ("hwnd:副号", "hwnd:主号"), ("副号", "主号")),
    ]
    loaded = Basic_Lib.read_config("./state/Last_times.yml")
    current_week = datetime.now().isocalendar()[:2]
    for account in ("主号", "副号"):
        assert datetime.fromisoformat(loaded[account]["真蛇"]).isocalendar()[:2] == current_week
    assert loaded["额外"]["真蛇"] == OLD_TIME
    assert loaded["孤立"]["真蛇"] == OLD_TIME


@pytest.mark.parametrize(
    "setting",
    [
        {"启动项": {"主号": {}, "副号": {}}},
        {"启动项": {"主号": {}, "副号": {}}, "寮三十": {"主账号": "主号"}},
        {"启动项": {"主号": {}, "副号": {}}, "寮三十": {"副账号": "副号"}},
        {
            "启动项": {"主号": {}, "副号": {}},
            "寮三十": {"主账号": "主号", "副账号": "主号"},
        },
        {
            "启动项": {"主号": {}, "副号": {}},
            "寮三十": {"主账号": "主号", "副账号": "未登记"},
        },
        {
            "启动项": {"主号": {}, "副号": {}},
            "寮三十": {"主账号": "", "副账号": "副号"},
        },
    ],
)
def test_real_snake_skips_invalid_pair(tmp_config_dir, tmp_state_dir, monkeypatch, setting):
    Basic_Lib.write_config("./config/Setting.yml", setting)

    def unexpected(*args):
        raise AssertionError("主副账号无效时不应操作窗口或进入真蛇")

    monkeypatch.setattr(Task_Thirty, "ensure_window", unexpected)
    monkeypatch.setattr(Task_Thirty, "Real_Snake", unexpected)

    Task_Thirty.MainTask_Real_Snake()

    assert not (tmp_state_dir / "Last_times.yml").exists()


@pytest.mark.parametrize("initial_content", [None, ""])
def test_real_snake_works_without_last_times_history(
    tmp_config_dir, tmp_state_dir, monkeypatch, initial_content
):
    Basic_Lib.write_config("./config/Setting.yml", _setting())
    if initial_content is not None:
        (tmp_state_dir / "Last_times.yml").write_text(initial_content, encoding="utf-8")
    windows, calls = _install_snake_fakes(monkeypatch)

    Task_Thirty.MainTask_Real_Snake()

    assert windows == ["主号", "副号"]
    assert len(calls) == 2
    loaded = Basic_Lib.read_config("./state/Last_times.yml")
    assert set(loaded) == {"主号", "副号"}
    assert "真蛇" in loaded["主号"] and "真蛇" in loaded["副号"]


def test_thirty_and_real_snake_share_pair_callback(tmp_config_dir, monkeypatch):
    Basic_Lib.write_config("./config/Setting.yml", _setting())
    captured = []

    def fake_run_shared_task(name, pair, work, window=None):
        captured.append((name, pair(), window))

    monkeypatch.setattr(Task_Thirty, "run_shared_task", fake_run_shared_task)

    Task_Thirty.MainTask_Thirty()

    assert captured == [
        ("寮三十", {0: "主号", 1: "副号"}, (time(9, 0), time(23, 0)))
    ]


def test_real_snake_weekly_gate_uses_iso_year(tmp_config_dir, monkeypatch):
    """跨年同周号（2026-W01 vs 2027-W01）应执行真蛇，而不是误判为本周已完成"""
    Basic_Lib.write_config("./config/Setting.yml", _setting())
    Basic_Lib.write_config(
        "./state/Last_times.yml",
        {
            "主号": {"真蛇": "2026-01-01 00:00:00"},
            "副号": {"真蛇": "2026-01-01 00:00:00"},
        },
    )
    windows, calls = _install_snake_fakes(monkeypatch)
    monkeypatch.setattr(Task_Thirty, "datetime", _FixedDatetime)

    Task_Thirty.MainTask_Real_Snake()

    assert windows == ["主号", "副号"]
    assert len(calls) == 2
    loaded = Basic_Lib.read_config("./state/Last_times.yml")
    assert loaded["主号"]["真蛇"] == "2027-01-04 12:00:00"
    assert loaded["副号"]["真蛇"] == "2027-01-04 12:00:00"


def test_real_snake_weekly_gate_skips_same_iso_week(tmp_config_dir, monkeypatch):
    """同一 ISO 年+周内已完成的真蛇仍应 SKIP，不重复执行"""
    Basic_Lib.write_config("./config/Setting.yml", _setting())
    Basic_Lib.write_config(
        "./state/Last_times.yml",
        {
            "主号": {"真蛇": "2027-01-04 00:00:00"},
            "副号": {"真蛇": "2027-01-04 00:00:00"},
        },
    )
    windows, calls = _install_snake_fakes(monkeypatch)
    monkeypatch.setattr(Task_Thirty, "datetime", _FixedDatetime)

    Task_Thirty.MainTask_Real_Snake()

    assert windows == ["主号", "副号"]
    assert calls == []
    loaded = Basic_Lib.read_config("./state/Last_times.yml")
    assert loaded["主号"]["真蛇"] == "2027-01-04 00:00:00"
    assert loaded["副号"]["真蛇"] == "2027-01-04 00:00:00"
