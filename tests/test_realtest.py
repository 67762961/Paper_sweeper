# -*- coding: utf-8 -*-
"""tools/realtest.py 的用例解析、契约、退出码与隔离测试。"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from tools import realtest


def _write_case(directory, name="probe.py", body="def run(run):\n    run.check('ok', True)\n"):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(body, encoding="utf-8")
    return path


def _read_run(logs_root):
    metas = list(Path(logs_root).rglob("run.json"))
    assert len(metas) == 1
    meta = json.loads(metas[0].read_text(encoding="utf-8"))
    return meta, metas[0].parent


def test_resolve_case_by_name_and_explicit_path(tmp_path, monkeypatch):
    cases = tmp_path / "cases"
    case = _write_case(cases, "probe.py")

    assert realtest.resolve_case("probe", cases_dir=cases) == case.resolve()
    assert realtest.resolve_case(str(case), cases_dir=cases) == case.resolve()

    monkeypatch.chdir(tmp_path)
    assert realtest.resolve_case("cases/probe.py", cases_dir=tmp_path / "unused") == case.resolve()


def test_resolve_case_rejects_missing_non_py_and_directory(tmp_path):
    cases = tmp_path / "cases"
    cases.mkdir()
    with pytest.raises(realtest.CaseError, match="找不到用例"):
        realtest.resolve_case("missing", cases_dir=cases)

    text = tmp_path / "probe.txt"
    text.write_text("x", encoding="utf-8")
    with pytest.raises(realtest.CaseError, match="\\.py"):
        realtest.resolve_case(str(text), cases_dir=cases)

    with pytest.raises(realtest.CaseError, match="目录"):
        realtest.resolve_case(str(cases), cases_dir=cases)


def test_main_missing_case_returns_2_without_starting_session(tmp_path, capsys):
    code = realtest.main(
        ["missing"], cases_dir=tmp_path / "cases", logs_root=tmp_path / "logs"
    )
    captured = capsys.readouterr()
    assert code == 2
    assert "找不到用例" in captured.err
    assert not (tmp_path / "logs").exists()


def test_main_no_run_contract_returns_2(tmp_path, capsys):
    cases = tmp_path / "cases"
    _write_case(cases, "no_run.py", "VALUE = 1\n")

    code = realtest.main(["no_run"], cases_dir=cases, logs_root=tmp_path / "logs")
    captured = capsys.readouterr()

    assert code == 2
    assert "run(run)" in captured.err
    meta, _ = _read_run(tmp_path / "logs")
    assert meta["outcome"] == "error"


def test_run_entry_signature_must_accept_one_argument(tmp_path):
    cases = tmp_path / "cases"
    path = _write_case(cases, "bad_signature.py", "def run():\n    pass\n")
    module = realtest.load_case(path)

    with pytest.raises(realtest.CaseContractError, match="run 参数"):
        realtest.get_run_entry(module, path)


def test_passed_case_sets_account_task_and_default_shot_mode(tmp_path):
    cases = tmp_path / "cases"
    body = '''from libs.Log_Lib import current_context

def run(run):
    ctx = current_context()
    ok = ctx.task == "实机测试" and ctx.account == "主账号" and run.shot_mode == "off"
    run.check("context", ok, detail=f"{ctx.task}/{ctx.account}/{run.shot_mode}")
'''
    _write_case(cases, "context_probe.py", body)

    code = realtest.main(
        ["context_probe", "--account", "主账号"],
        cases_dir=cases,
        logs_root=tmp_path / "logs",
    )

    assert code == 0
    meta, _ = _read_run(tmp_path / "logs")
    assert meta["kind"] == "script"
    assert meta["name"] == "context_probe"
    assert meta["outcome"] == "passed"
    assert meta["checks"][0]["detail"] == "实机测试/主账号/off"


def test_completed_without_checks_returns_0_from_explicit_path(tmp_path):
    cases = tmp_path / "cases"
    path = _write_case(cases, "plain.py", "def run(run):\n    pass\n")

    code = realtest.main([str(path)], cases_dir=cases, logs_root=tmp_path / "logs")

    assert code == 0
    meta, _ = _read_run(tmp_path / "logs")
    assert meta["outcome"] == "completed"
    assert meta["name"] == "plain"


def test_debug_shots_is_this_run_only(tmp_path, monkeypatch):
    import ui.prefs

    prefs_file = tmp_path / "gui.json"
    original = '{"debug_shots": "off", "theme": "light"}\n'
    prefs_file.write_text(original, encoding="utf-8")
    before = prefs_file.stat()
    monkeypatch.setattr(ui.prefs, "PREFS_PATH", str(prefs_file))

    def _forbidden(*args, **kwargs):
        raise AssertionError("realtest 不应写界面偏好")

    monkeypatch.setattr(ui.prefs, "save_prefs", _forbidden)

    cases = tmp_path / "cases"
    body = '''def run(run):
    run.check("shot-mode", run.shot_mode == "all", detail=run.shot_mode)
'''
    _write_case(cases, "shot_probe.py", body)

    code = realtest.main(
        ["shot_probe", "--debug-shots", "all"],
        cases_dir=cases,
        logs_root=tmp_path / "logs",
    )

    assert code == 0
    meta, _ = _read_run(tmp_path / "logs")
    assert meta["checks"][0]["ok"] is True
    assert prefs_file.read_text(encoding="utf-8") == original
    after = prefs_file.stat()
    assert (after.st_size, after.st_mtime_ns) == (before.st_size, before.st_mtime_ns)


def test_failed_check_returns_1_with_detail_and_screenshot(tmp_path, monkeypatch, capsys):
    import libs.Basic_Lib as basic

    monkeypatch.setattr(
        basic,
        "screenshot_window",
        lambda hwnd: np.zeros((12, 16, 3), dtype=np.uint8),
    )
    cases = tmp_path / "cases"
    body = '''def run(run):
    run.check("five_star_fish_visible", False, detail="匹配结果=0.01", hwnd=12345)
'''
    _write_case(cases, "failed_probe.py", body)

    code = realtest.main(
        ["failed_probe"], cases_dir=cases, logs_root=tmp_path / "logs"
    )
    captured = capsys.readouterr()

    assert code == 1
    meta, run_dir = _read_run(tmp_path / "logs")
    assert meta["outcome"] == "failed"
    check = meta["checks"][0]
    assert check["detail"] == "匹配结果=0.01"
    assert check["shot"] == 1
    shots = list(run_dir.glob("*check_fail*"))
    assert len(shots) == 1
    report = (run_dir / "index.md").read_text(encoding="utf-8")
    assert "匹配结果=0.01" in report
    assert shots[0].name in report
    assert "shot-0001" in report
    combined = captured.out + captured.err
    assert "failed" in combined
    assert "匹配结果=0.01" in combined
    assert "截图 #1" in combined


def test_runtime_error_returns_1_and_records_error(tmp_path, capsys):
    cases = tmp_path / "cases"
    _write_case(cases, "error_probe.py", "def run(run):\n    raise RuntimeError('boom')\n")

    code = realtest.main(["error_probe"], cases_dir=cases, logs_root=tmp_path / "logs")
    captured = capsys.readouterr()

    assert code == 1
    meta, _ = _read_run(tmp_path / "logs")
    assert meta["outcome"] == "error"
    assert "RuntimeError: boom" in meta["error"]
    assert "RuntimeError: boom" in captured.out + captured.err


def test_import_failure_returns_1_with_clear_reason(tmp_path, capsys):
    cases = tmp_path / "cases"
    _write_case(cases, "broken_import.py", "raise RuntimeError('import exploded')\n")

    code = realtest.main(["broken_import"], cases_dir=cases, logs_root=tmp_path / "logs")
    captured = capsys.readouterr()

    assert code == 1
    meta, _ = _read_run(tmp_path / "logs")
    assert meta["outcome"] == "error"
    assert "导入用例失败" in meta["error"]
    assert "RuntimeError: import exploded" in meta["error"]
    assert "import exploded" in captured.out + captured.err


@pytest.mark.parametrize(
    "body",
    [
        "from libs.Basic_Lib import TaskStopped\n\ndef run(run):\n    raise TaskStopped('停止')\n",
        "def run(run):\n    raise KeyboardInterrupt\n",
    ],
)
def test_interrupt_returns_130_and_stopped(tmp_path, body):
    cases = tmp_path / "cases"
    _write_case(cases, "interrupt_probe.py", body)

    code = realtest.main(["interrupt_probe"], cases_dir=cases, logs_root=tmp_path / "logs")

    assert code == 130
    meta, _ = _read_run(tmp_path / "logs")
    assert meta["outcome"] == "stopped"


def test_help_exits_zero(capsys):
    with pytest.raises(SystemExit) as excinfo:
        realtest.main(["--help"])
    assert excinfo.value.code == 0
    output = capsys.readouterr().out
    assert "--account" in output
    assert "--debug-shots" in output
