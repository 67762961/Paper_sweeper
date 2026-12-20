# -*- coding: utf-8 -*-
"""实机测试入口。

用法：
    python tools/realtest.py template_probe
    python tools/realtest.py dev/cases/template_probe.py --account 主账号 --debug-shots all

用例模块提供 ``run(run)``；传入的 ``run`` 是当前 RunSession，用例内用
``run.check(...)`` 记录检查、``run.capture(...)`` 留当前画面。本入口只负责
解析用例、创建运行会话、加载并执行入口，以及收尾的退出码和摘要。
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import inspect
import json
import sys
from pathlib import Path

# 直接以脚本方式运行（python tools/realtest.py）时，sys.path[0] 是 tools/；
# 把仓库根补进来，libs/ 和 tools.render_shots 才能按项目惯例导入。
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from libs.Basic_Lib import TaskStopped  # noqa: E402
from libs.Run_Lib import RunSession  # noqa: E402

CASES_DIR = PROJECT_ROOT / "dev" / "cases"
TASK_NAME = "实机测试"


class CaseError(Exception):
    """用例名/路径不符合要求（退出码 2）。"""


class CaseContractError(CaseError):
    """用例模块缺少可调用的 run(run) 入口（退出码 2）。"""


class CaseLoadError(Exception):
    """用例模块在会话内导入失败（退出码 1）。"""


def resolve_case(spec, *, cases_dir=None):
    """把用例名或显式路径解析成绝对路径。

    无路径、无后缀的参数按 ``dev/cases/<name>.py`` 解析；带路径或带后缀的
    参数按当前目录（绝对路径则按原样）解析，并且必须是存在的 .py 文件。
    """
    raw = str(spec).strip()
    if not raw:
        raise CaseError("用例名不能为空")
    directory = Path(cases_dir) if cases_dir is not None else CASES_DIR
    candidate = Path(raw).expanduser()
    explicit = (
        candidate.is_absolute()
        or "/" in raw
        or "\\" in raw
        or bool(candidate.suffix)
    )
    if not explicit:
        path = directory / f"{raw}.py"
        if not path.is_file():
            raise CaseError(f"找不到用例 {raw}：{path}")
        return path.resolve()

    path = candidate if candidate.is_absolute() else Path.cwd() / candidate
    if path.is_dir():
        raise CaseError(f"用例路径是目录，不是 .py 文件：{path}")
    if not path.exists():
        raise CaseError(f"找不到用例文件：{path}")
    if path.suffix.lower() != ".py":
        raise CaseError(f"用例文件必须是 .py：{path}")
    if not path.is_file():
        raise CaseError(f"用例路径不是普通文件：{path}")
    return path.resolve()


def load_case(path):
    """按路径加载用例模块；导入异常包装成带文件名和原因的 CaseLoadError。"""
    path = Path(path)
    if not path.is_file() or path.suffix.lower() != ".py":
        raise CaseError(f"用例文件必须是存在的 .py 文件：{path}")
    digest = hashlib.sha1(str(path.resolve()).encode("utf-8")).hexdigest()[:12]
    module_name = f"_realtest_case_{digest}"
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise CaseLoadError(f"无法为用例创建导入规格：{path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except TaskStopped:
        sys.modules.pop(module_name, None)
        raise
    except Exception as error:
        sys.modules.pop(module_name, None)
        raise CaseLoadError(
            f"导入用例失败：{path}：{type(error).__name__}: {error}"
        ) from error
    return module


def get_run_entry(module, path):
    """取出并校验用例的 run(run) 入口。"""
    entry = getattr(module, "run", None)
    if not callable(entry):
        raise CaseContractError(f"用例缺少可调用的 run(run) 入口：{path}")
    if inspect.iscoroutinefunction(entry):
        raise CaseContractError(f"用例的 run 入口必须是同步函数：{path}")
    try:
        inspect.signature(entry).bind(None)
    except TypeError as error:
        raise CaseContractError(
            f"用例的 run 入口必须能接收一个 run 参数：{path}（{error}）"
        ) from error
    except ValueError:
        # 少数内建可调用对象取不到签名，交给实际调用时判断。
        pass
    return entry


def _read_meta(run):
    meta_path = getattr(run, "meta_path", None)
    if not meta_path:
        return {}
    try:
        return json.loads(Path(meta_path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def format_summary(run):
    """给终端看的简短收尾摘要；详细的逐项内容仍在运行包的 index.md。"""
    checks = run.checks
    passed = sum(1 for check in checks if check.get("ok"))
    failed = [check for check in checks if not check.get("ok")]
    outcome = run.outcome or "unknown"
    lines = [f"运行结果：{outcome}（通过 {passed}，失败 {len(failed)}）"]
    error = _read_meta(run).get("error")
    if error:
        lines.append(f"错误：{error}")
    for check in failed:
        detail = check.get("detail") or "（无详情）"
        shot = f"截图 #{check['shot']}" if check.get("shot") else "无截图"
        lines.append(f"未通过 {check.get('id', '?')}：{detail}（{shot}）")
    if getattr(run, "run_dir", None):
        lines.append(f"运行包：{run.run_dir}")
    if getattr(run, "report_path", None):
        lines.append(f"报告：{run.report_path}")
    return "\n".join(lines)


def run_case(case_path, *, account=None, shot_mode="off", logs_root=None):
    """执行一个已解析的用例，返回 (退出码, RunSession)。"""
    path = Path(case_path)
    session = RunSession(
        "script",
        path.stem,
        shot_mode=shot_mode,
        task=TASK_NAME,
        account=account,
        logs_root=logs_root,
    )
    code = 1
    try:
        with session as run:
            try:
                module = load_case(path)
                entry = get_run_entry(module, path)
                entry(run)
            except KeyboardInterrupt:
                # Ctrl+C 算中断而不是 error；吞掉后让会话按 stopped 收尾。
                run.mark_stopped()
        outcome = session.outcome
        if outcome in ("completed", "passed"):
            code = 0
        elif outcome == "stopped":
            code = 130
        else:
            code = 1
    except CaseContractError as error:
        code = 2
        print(f"realtest: {error}", file=sys.stderr)
    except TaskStopped:
        code = 130
    except KeyboardInterrupt:
        code = 130
    except Exception as error:
        code = 1
        print(f"realtest: {type(error).__name__}: {error}", file=sys.stderr)
    return code, session


def build_parser():
    parser = argparse.ArgumentParser(
        prog="realtest.py",
        description="运行 dev/cases 下的实机测试用例，并生成统一运行包与报告。",
        epilog="示例：python tools/realtest.py template_probe --account 主账号 --debug-shots all",
    )
    parser.add_argument("case", help="用例名（解析为 dev/cases/<name>.py）或显式 .py 路径")
    parser.add_argument("--account", default=None, help="只设置本次日志的 account 上下文")
    parser.add_argument(
        "--debug-shots",
        choices=("off", "miss", "all"),
        default="off",
        help="只影响本次自动匹配截图，绝不写 state/gui.json（默认 off）",
    )
    return parser


def main(argv=None, *, cases_dir=None, logs_root=None):
    args = build_parser().parse_args(argv)
    try:
        case_path = resolve_case(args.case, cases_dir=cases_dir)
    except CaseError as error:
        print(f"realtest: {error}", file=sys.stderr)
        return 2

    code, session = run_case(
        case_path,
        account=args.account,
        shot_mode=args.debug_shots,
        logs_root=logs_root,
    )
    if getattr(session, "run_dir", None):
        print(format_summary(session))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
