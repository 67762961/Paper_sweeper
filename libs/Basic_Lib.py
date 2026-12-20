"""基础层（L1）：停止控制、图像读写、模板匹配、指纹与数字识别、截图落盘、配置读写、电源动作。

由原单文件 Lib.py 按层拆出；只依赖标准库与第三方库，不依赖其它业务层。
"""

import win32gui
import ctypes
import cv2
import pyautogui
import time
import numpy as np
import random
import re
import json
from datetime import datetime, timedelta
import os
import paths
import ruamel.yaml
import shutil
import threading
from libs.Log_Lib import log_info, log_move, log_shot, log_wait

# ---- 中断机制（GUI「中断运行」按钮）----
# 任务层不允许捕获 TaskStopped，让它一路抛到 app/main.py 统一收尾。
# 检查点放在本文件的公共原语里，因此所有 Task_*.py 无需改动。


class TaskStopped(Exception):
    """任务被用户中断：由 check_stop() 抛出，只允许在 app/main.py 收尾"""


_stop_event = threading.Event()
_STOP_SLICE = 0.2  # 长睡眠的切片长度，决定暂停的响应延迟上限


def request_stop():
    """请求中断当前任务（GUI 中断按钮 / 关闭窗口时调用）"""
    _stop_event.set()


def reset_stop():
    """清除中断请求（每次开始执行任务前调用）"""
    _stop_event.clear()


def stop_requested():
    """是否已请求中断：本模块的标志或项目级 runtime.stop_thread 任一为真"""
    if _stop_event.is_set():
        return True
    # 延迟导入避免与 GUI 入口循环依赖；runtime 缺失时按未请求处理
    try:
        import runtime

        return bool(getattr(runtime, "stop_thread", False))
    except Exception:
        return False


def check_stop():
    """检查点：已请求中断则抛 TaskStopped，否则立即返回"""
    if stop_requested():
        raise TaskStopped("用户中断运行")


def _sleep_with_stop(seconds):
    """可中断睡眠：按 _STOP_SLICE 切片，避免长等待把暂停卡住"""
    remaining = float(seconds)
    while remaining > 0:
        check_stop()
        chunk = _STOP_SLICE if remaining > _STOP_SLICE else remaining
        time.sleep(chunk)
        remaining -= chunk
    # 最后一个切片期间收到的中断也要生效
    check_stop()


def sleep_quietly(seconds):
    """可中断的静默等待

    扫描循环里每点一次都要等面板刷新，用 wait_and_dismiss 会把真正的信息淹没掉，
    所以这里只等不打日志。
    """
    _sleep_with_stop(seconds)


def scroll_wheel(hwnd, notches):
    check_stop()
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    _sleep_with_stop(0.1)
    for i in range(abs(notches)):
        check_stop()
        pyautogui.scroll(int(notches / abs(notches)))
        _sleep_with_stop(0.01)
    log_move(f"滚轮滚动{notches}")


# ---- 系统睡眠（GUI「完整运行完成后让电脑睡眠」）----
# 只用 ctypes 调 powrprof，不依赖第三方包，也不用 rundll32：
# `rundll32 powrprof.dll,SetSuspendState 0,1,0` 在开启了休眠的机器上
# 会变成「休眠」而不是「睡眠」，而且返回值不可检测。

_SE_SHUTDOWN_NAME = "SeShutdownPrivilege"
_TOKEN_ADJUST_PRIVILEGES = 0x0020
_TOKEN_QUERY = 0x0008
_ERROR_NOT_ALL_ASSIGNED = 1300


class _LUID(ctypes.Structure):
    _fields_ = [("LowPart", ctypes.c_ulong), ("HighPart", ctypes.c_long)]


class _LUID_AND_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("Luid", _LUID), ("Attributes", ctypes.c_ulong)]


class _TOKEN_PRIVILEGES(ctypes.Structure):
    _fields_ = [
        ("PrivilegeCount", ctypes.c_ulong),
        ("Privileges", _LUID_AND_ATTRIBUTES * 1),
    ]


def _enable_shutdown_privilege():
    """启用 SeShutdownPrivilege（普通用户默认未启用，不启用 SetSuspendState 会静默失败）

    :return: 成功返回 True；拿不到权限返回 False（调用方据此给出明确错误）
    """
    try:
        advapi32 = ctypes.windll.advapi32
        kernel32 = ctypes.windll.kernel32

        # 必须显式声明签名：GetCurrentProcess 的默认返回类型是 c_int，
        # 伪句柄 -1 会被截断成 0x00000000FFFFFFFF，传给 OpenProcessToken
        # 就变成无效句柄（GetLastError 返回 6）
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        advapi32.OpenProcessToken.argtypes = [
            ctypes.c_void_p,
            ctypes.c_ulong,
            ctypes.POINTER(ctypes.c_void_p),
        ]
        advapi32.OpenProcessToken.restype = ctypes.c_int

        token = ctypes.c_void_p()
        if not advapi32.OpenProcessToken(
            kernel32.GetCurrentProcess(),
            _TOKEN_ADJUST_PRIVILEGES | _TOKEN_QUERY,
            ctypes.byref(token),
        ):
            log_wait(f"打开进程令牌失败: {kernel32.GetLastError()}", level=0)
            return False

        try:
            luid = _LUID()
            if not advapi32.LookupPrivilegeValueW(None, _SE_SHUTDOWN_NAME, ctypes.byref(luid)):
                log_wait(f"查询关机特权失败: {kernel32.GetLastError()}", level=0)
                return False

            privileges = _TOKEN_PRIVILEGES()
            privileges.PrivilegeCount = 1
            privileges.Privileges[0].Luid = luid
            privileges.Privileges[0].Attributes = 0x0002  # SE_PRIVILEGE_ENABLED

            if not advapi32.AdjustTokenPrivileges(
                token, False, ctypes.byref(privileges), 0, None, None
            ):
                log_wait(f"启用关机特权失败: {kernel32.GetLastError()}", level=0)
                return False

            # AdjustTokenPrivileges 成功但没拿到权限时只置 ERROR_NOT_ALL_ASSIGNED，
            # 必须单独检查，否则会误以为成功
            error = kernel32.GetLastError()
            if error == _ERROR_NOT_ALL_ASSIGNED:
                log_wait("关机特权未被授予 当前账户可能无权睡眠", level=0)
                return False
            return True
        finally:
            kernel32.CloseHandle(ctypes.c_void_p(token.value))
    except Exception as error:
        log_wait(f"启用关机特权时异常: {error}", level=0)
        return False


# ExitWindowsEx 标志位：0x0 = 注销，0x8 = 关机（后者才真正切断电源）
_EWX_LOGOFF = 0x00000000
_EWX_POWEROFF = 0x00000008

POWER_ACTIONS = ("logoff", "sleep", "shutdown")


def power_action(action):
    """执行电源动作：logoff / sleep / shutdown。返回是否调用成功

    **注销与关机会结束本进程**，调用后不要指望还能执行任何代码。
    睡眠走 SetSuspendState，其余走 ExitWindowsEx —— 两者都需要
    SeShutdownPrivilege，统一在这里启用。

    不加 EWX_FORCE / EWX_FORCEIFHUNG：强制标志会杀掉所有未保存的工作
    （包括用户开着的文档）。此时模拟器已关，正常不会有阻拦者；
    万一有程序阻拦，系统会弹确认框，让用户自己决定。

    注销与睡眠的关键差别：注销**不挂起内核**，Session 0 的服务
    （如远程控制软件）继续运行，因此注销后仍可远程接管。
    """
    if action not in POWER_ACTIONS:
        log_wait(f"未知的电源动作: {action}", level=0)
        return False

    if not _enable_shutdown_privilege():
        return False

    try:
        if action == "sleep":
            # 参数依次为：Hibernate=False（睡眠而非休眠）、ForceCritical=False、
            # DisableWakeEvent=False
            result = ctypes.windll.powrprof.SetSuspendState(False, False, False)
        else:
            flag = _EWX_LOGOFF if action == "logoff" else _EWX_POWEROFF
            result = ctypes.windll.user32.ExitWindowsEx(flag, 0)
    except Exception as error:
        log_wait(f"执行电源动作异常: {action} {error}", level=0)
        return False

    if not result:
        log_wait(f"电源动作被拒绝: {action} {ctypes.windll.kernel32.GetLastError()}", level=0)
        return False
    log_info(f"已请求电源动作: {action}", level=0)
    return True


def read_image(file_path):
    """读取包含中文路径的图片"""
    # 使用numpy从二进制数据读取
    with open(file_path, "rb") as f:
        img_data = np.frombuffer(f.read(), dtype=np.uint8)
    img = cv2.imdecode(img_data, cv2.IMREAD_COLOR)
    return img


# ---- 调试截图 sink：底层只上报匹配事件，由上层 RunSession 决定是否保存 ----
_SHOT_SINK = None


def set_shot_sink(sink):
    """注册匹配截图接收器并返回旧接收器；传 None 表示清除。

    接收器由 RunSession 在进入时注册、退出时还原。Basic_Lib 不 import Run_Lib，
    保持「上层依赖下层」的方向。
    """
    global _SHOT_SINK
    previous = _SHOT_SINK
    _SHOT_SINK = sink
    return previous


def get_shot_sink():
    """返回当前注册的匹配截图接收器；没有时返回 None。"""
    return _SHOT_SINK


def _report_shot(img, origin, model_path, score, threshold, hit,
                 left_up=None, right_down=None, search_range=None, offset=None):
    """把一次匹配结果交给当前接收器；没有会话时保持无操作。"""
    sink = _SHOT_SINK
    if sink is None:
        return
    try:
        sink(
            img, origin, model_path, score, threshold, hit,
            left_up=left_up, right_down=right_down,
            search_range=search_range, offset=offset,
        )
    except TaskStopped:
        raise
    except Exception as error:
        log_wait(f"截图接收器异常: {error}", fallback_level0=True)


# ---- 调试截图（默认全关，热路径第一行 early return）----
_SHOT_MODE = "off"          # off / miss / all
_SHOT_DIR = None            # logs/<月>/<日>/shots_<stamp>
_SHOT_SEQ = 0               # 产出序号，等于「第几次匹配判定」
_SHOT_SAVED = 0
_SHOT_BYTES = 0             # 累计写盘字节，供 end_shots() 打汇总
_SHOT_FAILS = 0             # 连续写盘失败计数，达 3 熔断
_SHOT_INDEX = None          # index.tsv 文件句柄
_SHOT_LIMIT = 8000          # 单次运行张数上限（轮询场景会顶到数千）


def write_image(file_path, img, quality=80):
    """中文路径写图：cv2.imwrite 遇中文路径静默返回 False，必须走 imencode + tofile。

    按文件后缀选择编码：.png 写无损 PNG（quality 仅对 JPEG 生效）；
    .jpg / .jpeg 写 JPEG；其他后缀不写盘并返回 False，避免后缀与内容不一致。
    """
    try:
        suffix = os.path.splitext(os.fspath(file_path))[1].lower()
        if suffix == ".png":
            Ok, Buffer = cv2.imencode(".png", img)
        elif suffix in (".jpg", ".jpeg"):
            Ok, Buffer = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, quality])
        else:
            log_wait(f"截图写盘失败: {file_path} 不支持的图片后缀: {suffix or '（无后缀）'}", fallback_level0=True)
            return False
        if not Ok:
            return False
        Buffer.tofile(file_path)
        return True
    except Exception as error:
        log_wait(f"截图写盘失败: {file_path} {error}", fallback_level0=True)
        return False


def _read_shot_pref():
    """读 state/gui.json 的 debug_shots。直接用 json 读，不 import ui.prefs——
    Lib 是底层，不能反向依赖界面层（ui/__init__.py 写明了单向依赖）"""
    try:
        with open(paths.PREFS, "r", encoding="utf-8") as Handle:
            return json.load(Handle).get("debug_shots")
    except Exception:
        return None


def shot_enabled(mode=None):
    """本次运行是否会存截图。给 main._log_stream 提前判断日志该放哪用。

    和 begin_shots 用的是同一条优先级（显式 mode 参数 > gui.json > off），
    所以两处判断不会打架。
    """
    return (mode or _read_shot_pref() or "off").lower() in ("miss", "all")


_SHOT_BAD_CHARS = re.compile(r'[\\/:*?"<>|]')


def _shot_name(origin, model_path, score, hit):
    """000123_miss_确定_0.312.jpg。模板名走中文，必须先把 Windows 非法字符换掉"""
    name = os.path.splitext(os.path.basename(model_path or ""))[0] or origin
    name = _SHOT_BAD_CHARS.sub("_", name)[:40]
    try:
        score = "{0:.3f}".format(float(score))
    except (TypeError, ValueError):
        score = str(score)
    return f"{_SHOT_SEQ:06d}_{'hit' if hit else 'miss'}_{name}_{score}.jpg"


def begin_shots(log_file_path, mode=None, shot_dir=None):
    """在 _log_stream 里调用：按当前档位准备截图目录与 index.tsv

    优先级：显式 mode 参数 > state/gui.json 的 debug_shots > off。
    设置弹窗写的就是 gui.json，所以界面上显示什么，这里就执行什么。
    不再读 PAPER_SHOTS 环境变量——它曾让「设置里关着、实际却在存图」，
    用户无从察觉那个变量还在进程环境里。

    :param shot_dir: 截图目录。默认按 log 的 timestamp 推出 `shots_<stamp>`
                     并与 .log 同级；_log_stream 开着截图时会把 .log 一起
                     放进这个目录，所以那里会显式传进来（不传就会得到
                     `shots_x/shots_x` 这种套娃路径）
    """
    global _SHOT_MODE, _SHOT_DIR, _SHOT_SEQ, _SHOT_SAVED, _SHOT_BYTES, _SHOT_FAILS, _SHOT_INDEX

    _SHOT_MODE = (mode or _read_shot_pref() or "off").lower()
    _SHOT_SEQ = _SHOT_SAVED = _SHOT_BYTES = _SHOT_FAILS = 0
    if _SHOT_MODE not in ("miss", "all"):
        _SHOT_MODE = "off"
        return
    # 目录名沿用 log 的 timestamp，保证一一对应
    # log 名形如 console_output_2026-11-04_22-15-03.log，末 19 位就是 %Y-%m-%d_%H-%M-%S
    stem = os.path.splitext(os.path.basename(log_file_path))[0]
    stamp = stem[-19:] if len(stem) >= 19 else stem
    _SHOT_DIR = shot_dir or os.path.join(os.path.dirname(log_file_path), "shots_" + stamp)
    try:
        os.makedirs(_SHOT_DIR, exist_ok=True)
        _SHOT_INDEX = open(os.path.join(_SHOT_DIR, "index.tsv"), "w", encoding="utf-8")
        _SHOT_INDEX.write("序号\t时间\t结果\t来源\t模板\t得分\t阈值\t尺寸\t裁剪偏移\t文件\n")
    except OSError as error:
        log_wait(f"无法创建截图目录，已关闭截图: {error}", level=0)
        _SHOT_MODE = "off"


def _render_shot_index():
    """把本次截图目录渲染成 index.md（图片与它对应的日志区间逐帧对照）。

    只在开了截图档位、且确实存到图时调用。渲染器是 tools/render_shots.py，
    走 Python 3 的隐式命名空间包导入（tools/ 没有 __init__.py 也能 import）；
    打包版要能生效，GUI.spec 的 hiddenimports 里必须登记 tools.render_shots。

    任何异常都只提示、不外抛：排查工具失败不能反过来把任务收尾搞崩。
    """
    try:
        import tools.render_shots as render_shots
        text_lines = render_shots.render_run(_SHOT_DIR)
        path = render_shots.write_index(_SHOT_DIR, text_lines)
    except Exception as error:
        log_shot(f"图文对照生成失败（不影响本次运行）: {error}", level=0)
        return None
    log_shot(f"图文对照已生成\n-> {path}", level=0)
    return path


def end_shots():
    """收尾：打汇总、关 index.tsv、自动生成 index.md

    控制台固定两条 0 级 SHOT 主行，路径走 28 空格续行：
        MMDD-HH:MM:SS.hh SHOT ----- 本次共保存 8 张 / 约 3 MB
                                    -> logs\\2026-11\\...\\shots_2026-11-05_21-38-53
        MMDD-HH:MM:SS.hh SHOT ----- 图文对照已生成
                                    -> logs\\2026-11\\...\\shots_2026-11-05_21-38-53\\index.md
    逐张明细一律只进 index.tsv / index.md，不刷控制台。
    """
    global _SHOT_MODE, _SHOT_INDEX
    if _SHOT_INDEX is not None:
        try:
            _SHOT_INDEX.close()
        except Exception:
            pass
        _SHOT_INDEX = None
    if _SHOT_MODE != "off":
        # 汇总行：张数 + 体积，路径单独一行缩进（一行塞俩太长，日志里会折行）
        # 体积靠累加每张写盘后的 os.path.getsize，不额外扫目录
        #（扫几千个文件要几百毫秒，收尾时没必要再付一次）
        log_shot(
            f"本次共保存 {_SHOT_SAVED} 张 / 约 {_SHOT_BYTES / 1048576:.0f} MB"
            f"\n-> {_SHOT_DIR}",
            level=0,
        )
        # 开截图本来就是为了排查，跑完直接把图文对照摆好，省得再手敲命令。
        # 一张都没存下来就不生成，免得留下一份「没有可渲染的记录」的空文档。
        if _SHOT_SAVED:
            _render_shot_index()
    _SHOT_MODE = "off"


def _record_shot(img, origin, model_path, score, threshold, hit,
                 left_up=None, right_down=None, search_range=None, offset=None):
    """匹配后调用的唯一截图出口。任何异常都不允许影响匹配结果。

    Img          : 要存档的原始帧（不要传涂黑过/裁剪过的内部工作图）
    Origin       : match_model / models_in_image / models_all / models_rows
    Left_up/Right_down : 要画的框；为 None 时只存原图不画框
    Offset       : 裁剪块时的 (X0, Y0)，写进 index.tsv 供对坐标
    """
    global _SHOT_MODE, _SHOT_SEQ, _SHOT_SAVED, _SHOT_BYTES, _SHOT_FAILS

    if _SHOT_MODE == "off":
        return
    if _SHOT_MODE == "miss" and hit:
        return
    if _SHOT_SAVED >= _SHOT_LIMIT:
        return
    try:
        # ① 画框：与 Flag_show 的调试窗口完全一致
        if left_up is None:
            Img_display = img
        else:
            Img_display = _draw_boxes(img, left_up, right_down, search_range,
                                      origin in ("match_model", "models_all"))

        # ② 命名 + 写盘
        _SHOT_SEQ += 1
        Name = _shot_name(origin, model_path, score, hit)
        Path = os.path.join(_SHOT_DIR, Name)
        if not write_image(Path, Img_display):
            _SHOT_FAILS += 1
            if _SHOT_FAILS >= 3:
                log_wait("截图连续写盘失败，本次运行已停止保存截图", fallback_level0=True)
                _SHOT_MODE = "off"
            return
        _SHOT_SAVED += 1
        try:
            _SHOT_BYTES += os.path.getsize(Path)      # 供 end_shots() 打体积汇总
        except OSError:
            pass
        _SHOT_FAILS = 0                               # 成功一次就清零，熔断只针对「连续」失败

        # ③ 只写 index.tsv（图片明细的唯一权威清单）
        #    不给每张图 print —— GUI 控制台不要出现截图明细，
        #    「哪句 log 对应哪张图」靠 index.tsv 的序号 + 时间戳事后对齐
        if _SHOT_INDEX is not None:
            Height, Width = img.shape[0:2]
            _SHOT_INDEX.write("\t".join((
                str(_SHOT_SEQ),
                datetime.now().strftime("%H:%M:%S.%f")[:-3],
                "hit" if hit else "miss",
                origin,
                os.path.splitext(os.path.basename(model_path or ""))[0] or "-",
                str(score),
                str(threshold),
                f"{Width}x{Height}",
                f"{offset[0]},{offset[1]}" if offset else "-",
                Name,
            )) + "\n")
            _SHOT_INDEX.flush()
    except TaskStopped:
        raise                      # 中断必须一路抛到 main
    except Exception as error:
        _SHOT_FAILS += 1
        log_wait(f"截图保存异常: {error}", fallback_level0=True)
        if _SHOT_FAILS >= 3:
            _SHOT_MODE = "off"


def _draw_boxes(img, left_up, right_down, search_range=None, is_window_match=False):
    """
    在图像副本上画出匹配框（调试显示与截图保存共用）
    :param Img: 原始图像（三通道 BGR）
    :param Left_up: 匹配区域左上角
    :param Right_down: 匹配区域右下角
    :param search_range: 搜索区域，格式为[Left_up, Right_down]，指定时用蓝框标定
    :param is_window_match: 是否为窗口匹配，为真时用绿框标定点击区域
    :return: 画好框的图像副本（不修改传入的原图）
    """
    # 深拷贝原始图像以避免修改
    Img_display = img.copy()

    # 如果指定了搜索区域，用蓝框标定
    if search_range is not None:
        cv2.rectangle(Img_display, search_range[0], search_range[1], (255, 0, 0), 2)

    # 用红框标定匹配区域
    cv2.rectangle(Img_display, left_up, right_down, (0, 0, 255), 2)

    # 计算点击区域（与click函数中的计算一致）
    Width = right_down[0] - left_up[0]
    Height = right_down[1] - left_up[1]
    click_Left_up = (int(left_up[0] + Width / 4), int(left_up[1] + Height / 4))
    click_Right_down = (int(left_up[0] + 3 * Width / 4), int(left_up[1] + 3 * Height / 4))

    # 如果是窗口匹配，显示点击区域
    if is_window_match:
        cv2.rectangle(Img_display, click_Left_up, click_Right_down, (0, 255, 0), 2)

    return Img_display


def match_model(img, model_path, threshold, show_flag, search_range=None, is_window_match=False):
    """
    内部模板匹配函数
    :param Img: 输入图像
    :param Img_model_path: 模板图片路径
    :param Threshold: 匹配阈值
    :param Flag_show: 是否显示结果
    :param search_range: 搜索区域，格式为[Left_up, Right_down]（相对于输入图像）
    :param is_window_match: 是否为窗口匹配（用于控制是否显示内部点击区域）
    :return: (匹配框或 None, 匹配得分 float，保留三位小数)
    """
    check_stop()
    # 加载图像模板
    Img_model = read_image(model_path)
    if Img_model is None:
        raise ValueError(f"无法找到文件: {model_path}")

    Img_model_height, Img_model_width = Img_model.shape[0:2]

    # 确保数据类型为 np.uint8
    img = np.uint8(img)
    Img_model = np.uint8(Img_model)

    # 如果指定了搜索区域，则在区域内进行匹配
    if search_range is not None:
        # 提取区域坐标
        range_left_up, range_right_down = search_range

        # 确保区域在图像范围内
        height, width = img.shape[0:2]
        x1 = max(0, range_left_up[0])
        y1 = max(0, range_left_up[1])
        x2 = max(0, min(width, range_right_down[0]))
        y2 = max(0, min(height, range_right_down[1]))

        # 截取指定区域
        Img_region = img[y1:y2, x1:x2]
    else:
        # 如果没有指定区域，使用整个图像
        Img_region = img
        x1, y1 = 0, 0  # 区域相对于原图像的偏移量

    # 区域装不下模板时没有合法匹配位置，按未命中处理，避免 cv2.matchTemplate 抛错
    if Img_region.shape[0] < Img_model_height or Img_region.shape[1] < Img_model_width:
        _record_shot(img, "match_model", model_path, 1.0, threshold, False,
                     offset=(x1, y1) if search_range is not None else None)
        return None, 1.0

    # 进行模板匹配
    Result = cv2.matchTemplate(Img_region, Img_model, cv2.TM_SQDIFF_NORMED)

    # 获取匹配结果
    min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(Result)

    # 计算匹配区域在原图像中的位置
    match_x = min_loc[0] + x1
    match_y = min_loc[1] + y1

    # 确定识别到的区域
    Left_up = (match_x, match_y)
    Right_down = (match_x + Img_model_width, match_y + Img_model_height)

    # 显示结果
    if show_flag:
        # 画框逻辑与截图保存共用
        Img_display = _draw_boxes(img, Left_up, Right_down, search_range, is_window_match)

        window_title = "Window Match" if is_window_match else "Screen Match"
        if search_range is not None:
            window_title += " with Range"

        cv2.imshow(window_title, Img_display)
        cv2.waitKey(0)
        cv2.destroyAllWindows()

    # 返回结果
    # 得分直接返回 float（保留三位小数），调用方不必再解析字符串
    return2 = round(float(min_val), 3)

    if min_val > threshold:
        return1 = None
    else:
        return1 = [Left_up, Right_down]

    # 调试截图：每次匹配判定留一张图（默认档位下 _record_shot 首行即返回）
    _record_shot(img, "match_model", model_path, return2, threshold, return1 is not None,
                 Left_up, Right_down, search_range, (x1, y1) if search_range is not None else None)

    return return1, return2


def find_match_in_window(hwnd, model_path, threshold, show_flag):
    """
    窗口内截图并找到与模板匹配的图片区域
    """
    check_stop()
    # 获取窗口位置和大小
    window_rect = win32gui.GetWindowRect(hwnd)
    left, top, right, bottom = window_rect

    # 直接在全屏截图中截取窗口区域
    Screenshot = pyautogui.screenshot(region=(left, top, right - left, bottom - top))

    # 转换为OpenCV格式
    Img = cv2.cvtColor(np.array(Screenshot), cv2.COLOR_RGB2BGR)

    # 调用内部模板匹配函数，标记为窗口匹配
    return match_model(Img, model_path, threshold, show_flag, is_window_match=True)


# ---- 一帧多用：截一次图，在同一帧上做多次识别 ----
# 寄养列表扫描里原来的写法是「每识别一次就重新截一次窗口」，
# 一屏要截 5 次（定位列表 1 次 + 两次 find_and_click_window 内部各 2 次），
# 而模板匹配本身只要几十毫秒，截图才是大头。下面三个原语把它拆开。

_TEMPLATE_CACHE = {}  # 路径 -> (mtime_ns, size, 模板图像)


def clear_template_cache():
    """清空模板缓存（测试用；正常运行时不需要手动调用）"""
    _TEMPLATE_CACHE.clear()


def _read_template_cached(model_path):
    """读取模板图并缓存，避免同一张模板在循环里被反复解码

    缓存键带 mtime 与文件大小：用户替换了模板图会立刻失效，
    不会出现「改了图但程序还在用旧图」的怪事。
    """
    try:
        stat = os.stat(model_path)
        stamp = (stat.st_mtime_ns, stat.st_size)
    except OSError:
        # 文件不存在时不做缓存，交给 read_image 统一报错
        stamp = None

    if stamp is not None:
        cached = _TEMPLATE_CACHE.get(model_path)
        if cached is not None and cached[0] == stamp:
            return cached[1]

    Img_model = read_image(model_path)
    if Img_model is None:
        raise ValueError(f"无法找到文件: {model_path}")

    if stamp is not None:
        _TEMPLATE_CACHE[model_path] = (stamp, Img_model)
    return Img_model


def screenshot_window(hwnd):
    """截取窗口当前画面，返回 cv2 BGR 图像

    与 find_match_in_window 的区别：这里只截图，不做匹配、不点击。
    调用方可以拿同一帧去做多次识别，避免「识别几次就截几次」。
    """
    check_stop()
    window_rect = win32gui.GetWindowRect(hwnd)
    left, top, right, bottom = window_rect
    Screenshot = pyautogui.screenshot(region=(left, top, right - left, bottom - top))
    return cv2.cvtColor(np.array(Screenshot), cv2.COLOR_RGB2BGR)


def match_models_in_image(img, models, threshold, return_best=False):
    """在一张已经截好的图上依次试多个模板

    :param Img:       cv2 BGR 图像（调用方自己截，可用 screenshot_window）
    :param models:    [(名字, 模板路径), ...]
    :param Threshold: 匹配阈值，语义与 match_model 一致
                      （TM_SQDIFF_NORMED，得分越小越像，超过阈值判失败）
    :param return_best: 为 True 时连同未命中时最像的候选一起返回
    :return:          [(名字, [左上, 右下], 得分 float), ...]，
                      只含命中项，按得分升序（最像的在前）
                      return_best=True 时返回 (Results, Best)；
                      Best 为 (得分 float, 名字, [左上, 右下])，没有可匹配的模板时为 None
    """
    check_stop()
    img = np.uint8(img)

    Results = []
    Best = None          # (score, name, box)：未命中时也要知道「最像的那张差多少」
    for name, Model_path in models:
        Img_model = _read_template_cached(Model_path)
        Model_height, Model_width = Img_model.shape[0:2]

        # 模板比待匹配图还大时 matchTemplate 会直接抛错，这里当作未命中跳过
        if Model_height > img.shape[0] or Model_width > img.shape[1]:
            continue

        Result = cv2.matchTemplate(img, np.uint8(Img_model), cv2.TM_SQDIFF_NORMED)
        min_val, _max_val, min_loc, _max_loc = cv2.minMaxLoc(Result)

        Left_up = (min_loc[0], min_loc[1])
        Right_down = (min_loc[0] + Model_width, min_loc[1] + Model_height)
        if Best is None or min_val < Best[0]:
            Best = (float(min_val), name, [Left_up, Right_down])

        if min_val > threshold:
            continue

        Results.append((name, [Left_up, Right_down], round(float(min_val), 3)))

    Results.sort(key=lambda item: item[2])

    # 调试截图：一次调用留一张图。命中与否按「有没有至少一个命中」判定；
    # 未命中时也记下最像那张的分数，否则「为什么没认出来」无从判断
    if Results:
        _name, _box, _score = Results[0]
        _record_shot(img, "models_in_image", _name, _score, threshold, True,
                     _box[0], _box[1])
    elif Best is not None:
        _record_shot(img, "models_in_image", Best[1], round(Best[0], 3), threshold, False)
    else:
        _record_shot(img, "models_in_image", "-", "-", threshold, False)

    if return_best:
        return Results, Best
    return Results


def match_models_in_image_all(img, model_path, threshold, max_matches=10):
    """在同一帧上找出**所有**匹配位置（蒙版法重复匹配）

    match_models_in_image 对每张模板只返回最像的那一个位置，
    而寄养列表一屏有 4 行，同一档的卡可能同时出现好几个。
    这里在匹配成功后把该区域涂黑再找下一个，就能在同一帧上拿全。

    与 find_multiple_matches_in_window 的区别：那个每次循环都重新截一次窗口，
    这个只在一张已经截好的图上重复匹配，不额外截图。

    :param Img:         cv2 BGR 图像
    :param Model_path:  模板路径
    :param Threshold:   匹配阈值，语义与 match_model 一致
    :param max_matches: 最多返回几个
    :return:            [[左上, 右下], ...]，按从上到下排序
    """
    check_stop()
    Img_work = np.uint8(img).copy()

    Img_model = _read_template_cached(model_path)
    Model_height, Model_width = Img_model.shape[0:2]
    if Model_height > Img_work.shape[0] or Model_width > Img_work.shape[1]:
        # 模板比帧还大属于配置错误，但这也是一次「判定为未命中」，照 G1 留一张图
        _record_shot(img, "models_all", model_path, 1.0, threshold, False)
        return []

    Positions = []
    Last_score = None      # 循环结束那一轮的分数：未命中时它就是「最像的那次差多少」
    Hit_score = None       # 第一个命中的分数（最像的那个位置）
    for _ in range(max_matches):
        Result = cv2.matchTemplate(Img_work, np.uint8(Img_model), cv2.TM_SQDIFF_NORMED)
        min_val, _max_val, min_loc, _max_loc = cv2.minMaxLoc(Result)
        Last_score = float(min_val)
        if min_val > threshold:
            break
        if Hit_score is None:
            Hit_score = float(min_val)

        Left_up = (min_loc[0], min_loc[1])
        Right_down = (min_loc[0] + Model_width, min_loc[1] + Model_height)
        Positions.append([Left_up, Right_down])

        # 涂黑已匹配区域，避免同一行被重复找到
        cv2.rectangle(Img_work, Left_up, Right_down, (0, 0, 0), -1)

    Positions.sort(key=lambda box: box[0][1])

    # 调试截图：传原始 Img，不能传涂黑过的 Img_work（那会看不出当时屏幕什么样）
    if Positions:
        _record_shot(img, "models_all", model_path, round(Hit_score, 3), threshold, True,
                     Positions[0][0], Positions[0][1])
    else:
        Last = 1.0 if Last_score is None else round(Last_score, 3)
        _record_shot(img, "models_all", model_path, Last, threshold, False)

    return Positions


def match_models_rows(img, models, threshold, max_matches=8, origin_offset=None):
    """在一帧上找多个不同模板，并按「行」裁决：一行只出一个类型

    与 match_models_in_image_all 的区别是**行内竞争**。那个原语是
    每张模板各自独立搜索，涂黑只在同一张模板自己的循环里生效，
    所以同一张卡可能被两张模板各报一次（四张结界卡共用金色托盘与
    橙色星点，一张斗鱼卡在太鼓模板上换个滑窗位置也可能过阈值）。
    同一行被报两次的后果是：点两次、记两次账，斗鱼的收益记到太鼓名下，
    而太鼓封顶只有 76，于是又误触发「已达封顶」。

    这里的做法是先把所有命中按纵向聚成行，再在行内比分数取最像的那一张。
    实测三张真实截图 8 行：真实类型分数 0.0095~0.0254，次优 0.0584~0.1144，
    余量 6~12 倍，比「先到先得」稳得多。

    :param Img:         cv2 BGR 图像
    :param Models:      [(名字, 模板路径), ...]
    :param Threshold:   行内胜出者的分数上限，超过则该行不算命中
    :param max_matches: 每张模板最多取几个峰
    :param origin_offset: 这张 Img 来自整屏的哪个位置 (x, y)，只用于调试截图
                        记下裁剪偏移；不传表示 Img 就是整屏
    :return:            [(名字, [左上, 右下], 得分 float), ...]，按纵向排序
    """
    check_stop()
    Img_work = np.uint8(img)
    Img_height, Img_width = Img_work.shape[0:2]

    # 1) 每张模板只跑一次 matchTemplate，得到全图分数图
    Maps = []
    for Name, Model_path in models:
        Img_model = _read_template_cached(Model_path)
        Model_height, Model_width = Img_model.shape[0:2]
        if Model_height > Img_height or Model_width > Img_width:
            continue
        Maps.append({
            "name": Name,
            "map": cv2.matchTemplate(Img_work, np.uint8(Img_model), cv2.TM_SQDIFF_NORMED),
            "width": Model_width,
            "height": Model_height,
        })

    # 2) 各取若干峰（非极大抑制只压分数图，不重跑匹配）
    Peaks = []
    Best = None        # (score, name)：未命中时记下最像的那张差多少
    for Item in Maps:
        Work = Item["map"].copy()
        for _ in range(max_matches):
            min_val, _max_val, min_loc, _max_loc = cv2.minMaxLoc(Work)
            if Best is None or min_val < Best[0]:
                Best = (float(min_val), Item["name"])
            if min_val > threshold:
                break
            Peaks.append({
                "name": Item["name"],
                "score": float(min_val),
                "x": min_loc[0],
                "y": min_loc[1],
                "width": Item["width"],
                "height": Item["height"],
            })
            # 压掉这一带，避免同一处反复取到
            Half_w = Item["width"] // 2
            Half_h = Item["height"] // 2
            cv2.rectangle(
                Work,
                (max(0, min_loc[0] - Half_w), max(0, min_loc[1] - Half_h)),
                (min(Work.shape[1], min_loc[0] + Half_w), min(Work.shape[0], min_loc[1] + Half_h)),
                1.0,
                -1,
            )

    if not Peaks:
        # 全部模板都没过阈值：这是一次判定为未命中的匹配，照 G1 留一张图。
        # 记最像那张的分数，否则「为什么没认出来」只能靠猜
        if Best is not None:
            _record_shot(img, "models_rows", Best[1], round(Best[0], 3), threshold, False,
                         offset=origin_offset)
        else:
            _record_shot(img, "models_rows", models[0][1] if models else None, "-",
                         threshold, False, offset=origin_offset)
        return []

    # 3) 按纵向中心聚成行
    Peaks.sort(key=lambda item: item["y"] + item["height"] / 2.0)
    Rows = []
    for Peak in Peaks:
        Center = Peak["y"] + Peak["height"] / 2.0
        for Row in Rows:
            if abs(Row["center"] - Center) <= max(Row["heights"]) / 2.0:
                Row["peaks"].append(Peak)
                Row["center"] = sum(p["y"] + p["height"] / 2.0 for p in Row["peaks"]) / len(Row["peaks"])
                Row["heights"].append(Peak["height"])
                break
        else:
            Rows.append({"center": Center, "peaks": [Peak], "heights": [Peak["height"]]})

    # 4) 行内比分数，取最像的那一张
    Results = []
    for Row in Rows:
        Winner = min(Row["peaks"], key=lambda item: item["score"])
        if Winner["score"] > threshold:
            continue
        Results.append((
            Winner["name"],
            [[Winner["x"], Winner["y"]],
             [Winner["x"] + Winner["width"], Winner["y"] + Winner["height"]]],
            round(float(Winner["score"]), 3),
        ))

    Results.sort(key=lambda item: item[1][0][1])

    # 调试截图：一次调用可能有多个命中行，_draw_boxes 只认一个框，
    # 所以这里自己在副本上把所有框画完，再以 Left_up=None 交给 _record_shot。
    # Img_work 是原图别名，直接画会污染调用方的图，必须先 copy。
    if _SHOT_MODE != "off":
        Img_shot = np.uint8(img).copy()
        for _name, _box, _score in Results:
            cv2.rectangle(Img_shot, _box[0], _box[1], (0, 0, 255), 2)
        _record_shot(Img_shot, "models_rows",
                     Results[0][0] if Results else (models[0][0] if models else None),
                     Results[0][2] if Results else 1.0,
                     threshold, bool(Results), left_up=None, offset=origin_offset)

    return Results


def image_fingerprint(img, size=(32, 18)):
    """把图像压成一张小尺寸灰度指纹，用于判断「两帧是不是同一画面」

    缩小的作用是把压缩噪声与动画抖动平均掉，所以滚动到底之后
    相邻两帧的指纹几乎一模一样；而真的滚动了，内容整体位移，指纹差异很大。
    这替代了原来的 寄养列表末尾.png：那张图配 TM_SQDIFF_NORMED + 0.001
    等于要求逐像素相等，实拍图永远达不到，末尾判定形同虚设。

    注意：指纹本身是「缩略灰度」，比较时请用 fingerprint_diff / fingerprint_same，
    不要直接比字节串——同一画面带一点噪声时字节未必全等。

    :param Img:  cv2 BGR 图像
    :param size: 指纹尺寸 (宽, 高)，越小越不敏感
    :return:     指纹（np.uint8 二维数组，size[1] 行 size[0] 列）
    """
    check_stop()
    Gray = cv2.cvtColor(np.uint8(img), cv2.COLOR_BGR2GRAY)
    return cv2.resize(Gray, size, interpolation=cv2.INTER_AREA)


def fingerprint_diff(fp_a, fp_b):
    """两张指纹的平均灰度差（0~255，同一画面通常小于 2）"""
    a = np.asarray(fp_a, dtype=np.int16)
    b = np.asarray(fp_b, dtype=np.int16)
    if a.shape != b.shape:
        raise ValueError(f"指纹尺寸不一致: {a.shape} vs {b.shape}")
    return float(np.abs(a - b).mean())


def fingerprint_same(fp_a, fp_b, tolerance=3.0):
    """两张指纹是否算「同一画面」

    :param Tolerance: 平均灰度差上限。实测同一画面带噪声约 1~2，
                      真实滚动远超 10，取 3 能稳稳分开。
    """
    return fingerprint_diff(fp_a, fp_b) <= tolerance


# ---- 收益数字识别（寄养结界右侧面板的「勾玉 +NN」/「体力 +NN」）----
# 不用 OCR 库：这里的数字是固定字体、固定字号的灰黑字，笔画形状高度一致，
# 用「连通域切字 + 归一化画布 + 带位移容忍的像素距离」就足够，
# 而且能明确回答「认不出」（返回 None），不会像 OCR 那样猜一个错的。
#
# 实测（四张真实截图，1910x1121 / 1784x932 / 1632x854 / 1618x900）：
#   同一数字跨图距离 0.000~0.055，不同数字最近 5vs6 = 0.131、1vs4 = 0.148，
#   所以阈值取 0.10 —— 覆盖实测最差同类（0.055），离最近异类留 30% 缓冲。

JIEJIE_DIGIT_CANVAS = (28, 32)      # 归一化画布 (宽, 高)，按字高等比缩放后居中
JIEJIE_DIGIT_THRESHOLD = 0.10       # 像素差平方均值上限，超过判「认不出」
JIEJIE_DIGIT_LUM = 150              # 墨迹判据：亮度上限
JIEJIE_DIGIT_SAT = 60               # 墨迹判据：最大通道差上限（灰黑字饱和低）
JIEJIE_DIGIT_GAP_RATIO = 0.5        # 行内切段的最大字间距（占字高比例）

# 数字模板：pic/guild/收益数字0.png ~ 收益数字9.png，下标即数字本身。
# 这里刻意写成 10 个字面量而不是 f-string 拼接：tools/check_pics.py 会把
# f-string 目录整体豁免「死图」检查，写成字面量才能让这 10 张图被真正校验。
JIEJIE_DIGIT_PICS = {
    0: "./pic/guild/收益数字0.png",
    1: "./pic/guild/收益数字1.png",
    2: "./pic/guild/收益数字2.png",
    3: "./pic/guild/收益数字3.png",
    4: "./pic/guild/收益数字4.png",
    5: "./pic/guild/收益数字5.png",
    6: "./pic/guild/收益数字6.png",
    7: "./pic/guild/收益数字7.png",
    8: "./pic/guild/收益数字8.png",
    9: "./pic/guild/收益数字9.png",
}


def _digit_ink_mask(img):
    """灰度文字的墨迹掩码：足够暗、且三通道差异小

    游戏里的数字是灰黑色，背景是米色面板（R≈200 G≈192 B≈182），
    按「亮度 < 150 且最大通道差 < 60」就能把文字与背景干净分开，
    不会把面板上的浅色纹理算进来。
    """
    img = np.asarray(img, dtype=np.int32)
    Blue, Green, Red = img[:, :, 0], img[:, :, 1], img[:, :, 2]
    Lum = 0.299 * Red + 0.587 * Green + 0.114 * Blue
    Diff = img.max(axis=2) - img.min(axis=2)
    return (Lum < JIEJIE_DIGIT_LUM) & (Diff < JIEJIE_DIGIT_SAT)


def _digit_glyphs(img, origin_x, origin_y):
    """在图像右下区域切出候选字形

    :return: [(x, y, w, h, mask), ...]，坐标是相对整张图的绝对坐标
    """
    Sub = img[origin_y:, origin_x:]
    Mask = _digit_ink_mask(Sub)

    # cv2 的连通域比手写 DFS 快两个数量级，且返回的 stats 直接就是外接框
    Count, _Labels, Stats, _Centroids = cv2.connectedComponentsWithStats(
        Mask.astype(np.uint8), connectivity=8
    )

    Glyphs = []
    for index in range(1, Count):       # 0 是背景
        x, y, w, h, _area = Stats[index]
        # 尺寸过滤：数字高 22~25、宽 8~16（原生分辨率）
        if h < 14 or h > 44:
            continue
        if w < 3 or w > 32:
            continue
        # 宽高比过滤：把 `+` 号滤掉（它是 19x21，宽/高≈0.90；数字都 ≤0.68）
        if w > h * 0.78:
            continue
        Glyphs.append(
            (x + origin_x, y + origin_y, w, h, Mask[y:y + h, x:x + w].copy())
        )
    return Glyphs


def _digit_group_lines(glyphs):
    """按垂直重叠把字形聚成行，行内按 x 排序

    :return: [[(x, y, w, h, mask), ...], ...]，按 y 从上到下
    """
    Lines = []
    for Glyph in sorted(glyphs, key=lambda item: item[1]):
        Placed = False
        for Line in Lines:
            Line_y0 = Line[0][1]
            Line_y1 = Line[0][1] + Line[0][3]
            Glyph_y0 = Glyph[1]
            Glyph_y1 = Glyph[1] + Glyph[3]
            Overlap = min(Line_y1, Glyph_y1) - max(Line_y0, Glyph_y0)
            if Overlap > min(Line_y1 - Line_y0, Glyph_y1 - Glyph_y0) * 0.5:
                Line.append(Glyph)
                Placed = True
                break
        if not Placed:
            Lines.append([Glyph])
    return [sorted(Line, key=lambda item: item[0]) for Line in Lines]


def _digit_rightmost_run(line):
    """行内按间距切段，取最右边那段

    数字是右对齐的，左边混进来的汉字碎片、`+` 号与数字之间有明显空隙；
    而数字与数字之间只隔 3~10 像素。按「字高的一半」作切分阈值正好分开。
    """
    if not line:
        return []

    Heights = sorted(Glyph[3] for Glyph in line)
    Median = Heights[len(Heights) // 2]
    Gap_max = max(6, int(round(Median * JIEJIE_DIGIT_GAP_RATIO)))

    Runs = []
    Current = [line[0]]
    for Prev, Glyph in zip(line, line[1:]):
        Gap = Glyph[0] - (Prev[0] + Prev[2])
        if Gap <= Gap_max:
            Current.append(Glyph)
        else:
            Runs.append(Current)
            Current = [Glyph]
    Runs.append(Current)

    # 单字形段不算数字（可能是 `+` 剩下的碎片或标点）
    Runs = [Run for Run in Runs if len(Run) >= 2]
    return Runs[-1] if Runs else []


def _digit_canvas(glyph):
    """把一个字形缩放居中到统一画布，返回 float32 的 0/1 数组

    按高度等比缩放（数字高度一致，宽度才携带信息：1 很窄、0 很宽），
    所以不能用「拉伸铺满」的方式归一化。
    """
    _x, _y, w, h, Mask = glyph
    Canvas_w, Canvas_h = JIEJIE_DIGIT_CANVAS
    Scale = Canvas_h / h
    New_w = max(1, int(round(w * Scale)))
    Offset = (Canvas_w - New_w) // 2

    Canvas = np.zeros((Canvas_h, Canvas_w), dtype=np.float32)
    Source_y = np.clip(
        ((np.arange(Canvas_h) + 0.5) / Scale).astype(np.int32), 0, h - 1
    )
    Source_x = np.clip(
        ((np.arange(New_w) + 0.5) / Scale).astype(np.int32), 0, w - 1
    )
    Canvas[:, Offset:Offset + New_w] = Mask[np.ix_(Source_y, Source_x)].astype(np.float32)
    return Canvas


def _digit_distance(canvas_a, canvas_b):
    """两张画布的像素差平方均值，在 ±2 横移 / ±1 纵移内取最小值

    位移容忍是为了吸收「字形框起点差 1 像素」这种抖动——
    同一数字重切一次，外接框可能差一格，不放开位移会把它们判成两个数字。
    """
    Canvas_h, Canvas_w = canvas_a.shape
    Best = float("inf")
    for dy in (-1, 0, 1):
        for dx in (-2, -1, 0, 1, 2):
            Shifted = np.zeros_like(canvas_b)
            y0, y1 = max(0, dy), min(Canvas_h, Canvas_h + dy)
            x0, x1 = max(0, dx), min(Canvas_w, Canvas_w + dx)
            Shifted[y0:y1, x0:x1] = canvas_b[y0 - dy:y1 - dy, x0 - dx:x1 - dx]
            Diff = float(((canvas_a - Shifted) ** 2).mean())
            if Diff < Best:
                Best = Diff
    return Best


def _digit_read_run(run, prototypes):
    """把一个数字段读成整数

    :param Run:        [(x, y, w, h, mask), ...]，同一段里的字形
    :param Prototypes: {数字: 画布}
    :return:           读到的整数；任何一个字认不出就返回 None（不猜）
    """
    Text = ""
    for Glyph in run:
        Canvas = _digit_canvas(Glyph)
        Best_digit = -1
        Best_distance = float("inf")
        for digit, Prototype in prototypes.items():
            distance = _digit_distance(Canvas, Prototype)
            if distance < Best_distance:
                Best_distance = distance
                Best_digit = digit
        if Best_distance > JIEJIE_DIGIT_THRESHOLD:
            return None
        Text += str(Best_digit)

    try:
        return int(Text)
    except ValueError:      # 理论上不会发生，防御一下
        return None


_DIGIT_PROTOTYPES = {}


def clear_digit_cache():
    """清空数字模板缓存（测试用）"""
    _DIGIT_PROTOTYPES.clear()


def _digit_prototypes():
    """载入并缓存 10 张数字原型（灰度 0~1）"""
    if _DIGIT_PROTOTYPES:
        return _DIGIT_PROTOTYPES

    for digit, path in JIEJIE_DIGIT_PICS.items():
        Img = _read_template_cached(path)
        if Img is None:
            raise ValueError(f"无法找到数字模板: {path}")
        Gray = cv2.cvtColor(Img, cv2.COLOR_BGR2GRAY)
        _DIGIT_PROTOTYPES[digit] = Gray.astype(np.float32) / 255.0
    return _DIGIT_PROTOTYPES



def find_match_in_window_range(hwnd, search_range, model_path, threshold, show_flag):
    """
    在窗口内的指定区域内进行模板匹配
    """
    check_stop()
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    # 获取窗口位置和大小
    window_rect = win32gui.GetWindowRect(hwnd)
    left, top, right, bottom = window_rect

    # 截取整个窗口
    Screenshot = pyautogui.screenshot(region=(left, top, right - left, bottom - top))
    Img = cv2.cvtColor(np.array(Screenshot), cv2.COLOR_RGB2BGR)

    # 调用match_model函数，传入搜索区域
    return1, return2 = match_model(Img, model_path, threshold, show_flag, search_range=search_range, is_window_match=True)

    # 如果匹配成功，返回窗口坐标
    if return1 is not None:
        return1_window = return1
    else:
        return1_window = None

    return return1_window, return2


def find_multiple_matches_in_window(hwnd, model_path, threshold, show_flag, max_matches=10):
    """
    窗口内截图并找到多个与模板匹配的图片区域
    通过重复调用match_model实现 每次找到后蒙版盖住再找下一个
    """
    check_stop()
    # 获取窗口位置和大小
    window_rect = win32gui.GetWindowRect(hwnd)
    left, top, right, bottom = window_rect

    # 直接在全屏截图中截取窗口区域
    Screenshot = pyautogui.screenshot(region=(left, top, right - left, bottom - top))

    # 转换为OpenCV格式
    Img_original = cv2.cvtColor(np.array(Screenshot), cv2.COLOR_RGB2BGR)

    # 创建用于匹配的图像副本
    Img_working = Img_original.copy()

    positions = []  # 存储匹配位置 [(Left_up, Right_down), ...]
    scores = []  # 存储匹配得分

    # 循环查找多个匹配
    for i in range(max_matches):
        check_stop()
        # 调用现有的match_model函数
        return1, return2 = match_model(Img_working, model_path, threshold, False, None, True)

        # match_model 直接返回 float 得分
        match_score = return2

        # 如果没有找到匹配或匹配度超过阈值，停止搜索
        if return1 is None or match_score > threshold:
            break

        # 获取匹配位置
        Left_up, Right_down = return1

        # 记录匹配结果
        positions.append((Left_up, Right_down))
        scores.append(match_score)

        # 用蒙版盖住已匹配区域（避免重复检测）
        cv2.rectangle(Img_working, Left_up, Right_down, (0, 0, 0), -1)

        _sleep_with_stop(0.05)

    # 显示结果（如果启用）
    if show_flag and positions:
        # 深拷贝原始图像以避免修改
        Img_display = Img_original.copy()

        # 每个匹配位置都显示红色框和绿色点击区域框
        for Left_up, Right_down in positions:
            # 用红框标定匹配区域
            cv2.rectangle(Img_display, Left_up, Right_down, (0, 0, 255), 2)

            # 计算点击区域（与click函数中的计算一致）
            Width = Right_down[0] - Left_up[0]
            Height = Right_down[1] - Left_up[1]
            click_Left_up = (int(Left_up[0] + Width / 4), int(Left_up[1] + Height / 4))
            click_Right_down = (int(Left_up[0] + 3 * Width / 4), int(Left_up[1] + 3 * Height / 4))

            # 显示点击区域（绿色框）
            cv2.rectangle(Img_display, click_Left_up, click_Right_down, (0, 255, 0), 2)

        cv2.imshow("Multiple Window Matches", Img_display)
        cv2.waitKey(0)
        cv2.destroyAllWindows()

    # 返回结果：数量, 位置列表, 匹配度列表
    return len(positions), positions, scores


def move_to_range(hwnd, loc):
    """
    计算点击位置并移动鼠标到该位置
    :param Hwnd: 窗口句柄 如果为None则使用屏幕坐标
    :param Loc: 坐标元组 格式为[(左上x,左上y), (右下x,右下y)]
    :return: 移动到的目标坐标 (x, y) 或 0 当Loc为空时
    """
    # 移动鼠标前检查：避免用户按下中断后还多点/多移动一下
    check_stop()
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    # 检测Loc是否为空
    if not loc or len(loc) < 2:
        log_wait(f"Loc参数非法 {loc} 跳过鼠标移动操作", fallback_level0=True)
        return 0

    if hwnd:
        # 计算点击区域在窗口内的绝对坐标
        window_x, window_y, _, _ = win32gui.GetWindowRect(hwnd)
        ctypes.windll.user32.SetForegroundWindow(hwnd)
    else:
        window_x, window_y = 0, 0

    # 计算出识别区域长宽
    Width = loc[1][0] - loc[0][0]
    Height = loc[1][1] - loc[0][1]

    # 计算点击区域（在识别区域内部的1/4到3/4范围内随机点击）
    target_x = window_x + loc[0][0] + Width / 4 + random.randint(0, Width) / 2
    target_y = window_y + loc[0][1] + Height / 4 + random.randint(0, Height) / 2

    # 移动鼠标到目标位置
    pyautogui.moveTo(x=target_x, y=target_y)

    return target_x, target_y


def click(hwnd, loc, wait_seconds):
    """
    接受一个坐标元组 自动点击
    :param Hwnd: 窗口句柄 如果为None则使用屏幕坐标
    :param Loc: 坐标元组 格式为[(左上x,左上y), (右下x,右下y)]
    :param Wait: 点击后自动延时的等待时间
    :return: None
    """
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    # 先移动鼠标到目标位置
    if not move_to_range(hwnd, loc):
        log_wait("点击位置无效 跳过点击操作", fallback_level0=True)
        return 0
    else:
        # 执行点击操作
        pyautogui.click(button="left")
        _sleep_with_stop(wait_seconds)
        return 1


def find_and_click_window(hwnd, model_path, threshold, message_ok, message_fail):
    check_stop()
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    Range, Matchs = find_match_in_window(hwnd, model_path, threshold, 0)
    if not Matchs:
        Matchs = 0
    if Range and (len(Range) >= 2):
        Range, Matchs = find_match_in_window(hwnd, model_path, threshold, 0)
        if click(hwnd, Range, 1):
            log_info(message_ok, score=Matchs)
            return 1
        else:
            log_info(f"点击失败 {message_fail}", score=Matchs)
            return 0
    else:
        log_info(message_fail, score=Matchs)
        return 0


def find_match_in_screen(model_path, threshold, show_flag):
    """
    全屏截图并找到与模板匹配的图片区域
    """
    check_stop()
    # 截取屏幕
    Screenshot = pyautogui.screenshot()

    # 转换为OpenCV格式
    Img = cv2.cvtColor(np.array(Screenshot), cv2.COLOR_RGB2BGR)

    # 调用内部模板匹配函数
    return match_model(Img, model_path, threshold, show_flag)


def find_and_click_screen(model_path, threshold, message_ok, message_fail):
    Range, Matchs = find_match_in_screen(model_path, threshold, 0)
    if not Matchs:
        Matchs = 0
    if Range:
        click(None, Range, 1)
        log_info(message_ok, score=Matchs)
        return 1
    else:
        log_info(message_fail, score=Matchs)
        return 0


def read_config(file_path):
    """
    读取YAML配置文件

    文件不存在、内容为空或格式损坏时返回空字典，而不是抛异常。
    配置损坏不应该让 GUI 在启动时就崩掉——具体是哪个文件、什么原因，由日志暴露；
    真正依赖配置内容的调用方会在取键时失败，报错位置更准确。

    :param FILE_PATH: 配置文件路径
    :return: 解析后的配置字典；无法读取或解析时返回 {}
    """
    if not os.path.exists(file_path):
        return {}

    try:
        yaml = ruamel.yaml.YAML()
        with open(file_path, "r", encoding="utf-8") as f:
            data = yaml.load(f)
    except (OSError, UnicodeDecodeError, ruamel.yaml.YAMLError) as error:
        reason = str(error).splitlines()[0] if str(error) else type(error).__name__
        log_info(f"配置文件无法解析，按空配置处理: {file_path}", level=0)
        log_info(reason, level=0)
        return {}

    # 空文件解析结果是 None，统一成空字典，避免调用方对 None 取键
    return data if data is not None else {}


def write_config(file_path, data):
    """
    将配置写入文件
    """
    yaml = ruamel.yaml.YAML()
    # 设置保留引号格式和缩进
    yaml.preserve_quotes = True
    yaml.indent(mapping=2, sequence=4, offset=2)
    with open(file_path, "w", encoding="utf-8") as file:
        yaml.dump(data, file)


def _backup_corrupt_config(file_path):
    """把损坏的配置文件另存为带时间戳的 .bak，返回备份路径；失败返回 None

    check_lasttime 在配置损坏时会把文件重置为初始值，原内容若不先备份就永久丢失。
    备份文件名形如 Last_times.yml.corrupt-20261021-204700.bak，与配置同目录。
    """
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_path = f"{file_path}.corrupt-{stamp}.bak"
    try:
        shutil.copy2(file_path, backup_path)
        return backup_path
    except OSError as error:
        log_wait(f"备份损坏配置失败: {error}", fallback_level0=True)
        return None
