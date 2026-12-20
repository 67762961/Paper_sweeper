"""日志基础层（L0）：显示宽度、折行、时间戳、行格式与 task/account 上下文。

只依赖标准库，不 import 项目内任何模块；上层公共库与任务模块都可以依赖它。
运行期日志写盘由 app.main 的 _log_stream / Tee 负责，log() 只向 sys.stdout 输出；
界面侧（_log_stream 之外）的异常由 append_crash_log / log_eror_persist 直接落盘。
"""

from __future__ import annotations

import math
import os
import sys
import threading
import unicodedata
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import datetime
from typing import Iterator


LOG_WIDTH = 85
LEVEL0_PREFIX = 28
LEVEL1_PREFIX = 44
LEVEL0_TEXT_WIDTH = LOG_WIDTH - LEVEL0_PREFIX
LEVEL1_TEXT_WIDTH = LOG_WIDTH - LEVEL1_PREFIX
LEVEL0_PADDING_MARKER = "\u2060"
CONTINUATION_MARKER = "\u2062"
TEXT_SUGGESTED = 40

VALID_TAGS = {
    "MAIN", "TASK", "STEP", "INFO", "WAIT", "SKIP",
    "TIME", "MOVE", "QUIT", "SHOT", "EROR", "ACCT",
}

# 这些标点之后是优先断行点；空格单独处理（断在空格之前，不留行尾空格）。
_BREAK_AFTER = frozenset(",，.。;；:：!?！？、")
_LOG_LOCK = threading.RLock()
# 规范约定的账号简称；其余账号按显示宽度取前 2 列。
_ACCOUNT_SHORT_NAMES = {"master": "主", "slaves": "副"}
# 界面侧异常日志（与 GUI.LOG_DIR 保持同一口径：相对当前工作目录，打包后即 exe 目录）。
CRASH_LOG_PATH = os.path.join(os.getcwd(), "logs", "app_crash.log")


class LogContextError(ValueError):
    """1 级日志缺少或无法容纳 task/account 上下文。"""


@dataclass(frozen=True)
class LogContext:
    """当前日志上下文的一份不可变快照。"""

    task: str | None = None
    account: str | None = None


_CONTEXT: ContextVar[LogContext] = ContextVar(
    "paper_sweeper_log_context", default=LogContext()
)


def _char_width(ch: str) -> int:
    """单个字符的显示列数：零宽组合字符 0，宽/全角 2，其余 1。"""
    if unicodedata.combining(ch):
        return 0
    if unicodedata.category(ch) in {"Mn", "Me", "Cf"}:
        return 0
    return 2 if unicodedata.east_asian_width(ch) in {"W", "F"} else 1


def display_width(text: str) -> int:
    """按终端显示列计算字符串宽度（不是 len）。"""
    return sum(_char_width(ch) for ch in text)


def _wrap_paragraph(text: str, width: int) -> list[str]:
    """对不含换行符的一段文本按显示列折行。"""
    if not text:
        return [""]
    lines: list[str] = []
    rest = text
    while rest:
        if display_width(rest) <= width:
            lines.append(rest)
            break

        used = 0
        end = 0
        candidate = 0
        for index, ch in enumerate(rest):
            ch_width = _char_width(ch)
            if used + ch_width > width:
                # 当前字符是空格时不把它算进本行，正好可在它前面断行。
                if ch == " " and used:
                    candidate = index
                break
            used += ch_width
            end = index + 1
            if ch == " ":
                candidate = index
            elif ch in _BREAK_AFTER:
                candidate = end

        if candidate:
            cut = candidate
        elif end:
            cut = end
        else:
            # 单个宽字符比 width 还大时也要前进，避免死循环。
            cut = 1

        piece = rest[:cut].rstrip(" ")
        if piece:
            lines.append(piece)
        rest = rest[cut:].lstrip(" ")
    return lines or [""]


def wrap_text(text: str, width: int) -> list[str]:
    """把 text 折成每段显示宽不超过 width 的列表。

    优先在空格、逗号、句号等标点后断，避免拆开英文单词；没有断点再按显示列硬切。
    文本里的换行符会当作段落边界。width 必须为正整数。
    """
    if width <= 0:
        raise ValueError("width 必须为正整数")
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    if "\n" not in normalized:
        return _wrap_paragraph(normalized, width)
    lines: list[str] = []
    for paragraph in normalized.split("\n"):
        lines.extend(_wrap_paragraph(paragraph, width))
    return lines


def format_timestamp(when: datetime | None = None) -> str:
    """格式化行首时间戳：MMDD-HH:MM:SS.hh（毫秒取前两位，共 16 列）。"""
    current = when if when is not None else datetime.now()
    return current.strftime("%m%d-%H:%M:%S") + f".{current.microsecond // 10000:02d}"


def _safe_score(score: float | None) -> str:
    """把分数格式化为固定 5 列；缺失、非法或越界值降级为 -----，不让日志反过来打断任务。"""
    if score is None:
        return "-----"
    try:
        value = float(score)
    except (TypeError, ValueError):
        return "-----"
    if not math.isfinite(value) or not 0.0 <= value <= 1.0:
        return "-----"
    if value == 0:
        value = 0.0  # 避免 -0.0 格式化成占 6 列的 "-0.000"
    field = f"{value:.3f}"
    if display_width(field) != 5:
        return "-----"
    return field


def _format_task(task: str | None) -> str:
    """把 task 补成 8 列，短于 4 个汉字时用全角空格补齐。"""
    if not task:
        raise LogContextError("1 级日志缺少 task 上下文")
    width = display_width(task)
    if width > 8:
        raise LogContextError(f"task 上下文超过 8 显示列：{task!r}")
    padding = 8 - width
    return task + "　" * (padding // 2) + (" " if padding % 2 else "")


def _format_account(account: str | None) -> str:
    """account 槽占 2 显示列：master→主、slaves→副，其他账号按列宽截取。"""
    if not account:
        raise LogContextError("1 级日志缺少 account 上下文")
    if account in _ACCOUNT_SHORT_NAMES:
        short = _ACCOUNT_SHORT_NAMES[account]
    else:
        short = ""
        for char in account:
            if display_width(short + char) > 2:
                break
            short += char
    width = display_width(short)
    return short + " " * (2 - width)


def format_lines(
    tag: str,
    text: str,
    *,
    level: int,
    score: float | None = None,
    task: str | None = None,
    account: str | None = None,
    when: datetime | None = None,
) -> list[str]:
    """按 85 列规范把一条日志格式化成若干行（不含行尾换行符）。

    建议 text 不超过 40 显示列（1 级硬上限 41 列；0 级消息格 57 列，行尾用 - 补到 85 列）。
    0 级不设 task/account 槽；1 级必须提供 task 与 account，缺一即抛 LogContextError。
    超长 text 按显示宽折行，续行补空格到该级消息起始列并带零宽续行标记。
    """
    if tag not in VALID_TAGS:
        raise ValueError(f"未知日志标签：{tag!r}")
    if isinstance(level, bool) or level not in (0, 1):
        raise ValueError(f"日志 level 只能是 0 或 1，实际为 {level!r}")
    if not isinstance(text, str):
        raise TypeError("日志 text 必须是字符串")

    timestamp = format_timestamp(when)
    score_field = _safe_score(score)
    if level == 0:
        prefix = f"{timestamp} {tag} {score_field} "
        text_width = LEVEL0_TEXT_WIDTH
    else:
        if not task or not account:
            raise LogContextError("1 级日志必须提供 task 和 account 上下文")
        task_field = _format_task(task)
        account_field = _format_account(account)
        prefix = (
            f"{timestamp}     {tag} {score_field} "
            f"{task_field} {account_field} "
        )
        text_width = LEVEL1_TEXT_WIDTH

    lines: list[str] = []
    for index, segment in enumerate(wrap_text(text, text_width)):
        if index == 0:
            line = prefix + segment
        else:
            indent = " " * (LEVEL0_PREFIX if level == 0 else LEVEL1_PREFIX)
            line = indent + CONTINUATION_MARKER + segment
        if level == 0:
            # 正文以 - 结尾时与行尾补位粘连，插入零宽标记让读取端只去掉补位。
            if segment.endswith("-"):
                line += LEVEL0_PADDING_MARKER
            line += "-" * (LOG_WIDTH - display_width(line))
        lines.append(line)
    return lines


def append_crash_log(text: str) -> bool:
    """把一条界面侧异常追加到 CRASH_LOG_PATH；目录不可写时返回 False，不抛异常。"""
    try:
        directory = os.path.dirname(CRASH_LOG_PATH)
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(CRASH_LOG_PATH, "a", encoding="utf-8") as handle:
            handle.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} - CRITICAL - {text}\n")
        return True
    except Exception:
        return False


def log(
    tag: str,
    text: str,
    *,
    level: int = 1,
    score: float | None = None,
    fallback_level0: bool = False,
) -> None:
    """向 sys.stdout 写一条新格式日志；默认 1 级，只有显式 level=0 才走 0 级。

    建议 text 不超过 40 显示列（1 级硬上限 41 列；0 级消息格 57 列，行尾用 - 补到 85 列）。
    1 级从 contextvars 读取 task/account，缺失默认抛 LogContextError；
    公共库的兜底分支可显式传 fallback_level0=True，此时改按 0 级输出，不静默吞掉日志。
    """
    if isinstance(level, bool) or level not in (0, 1):
        raise ValueError(f"日志 level 只能是 0 或 1，实际为 {level!r}")
    if level == 1:
        context = current_context()
        if fallback_level0 and (not context.task or not context.account):
            lines = format_lines(tag, text, level=0, score=score)
        else:
            lines = format_lines(
                tag,
                text,
                level=1,
                score=score,
                task=context.task,
                account=context.account,
            )
    else:
        lines = format_lines(tag, text, level=0, score=score)
    with _LOG_LOCK:
        stream = sys.stdout
        if stream is None:
            # 打包版 console=False 时 sys.stdout 可能为 None，不能因为写日志反而打断界面
            return
        stream.write("\n".join(lines) + "\n")


def log_eror_persist(text: str, *, level: int = 0, crash_text: str | None = None) -> None:
    """界面侧异常：先落 app_crash.log，再按新格式输出 EROR 行。

    crash_text 提供时写到崩溃日志的是它（可保留完整多行堆栈），控制台只输出单行 text；
    不传时 text 同时落盘并输出，保持旧调用行为。
    只用于 _log_stream 之外的路径（它们往 stdout 写不会进当次 .log），
    不要用于任务运行中的日志，否则会同时写进运行日志和崩溃日志。
    """
    append_crash_log(text if crash_text is None else crash_text)
    log("EROR", text, level=level)


def current_context() -> LogContext:
    """返回当前上下文快照；未设置时为空的 LogContext。"""
    return _CONTEXT.get()


@contextmanager
def log_context(
    *,
    task: str | None = None,
    account: str | None = None,
) -> Iterator[LogContext]:
    """在当前上下文上合并 task/account；退出（含异常）时用 Token 原样恢复。"""
    previous = _CONTEXT.get()
    current = LogContext(
        task=previous.task if task is None else task,
        account=previous.account if account is None else account,
    )
    token = _CONTEXT.set(current)
    try:
        yield current
    finally:
        _CONTEXT.reset(token)


def log_main(text: str, *, level: int = 1, score: float | None = None, fallback_level0: bool = False) -> None:
    log("MAIN", text, level=level, score=score, fallback_level0=fallback_level0)


def log_task(text: str, *, level: int = 1, score: float | None = None, fallback_level0: bool = False) -> None:
    log("TASK", text, level=level, score=score, fallback_level0=fallback_level0)


def log_step(text: str, *, level: int = 1, score: float | None = None, fallback_level0: bool = False) -> None:
    log("STEP", text, level=level, score=score, fallback_level0=fallback_level0)


def log_info(text: str, *, level: int = 1, score: float | None = None, fallback_level0: bool = False) -> None:
    log("INFO", text, level=level, score=score, fallback_level0=fallback_level0)


def log_wait(text: str, *, level: int = 1, score: float | None = None, fallback_level0: bool = False) -> None:
    log("WAIT", text, level=level, score=score, fallback_level0=fallback_level0)


def log_skip(text: str, *, level: int = 1, score: float | None = None, fallback_level0: bool = False) -> None:
    log("SKIP", text, level=level, score=score, fallback_level0=fallback_level0)


def log_time(text: str, *, level: int = 1, score: float | None = None, fallback_level0: bool = False) -> None:
    log("TIME", text, level=level, score=score, fallback_level0=fallback_level0)


def log_move(text: str, *, level: int = 1, score: float | None = None, fallback_level0: bool = False) -> None:
    log("MOVE", text, level=level, score=score, fallback_level0=fallback_level0)


def log_quit(text: str, *, level: int = 1, score: float | None = None, fallback_level0: bool = False) -> None:
    log("QUIT", text, level=level, score=score, fallback_level0=fallback_level0)


def log_shot(text: str, *, level: int = 1, score: float | None = None, fallback_level0: bool = False) -> None:
    log("SHOT", text, level=level, score=score, fallback_level0=fallback_level0)


def log_eror(text: str, *, level: int = 1, score: float | None = None, fallback_level0: bool = False) -> None:
    log("EROR", text, level=level, score=score, fallback_level0=fallback_level0)


def log_acct(text: str, *, level: int = 1, score: float | None = None, fallback_level0: bool = False) -> None:
    log("ACCT", text, level=level, score=score, fallback_level0=fallback_level0)


__all__ = [
    "LOG_WIDTH",
    "LEVEL0_PREFIX",
    "LEVEL1_PREFIX",
    "LEVEL0_TEXT_WIDTH",
    "LEVEL1_TEXT_WIDTH",
    "LEVEL0_PADDING_MARKER",
    "CONTINUATION_MARKER",
    "TEXT_SUGGESTED",
    "VALID_TAGS",
    "CRASH_LOG_PATH",
    "LogContext",
    "LogContextError",
    "display_width",
    "wrap_text",
    "format_timestamp",
    "format_lines",
    "append_crash_log",
    "log",
    "log_eror_persist",
    "current_context",
    "log_context",
    "log_main",
    "log_task",
    "log_step",
    "log_info",
    "log_wait",
    "log_skip",
    "log_time",
    "log_move",
    "log_quit",
    "log_shot",
    "log_eror",
    "log_acct",
]
