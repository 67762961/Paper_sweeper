# -*- coding: utf-8 -*-
"""build_exe.py —— 使用 PyInstaller 把 GUI.py 打包为单文件 GUI.exe

产物直接输出到项目根目录（不经过 dist/），与 pic/、config/ 同级，打包完即可运行。

用法（在任意目录执行均可，脚本会自动切到项目根目录）：
    python build_exe.py            # 打包，产物输出到项目根目录 GUI.exe
    python build_exe.py --fresh    # 先删除构建缓存与残留产物，做全新构建

说明：
- 打包配置来自项目根目录的 GUI.spec（onefile、无控制台窗口），通过 --distpath 指定输出位置。
- PyInstaller 的中间产物（分析结果、依赖拷贝）默认写到源码树的 build/ 目录，
  会污染根目录；本脚本通过 --workpath 统一改写到收容所 .agent-scratch/build-tmp/pyinstaller/，
  该目录已被 .gitignore 忽略，可随时整体删除。
- pic/ 与 config/ 属于运行期外部资源，不打进 exe；exe 需要和它们放在同一目录下运行。
- ui/window.py 会 import runtime，因此打包前若缺少 runtime.py 会自动生成最小版本（stop_thread = False）。
- 若根目录 GUI.exe 正在运行会被系统锁定，脚本会在打包前直接报错提示，避免打包到一半失败。
"""

import argparse
import importlib.util
import os
import shutil
import subprocess
import sys
import time

# 项目根目录（本脚本所在目录），也是 exe 的最终输出位置
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
SPEC_FILE = "GUI.spec"  # PyInstaller 打包配置
ENTRY_FILE = "GUI.py"  # 打包入口
APP_NAME = "GUI"  # 产物名，与 GUI.spec 中的 name 保持一致
MIN_PYTHON = (3, 11)  # 项目要求 Python 3.11+
# 运行期开关模块。PR7 起从 config.py 改名为 runtime.py：
# 原先 config.py 与 config/ 目录同名，`import config` 的解析依赖「目录里没有
# __init__.py」这一隐含前提，一旦有人往 config/ 加 __init__.py 就会变成包导入，
# stop_thread 直接失效且没有任何报错。改名后彻底消除这个阴影。
RUNTIME_PY = "runtime.py"
# 旧名字，仅用于提示用户改名（不再生成）
LEGACY_CONFIG_PY = "config.py"

# 构建中间产物目录：放到收容所里，避免 PyInstaller 在源码树里建 build/
SCRATCH_DIR = os.path.join(PROJECT_ROOT, ".agent-scratch", "build-tmp", "pyinstaller")
WORK_PATH = os.path.join(SCRATCH_DIR, "work")
DIST_PATH = os.path.join(SCRATCH_DIR, "dist")

# 缺少 runtime.py 时自动生成的最小内容（ui/window.py 与 libs/Basic_Lib.py 只依赖 stop_thread）
DEFAULT_RUNTIME_PY = '''# -*- coding: utf-8 -*-
"""项目级运行时开关（由 build_exe.py 自动生成的最小内容）。

ui/window.py 与 libs/Basic_Lib.py 通过 runtime.stop_thread 控制任务线程，后续需要额外开关时在此文件追加。
"""

stop_thread = False
'''


def log(message):
    """统一格式的构建日志"""
    print(f"BUILD- {message}", flush=True)


def fail(message):
    """打印错误并退出"""
    print(f"BUILD- 失败: {message}", flush=True)
    sys.exit(1)


def target_exe():
    """打包产物路径：项目根目录下的 GUI.exe"""
    return os.path.join(PROJECT_ROOT, f"{APP_NAME}.exe")


def check_environment():
    """检查 Python 版本、平台与 PyInstaller 是否可用"""
    log("STEP 1/4 检查构建环境")

    if os.name != "nt":
        fail("本项目依赖 Win32 窗口控制，只能在 Windows 上打包")

    if sys.version_info[:2] < MIN_PYTHON:
        fail(
            f"需要 Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]}+，"
            f"当前为 {sys.version_info.major}.{sys.version_info.minor}"
        )

    for name in (SPEC_FILE, ENTRY_FILE):
        if not os.path.exists(os.path.join(PROJECT_ROOT, name)):
            fail(f"缺少 {name}，请确认脚本位于项目根目录")

    if importlib.util.find_spec("PyInstaller") is None:
        fail("未安装 PyInstaller，请先执行: pip install -r requirements.txt")

    # 界面依赖自检：qfluentwidgets 由动态导入，缺失时打包出的 exe 会启动即崩
    for module in ("qfluentwidgets", "qframelesswindow"):
        if importlib.util.find_spec(module) is None:
            fail(f"缺少界面依赖 {module}，请先执行: pip install -r requirements.txt")

    if os.path.basename(sys.executable).lower() == "pythonw.exe":
        log("提示: 当前用 pythonw.exe 运行，构建输出不可见，建议改用 python.exe")

    log(f"INFO- Python {sys.version.split()[0]} | {sys.executable}")


def ensure_runtime_py():
    """确保存在 runtime.py：缺失时生成最小版本，否则打包出的 exe 启动即报 ModuleNotFoundError"""
    log("STEP 2/4 检查本地运行期开关 runtime.py")
    runtime_path = os.path.join(PROJECT_ROOT, RUNTIME_PY)

    # 旧名字存在时提示一下（不自动改，避免动用户文件）
    legacy_path = os.path.join(PROJECT_ROOT, LEGACY_CONFIG_PY)
    if os.path.exists(legacy_path) and not os.path.exists(runtime_path):
        log(f"WAIT- 发现旧的 {LEGACY_CONFIG_PY}，程序已改用 {RUNTIME_PY}；"
            f"请改名或删除它，否则会被忽略")

    if os.path.exists(runtime_path):
        log(f"INFO- 已存在 {RUNTIME_PY}，保持不变")
    else:
        with open(runtime_path, "w", encoding="utf-8", newline="\r\n") as f:
            f.write(DEFAULT_RUNTIME_PY)
        log(f"INFO- 未找到 {RUNTIME_PY}，已自动生成最小版本（stop_thread = False）")

    for directory in ("pic", "config"):
        if not os.path.isdir(os.path.join(PROJECT_ROOT, directory)):
            log(f"WAIT- 缺少 {directory}/ 目录：exe 运行时需要与它同目录，请自行准备")


def check_target_writable():
    """输出位置预检：已存在的 GUI.exe 若正在运行会被锁定，提前报错而不是等打包到最后才失败"""
    exe_path = target_exe()
    if not os.path.exists(exe_path):
        return

    try:
        with open(exe_path, "r+b"):
            pass
    except PermissionError:
        fail(
            f"根目录 {APP_NAME}.exe 正被占用（可能程序还在运行），请先关闭它再重新打包。\n"
            f"       目标文件: {exe_path}"
        )
    except OSError as error:
        fail(f"无法写入目标文件 {exe_path}: {error}")

    log(f"INFO- 输出位置可用: {exe_path}")


def clean_outputs():
    """可选：清空构建缓存与残留产物，保证全新构建

    清理的是收容所里的 build-tmp 目录，而不是源码树；另外顺带清掉历史版本
    遗留在根目录的 build/ 与 dist/（旧脚本曾把中间产物写在那里）。
    """
    for path in (WORK_PATH, DIST_PATH):
        if os.path.isdir(path):
            log(f"INFO- 删除构建缓存 {os.path.relpath(path, PROJECT_ROOT)}")
            shutil.rmtree(path, ignore_errors=True)

    # 历史遗留：旧版本把中间产物写在源码树里，这里顺手清理
    for name in ("build", "dist"):
        path = os.path.join(PROJECT_ROOT, name)
        if os.path.isdir(path):
            log(f"INFO- 删除历史遗留目录 {name}/")
            shutil.rmtree(path, ignore_errors=True)


def run_pyinstaller():
    """调用 PyInstaller 依据 GUI.spec 打包，产物直接写入项目根目录"""
    log("STEP 3/4 调用 PyInstaller 打包（首次构建耗时较长，请耐心等待）")
    os.makedirs(SCRATCH_DIR, exist_ok=True)

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",              # 覆盖旧产物时不询问
        "--clean",                  # 清理 PyInstaller 缓存，避免旧依赖残留
        "--workpath",
        WORK_PATH,                  # 关键：中间产物改写到收容所，不污染源码树
        "--distpath",
        DIST_PATH,                  # 先输出到收容所，再由下面搬到根目录
        SPEC_FILE,
    ]
    log("INFO- " + " ".join(command))

    started = time.time()
    result = subprocess.run(command, cwd=PROJECT_ROOT)
    elapsed = time.time() - started

    if result.returncode != 0:
        fail(f"PyInstaller 返回码 {result.returncode}，打包失败；请查看上方日志")
    log(f"INFO- 打包完成，耗时 {elapsed:.1f} 秒")


def move_artifact_to_root():
    """把收容所里的产物搬到项目根目录（exe 必须与 pic/、config/ 同级才能运行）"""
    built = os.path.join(DIST_PATH, f"{APP_NAME}.exe")
    if not os.path.exists(built):
        fail(f"PyInstaller 未产出 {built}")

    target = target_exe()
    if os.path.exists(target):
        try:
            os.remove(target)
        except OSError as error:
            fail(f"无法覆盖根目录的 {APP_NAME}.exe（可能程序还在运行）: {error}")

    shutil.move(built, target)
    log(f"INFO- 产物已移至根目录: {target}")


def report():
    """校验产物并输出提示"""
    log("STEP 4/4 构建结束")
    exe_path = target_exe()
    if not os.path.exists(exe_path):
        fail(f"未找到打包产物 {exe_path}")

    size_mb = os.path.getsize(exe_path) / 1024 / 1024
    log(f"INFO- 产物: {exe_path}（{size_mb:.1f} MB）")
    log("INFO- exe 已与 pic/、config/ 同级，可直接在本目录运行")


def main():
    parser = argparse.ArgumentParser(description="打包 Paper Sweeper 为单文件 GUI.exe（输出到项目根目录）")
    parser.add_argument(
        "--fresh",
        action="store_true",
        help="先清空构建缓存（.agent-scratch/build-tmp）与历史遗留的 build/、dist/，做全新构建",
    )
    args = parser.parse_args()

    os.chdir(PROJECT_ROOT)

    try:
        check_environment()
        ensure_runtime_py()
        check_target_writable()
        if args.fresh:
            clean_outputs()
        run_pyinstaller()
        move_artifact_to_root()
        report()
    except KeyboardInterrupt:
        print("BUILD- 已取消", flush=True)
        sys.exit(130)


if __name__ == "__main__":
    main()
