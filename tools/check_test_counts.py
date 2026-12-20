# -*- coding: utf-8 -*-
"""测试用例数校验工具。

以 `python -m pytest --collect-only -q` 的按文件计数为准，
校验 README.md 的用例表、两处 README 总数，以及 ARCHITECTURE.md 的目录树计数。

用法：
    python tools/check_test_counts.py          # 只校验，不一致返回 1
    python tools/check_test_counts.py --fix    # 按实际收集结果回填数字
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
README_PATH = os.path.join(PROJECT_ROOT, "README.md")
ARCHITECTURE_PATH = os.path.join(PROJECT_ROOT, "ARCHITECTURE.md")

TABLE_ROW_RE = re.compile(
    r"^\|\s*`(?P<file>tests/[^`]+\.py)`\s*\|\s*(?P<count>\d+)\s*\|",
    re.MULTILINE,
)
COLLECT_LINE_RE = re.compile(r"^(?P<file>tests[\\/][^:]+\.py): (?P<count>\d+)$")

README_TOTAL_PATTERNS = (
    ("README 的「当前收集到」", re.compile(r"当前收集到 (?P<count>\d+) 个用例")),
    ("README 的「当前 N 个用例覆盖」", re.compile(r"当前 (?P<count>\d+) 个用例覆盖")),
)
ARCHITECTURE_TOTAL_PATTERNS = (
    (
        "ARCHITECTURE 的 tests 目录计数",
        re.compile(r"pytest 用例（(?P<count>\d+) 个，纯逻辑不碰窗口）"),
    ),
)


class CollectError(RuntimeError):
    """pytest --collect-only 失败，或输出无法解析。"""

    def __init__(self, message: str, output: str):
        super().__init__(message)
        self.output = output


def parse_collect_output(output: str) -> dict[str, int]:
    """把 pytest --collect-only -q 的「文件: 数量」输出解析成字典。"""
    counts: dict[str, int] = {}
    for raw_line in output.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = COLLECT_LINE_RE.match(line)
        if not match:
            raise ValueError(f"无法解析 pytest --collect-only 输出：{raw_line!r}")
        path = match.group("file").replace("\\", "/")
        if path in counts:
            raise ValueError(f"pytest --collect-only 输出里重复出现：{path}")
        counts[path] = int(match.group("count"))
    if not counts:
        raise ValueError("pytest --collect-only 没有返回任何按文件计数")
    return counts


def parse_readme_table(text: str) -> dict[str, int]:
    """读取 README.md 里的用例表：文件 -> 用例数。"""
    counts: dict[str, int] = {}
    for match in TABLE_ROW_RE.finditer(text):
        path = match.group("file")
        if path in counts:
            raise ValueError(f"README.md 用例表里重复出现：{path}")
        counts[path] = int(match.group("count"))
    if not counts:
        raise ValueError("README.md 中找不到测试用例表")
    return counts


def _doc_totals(readme_text: str, arch_text: str) -> list[tuple[str, int]]:
    """取出文档里 3 处手写总数（每处必须恰好出现一次）。"""
    totals: list[tuple[str, int]] = []
    for text, patterns in (
        (readme_text, README_TOTAL_PATTERNS),
        (arch_text, ARCHITECTURE_TOTAL_PATTERNS),
    ):
        for label, pattern in patterns:
            matches = list(pattern.finditer(text))
            if len(matches) != 1:
                raise ValueError(f"{label} 的匹配数不是 1（实际 {len(matches)} 处）")
            totals.append((label, int(matches[0].group("count"))))
    return totals


def check_docs(readme_text: str, arch_text: str, counts: dict[str, int]) -> list[str]:
    """对比文档与收集结果，返回差异描述；空列表表示一致。"""
    table = parse_readme_table(readme_text)
    problems: list[str] = []
    for path in sorted(set(counts) - set(table)):
        problems.append(f"README 用例表缺少：{path}（实际收集到 {counts[path]} 个）")
    for path in sorted(set(table) - set(counts)):
        problems.append(f"README 用例表多出：{path}（pytest 没有收集到）")
    for path in sorted(set(counts) & set(table)):
        if table[path] != counts[path]:
            problems.append(f"{path} 用例数不一致：README {table[path]}，实际 {counts[path]}")
    total = sum(counts.values())
    for label, value in _doc_totals(readme_text, arch_text):
        if value != total:
            problems.append(f"{label} 写的是 {value}，实际收集到 {total}")
    return problems


def _replace_doc_totals(
    text: str, patterns: tuple[tuple[str, re.Pattern[str]], ...], total: int
) -> str:
    for label, pattern in patterns:
        matches = list(pattern.finditer(text))
        if len(matches) != 1:
            raise ValueError(f"{label} 的匹配数不是 1（实际 {len(matches)} 处）")
        start, end = matches[0].span("count")
        text = text[:start] + str(total) + text[end:]
    return text


def fix_docs(readme_text: str, arch_text: str, counts: dict[str, int]) -> tuple[str, str]:
    """按收集结果回填 README 表格和三处总数；不改文件，只返回新文本。"""
    table = parse_readme_table(readme_text)
    if set(table) != set(counts):
        raise ValueError("README 用例表的文件集合与 pytest 收集结果不一致，请先手工增删表行")

    pieces: list[str] = []
    last = 0
    for match in TABLE_ROW_RE.finditer(readme_text):
        start, end = match.span("count")
        pieces.append(readme_text[last:start])
        pieces.append(str(counts[match.group("file")]))
        last = end
    pieces.append(readme_text[last:])
    new_readme = "".join(pieces)
    total = sum(counts.values())
    new_readme = _replace_doc_totals(new_readme, README_TOTAL_PATTERNS, total)
    new_arch = _replace_doc_totals(arch_text, ARCHITECTURE_TOTAL_PATTERNS, total)
    return new_readme, new_arch


def _output_of(result: object) -> str:
    stdout = getattr(result, "stdout", "") or ""
    stderr = getattr(result, "stderr", "") or ""
    if stderr:
        return stdout + ("\n" if stdout and not stdout.endswith("\n") else "") + stderr
    return stdout


def collect_counts() -> dict[str, int]:
    """跑 pytest --collect-only -q 并返回按文件的用例数。"""
    command = [sys.executable, "-m", "pytest", "--collect-only", "-q"]
    # 子进程 stdout 默认跟随系统代码页（中文 Windows 是 cp936），这里显式固定为 UTF-8。
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    result = subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
    )
    if result.returncode != 0:
        raise CollectError(
            f"pytest --collect-only 失败（退出码 {result.returncode}）",
            _output_of(result),
        )
    try:
        return parse_collect_output(result.stdout)
    except ValueError as error:
        raise CollectError(f"无法解析 pytest --collect-only 输出：{error}", _output_of(result)) from error


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验 README / ARCHITECTURE 中的 pytest 用例数")
    parser.add_argument("--fix", action="store_true", help="按 pytest 收集结果回填文档里的数字")
    args = parser.parse_args(argv)

    try:
        with open(README_PATH, "r", encoding="utf-8", newline="") as stream:
            readme_text = stream.read()
        with open(ARCHITECTURE_PATH, "r", encoding="utf-8", newline="") as stream:
            arch_text = stream.read()
        counts = collect_counts()
        if args.fix:
            new_readme, new_arch = fix_docs(readme_text, arch_text, counts)
            if new_readme != readme_text:
                with open(README_PATH, "w", encoding="utf-8", newline="") as stream:
                    stream.write(new_readme)
            if new_arch != arch_text:
                with open(ARCHITECTURE_PATH, "w", encoding="utf-8", newline="") as stream:
                    stream.write(new_arch)
            print(f"已按 pytest 收集结果回填：{len(counts)} 个文件，{sum(counts.values())} 个用例。")
            return 0
        problems = check_docs(readme_text, arch_text, counts)
    except (CollectError, ValueError, OSError) as error:
        print(f"检查测试用例数失败：{error}", file=sys.stderr)
        if isinstance(error, CollectError) and error.output:
            print(error.output, file=sys.stderr)
        return 1

    if problems:
        print("测试用例数与 pytest 收集结果不一致：", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        print("可运行 python tools/check_test_counts.py --fix 回填数字。", file=sys.stderr)
        return 1
    print(f"测试用例数与文档一致：{len(counts)} 个文件，{sum(counts.values())} 个用例。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
