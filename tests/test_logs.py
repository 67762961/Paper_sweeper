# -*- coding: utf-8 -*-
"""运行包目录与日志清理工具的测试。

RunSession 把每次运行放进 logs/<YYYY-MM>/<YYYY-MM-DD>/run_*；
tools/clean_logs.py 按月/按天清理时只碰形如 YYYY-MM / YYYY-MM-DD 的目录。
"""

import datetime
import json
import os
import sys
from pathlib import Path

import pytest

from libs.Log_Lib import log_main
from libs.Run_Lib import RunSession

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS_DIR = os.path.join(PROJECT_ROOT, "tools")
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import clean_logs  # noqa: E402


def test_run_session_uses_year_month_day_dirs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    now = datetime.datetime.now()
    with RunSession("gui", "full") as run:
        log_main("测试输出", level=0)

    run_dir = Path(run.run_dir)
    assert run_dir.parent.parent.name == now.strftime("%Y-%m")
    assert run_dir.parent.name == now.strftime("%Y-%m-%d")
    assert run_dir.parent.parent.parent.name == "logs"
    for name in ("run.log", "run.json", "index.tsv", "index.md"):
        assert (run_dir / name).is_file()
    assert "测试输出" in Path(run.log_path).read_text(encoding="utf-8")
    meta = json.loads(Path(run.meta_path).read_text(encoding="utf-8"))
    assert (meta["kind"], meta["name"], meta["outcome"]) == ("gui", "full", "completed")


def test_run_session_restores_stdout_on_error(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    before = sys.stdout
    with pytest.raises(RuntimeError):
        with RunSession("gui", "dummy") as run:
            raise RuntimeError("boom")

    assert sys.stdout is before
    meta = json.loads(Path(run.meta_path).read_text(encoding="utf-8"))
    assert meta["outcome"] == "error"
    assert "RuntimeError: boom" in meta["error"]


# --------------------------------------------------------- 清理工具


@pytest.fixture()
def fake_logs(tmp_path):
    """造一个假 logs/ 目录：8 个月份 + 1 个非月份目录 + app_crash.log"""
    logs = tmp_path / "logs"
    logs.mkdir()
    for month in ("2026-03", "2026-04", "2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"):
        day_dir = logs / month / f"{month}-15"
        day_dir.mkdir(parents=True)
        (day_dir / "x.log").write_text("log", encoding="utf-8")
    (logs / "not-a-month").mkdir()
    (logs / "app_crash.log").write_text("crash", encoding="utf-8")
    return logs


def test_iter_month_dirs_sorted_and_filtered(fake_logs, monkeypatch):
    monkeypatch.setattr(clean_logs, "LOGS_DIR", str(fake_logs))
    names = [name for name, _path in clean_logs.iter_month_dirs()]
    assert names == ["2026-03", "2026-04", "2026-05", "2026-06",
                     "2026-07", "2026-08", "2026-09", "2026-10"]
    assert "not-a-month" not in names, "非 YYYY-MM 目录不应被当作月份"


def test_plan_month_cleanup_keeps_recent(fake_logs, monkeypatch):
    monkeypatch.setattr(clean_logs, "LOGS_DIR", str(fake_logs))
    to_delete, kept = clean_logs.plan_month_cleanup(6)
    assert [os.path.basename(p) for p in to_delete] == ["2026-03", "2026-04"]
    assert [name for name, _p in kept] == [
        "2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"
    ]


def test_plan_month_cleanup_keep_more_than_exist(fake_logs, monkeypatch):
    monkeypatch.setattr(clean_logs, "LOGS_DIR", str(fake_logs))
    to_delete, kept = clean_logs.plan_month_cleanup(99)
    assert to_delete == []
    assert len(kept) == 8


def test_plan_month_cleanup_keep_zero_deletes_all(fake_logs, monkeypatch):
    monkeypatch.setattr(clean_logs, "LOGS_DIR", str(fake_logs))
    to_delete, kept = clean_logs.plan_month_cleanup(0)
    assert len(to_delete) == 8
    assert kept == []


@pytest.fixture()
def day_month(tmp_path):
    """单独一个月份目录，按天清理的用例不受 fake_logs 其它月份干扰"""
    month_dir = tmp_path / "2026-10"
    month_dir.mkdir()
    return month_dir


_FIXED_TODAY = datetime.date(2026, 11, 20)


def test_plan_day_cleanup_removes_old_days(day_month):
    """固定 today 后旧日期必删，不再依赖运行时的真实日期"""
    (day_month / "2020-01-01").mkdir()

    stale = clean_logs.plan_day_cleanup(
        [("2026-10", str(day_month))], 30, today=_FIXED_TODAY
    )
    assert [os.path.basename(p) for p in stale] == ["2020-01-01"]


def test_plan_day_cleanup_cutoff_boundary(day_month):
    """cutoff=2026-10-21：恰好 30 天保留，31 天删除，更晚的保留"""
    for name in ("2026-10-20", "2026-10-21", "2026-10-22"):
        (day_month / name).mkdir()

    stale = clean_logs.plan_day_cleanup(
        [("2026-10", str(day_month))], 30, today=_FIXED_TODAY
    )
    assert [os.path.basename(p) for p in stale] == ["2026-10-20"]


@pytest.mark.parametrize(
    ("today", "month", "stale_day", "kept_day"),
    [
        (datetime.date(2024, 3, 1), "2024-02", "2024-02-28", "2024-02-29"),
        (datetime.date(2027, 1, 1), "2026-12", "2026-12-30", "2026-12-31"),
    ],
)
def test_plan_day_cleanup_cutoff_across_month_and_year(
    tmp_path, today, month, stale_day, kept_day
):
    """keep_days=1 时 cutoff 前一天删、当天留：覆盖闰年 2 月与跨年"""
    month_dir = tmp_path / month
    month_dir.mkdir()
    for day in (stale_day, kept_day):
        (month_dir / day).mkdir()

    stale = clean_logs.plan_day_cleanup([(month, str(month_dir))], 1, today=today)
    assert [os.path.basename(p) for p in stale] == [stale_day]
    assert (month_dir / kept_day).is_dir()


def test_plan_day_cleanup_defaults_to_today(day_month, monkeypatch):
    """不传 today 时走 _today()，测试只替换这个收口函数"""
    monkeypatch.setattr(clean_logs, "_today", lambda: _FIXED_TODAY)
    for name in ("2026-10-20", "2026-10-21"):
        (day_month / name).mkdir()

    stale = clean_logs.plan_day_cleanup([("2026-10", str(day_month))], 30)
    assert [os.path.basename(p) for p in stale] == ["2026-10-20"]


def test_plan_day_cleanup_skips_invalid_day_names(day_month):
    """形似日期但日期非法（2026-10-32）以及非日期目录，跳过不报错"""
    for name in ("2026-10-32", "not-a-day", "2020-01-01"):
        (day_month / name).mkdir()

    stale = clean_logs.plan_day_cleanup(
        [("2026-10", str(day_month))], 30, today=_FIXED_TODAY
    )
    assert [os.path.basename(p) for p in stale] == ["2020-01-01"]


def test_plan_day_cleanup_disabled_by_zero(fake_logs, monkeypatch):
    monkeypatch.setattr(clean_logs, "LOGS_DIR", str(fake_logs))
    _to_delete, kept = clean_logs.plan_month_cleanup(6)
    assert clean_logs.plan_day_cleanup(kept, 0) == []


def test_missing_logs_dir_is_safe(tmp_path, monkeypatch):
    monkeypatch.setattr(clean_logs, "LOGS_DIR", str(tmp_path / "不存在"))
    assert clean_logs.iter_month_dirs() == []
    to_delete, kept = clean_logs.plan_month_cleanup(6)
    assert to_delete == [] and kept == []


def test_main_default_keep_days_zero_keeps_day_dirs(fake_logs, monkeypatch, capsys):
    """--apply 且缺省 --keep-days 0 时，不应删任何日期目录"""
    monkeypatch.setattr(clean_logs, "LOGS_DIR", str(fake_logs))
    monkeypatch.setattr(sys, "argv", ["clean_logs.py", "--apply", "--keep-months", "99"])

    assert clean_logs.main() == 0

    day_dirs = [p for p in fake_logs.glob("20??-??/20??-??-??") if p.is_dir()]
    assert len(day_dirs) == 8
    assert "保留天数" not in capsys.readouterr().out


def test_main_keep_days_30_deletes_only_days_before_cutoff(fake_logs, monkeypatch, capsys):
    """--keep-days 30 + 固定 today：cutoff 前删，cutoff 当天及之后留"""
    monkeypatch.setattr(clean_logs, "LOGS_DIR", str(fake_logs))
    monkeypatch.setattr(clean_logs, "_today", lambda: _FIXED_TODAY)
    (fake_logs / "2026-10" / "2026-10-25").mkdir()
    monkeypatch.setattr(
        sys,
        "argv",
        ["clean_logs.py", "--apply", "--keep-months", "99", "--keep-days", "30"],
    )

    assert clean_logs.main() == 0

    day_dirs = sorted(p.name for p in fake_logs.glob("20??-??/20??-??-??") if p.is_dir())
    assert day_dirs == ["2026-10-25"]
    assert "保留天数：最近 30 天" in capsys.readouterr().out


def test_dir_size_and_human_size(fake_logs):
    size = clean_logs.dir_size(str(fake_logs / "2026-03"))
    assert size > 0
    assert "B" in clean_logs.human_size(size)
