# -*- coding: utf-8 -*-
"""日志目录结构与清理工具的测试。

覆盖 PR6 改动的两处：
1. main._log_stream 的日志目录改为 logs/<YYYY-MM>/<YYYY-MM-DD>/；
2. tools/clean_logs.py 的按月/按天清理计划（只碰形如 YYYY-MM / YYYY-MM-DD 的目录）。
"""

import datetime
import importlib.util
import os
import sys

import numpy as np
import pytest

from conftest import FROZEN_NOW
from app import main

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS_DIR = os.path.join(PROJECT_ROOT, "tools")
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import clean_logs  # noqa: E402


@pytest.fixture(autouse=True)
def _reset_shot_state():
    """截图是模块级全局状态，用例之间必须清干净，句柄也要关掉"""
    from libs import Basic_Lib

    Basic_Lib._SHOT_MODE = "off"
    Basic_Lib._SHOT_DIR = None
    Basic_Lib._SHOT_SAVED = 0
    Basic_Lib._SHOT_INDEX = None
    yield
    if Basic_Lib._SHOT_INDEX is not None:
        Basic_Lib._SHOT_INDEX.close()
        Basic_Lib._SHOT_INDEX = None
    Basic_Lib._SHOT_MODE = "off"


# ------------------------------------------------------- 日志目录分层


def test_log_stream_uses_year_month_day_dirs(tmp_path, monkeypatch, frozen_clock):
    """日志应落在 logs/<YYYY-MM>/<YYYY-MM-DD>/ 下，而不是直接 logs/<YYYY-MM-DD>/"""
    monkeypatch.chdir(tmp_path)
    frozen_clock(main)

    with main._log_stream(None, "console_output") as log_path:
        print("hello")

    expected_dir = os.path.join(
        "logs", FROZEN_NOW.strftime("%Y-%m"), FROZEN_NOW.strftime("%Y-%m-%d")
    )
    assert os.path.dirname(log_path) == expected_dir
    assert os.path.exists(log_path)


def test_log_stream_creates_nested_dirs(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with main._log_stream(None, "single_digui") as log_path:
        print("x")
    assert os.path.isdir(os.path.dirname(log_path))


def test_log_stream_filename_contains_prefix_and_timestamp(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with main._log_stream(None, "console_output") as log_path:
        print("x")
    name = os.path.basename(log_path)
    assert name.startswith("console_output_")
    assert name.endswith(".log")
    # 形如 console_output_2026-10-21_21-30-00.log
    assert name.count("_") >= 3


def test_log_stream_writes_content(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with main._log_stream(None, "console_output") as log_path:
        main.log_main("测试输出", level=0)
    content = open(log_path, encoding="utf-8").read()
    from tools.render_shots import parse_new_log_lines

    records = parse_new_log_lines(content.splitlines())
    assert len(records) == 1
    assert records[0].level == 0
    assert records[0].tag == "MAIN"
    assert records[0].text == "测试输出"


def test_log_stream_restores_stdout_on_error(tmp_path, monkeypatch):
    """任务抛异常时也必须恢复 sys.stdout，否则后续 print 会写进已关闭的文件"""
    monkeypatch.chdir(tmp_path)
    original = sys.stdout

    with pytest.raises(RuntimeError):
        with main._log_stream(None, "console_output"):
            raise RuntimeError("boom")

    assert sys.stdout is original


# ------------------------------------------------------- 截图与日志同进退


def _write_shot_pref(mode):
    """在当前工作目录写一份只含 debug_shots 的 state/gui.json。

    截图档位只认这个文件和 begin_shots(mode=) 参数（PAPER_SHOTS 环境变量已废弃），
    所以用例要先 monkeypatch.chdir 到临时目录，再落这份配置。
    """
    os.makedirs("state", exist_ok=True)
    with open(os.path.join("state", "gui.json"), "w", encoding="utf-8") as handle:
        handle.write('{"debug_shots": "%s"}' % mode)


def test_log_stream_日志放进截图目录(tmp_path, monkeypatch):
    """开了截图档位时，这次 .log 直接进 shots_<stamp>/，日期目录下不再散着 .log"""
    from libs import Basic_Lib

    monkeypatch.chdir(tmp_path)
    _write_shot_pref("all")
    Basic_Lib._SHOT_MODE = "off"

    with main._log_stream(None, "console_output") as log_path:
        print("x")

    shot_dir = os.path.dirname(log_path)
    assert os.path.basename(shot_dir) == "shots_" + os.path.splitext(
        os.path.basename(log_path))[0][-19:], "日志应放在同 stamp 的截图目录里"
    assert os.path.exists(os.path.join(shot_dir, "index.tsv"))
    # 日期目录下只剩这个 shots_*，不再有裸 .log
    siblings = os.listdir(os.path.dirname(shot_dir))
    assert not [n for n in siblings if n.endswith(".log")], "日期目录下不该再散落 .log"
    # begin_shots 收到显式 shot_dir，不该套娃出 shots_x/shots_x
    assert not os.path.isdir(os.path.join(shot_dir, os.path.basename(shot_dir)))


def test_log_stream_收尾只多两行SHOT(tmp_path, monkeypatch):
    """截图明细不进控制台：整场只在收尾多两行 SHOT（汇总 + 指路）"""
    from libs import Basic_Lib

    monkeypatch.chdir(tmp_path)
    _write_shot_pref("all")
    Basic_Lib._SHOT_MODE = "off"

    with main._log_stream(None, "console_output") as log_path:
        main.log_main("干正事", level=0)
        for _ in range(5):
            Basic_Lib._record_shot(np.zeros((20, 30, 3), dtype=np.uint8), "match_model",
                             "./pic/common/确定.png", 0.3, 0.05, True, (1, 1), (10, 10))

    content = open(log_path, encoding="utf-8").read()
    from tools.render_shots import parse_new_log_lines

    records = [record for record in parse_new_log_lines(content.splitlines()) if record.tag == "SHOT"]
    main_records = [record for record in records if not record.is_continuation]
    assert len(main_records) == 2, f"5 张图只该有 2 条收尾，实际 {main_records}"
    assert "本次共保存 5 张" in main_records[0].text
    assert "图文对照已生成" in main_records[1].text
    assert all(not record.text.startswith("#") for record in records), "逐张明细行不该出现在日志里"


def test_log_stream_关闭时不建截图目录(tmp_path, monkeypatch):
    from libs import Basic_Lib

    monkeypatch.chdir(tmp_path)
    _write_shot_pref("off")
    Basic_Lib._SHOT_MODE = "off"

    with main._log_stream(None, "single_digui") as log_path:
        print("x")

    siblings = os.listdir(os.path.dirname(log_path))
    assert not any(name.startswith("shots_") for name in siblings)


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
