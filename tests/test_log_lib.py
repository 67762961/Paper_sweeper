# -*- coding: utf-8 -*-
"""Log_Lib 的列宽、折行、时间戳、格式与上下文测试。"""

import sys
from datetime import datetime

import pytest

from libs import Log_Lib


FIXED_WHEN = datetime(2026, 12, 19, 17, 53, 18, 123456)


@pytest.fixture(autouse=True)
def _clean_log_context():
    """每个用例从空上下文开始，避免 contextvars 跨用例残留。"""
    token = Log_Lib._CONTEXT.set(Log_Lib.LogContext())
    yield
    Log_Lib._CONTEXT.reset(token)


# --------------------------------------------------------------- 显示宽度


def test_display_width_ascii_cjk_fullwidth_and_arrow():
    assert Log_Lib.display_width("abc") == 3
    assert Log_Lib.display_width("中文") == 4
    assert Log_Lib.display_width("ＡＢ") == 4
    assert Log_Lib.display_width("→") == 1
    assert Log_Lib.display_width("a→中") == 4


def test_display_width_zero_width_combining_mark():
    assert Log_Lib.display_width("e\u0301") == 1
    assert Log_Lib.display_width("a\u200db") == 2


# ------------------------------------------------------------------ 折行


def test_wrap_text_prefers_space_boundary_and_keeps_english_words():
    assert Log_Lib.wrap_text("hello world foo bar", 11) == ["hello world", "foo bar"]
    assert Log_Lib.wrap_text("hello world", 20) == ["hello world"]


def test_wrap_text_prefers_chinese_punctuation():
    assert Log_Lib.wrap_text("你好，世界。再见", 8) == ["你好，", "世界。", "再见"]


def test_wrap_text_hard_cuts_when_no_break_point():
    assert Log_Lib.wrap_text("abcdefghij", 3) == ["abc", "def", "ghi", "j"]
    pieces = Log_Lib.wrap_text("中" * 10, 7)
    assert pieces == ["中" * 3, "中" * 3, "中" * 3, "中"]
    assert all(Log_Lib.display_width(piece) <= 7 for piece in pieces)


def test_wrap_text_overwide_english_word_hard_cuts_by_column():
    assert Log_Lib.wrap_text("go abcdefghij", 8) == ["go", "abcdefgh", "ij"]
    assert Log_Lib.wrap_text("go abcdefg", 8) == ["go", "abcdefg"]
    assert Log_Lib.wrap_text("one two three", 8) == ["one two", "three"]


def test_wrap_text_rejects_non_positive_width():
    with pytest.raises(ValueError):
        Log_Lib.wrap_text("abc", 0)


# ------------------------------------------------------------ 时间戳与分数


def test_format_timestamp_uses_first_two_millisecond_digits():
    assert Log_Lib.format_timestamp(FIXED_WHEN) == "1219-17:53:18.12"
    assert len(Log_Lib.format_timestamp(FIXED_WHEN)) == 16


def test_format_timestamp_default_is_well_formed():
    import re

    assert re.fullmatch(r"\d{4}-\d{2}:\d{2}:\d{2}\.\d{2}", Log_Lib.format_timestamp())


# --------------------------------------------------------------- 0 级格式


def test_level0_line_is_85_columns_and_dash_padded():
    line = Log_Lib.format_lines("MAIN", "完整运行流程开始", level=0, when=FIXED_WHEN)[0]
    assert line.startswith("1219-17:53:18.12 MAIN ----- 完整运行流程开始")
    assert Log_Lib.display_width(line) == Log_Lib.LOG_WIDTH == 85
    assert line.endswith("-" * 41)
    assert " " not in line[44:]


def test_level0_text_ending_dash_is_separated_from_padding():
    line = Log_Lib.format_lines("INFO", "abc-", level=0, when=FIXED_WHEN)[0]
    assert Log_Lib.display_width(line) == Log_Lib.LOG_WIDTH == 85
    assert Log_Lib.LEVEL0_PADDING_MARKER in line
    assert line.endswith("-")
    assert line.split(Log_Lib.LEVEL0_PADDING_MARKER, 1)[0].endswith("abc-")


def test_level0_text_width_boundary_and_continuation_indent():
    fits = Log_Lib.format_lines("TASK", "a" * 57, level=0, when=FIXED_WHEN)
    assert len(fits) == 1 and Log_Lib.display_width(fits[0]) == 85

    lines = Log_Lib.format_lines("TASK", "a" * 58, level=0, when=FIXED_WHEN)
    assert len(lines) == 2
    assert lines[1].startswith(" " * Log_Lib.LEVEL0_PREFIX + Log_Lib.CONTINUATION_MARKER + "a")
    assert Log_Lib.display_width(lines[1]) == 85 and lines[1].endswith("-")
    assert all(Log_Lib.display_width(line) == 85 for line in lines)
    assert lines[0].endswith("a")
    assert lines[1].endswith("-")


# --------------------------------------------------------------- 1 级格式


def test_level1_prefix_is_44_columns_and_does_not_pad_tail():
    line = Log_Lib.format_lines(
        "INFO", "检测到进入庭院", level=1, score=0.01,
        task="邮件领取", account="master", when=FIXED_WHEN,
    )[0]
    assert line.startswith("1219-17:53:18.12     INFO 0.010 邮件领取 主 检测到进入庭院")
    prefix = line.split("检测到进入庭院", 1)[0]
    assert Log_Lib.display_width(prefix) == Log_Lib.LEVEL1_PREFIX == 44
    assert Log_Lib.display_width(line) == 44 + Log_Lib.display_width("检测到进入庭院")
    assert not line.endswith("-")


def test_acct_line_uses_full_switch_message():
    line = Log_Lib.format_lines(
        "ACCT", "切换到 master 账号", level=1,
        task="邮件领取", account="master", when=FIXED_WHEN,
    )[0]
    assert line == "1219-17:53:18.12     ACCT ----- 邮件领取 主 切换到 master 账号"


def test_task_slot_pads_short_name_with_fullwidth_spaces():
    line = Log_Lib.format_lines(
        "INFO", "x", level=1, task="真蛇", account="slaves", when=FIXED_WHEN,
    )[0]
    assert "真蛇\u3000\u3000 副 " in line
    assert Log_Lib.display_width(line.split("x", 1)[0]) == 44


def test_other_account_names_are_truncated_to_two_display_columns():
    line = Log_Lib.format_lines(
        "ACCT", "切换到 主号 账号", level=1, task="邮件领取", account="主号",
        when=FIXED_WHEN,
    )[0]
    assert line.startswith("1219-17:53:18.12     ACCT ----- 邮件领取 主 切换到 主号 账号")
    assert Log_Lib.display_width(line.split("切换到", 1)[0]) == 44


def test_level1_text_width_boundary_and_continuation_indent():
    fits = Log_Lib.format_lines(
        "INFO", "a" * 41, level=1, task="邮件领取", account="master", when=FIXED_WHEN,
    )
    assert len(fits) == 1 and Log_Lib.display_width(fits[0]) == 85

    lines = Log_Lib.format_lines(
        "INFO", "a" * 42, level=1, task="邮件领取", account="master", when=FIXED_WHEN,
    )
    assert len(lines) == 2
    assert lines[1] == " " * Log_Lib.LEVEL1_PREFIX + Log_Lib.CONTINUATION_MARKER + "a"
    assert all(Log_Lib.display_width(line) <= 85 for line in lines)


def test_newline_starts_new_line_with_continuation_indent():
    zero = Log_Lib.format_lines("TASK", "第一行\n第二行", level=0, when=FIXED_WHEN)
    assert len(zero) == 2
    assert zero[1].startswith(" " * Log_Lib.LEVEL0_PREFIX + Log_Lib.CONTINUATION_MARKER + "第二行")
    assert all(Log_Lib.display_width(line) == 85 for line in zero)
    assert zero[0].endswith("-") and zero[1].endswith("-")

    one = Log_Lib.format_lines(
        "INFO", "第一行\n第二行", level=1,
        task="邮件领取", account="master", when=FIXED_WHEN,
    )
    assert len(one) == 2
    assert one[1] == " " * Log_Lib.LEVEL1_PREFIX + Log_Lib.CONTINUATION_MARKER + "第二行"
    assert Log_Lib.display_width(one[1]) == 44 + Log_Lib.display_width("第二行")


def test_score_is_formatted_to_three_decimals():
    line = Log_Lib.format_lines(
        "INFO", "x", level=1, score=0.01, task="邮件领取", account="master",
        when=FIXED_WHEN,
    )[0]
    assert " INFO 0.010 " in line


@pytest.mark.parametrize(
    "score",
    [None, float("nan"), float("inf"), float("-inf"), -0.001, 1.001, 10, -1, "not-a-number"],
)
def test_invalid_score_degrades_to_placeholder(score):
    line = Log_Lib.format_lines(
        "INFO", "x", level=1, score=score, task="邮件领取", account="master",
        when=FIXED_WHEN,
    )[0]
    assert line.startswith("1219-17:53:18.12     INFO ----- 邮件领取 主 x")
    assert Log_Lib.display_width(line) == Log_Lib.LEVEL1_PREFIX + 1

    zero_line = Log_Lib.format_lines("INFO", "x", level=0, score=score, when=FIXED_WHEN)[0]
    assert " INFO ----- x" in zero_line
    assert Log_Lib.display_width(zero_line) == Log_Lib.LOG_WIDTH


@pytest.mark.parametrize("score,token", [(0.0, "0.000"), (1.0, "1.000"), (-0.0, "0.000")])
def test_score_accepts_zero_and_one_boundaries(score, token):
    line = Log_Lib.format_lines(
        "INFO", "x", level=1, score=score, task="邮件领取", account="master",
        when=FIXED_WHEN,
    )[0]
    assert f" INFO {token} " in line


# ------------------------------------------------------- 参数校验与上下文


@pytest.mark.parametrize("task,account", [(None, "master"), ("邮件领取", None), ("", "master")])
def test_level1_requires_task_and_account(task, account):
    with pytest.raises(Log_Lib.LogContextError):
        Log_Lib.format_lines("INFO", "x", level=1, task=task, account=account, when=FIXED_WHEN)


def test_invalid_tag_level_and_overwide_task_raise():
    with pytest.raises(ValueError):
        Log_Lib.format_lines("ERROR", "x", level=0, when=FIXED_WHEN)
    with pytest.raises(ValueError):
        Log_Lib.format_lines("INFO", "x", level=2, when=FIXED_WHEN)
    with pytest.raises(Log_Lib.LogContextError):
        Log_Lib.format_lines(
            "INFO", "x", level=1, task="太长的任务名字", account="master",
            when=FIXED_WHEN,
        )


def test_context_merges_nested_fields_and_restores_on_exception():
    assert Log_Lib.current_context() == Log_Lib.LogContext()
    with Log_Lib.log_context(task="邮件领取"):
        assert Log_Lib.current_context() == Log_Lib.LogContext(task="邮件领取")
        with Log_Lib.log_context(account="master"):
            assert Log_Lib.current_context() == Log_Lib.LogContext("邮件领取", "master")
        assert Log_Lib.current_context() == Log_Lib.LogContext(task="邮件领取")

        with pytest.raises(RuntimeError):
            with Log_Lib.log_context(account="slaves"):
                raise RuntimeError("boom")
        assert Log_Lib.current_context() == Log_Lib.LogContext(task="邮件领取")
    assert Log_Lib.current_context() == Log_Lib.LogContext()


# --------------------------------------------------------------- log 出口


def test_log_defaults_to_level1_and_requires_context(capsys):
    with pytest.raises(Log_Lib.LogContextError):
        Log_Lib.log_info("没有上下文")
    assert capsys.readouterr().out == ""


def test_log_fallback_level0_emits_level0_without_context(capsys):
    Log_Lib.log_info("公共兜底", fallback_level0=True)
    line = capsys.readouterr().out.rstrip("\n")
    assert " INFO ----- 公共兜底" in line
    assert "     INFO" not in line
    assert Log_Lib.display_width(line) == 85


def test_log_fallback_level0_with_task_only_degrades(capsys):
    """共享任务只设 task 时，公共库兜底也不能因缺 account 再抛错。"""
    with Log_Lib.log_context(task="寮三十"):
        Log_Lib.log_wait("等待1秒钟", fallback_level0=True)
    line = capsys.readouterr().out.rstrip("\n")
    assert " WAIT ----- 等待1秒钟" in line
    assert "寮三十" not in line


def test_log_fallback_level0_keeps_level1_when_context_complete(capsys):
    with Log_Lib.log_context(task="邮件领取", account="master"):
        Log_Lib.log_info("有上下文", fallback_level0=True)
    line = capsys.readouterr().out.rstrip("\n")
    assert "     INFO ----- 邮件领取 主 有上下文" in line


def test_log_explicit_level0_does_not_need_context(capsys):
    Log_Lib.log_main("开始", level=0)
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 1
    assert " MAIN ----- 开始" in lines[0]
    assert Log_Lib.display_width(lines[0]) == 85


def test_log_does_not_raise_when_stdout_is_none(monkeypatch):
    """打包版 console=False 时 sys.stdout 为 None，写日志不能反过来打断界面。"""
    monkeypatch.setattr(sys, "stdout", None)
    Log_Lib.log_main("没有控制台", level=0)


def test_append_crash_log_writes_timestamped_line(tmp_path, monkeypatch):
    path = tmp_path / "logs" / "app_crash.log"
    monkeypatch.setattr(Log_Lib, "CRASH_LOG_PATH", str(path))
    assert Log_Lib.append_crash_log("界面侧异常") is True
    text = path.read_text(encoding="utf-8")
    assert text.endswith(" - CRITICAL - 界面侧异常\n")
    assert len(text.splitlines()) == 1


def test_append_crash_log_returns_false_when_unwritable(tmp_path, monkeypatch):
    blocker = tmp_path / "blocker"
    blocker.write_text("不是目录", encoding="utf-8")
    monkeypatch.setattr(Log_Lib, "CRASH_LOG_PATH", str(blocker / "app_crash.log"))
    assert Log_Lib.append_crash_log("写不进去") is False


def test_log_eror_persist_writes_file_and_level0_stdout(tmp_path, monkeypatch, capsys):
    path = tmp_path / "app_crash.log"
    monkeypatch.setattr(Log_Lib, "CRASH_LOG_PATH", str(path))
    Log_Lib.log_eror_persist("界面异常")
    assert " - CRITICAL - 界面异常\n" in path.read_text(encoding="utf-8")
    line = capsys.readouterr().out.rstrip("\n")
    assert " EROR ----- 界面异常" in line
    assert Log_Lib.display_width(line) == 85


def test_log_eror_persist_crash_text_keeps_traceback_out_of_stdout(tmp_path, monkeypatch, capsys):
    path = tmp_path / "app_crash.log"
    monkeypatch.setattr(Log_Lib, "CRASH_LOG_PATH", str(path))
    full = '摘要\nTraceback (most recent call last):\n  File "x.py", line 1\n    raise RuntimeError("boom")'
    Log_Lib.log_eror_persist("摘要", crash_text=full)
    assert path.read_text(encoding="utf-8").endswith(" - CRITICAL - " + full + "\n")

    out = capsys.readouterr().out
    lines = out.splitlines()
    assert len(lines) == 1
    assert " EROR ----- 摘要" in lines[0]
    assert Log_Lib.display_width(lines[0]) == 85
    assert "Traceback" not in out and "raise RuntimeError" not in out


def test_log_writes_context_prefixed_line_to_stdout(capsys):
    with Log_Lib.log_context(task="邮件领取", account="master"):
        Log_Lib.log_info("检测到进入庭院", score=0.01)
    out = capsys.readouterr().out
    assert out.endswith("\n")
    line = out.rstrip("\n")
    assert "     INFO 0.010 邮件领取 主 检测到进入庭院" in line
    assert Log_Lib.display_width(line) == 44 + Log_Lib.display_width("检测到进入庭院")


def test_log_wraps_long_text_with_continuation_indent(capsys):
    with Log_Lib.log_context(task="邮件领取", account="master"):
        Log_Lib.log_info("a" * 42)
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 2
    assert lines[1] == " " * 44 + Log_Lib.CONTINUATION_MARKER + "a"


def test_all_tag_wrappers_default_to_level1():
    import inspect

    for name in (
        "log_main", "log_task", "log_step", "log_info", "log_wait", "log_skip",
        "log_time", "log_move", "log_quit", "log_shot", "log_eror", "log_acct",
    ):
        params = inspect.signature(getattr(Log_Lib, name)).parameters
        assert params["level"].default == 1
        assert params["fallback_level0"].default is False
