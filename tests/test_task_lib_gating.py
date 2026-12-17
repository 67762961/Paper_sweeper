# -*- coding: utf-8 -*-
"""Task_Lib 准入策略与共享任务门禁的回归用例。

覆盖 ready_weekly 的 ISO 年+周比较、ready_after 的正向时间差，以及
run_shared_task 按配置主副账号判定（与 Last_times.yml 的账号顺序无关）。
全部在临时目录运行，不读取也不修改真实 state/。
"""

from datetime import datetime, timedelta

import pytest

from libs import Basic_Lib, Task_Lib


def _write_launch_items(*accounts):
    Basic_Lib.write_config(
        "./config/Setting.yml",
        {"启动项": {account: {"启动命令": f"{account}.exe"} for account in accounts}},
    )


_NOW = datetime(2027, 1, 4, 12, 0, 0)  # ISO 2027-W01 周一
_NOW_STAMP = "2027-01-04 12:00:00"
_TODAY_STAMP = "2027-01-04 00:00:00"


class _FixedDatetime(datetime):
    """把 Task_Lib 的「现在」固定在 2027-01-04（ISO 2027-W01）周一 12:00"""

    @classmethod
    def now(cls, tz=None):
        return _NOW


@pytest.fixture
def fixed_now(monkeypatch):
    monkeypatch.setattr(Task_Lib, "datetime", _FixedDatetime)
    return _NOW


OLD_STAMP = "2026-01-01 00:00:00"


@pytest.mark.parametrize(
    ("last_time", "now", "expected"),
    [
        # 过去时间、不同 ISO 年（跨年同周号）→ 不是同一周，应放行
        (datetime(2026, 1, 1), datetime(2027, 1, 4), True),
        # 上次时间在未来 → 即使不同 ISO 周也不放行
        (datetime(2027, 1, 4), datetime(2026, 1, 1), False),
        # 跨公历年但同属 ISO 2026-W53 → 仍算同一周，跳过
        (datetime(2026, 12, 31), datetime(2027, 1, 1), False),
        # 同一 ISO 周与下一周
        (datetime(2027, 1, 4), datetime(2027, 1, 10), False),
        (datetime(2027, 1, 4), datetime(2027, 1, 11), True),
    ],
)
def test_ready_weekly_compares_iso_year_and_week(last_time, now, expected):
    assert Task_Lib.ready_weekly(last_time, now) is expected


def test_ready_weekly_rejects_future_last_time():
    now = datetime(2026, 1, 1)

    assert Task_Lib.ready_weekly(datetime(2027, 1, 4), now) is False  # 不同 ISO 年
    assert Task_Lib.ready_weekly(datetime(2026, 1, 10), now) is False  # 下一周
    assert Task_Lib.ready_weekly(datetime(2026, 1, 2), now) is False  # 同一周
    assert Task_Lib.ready_weekly(datetime(2025, 12, 25), now) is True  # 过去、不同周


def test_ready_after_requires_elapsed_interval():
    check = Task_Lib.ready_after(2)
    now = datetime(2026, 12, 17, 12, 0, 0)

    assert check(now - timedelta(hours=1, minutes=59), now) is False
    assert check(now - timedelta(hours=2), now) is True
    assert check(now - timedelta(hours=3), now) is True
    assert check.hours == 2


def test_ready_after_rejects_future_last_time():
    now = datetime(2026, 12, 17, 12, 0, 0)

    assert Task_Lib.ready_after(1)(now + timedelta(hours=2), now) is False
    assert Task_Lib.ready_after(24)(now + timedelta(days=3), now) is False


def test_shared_task_runs_when_pair_main_pending_despite_other_accounts_done(
    tmp_config_dir, fixed_now
):
    """Last_times 三账号前两个已完成、pair 主账号未完成 → 仍执行并收到 pair"""
    _write_launch_items("extra1", "extra2", "master", "slaves")
    today = _TODAY_STAMP
    Basic_Lib.write_config(
        "./state/Last_times.yml",
        {
            "extra1": {"寮三十": today},
            "extra2": {"寮三十": today},
            "master": {"寮三十": OLD_STAMP},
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
    assert loaded["master"]["寮三十"] == _NOW_STAMP
    assert loaded["slaves"]["寮三十"] == _NOW_STAMP
    assert loaded["extra1"]["寮三十"] == today
    assert loaded["extra2"]["寮三十"] == today


def test_shared_task_skips_when_pair_done_even_if_other_account_pending(
    tmp_config_dir, capsys, fixed_now
):
    """pair 两账号均完成、无关第三账号未完成 → SKIP，状态文件不变"""
    _write_launch_items("extra", "master", "slaves")
    today = _TODAY_STAMP
    Basic_Lib.write_config(
        "./state/Last_times.yml",
        {
            "extra": {"寮三十": OLD_STAMP},
            "master": {"寮三十": today},
            "slaves": {"寮三十": today},
        },
    )
    calls = []

    Task_Lib.run_shared_task(
        "寮三十",
        lambda: {0: "master", 1: "slaves"},
        lambda pair: calls.append(dict(pair)) or True,
    )

    output = capsys.readouterr().out
    assert calls == []
    assert "跳过" in output
    loaded = Basic_Lib.read_config("./state/Last_times.yml")
    assert loaded["extra"]["寮三十"] == OLD_STAMP
    assert loaded["master"]["寮三十"] == today
    assert loaded["slaves"]["寮三十"] == today


def test_shared_task_recovers_from_corrupt_last_times(
    tmp_config_dir, tmp_state_dir, capsys, fixed_now
):
    """Last_times 损坏时 run_shared_task 先备份恢复，再执行并双写"""
    _write_launch_items("master", "slaves")
    broken = "master:\n  寮三十: [未闭合\n"
    (tmp_state_dir / "Last_times.yml").write_text(broken, encoding="utf-8")
    calls = []

    Task_Lib.run_shared_task(
        "寮三十",
        lambda: {0: "master", 1: "slaves"},
        lambda pair: calls.append(dict(pair)) or True,
    )

    output = capsys.readouterr().out
    assert calls == [{0: "master", 1: "slaves"}]
    assert "配置文件格式错误" in output
    backups = list(tmp_state_dir.glob("Last_times.yml.corrupt-*.bak"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == broken
    loaded = Basic_Lib.read_config("./state/Last_times.yml")
    assert loaded["master"]["寮三十"] == _NOW_STAMP
    assert loaded["slaves"]["寮三十"] == _NOW_STAMP
