# -*- coding: utf-8 -*-
"""Task_Lib 准入策略的回归用例。

覆盖 ready_weekly 的 ISO 年+周比较与 ready_after 的正向时间差。
"""

from datetime import datetime, timedelta

import pytest

from libs import Task_Lib


@pytest.mark.parametrize(
    ("last_time", "now", "expected"),
    [
        # 都是 ISO 第 1 周，但 ISO 年不同 → 不是同一周，应放行
        (datetime(2026, 1, 1), datetime(2027, 1, 4), True),
        (datetime(2027, 1, 4), datetime(2026, 1, 1), True),
        # 跨公历年但同属 ISO 2026-W53 → 仍算同一周，跳过
        (datetime(2026, 12, 31), datetime(2027, 1, 1), False),
        # 同一 ISO 周与下一周
        (datetime(2027, 1, 4), datetime(2027, 1, 10), False),
        (datetime(2027, 1, 4), datetime(2027, 1, 11), True),
    ],
)
def test_ready_weekly_compares_iso_year_and_week(last_time, now, expected):
    assert Task_Lib.ready_weekly(last_time, now) is expected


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
