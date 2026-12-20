# -*- coding: utf-8 -*-
"""Paper Sweeper 图形界面入口。

界面实现位于 ``ui/`` 包，本文件只负责：

1. 日志与未捕获异常钩子；
2. 创建 QApplication、初始化 Fluent 主题并显示主窗口；
3. 为兼容旧脚本/测试而转出主要界面类。
"""

import os
import sys
import traceback

from PyQt6.QtWidgets import QApplication, QMessageBox

from libs import Log_Lib
from ui.icons import IconButton, StatusIcon
from ui.panels import LeftPanel, RightPanel
from ui.theme_manager import apply_theme, init_theme, toggle_theme
from ui.widgets import TaskRow, ToggleSwitch
from ui.window import MainWindow, WorkerThread

# 崩溃日志统一放 logs/（与运行日志同处），不再散落在项目根目录。
# 注意取基目录的方式：
# - 源码运行时用 __file__ 所在目录（项目根）；
# - PyInstaller 打包后 __file__ 指向临时解压目录（_MEIPASS），会被清理，
#   必须改用 sys.executable 所在目录（即 GUI.exe 旁边）。
def _base_dir():
    """返回"程序所在目录"：源码运行时是项目根，打包后是 exe 所在目录"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


LOG_DIR = os.path.join(_base_dir(), "logs")
# 默认与 Log_Lib.CRASH_LOG_PATH 指向同一文件（冻结后 __file__ 在临时解压目录，以 GUI 为准）
Log_Lib.CRASH_LOG_PATH = os.path.join(LOG_DIR, "app_crash.log")
CRASH_LOG_PATH = Log_Lib.CRASH_LOG_PATH


def _write_crash_log(text):
    """追加写入未捕获异常；目录不可写时静默跳过，不能反过来影响界面。"""
    Log_Lib.CRASH_LOG_PATH = CRASH_LOG_PATH
    Log_Lib.append_crash_log(text)


def handle_exception(exc_type, exc_value, exc_traceback):
    """处理未捕获的异常"""
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
    detail = "".join(traceback.format_exception(exc_type, exc_value, exc_traceback)).rstrip()
    text = f"未捕获的异常:\n{detail}"
    # 落盘与 0 级 EROR 互不牵连：CRASH_LOG_PATH 可能被测试或运行期改写，先同步再持久化
    _write_crash_log(text)
    try:
        Log_Lib.log_eror(text, level=0)
    except Exception:
        pass


def main():
    """创建应用、初始化主题并显示主窗口"""
    Log_Lib.CRASH_LOG_PATH = CRASH_LOG_PATH
    sys.excepthook = handle_exception

    app = QApplication(sys.argv)
    init_theme()

    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
