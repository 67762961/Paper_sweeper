# -*- coding: utf-8 -*-
"""tools/check_test_counts.py 的回归测试。

守卫本身坏了比数字漂移更糟：解析失败必须报错，不能当 0；
--fix 只能改数字，不能破坏 README 的表格和 CRLF 行尾。
"""

import os
import sys
from types import SimpleNamespace

import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS_DIR = os.path.join(PROJECT_ROOT, "tools")
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import check_test_counts  # noqa: E402


SAMPLE_README = (
    "前言\n"
    "`pytest` 当前收集到 2 个用例：\n"
    "\n"
    "| 文件 | 用例数 | 覆盖内容 |\n"
    "|---|---|---|\n"
    "| `tests/test_a.py` | 1 | 甲 |\n"
    "| `tests/test_b.py` | 1 | 乙 |\n"
    "\n"
    "当前 2 个用例覆盖的都是纯逻辑。\n"
)
SAMPLE_ARCH = "├── tests/   pytest 用例（2 个，纯逻辑不碰窗口）\n"
SAMPLE_COUNTS = {"tests/test_a.py": 1, "tests/test_b.py": 1}


def _read(path):
    with open(path, "r", encoding="utf-8", newline="") as stream:
        return stream.read()


def _write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as stream:
        stream.write(text)


def _use_sample_docs(monkeypatch, tmp_path, readme=SAMPLE_README, arch=SAMPLE_ARCH):
    readme_path = tmp_path / "README.md"
    arch_path = tmp_path / "ARCHITECTURE.md"
    _write(readme_path, readme)
    _write(arch_path, arch)
    monkeypatch.setattr(check_test_counts, "README_PATH", str(readme_path))
    monkeypatch.setattr(check_test_counts, "ARCHITECTURE_PATH", str(arch_path))
    return readme_path, arch_path


def test_parse_collect_output_reads_file_counts():
    assert check_test_counts.parse_collect_output(
        "tests/test_a.py: 2\ntests/test_b.py: 10\n\n"
    ) == {"tests/test_a.py": 2, "tests/test_b.py": 10}


def test_parse_collect_output_normalizes_backslash_paths():
    assert check_test_counts.parse_collect_output("tests\\test_a.py: 2\n") == {
        "tests/test_a.py": 2
    }


def test_parse_collect_output_rejects_unknown_line():
    with pytest.raises(ValueError, match="无法解析"):
        check_test_counts.parse_collect_output("tests/test_a.py: 2\nnot a count\n")


def test_parse_collect_output_rejects_empty_output():
    with pytest.raises(ValueError, match="没有返回"):
        check_test_counts.parse_collect_output("\n")


def test_parse_collect_output_rejects_duplicate_file():
    with pytest.raises(ValueError, match="重复"):
        check_test_counts.parse_collect_output("tests/test_a.py: 2\ntests/test_a.py: 2\n")


def test_parse_readme_table_reads_counts():
    assert check_test_counts.parse_readme_table(SAMPLE_README) == SAMPLE_COUNTS


def test_parse_readme_table_requires_table():
    with pytest.raises(ValueError, match="找不到"):
        check_test_counts.parse_readme_table("当前收集到 2 个用例\n")


def test_parse_readme_table_rejects_duplicate_rows():
    text = SAMPLE_README + "| `tests/test_a.py` | 1 | 重复 |\n"
    with pytest.raises(ValueError, match="重复"):
        check_test_counts.parse_readme_table(text)


def test_check_docs_clean():
    assert check_test_counts.check_docs(SAMPLE_README, SAMPLE_ARCH, SAMPLE_COUNTS) == []


def test_check_docs_reports_changed_missing_and_extra():
    counts = {"tests/test_a.py": 5, "tests/test_b.py": 1, "tests/test_c.py": 3}
    joined = "\n".join(check_test_counts.check_docs(SAMPLE_README, SAMPLE_ARCH, counts))
    assert "tests/test_a.py 用例数不一致：README 1，实际 5" in joined
    assert "README 用例表缺少：tests/test_c.py" in joined
    assert "实际收集到 9" in joined

    joined = "\n".join(
        check_test_counts.check_docs(SAMPLE_README, SAMPLE_ARCH, {"tests/test_a.py": 1})
    )
    assert "README 用例表多出：tests/test_b.py" in joined


def test_check_docs_checks_all_three_totals():
    readme = SAMPLE_README.replace("当前收集到 2 个用例", "当前收集到 8 个用例").replace(
        "当前 2 个用例覆盖", "当前 9 个用例覆盖"
    )
    arch = SAMPLE_ARCH.replace("2 个", "7 个")
    problems = check_test_counts.check_docs(readme, arch, SAMPLE_COUNTS)
    assert len(problems) == 3
    assert any("写的是 8，实际收集到 2" in problem for problem in problems)
    assert any("写的是 9，实际收集到 2" in problem for problem in problems)
    assert any("写的是 7，实际收集到 2" in problem for problem in problems)


def test_fix_docs_replaces_counts_and_totals():
    counts = {"tests/test_a.py": 5, "tests/test_b.py": 7}
    readme, arch = check_test_counts.fix_docs(SAMPLE_README, SAMPLE_ARCH, counts)
    assert "| `tests/test_a.py` | 5 |" in readme
    assert "| `tests/test_b.py` | 7 |" in readme
    assert "当前收集到 12 个用例" in readme
    assert "当前 12 个用例覆盖" in readme
    assert "pytest 用例（12 个，纯逻辑不碰窗口）" in arch
    assert check_test_counts.check_docs(readme, arch, counts) == []


def test_fix_docs_preserves_crlf():
    readme = SAMPLE_README.replace("\n", "\r\n")
    arch = SAMPLE_ARCH.replace("\n", "\r\n")
    new_readme, new_arch = check_test_counts.fix_docs(
        readme, arch, {"tests/test_a.py": 5, "tests/test_b.py": 7}
    )
    assert new_readme.count("\r\n") == readme.count("\r\n")
    assert new_arch.count("\r\n") == arch.count("\r\n")
    assert "\n" not in new_readme.replace("\r\n", "")
    assert "\n" not in new_arch.replace("\r\n", "")


def test_fix_docs_refuses_when_table_and_collection_differ():
    with pytest.raises(ValueError, match="文件集合"):
        check_test_counts.fix_docs(SAMPLE_README, SAMPLE_ARCH, {"tests/test_a.py": 1})


def test_collect_counts_runs_pytest_collect_only(monkeypatch):
    seen = {}

    def fake_run(command, **kwargs):
        seen["command"] = command
        seen["kwargs"] = kwargs
        return SimpleNamespace(returncode=0, stdout="tests/test_a.py: 2\n", stderr="")

    monkeypatch.setattr(check_test_counts.subprocess, "run", fake_run)
    assert check_test_counts.collect_counts() == {"tests/test_a.py": 2}
    assert seen["command"][0] == sys.executable
    assert seen["command"][1:] == ["-m", "pytest", "--collect-only", "-q"]
    assert seen["kwargs"]["cwd"] == check_test_counts.PROJECT_ROOT
    assert seen["kwargs"]["env"]["PYTHONIOENCODING"] == "utf-8"


def test_collect_counts_forces_utf8_when_parent_uses_cp936(monkeypatch):
    """中文 Windows 默认代码页下，中文测试文件名也不能被解成乱码。"""
    monkeypatch.setenv("PYTHONIOENCODING", "cp936")
    counts = check_test_counts.collect_counts()
    assert counts["tests/test_示例_教学用.py"] == 10


def test_collect_counts_reports_failure_output(monkeypatch):
    monkeypatch.setattr(
        check_test_counts.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(
            returncode=2, stdout="collected 0", stderr="ERROR bad"
        ),
    )
    with pytest.raises(check_test_counts.CollectError) as excinfo:
        check_test_counts.collect_counts()
    assert "退出码 2" in str(excinfo.value)
    assert "ERROR bad" in excinfo.value.output


def test_collect_counts_wraps_unparsable_output(monkeypatch):
    monkeypatch.setattr(
        check_test_counts.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="nonsense\n", stderr=""),
    )
    with pytest.raises(check_test_counts.CollectError, match="无法解析"):
        check_test_counts.collect_counts()


def test_main_returns_zero_when_docs_match(monkeypatch, tmp_path, capsys):
    _use_sample_docs(monkeypatch, tmp_path)
    monkeypatch.setattr(check_test_counts, "collect_counts", lambda: dict(SAMPLE_COUNTS))
    assert check_test_counts.main([]) == 0
    assert "一致" in capsys.readouterr().out


def test_main_reports_diff_and_returns_one(monkeypatch, tmp_path, capsys):
    _use_sample_docs(monkeypatch, tmp_path)
    monkeypatch.setattr(
        check_test_counts, "collect_counts", lambda: {"tests/test_a.py": 5, "tests/test_b.py": 1}
    )
    assert check_test_counts.main([]) == 1
    captured = capsys.readouterr()
    assert "不一致" in captured.err
    assert "tests/test_a.py" in captured.err


def test_main_fix_writes_docs_and_keeps_crlf(monkeypatch, tmp_path, capsys):
    readme = SAMPLE_README.replace("\n", "\r\n")
    arch = SAMPLE_ARCH.replace("\n", "\r\n")
    readme_path, arch_path = _use_sample_docs(monkeypatch, tmp_path, readme, arch)
    monkeypatch.setattr(
        check_test_counts, "collect_counts", lambda: {"tests/test_a.py": 5, "tests/test_b.py": 7}
    )
    assert check_test_counts.main(["--fix"]) == 0
    assert "当前收集到 12 个用例" in _read(readme_path)
    assert "pytest 用例（12 个" in _read(arch_path)
    raw = readme_path.read_bytes()
    assert raw.count(b"\r\n") == readme.count("\r\n")
    assert raw.count(b"\n") == raw.count(b"\r\n")
    assert "已按 pytest 收集结果回填" in capsys.readouterr().out


def test_main_prints_collect_error_output(monkeypatch, tmp_path, capsys):
    _use_sample_docs(monkeypatch, tmp_path)

    def boom():
        raise check_test_counts.CollectError("pytest 失败", "RAW OUTPUT")

    monkeypatch.setattr(check_test_counts, "collect_counts", boom)
    assert check_test_counts.main([]) == 1
    captured = capsys.readouterr()
    assert "pytest 失败" in captured.err
    assert "RAW OUTPUT" in captured.err


def test_docs_match_current_collection():
    """真实仓库的 README / ARCHITECTURE 计数必须和 pytest 收集结果一致。"""
    counts = check_test_counts.collect_counts()
    problems = check_test_counts.check_docs(
        _read(check_test_counts.README_PATH),
        _read(check_test_counts.ARCHITECTURE_PATH),
        counts,
    )
    assert problems == [], "文档用例数已漂移：\n" + "\n".join(problems)
