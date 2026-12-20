# -*- coding: utf-8 -*-
"""libs 分层（L0 Log_Lib + 原四层 + L5 Run_Lib）的依赖方向守卫。

只允许上层 import 下层：

- L0 Log_Lib：只依赖标准库，不依赖其它 libs 层
- L1 Basic_Lib：只依赖 Log_Lib
- L2 Device_Lib：只依赖 Basic_Lib / Log_Lib
- L3 Step_Lib：只依赖 Basic_Lib / Device_Lib / Log_Lib
- L4 Task_Lib：只依赖 Basic_Lib / Log_Lib
- L5 Run_Lib：只依赖 Log_Lib / Basic_Lib（渲染器在收尾时延迟 import）

另外守住三件事：
1. 不再存在 libs/Lib.py 门面，任何源码都不得 import 它；
2. libs/__init__.py 不做 re-export（不 import 任何子模块）；
3. 旧的大驼峰函数名不再残留在源码、测试与文档里。
"""

import ast
import importlib
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LIBS_DIR = PROJECT_ROOT / "libs"

# 层 → 允许依赖的层
ALLOWED = {
    "Log_Lib": set(),
    "Basic_Lib": {"Log_Lib"},
    "Device_Lib": {"Basic_Lib", "Log_Lib"},
    "Step_Lib": {"Basic_Lib", "Device_Lib", "Log_Lib"},
    "Task_Lib": {"Basic_Lib", "Log_Lib"},
    "Run_Lib": {"Log_Lib", "Basic_Lib"},
}

# 拆分前的大驼峰函数名（旧名 → 新名），拆分后不应再出现
LEGACY_NAMES = {
    "Img_read_ch": "read_image",
    "Img_write_ch": "write_image",
    "Match_model": "match_model",
    "Find_in_windows_Matchs": "find_match_in_window",
    "Screenshot_window": "screenshot_window",
    "Match_models_in_image": "match_models_in_image",
    "Match_models_in_image_all": "match_models_in_image_all",
    "Match_models_rows": "match_models_rows",
    "Find_in_windows_Range": "find_match_in_window_range",
    "Find_multiple_in_windows_Matchs": "find_multiple_matches_in_window",
    "Move_to_range": "move_to_range",
    "Click": "click",
    "Find_Click_windows": "find_and_click_window",
    "Find_in_screen_Matchs": "find_match_in_screen",
    "Find_Click_screen": "find_and_click_screen",
    "Image_fingerprint": "image_fingerprint",
    "Fingerprint_diff": "fingerprint_diff",
    "Fingerprint_same": "fingerprint_same",
    "find_windows_silent": "find_window",
    "Sleep_print": "wait_and_dismiss",
    "Sleep_print_long": "_long_wait_and_dismiss",
    "Find_windows": "ensure_window",
    "Esc_print": "press_esc",
    "Log_in": "log_in",
    "Itface_Quit": "itface_quit",
    "Itface_Host": "itface_host",
    "Itface_scroll": "itface_scroll",
    "Itface_guild": "itface_guild",
    "Itface_daily": "itface_daily",
    "Itface_explore": "itface_explore",
    "Team_Preset": "team_preset",
    "Sleep_quiet": "sleep_quietly",
    "Scroll_print": "scroll_wheel",
}

SOURCE_DIRS = ("app", "libs", "ui", "tools", "tests")
SOURCE_FILES = ("GUI.py", "build_exe.py", "paths.py")


def _iter_source_files():
    """遍历仓库内的 Python 源码与文档（不含 .venv / .dsh-scratch 等）。"""
    for name in SOURCE_DIRS:
        folder = PROJECT_ROOT / name
        if not folder.is_dir():
            continue
        for path in folder.rglob("*.py"):
            if "__pycache__" in path.parts:
                continue
            yield path
    for name in SOURCE_FILES:
        path = PROJECT_ROOT / name
        if path.is_file():
            yield path
    for path in PROJECT_ROOT.glob("*.md"):
        yield path


def _lib_imports(path):
    """取出某个文件从 libs 包内导入了哪些子模块（只认绝对导入）。"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if len(parts) >= 2 and parts[0] == "libs" and parts[1] in ALLOWED:
                    found.add(parts[1])
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            parts = module.split(".")
            if parts[0] == "libs":
                if len(parts) >= 2 and parts[1] in ALLOWED:
                    found.add(parts[1])
                elif module == "libs":
                    for alias in node.names:
                        if alias.name in ALLOWED:
                            found.add(alias.name)
    return found


@pytest.mark.parametrize("layer", sorted(ALLOWED))
def test_layer_only_imports_lower_layers(layer):
    used = _lib_imports(LIBS_DIR / f"{layer}.py")
    unexpected = used - ALLOWED[layer]
    assert not unexpected, f"{layer} 不应依赖 {sorted(unexpected)}"


def test_no_lib_facade_module():
    assert not (LIBS_DIR / "Lib.py").exists()


def test_nobody_imports_lib_facade():
    offenders = []
    for path in _iter_source_files():
        if path.suffix != ".py":
            continue
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if stripped.startswith(("from libs.Lib ", "from libs.Lib import", "import libs.Lib")):
                offenders.append(f"{path.relative_to(PROJECT_ROOT)}:{lineno}")
            if stripped.startswith("from libs import ") and "Lib" in stripped and "Basic_Lib" not in stripped:
                # 只拦 `from libs import Lib` 这类门面导入
                names = stripped.split("import", 1)[1]
                if any(part.strip() == "Lib" for part in names.split(",")):
                    offenders.append(f"{path.relative_to(PROJECT_ROOT)}:{lineno}")
    assert not offenders, "仍在 import 已删除的 libs.Lib 门面: " + ", ".join(offenders)


def test_package_init_does_not_reexport():
    tree = ast.parse((LIBS_DIR / "__init__.py").read_text(encoding="utf-8"))
    imports = [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]
    assert not imports, "libs/__init__.py 不应 import 子模块（不做 re-export）"


def test_legacy_names_gone_from_sources():
    import re

    pattern = re.compile(
        r"(?<![A-Za-z0-9_])(" + "|".join(sorted(map(re.escape, LEGACY_NAMES), key=len, reverse=True)) + r")(?![A-Za-z0-9_])"
    )
    me = Path(__file__).resolve()
    offenders = []
    for path in _iter_source_files():
        if path.resolve() == me:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for lineno, line in enumerate(text.splitlines(), 1):
            m = pattern.search(line)
            if m:
                offenders.append(f"{path.relative_to(PROJECT_ROOT)}:{lineno} {m.group(1)}→{LEGACY_NAMES[m.group(1)]}")
    assert not offenders, "旧名残留: " + "; ".join(offenders[:20])


def test_public_api_lives_in_expected_layer():
    expected = {
        "Log_Lib": ["display_width", "wrap_text", "format_timestamp", "format_lines", "log", "current_context", "log_context"],
        "Basic_Lib": [
            "click", "match_model", "read_config", "write_config", "power_action",
            "request_stop", "set_shot_sink", "get_shot_sink", "begin_shots",
        ],
        "Device_Lib": ["find_window", "close_emulators", "wait_and_dismiss", "jiejie_read_yield", "find_mumu_manager"],
        "Step_Lib": ["ensure_window", "log_in", "itface_host", "team_preset", "press_esc"],
        "Task_Lib": [
            "run_accounts_task", "run_shared_task", "resolve_shared_accounts",
            "check_lasttime", "load_jiejie_settings",
        ],
        "Run_Lib": ["Tee", "RunSession"],
    }
    for mod_name, names in expected.items():
        mod = importlib.import_module(f"libs.{mod_name}")
        for name in names:
            obj = getattr(mod, name)
            owner = getattr(obj, "__module__", None)
            if owner is not None:
                assert owner == f"libs.{mod_name}", f"{name} 应定义在 libs.{mod_name}，实际 {owner}"


def test_find_window_vs_ensure_window_are_separate():
    """关闭模拟器用的只读 find_window 与会启动游戏的 ensure_window 必须分属两层。"""
    from libs import Device_Lib, Step_Lib

    assert Device_Lib.find_window.__module__ == "libs.Device_Lib"
    assert Step_Lib.ensure_window.__module__ == "libs.Step_Lib"
    assert not hasattr(Device_Lib, "ensure_window")
    assert "log_in" not in Device_Lib.find_window.__code__.co_names
