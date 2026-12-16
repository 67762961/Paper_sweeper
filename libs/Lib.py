import win32gui
import win32con
import ctypes
import cv2
import pyautogui
import pydirectinput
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
import subprocess
import threading
import yaml
from libs.Basic_Lib import (
    TaskStopped,
    _backup_corrupt_config,
    _digit_glyphs,
    _digit_group_lines,
    _digit_prototypes,
    _digit_read_run,
    _digit_rightmost_run,
    _sleep_with_stop,
    check_stop,
    click,
    find_and_click_screen,
    find_and_click_window,
    find_match_in_screen,
    find_match_in_window,
    read_config,
    write_config,
)


def Sleep_print(Wait_time):
    if Wait_time <= 1:
        print("        WAIT- sssss 等待{Time}秒钟".format(Time=Wait_time))
        _sleep_with_stop(Wait_time)
    else:
        Sleep_print_long(Wait_time)


def Esc_print(Hwnd):
    check_stop()
    ctypes.windll.user32.SetForegroundWindow(Hwnd)
    _sleep_with_stop(0.1)
    pydirectinput.press("esc")
    _sleep_with_stop(0.1)
    print("        QUIT- ccccc 按Esc退出")
    return Itface_Quit(Hwnd)


def Find_windows(title):
    """
    寻找与标题相符的句柄
    :param title:   窗口标题
    :return:        返回符合的窗口列表
    """

    # 枚举窗口
    def callback(hwnd, hwnds):
        if win32gui.IsWindowVisible(hwnd) and title in win32gui.GetWindowText(hwnd):
            hwnds.append(hwnd)
        return True

    check_stop()
    hwnds = []
    win32gui.EnumWindows(callback, hwnds)
    if hwnds:
        return hwnds[0]
    else:
        print("        INFO- ----- 未检测到窗口", title, "正在尝试启动游戏")
        Log_in(title)
        return Find_windows(title)


def Log_in(title):
    check_stop()
    config = read_config(paths.SETTING)
    launch_cmd = config["启动项"][title]["启动命令"]
    subprocess.Popen(launch_cmd, shell=True)
    print("        INFO- -----", title, "正在启动")
    _sleep_with_stop(25)
    Hwnd = Find_windows(title)

    for Wait in range(100):
        check_stop()
        Range, Matchs = find_match_in_window(Hwnd, "./pic/common/适龄提示标.png", 0.03, 0)
        if Range:
            Sleep_print(1)
            print("        INFO-", Matchs, "检测到适龄提示界面 点击进入游戏")
            click(Hwnd, [(830, 940), (1085, 1010)], 1)
            Sleep_print(1)
            Range, Matchs = find_match_in_window(Hwnd, "./pic/common/适龄提示标.png", 0.03, 0)
            if not Range:
                print("        INFO-", Matchs, "未检测到适龄提示界面 已经进入游戏")
                Sleep_print(5)
                return 1
        else:
            print("        INFO-", Matchs, "未检测到适龄提示界面")
            print("        WAIT- wwwww 等待准备 已等待 {waittime} 秒".format(waittime=Wait * 1 + 20))
            Sleep_print(1)


# ---- 系统动作（GUI「关闭模拟器」按钮）----
# 与任务流程完全解耦：这些函数不在任务线程里跑，也不依赖中断机制。
# 关键约束：**只读枚举窗口，绝不调用 Find_windows**——那个函数找不到窗口时会去
# 启动游戏（Log_in），"关闭"场景一旦复用它就变成"先启动再关闭"，还会卡 25 秒以上。


def find_windows_silent(title):
    """按标题子串只读枚举可见窗口，找不到返回 None

    与 Find_windows 的唯一区别：**不启动游戏**。关闭模拟器只能用它。
    """
    hwnds = []

    def callback(hwnd, collected):
        if win32gui.IsWindowVisible(hwnd) and title in win32gui.GetWindowText(hwnd):
            collected.append(hwnd)
        return True

    win32gui.EnumWindows(callback, hwnds)
    return hwnds[0] if hwnds else None


def controlled_accounts(config=None):
    """受程序管理的账号名列表（即 Setting.yml 里 启动项 的 key）

    这是"受程序掌握"的唯一判定依据：只有登记过的账号窗口才会被关闭，
    用户手动开的、标题不匹配的窗口一律不碰。
    """
    config = read_config(paths.SETTING) if config is None else config
    launch_items = (config or {}).get("启动项") or {}
    if not isinstance(launch_items, dict):
        return []
    return [account for account in launch_items.keys()]


def _launch_commands(config=None):
    """返回 {账号: 启动命令字符串}；缺失或格式异常时跳过该账号"""
    config = read_config(paths.SETTING) if config is None else config
    launch_items = (config or {}).get("启动项") or {}
    if not isinstance(launch_items, dict):
        return {}
    commands = {}
    for account, item in launch_items.items():
        if isinstance(item, dict):
            command = item.get("启动命令")
            if isinstance(command, str) and command.strip():
                commands[account] = command.strip()
    return commands


def parse_instance_number(launch_cmd):
    """从启动命令里取出 MuMu 实例号（-v N 的 N），解析失败返回 None

    形如 "...MuMuNxMain.exe -p com.xxx -v 1" -> 1
    """
    if not launch_cmd:
        return None
    match = re.search(r"-v\s+(\d+)", launch_cmd)
    return match.group(1) if match else None


def _launch_exe_dir(launch_cmd):
    """从启动命令里取出主程序所在目录，解析失败返回 None

    不写死任何安装路径：MuMu 装在哪、换盘符、升级换目录都从
    Setting.yml 的启动命令推导，那里已经是权威来源。
    """
    if not launch_cmd:
        return None
    match = re.search(r'"?([A-Za-z]:[^"]*?\.exe)"?', launch_cmd, re.IGNORECASE)
    if not match:
        return None
    return os.path.dirname(match.group(1).replace("\\", os.sep).replace("/", os.sep))


def find_mumu_manager(launch_cmd, config=None):
    """定位 MuMuManager.exe，找不到返回 None

    优先级：
    1. Setting.yml 的 模拟器.MuMuManager（可选键，用户想显式指定时的逃生口）
    2. 从启动命令推导出的主程序目录 → 同目录 / 上一级 / shell 子目录
    3. 都找不到 → None（调用方降级为关窗口）
    """
    explicit = (read_config(paths.SETTING) if config is None else config) or {}
    simulator = explicit.get("模拟器") or {}
    if isinstance(simulator, dict):
        manual = simulator.get("MuMuManager")
        if isinstance(manual, str) and manual.strip() and os.path.isfile(manual.strip()):
            return manual.strip()

    exe_dir = _launch_exe_dir(launch_cmd)
    if not exe_dir:
        return None

    parent = os.path.dirname(exe_dir)
    candidates = (
        os.path.join(exe_dir, "MuMuManager.exe"),
        os.path.join(parent, "MuMuManager.exe"),
        os.path.join(parent, "shell", "MuMuManager.exe"),
    )
    for candidate in candidates:
        if os.path.isfile(candidate):
            return candidate
    return None


def _run_manager(manager_path, args, timeout=15):
    """调用 MuMuManager 并解析其 JSON 输出，成功返回 True

    MuMuManager 的约定是输出 {"errcode": 0, "errmsg": ""}，errcode 为 0 表示成功。
    进程起不来、超时、输出不是 JSON 都按失败处理，由调用方降级。
    """
    try:
        completed = subprocess.run(
            [manager_path] + list(args),
            capture_output=True,
            timeout=timeout,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError) as error:
        print("        WAIT- ----- MuMuManager 调用失败:", error)
        return False

    output = (completed.stdout or b"").decode("utf-8", errors="replace").strip()
    if not output:
        return False
    try:
        payload = json.loads(output)
    except ValueError:
        # 老版本可能直接输出纯文本，返回码为 0 也认
        return completed.returncode == 0
    if isinstance(payload, dict):
        return payload.get("errcode", 0) == 0
    return completed.returncode == 0


def shutdown_via_manager(manager_path, indexes):
    """按实例号关机；两种子命令顺序都试，任一成功即返回 True

    不同 MuMu 大版本的参数位置不同（control -v N shutdown / control shutdown -v N），
    这里不猜版本，两种都试一遍，都失败再由调用方降级为关窗口。
    """
    index_arg = ",".join(str(index) for index in indexes)
    attempts = (
        ["control", "-v", index_arg, "shutdown"],
        ["control", "shutdown", "-v", index_arg],
    )
    for args in attempts:
        if _run_manager(manager_path, args):
            print("        INFO- ----- 已通过 MuMuManager 请求关机 实例:", index_arg)
            return True
        print("        INFO- ----- MuMuManager 关机命令未成功 尝试下一种写法:", " ".join(args))
    return False


def close_emulators(wait_seconds=2):
    """关闭所有受程序管理的模拟器窗口

    流程：MuMuManager 按实例号关机（最干净）→ 等待 → 复查
          仍在的窗口逐个发 WM_CLOSE（兜底）

    :return: {"closed": [账号...], "missing": [...], "stuck": [...]}
             closed  本次确认已关闭的账号
             missing 本来就没在运行的账号
             stuck   发了 WM_CLOSE 但窗口仍在的账号
    """
    result = {"closed": [], "missing": [], "stuck": []}

    config = read_config(paths.SETTING) or {}
    commands = _launch_commands(config)
    accounts = controlled_accounts(config)
    if not accounts:
        print("        INFO- ----- Setting.yml 未登记任何启动项 无可关闭的模拟器")
        return result

    # 关闭前先记录哪些账号本来就在跑，用来区分 closed 与 missing
    running_before = {account: find_windows_silent(account) for account in accounts}
    alive = [account for account, hwnd in running_before.items() if hwnd]

    if not alive:
        print("        INFO- ----- 未发现正在运行的受控模拟器窗口")
        result["missing"] = list(accounts)
        return result

    # 第一级：MuMuManager 按实例号关机（虚拟机正常退出，最干净）
    manager_path = None
    for account in alive:
        manager_path = find_mumu_manager(commands.get(account), config)
        if manager_path:
            break

    if manager_path:
        print("        INFO- ----- 使用 MuMuManager:", manager_path)
        indexes = [parse_instance_number(commands.get(account)) for account in alive]
        indexes = [index for index in indexes if index is not None]
        if indexes:
            shutdown_via_manager(manager_path, indexes)
            try:
                _sleep_with_stop(wait_seconds)
            except TaskStopped:
                print("        QUIT- ----- 关闭模拟器收到中断请求 已停止")
                return result
    else:
        print("        INFO- ----- 未找到 MuMuManager 降级为关窗口")

    # 第二级：仍在的窗口逐个发 WM_CLOSE（只关窗口，虚拟机由 MuMu 自己回收）
    for account in alive:
        hwnd = find_windows_silent(account)
        if hwnd is None:
            continue
        try:
            win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
            print("        INFO- ----- 已向窗口发送关闭消息:", account)
        except Exception as error:
            print("        WAIT- ----- 发送关闭消息失败:", account, error)

    # 复查：关掉的算 closed，仍在的算 stuck，原本没开的算 missing
    for account in accounts:
        if account not in alive:
            result["missing"].append(account)
            continue
        if find_windows_silent(account) is None:
            result["closed"].append(account)
        else:
            result["stuck"].append(account)

    print(
        "        INFO- ----- 关闭模拟器完成 已关闭 {closed} 个 未运行 {missing} 个 仍残留 {stuck} 个".format(
            closed=len(result["closed"]),
            missing=len(result["missing"]),
            stuck=len(result["stuck"]),
        )
    )
    return result
JIEJIE_YIELD_BOX_X = 0.55           # 数字区粗定位：右半边起点（占窗口宽比例）
JIEJIE_YIELD_BOX_Y = 0.45           # 数字区粗定位：下半部起点（占窗口高比例）


def jiejie_read_yield(Img, Box=None):
    """读寄养结界右侧面板的收益数字（勾玉 / 体力后面的那个数）

    面板上有两行数字：上面是「式神经验 +NNNNN」，下面是「勾玉/体力 +NN」。
    这里只读**下面那一行**，因为寄养优先级只看勾玉 / 体力。

    :param Img: cv2 BGR 图像（通常来自 Screenshot_window）
    :param Box: 数字区粗定位 (x, y, w, h)；None 表示按窗口右下区域自动取
    :return:    收益值；认不出返回 None（调用方必须把 None 当作「没有数据」）
    """
    check_stop()
    Img = np.asarray(Img)

    if Box is None:
        Height, Width = Img.shape[0:2]
        Origin_x = int(Width * JIEJIE_YIELD_BOX_X)
        Origin_y = int(Height * JIEJIE_YIELD_BOX_Y)
        Region = Img[Origin_y:, Origin_x:]
    else:
        x, y, w, h = Box
        Origin_x, Origin_y = x, y
        Region = Img[y:y + h, x:x + w]

    if Region.size == 0:
        return None

    Glyphs = _digit_glyphs(Region, 0, 0)
    Lines = _digit_group_lines(Glyphs)
    if len(Lines) < 2:
        return None

    # 只保留「字高接近最大字高」的行：真正的数字行字号统一，
    # 而界面上的小图标、标点会形成矮行，先剔掉再取最后一行。
    Heights = [sorted(g[3] for g in Line)[len(Line) // 2] for Line in Lines]
    Top = max(Heights)
    Digit_lines = [Line for Line, Med in zip(Lines, Heights) if Med >= Top * 0.85]
    if len(Digit_lines) < 2:
        return None

    # 最后一行就是收益行（上一行是「式神经验 +NNNNN」，字号相同但数值不是收益）
    Run = _digit_rightmost_run(Digit_lines[-1])
    if not Run:
        return None

    Prototypes = _digit_prototypes()
    return _digit_read_run(Run, Prototypes)


def Sleep_print_long(Wait_time):

    print("        WAIT- sssss 等待{Time}秒钟".format(Time=Wait_time))
    _sleep_with_stop(Wait_time)

    # 拒绝协作
    if Wait_time > 1:
        Range, Matchs = find_match_in_screen("./pic/common/拒绝协作.png", 0.01, 0)
        if Range:
            find_and_click_screen("./pic/common/拒绝协作.png", 0.01, "拒绝协作", "未发现协作")


def check_lasttime(Account, Times_name):
    """
    检测上次运行的时间 如果文件或配置不存在则自动创建
    使用ruamel.yaml处理YAML格式配置文件

    配置损坏时会重置为初始值，但重置前会把原文件备份成 .corrupt-*.bak，
    避免用户的历史记录被静默清空。
    """
    file_path = paths.LAST_TIMES

    # 初始化ruamel.yaml
    yaml = ruamel.yaml.YAML()
    yaml.preserve_quotes = True
    yaml.indent(mapping=2, sequence=4, offset=2)
    CommentedMap = ruamel.yaml.comments.CommentedMap

    # 确保状态目录存在（同时把旧布局 config/Last_times.yml 迁过来）
    paths.ensure_state_dir()
    config_dir = os.path.dirname(file_path)
    if config_dir and not os.path.exists(config_dir):
        try:
            os.makedirs(config_dir, exist_ok=True)
            print("创建配置目录: ", config_dir)
        except OSError as e:
            print("无法创建目录 ", config_dir, ":", e)
            return datetime(2000, 1, 1, 0, 0)

    # 检查文件是否存在 不存在则创建
    if not os.path.exists(file_path):
        print("配置文件不存在 创建新文件: ", file_path)
        try:
            # 创建空的CommentedMap以保留YAML结构
            config = CommentedMap()
            # 使用ruamel.yaml保存空配置
            with open(file_path, "w", encoding="utf-8") as f:
                yaml.dump(config, f)
            config = CommentedMap()
        except Exception as e:
            print("创建配置文件失败: ", e)
            return datetime(2000, 1, 1, 0, 0)
    else:
        # 文件存在 正常读取
        try:
            with open(file_path, "r", encoding="utf-8") as file:
                content = file.read().strip()
                if not content:  # 处理空文件情况
                    config = CommentedMap()
                else:
                    config = yaml.load(content)
                    if config is None:  # 处理YAML文件内容为null的情况
                        config = CommentedMap()
        except (OSError, UnicodeDecodeError, ruamel.yaml.YAMLError) as error:
            print("        WAIT- ----- 读取配置文件失败:", str(error).splitlines()[0] if str(error) else type(error).__name__)
            # 尝试使用更宽松的方式重新读取
            try:
                with open(file_path, "r", encoding="utf-8") as file:
                    config = yaml.load(file) or CommentedMap()
            except (OSError, UnicodeDecodeError, ruamel.yaml.YAMLError) as retry_error:
                # 文件确实坏了：重置前先备份，否则历史记录会被静默清空
                backup_path = _backup_corrupt_config(file_path)
                print("        WAIT- ----- 配置文件格式错误，将重置为初始值")
                if backup_path:
                    print("        WAIT- ----- 原文件已备份:", backup_path)
                else:
                    print("        WAIT- ----- 备份失败，原文件内容将丢失")
                print("        WAIT- ----- 原因:", str(retry_error).splitlines()[0] if str(retry_error) else type(retry_error).__name__)
                config = CommentedMap()

    # 确保配置是CommentedMap类型
    if not isinstance(config, CommentedMap):
        config = CommentedMap(config)

    # 确保Account键存在
    if Account not in config:
        config[Account] = CommentedMap()

    # 确保Account对应的值也是CommentedMap类型
    if not isinstance(config[Account], (dict, CommentedMap)):
        config[Account] = CommentedMap({Times_name: config[Account]})

    Times_need_str = config[Account].get(Times_name, None)

    # 解析时间字符串
    if Times_need_str is not None:
        try:
            Times_need = datetime.fromisoformat(Times_need_str)
        except (ValueError, TypeError):
            print(f"时间格式错误: {Times_need_str}，将使用默认时间")
            Times_need = None
    else:
        Times_need = None

    if Times_need is not None:
        print("        TIME- ----- ", Times_need.strftime("%Y-%m-%d %H:%M:%S"))
        return Times_need
    else:
        print("        TIME- ----- 没有记录上次时间 已重置初始化值")
        Initial_time = datetime(2000, 1, 1, 0, 0)
        config[Account][Times_name] = Initial_time.isoformat()

        # 安全写入配置
        try:
            with open(file_path, "w", encoding="utf-8") as f:
                yaml.dump(config, f)
            print("配置已更新并保存")
        except Exception as e:
            print("保存配置失败: ", e)

        return Initial_time


# ---- 结界养成配置（config/Setting.yml 的「结界养成」段）----
# 段名与 run_accounts_task 的任务键同名，便于日志对照；段内每个账号一组配置。
#
# **为什么放这里而不是 ui/**：任务层不能 import ui/（ui → main → 任务模块会成环），
# 根目录白名单也不允许新增顶层模块。枚举与归一化留在这里，界面层
# （ui/jiejie_settings.py）反向复用它，从而保证「弹窗能选出来的」与
# 「任务层能接受的」永远是同一套规则。

JIEJIE_SECTION = "结界养成"
JIEJIE_KEY_CARD = "优先结界卡"       # 太鼓 / 斗鱼
JIEJIE_KEY_PRIORITY = "寄养优先级"   # 4 项，越靠左越优先

JIEJIE_CARD_OPTIONS = ("太鼓", "斗鱼")
JIEJIE_PRIORITY_OPTIONS = ("六星太鼓", "六星斗鱼", "五星太鼓", "五星斗鱼")
JIEJIE_PRIORITY_COUNT = 4

# 默认值 = 本次改动之前写死的行为，老配置缺段缺键时零迁移
JIEJIE_DEFAULT_CARD = "太鼓"
JIEJIE_DEFAULT_PRIORITY = ("六星太鼓", "六星斗鱼", "五星太鼓", "五星斗鱼")

# 配置值就是模板文件名（pic/guild/ 下的同名图片），不另设显示名
JIEJIE_PRIORITY_PICS = {
    "六星太鼓": "./pic/guild/六星太鼓.png",
    "六星斗鱼": "./pic/guild/六星斗鱼.png",
    "五星太鼓": "./pic/guild/五星太鼓.png",
    "五星斗鱼": "./pic/guild/五星斗鱼.png",
}

# 结界卡池的列表页签（放置结界卡时按优先顺序点开）
JIEJIE_CARD_LIST_PICS = {
    "太鼓": "./pic/guild/太鼓列表.png",
    "斗鱼": "./pic/guild/斗鱼列表.png",
}

# 各档位的已知封顶收益（6 小时寄养，含 1.4 倍加成）
# 太鼓六星满时率 9 勾/时 → 76；斗鱼六星满时率 18 体/时 → 151。
# 扫到封顶值就说明本档不可能更好，可以提前结束这一档的剩余扫描。
#
# 键是「档位」（六星太鼓/五星斗鱼），不是「类型」（太鼓/斗鱼）：
# 同一类型里六星与五星的上限并不相同——六星斗鱼能到 151，五星斗鱼最高
# 只到 134；太鼓这边六星 67~76、五星 59~67。若按类型记，「五星斗鱼读到
# 134」永远够不到斗鱼的 151，这一档的剩余行会被白点一遍。
JIEJIE_YIELD_CAP = {
    "六星太鼓": 76,
    "五星太鼓": 67,
    "六星斗鱼": 151,
    "五星斗鱼": 134,
}


def jiejie_yield_cap(priority_name):
    """取某个档位的收益上限：``六星太鼓`` → 76

    :param priority_name: ``寄养优先级`` 的一项（六星太鼓 / 六星斗鱼 / 五星太鼓 / 五星斗鱼）
    :return:              上限值；无法识别时返回 None（调用方按「没有上限」处理）
    """
    return JIEJIE_YIELD_CAP.get(str(priority_name))


def jiejie_card_type(priority_name):
    """从档位名取出类型：``六星太鼓`` → ``太鼓``

    :param priority_name: ``寄养优先级`` 的一项（六星太鼓 / 六星斗鱼 / 五星太鼓 / 五星斗鱼）
    :return:              类型名；无法识别时返回空串（调用方按「没有封顶」处理）
    """
    for name in JIEJIE_CARD_OPTIONS:
        if name in str(priority_name):
            return name
    return ""


def normalize_jiejie_card(value, warnings=None):
    """把「优先结界卡」修成太鼓或斗鱼

    只有两项，没有「不放置」这个第三态：「今天不放卡」是「结界卡未耗尽」这条
    既有判据自己得出的结果，不需要用户配置。

    :param value:    配置里的原始值
    :param warnings: 可选列表，非法取值会追加一条回落原因
    :return:         ``太鼓`` 或 ``斗鱼``
    """
    if isinstance(value, str) and value in JIEJIE_CARD_OPTIONS:
        return value
    if value is not None and warnings is not None:
        warnings.append(
            f"「{JIEJIE_KEY_CARD}」取值 {value!r} 不受支持，已按 {JIEJIE_DEFAULT_CARD!r} 执行"
        )
    return JIEJIE_DEFAULT_CARD


def normalize_jiejie_priority(values, warnings=None):
    """把「寄养优先级」修成恰好 4 项、互不相同、都在枚举内

    规则：**先出现者保留**——后出现的重复项换成池中第一个还没被占用的值；
    非法值视同缺位，同样按 ``JIEJIE_PRIORITY_OPTIONS`` 的顺序补。
    输出永远是那 4 个卡名的一个排列。

    弹窗的「撞车自动改派」也走这个函数：第 N 级抢了第 M 级（M > N）的值时，
    第 M 级作为较后者被改派，效果正好是需求里的「后面的让位」。

    :param values:   配置里的原始值（列表 / 元组 / 其它任意值）
    :param warnings: 可选列表，回落原因会追加进去
    :return:         长度恒为 4 的新列表
    """
    if values is None:
        items = []
    elif isinstance(values, (list, tuple)):
        items = list(values)
    else:
        if warnings is not None:
            warnings.append(
                f"「{JIEJIE_KEY_PRIORITY}」不是列表，已按默认值执行"
            )
        items = []

    if items and len(items) != JIEJIE_PRIORITY_COUNT and warnings is not None:
        warnings.append(
            f"「{JIEJIE_KEY_PRIORITY}」应为 {JIEJIE_PRIORITY_COUNT} 项，"
            f"实际 {len(items)} 项，已按 {JIEJIE_PRIORITY_COUNT} 项执行"
        )

    result = [None] * JIEJIE_PRIORITY_COUNT
    taken = set()
    for index in range(JIEJIE_PRIORITY_COUNT):
        if index >= len(items):
            continue
        value = items[index]
        if not isinstance(value, str) or value not in JIEJIE_PRIORITY_OPTIONS:
            if warnings is not None:
                warnings.append(
                    f"寄养优先级第 {index + 1} 项 {value!r} 不受支持，已按顺序补默认值"
                )
            continue
        if value in taken:
            if warnings is not None:
                warnings.append(
                    f"寄养优先级第 {index + 1} 项 {value!r} 与更靠前的项重复，已换成一个未占用的值"
                )
            continue
        result[index] = value
        taken.add(value)

    # 空位按池序补齐：空位数恒等于池中剩余项数（4 个选项、4 个位置）
    pool = [option for option in JIEJIE_PRIORITY_OPTIONS if option not in taken]
    for index in range(JIEJIE_PRIORITY_COUNT):
        if result[index] is None:
            result[index] = pool.pop(0)
    return result


def jiejie_card_order(card):
    """两张结界卡的尝试顺序：优先的那张在前

    :param card: ``太鼓`` 或 ``斗鱼``（非法值按默认的太鼓处理）
    :return:     二元组，如 ``("太鼓", "斗鱼")``
    """
    first = normalize_jiejie_card(card)
    rest = [option for option in JIEJIE_CARD_OPTIONS if option != first]
    return (first, rest[0])


def jiejie_priority_cards(priority):
    """把寄养优先级转成 ((卡名, 模板路径), ...)，顺序即尝试顺序

    :param priority: 4 项配置值（会被归一化，非法/重复自动修正）
    :return:         元组，每项 ``(卡名, "./pic/guild/<卡名>.png")``
    """
    return tuple(
        (name, JIEJIE_PRIORITY_PICS[name])
        for name in normalize_jiejie_priority(priority)
    )


def load_jiejie_settings(Account=None, path=None):
    """读取某账号的结界养成配置；任何异常都回落默认值，绝不抛

    默认值就是本次改动之前写死的行为，所以老配置（没有「结界养成」段）
    跑起来与以前完全一致。

    :param Account: 账号名（「结界养成」段的子键，与「启动项」同名）；
                    None 表示不区分账号，直接取默认值
    :param path:    配置文件路径，默认 ``config/Setting.yml``
    :return:        ``{"card": str, "priority": list[str], "warnings": [str]}``
    """
    warnings = []
    try:
        config = read_config(path or paths.SETTING)
    except Exception as error:      # read_config 已兜住常见异常，这里只是不信任
        config = {}
        warnings.append(f"读取结界养成配置失败：{error}")

    section = config.get(JIEJIE_SECTION) if isinstance(config, dict) else None
    account_config = None
    if isinstance(section, dict) and Account is not None:
        account_config = section.get(Account)
    if not isinstance(account_config, dict):
        account_config = {}

    return {
        "card": normalize_jiejie_card(account_config.get(JIEJIE_KEY_CARD), warnings),
        "priority": normalize_jiejie_priority(
            account_config.get(JIEJIE_KEY_PRIORITY), warnings
        ),
        "warnings": warnings,
    }


# ---- 任务准入策略（供 run_accounts_task 使用）----
# 每个策略接收 (上次完成时间, 当前时间)，返回 True 表示本次可以执行。


def read_accounts():
    """读取 Last_times.yml 中的账号列表，保持文件中的顺序"""
    config_data = read_config(paths.LAST_TIMES)
    return list(config_data.keys())


def ready_daily(last_time, now):
    """当日未完成才执行：上次完成时间不是今天"""
    return last_time.date() != now.date()


def ready_weekly(last_time, now):
    """本周未完成才执行：按 ISO 周比较"""
    return last_time.isocalendar()[1] != now.isocalendar()[1]


def ready_after(hours):
    """距上次完成满 N 小时才执行（工厂函数）

    :param hours: 冷却小时数
    :return:      准入判断函数，带 hours 属性供 skip_text 生成文案
    """

    def check(last_time, now):
        return abs(now - last_time) >= timedelta(hours=hours)

    check.hours = hours
    return check


def skip_text(name, ready):
    """按准入策略生成 SKIP 日志文案

    :param name:  任务名
    :param ready: 准入判断函数（ready_daily / ready_weekly / ready_after 的产物）
    """
    if ready is ready_daily:
        return "        SKIP- ----- 今日已完成" + name + "任务 跳过"
    if ready is ready_weekly:
        return "        SKIP- ----- 本周已完成" + name + "任务 跳过"
    hours = getattr(ready, "hours", None)
    if hours:
        hours_cn = {1: "一小时", 6: "六小时"}.get(hours, str(hours) + "小时")
        return "        SKIP- ----- " + name + "任务时间间隔未满" + hours_cn + " 跳过"
    return "        SKIP- ----- " + name + "任务未到执行时间 跳过"


def write_task_time(Account, Times_name):
    """把某账号某任务的成功时间写回 Last_times.yml

    :param Account:    账号名（Last_times.yml 的顶层键）
    :param Times_name: 任务键（如「逢魔之时」「邮件领取」）
    :return:           写入的时间字符串，便于调用方打印 TIME- 日志
    """
    config = read_config(paths.LAST_TIMES)
    Now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    config[Account][Times_name] = Now
    write_config(paths.LAST_TIMES, config)
    return Now


# ---- 单账号任务的固定流程 ----

TASK_LINE_WIDTH = 84  # 任务分隔线总宽度（统一值）


def _task_line(title):
    """输出一条总宽 TASK_LINE_WIDTH 的 TASK- 分隔线"""
    print("TASK- ----- " + title + " " + "-" * (TASK_LINE_WIDTH - 12 - len(title) - 1))


def _fmt_window(window):
    """把时间窗 (time, time) 格式化为 'HH:MM-HH:MM'"""
    return window[0].strftime("%H:%M") + "-" + window[1].strftime("%H:%M")


def run_accounts_task(name, ready, work, window=None, write_back=True):
    """单账号任务的固定流程：时间窗 → 遍历账号 → 准入判断 → 执行业务 → 写回时间

    所有日志文案由任务名与时间窗自动生成，调用方只需描述"这个任务是什么"。

    :param name:       任务名（同时是 Last_times.yml 的任务键）
    :param ready:      准入判断函数 (last_time, now) -> bool；
                       None 表示硬跑：不读上次时间、不判断冷却与时间窗，直接执行
    :param work:       业务执行函数 (Account) -> 真值表示成功
    :param window:     时间窗 (begin, end)，None 表示不限；ready=None 时忽略
    :param write_back: 成功后是否写回时间（纸人奖励不写回）
    """
    _task_line("开始" + name + "任务")

    if ready is not None:
        # ---- 按需跑：时间窗 + 读上次时间 + 冷却判断 ----
        now = datetime.now()
        if window is not None:
            if not (window[0] <= now.time() <= window[1]):
                print("TASK- ----- 当前时间不在" + _fmt_window(window) + "之间 跳过")
                _task_line(name + "任务结束")
                return
            print("TASK- ----- 当前时间在" + _fmt_window(window) + "之间 开始执行" + name + "任务")

        for Account in read_accounts():
            check_stop()
            print("    切换到 ", Account, " 账号")
            print("        TIME- ----- 读取上次账号", Account, "完成" + name + "任务时间")
            last_time = check_lasttime(Account, name)
            now = datetime.now()
            if ready(last_time, now):
                if work(Account):
                    Now = write_task_time(Account, name) if write_back else None
                    if write_back:
                        print("        TIME- ----- 本次" + name + "完成时间")
                        print("        TIME- ----- ", Now)
                    else:
                        # 不写回的任务（如纸人奖励）只打印时间，不打印"本次…完成时间"
                        print("        TIME- ----- ", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
                    print("        TASK- ----- " + name + "任务完成")
                else:
                    print("        TASK- ----- " + name + "任务执行过程中出现错误 中断任务")
            else:
                print(skip_text(name, ready))
    else:
        # ---- 硬跑：不读上次时间，直接执行 ----
        for Account in read_accounts():
            check_stop()
            print("    切换到 ", Account, " 账号")
            if work(Account):
                Now = write_task_time(Account, name) if write_back else None
                if write_back:
                    print("        TIME- ----- 本次" + name + "完成时间")
                    print("        TIME- ----- ", Now)
                else:
                    # 不写回的任务（如纸人奖励）只打印时间，不打印"本次…完成时间"
                    print("        TIME- ----- ", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
                print("        TASK- ----- " + name + "任务完成")
            else:
                print("        TASK- ----- " + name + "任务执行过程中出现错误 中断任务")

    _task_line(name + "任务结束")


# ---- 双账号协作任务的固定流程 ----


def write_task_time_pair(Accounts, Times_name):
    """把同一时间写回多个账号（一次读、全部写、一次存）

    :param Accounts:   账号容器，支持 Accounts[0] / Accounts[1] 索引
                       （list 或 dict 均可，与 Task_Liao_30 的参数形式保持一致）
    :param Times_name: 任务键
    :return:           写入的时间字符串
    """
    config = read_config(paths.LAST_TIMES)
    Now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for i in range(len(Accounts)):
        config[Accounts[i]][Times_name] = Now
    write_config(paths.LAST_TIMES, config)
    return Now


def run_shared_task(name, pair, work, window=None):
    """双账号协作任务的固定流程：两账号一起判定，任一未完成则整体执行一次

    与 run_accounts_task 的区别：
    - 判定是「或」：任一账号未完成就执行
    - 业务只执行一次（需要两个窗口同时操作）
    - 成功时给主副账号都写回时间

    :param name:   任务名（Last_times.yml 的任务键）
    :param pair:   取主副账号的回调 () -> [主账号, 副账号]（通常来自 Setting.yml）
    :param work:   业务执行函数 (Accounts) -> 真值表示成功
    :param window: 时间窗 (begin, end)，None 表示不限
    """
    _task_line("开始" + name + "任务")

    now = datetime.now()
    if window is not None:
        if not (window[0] <= now.time() <= window[1]):
            print("TASK- ----- 时间不在" + _fmt_window(window) + "之间 跳过")
            _task_line(name + "任务结束")
            return
        print("TASK- ----- 当前时间在" + _fmt_window(window) + "之间 可以执行" + name + "任务")

    # 用 Last_times.yml 的账号判断「该不该跑」
    Accounts = read_accounts()
    Flag = {}
    for i in range(2):
        check_stop()
        print("        TIME- ----- 读取上次账号", Accounts[i], "完成" + name + "任务时间")
        last_time = check_lasttime(Accounts[i], name)
        Flag[i] = now.date() == last_time.date()

    if not (Flag[0] and Flag[1]):
        # 用 Setting.yml 的主副账号决定「谁跟谁配对跑」
        Pair = pair()
        print("        TASK- ----- 开始执行" + name + "任务")
        if work(Pair):
            Now = write_task_time_pair(Pair, name)
            print("        TIME- ----- 本次" + name + "完成时间")
            print("        TIME- ----- ", Now)
            print("        TASK- ----- " + name + "任务完成")
        else:
            print("        TASK- ----- " + name + "任务执行过程中出现错误 中断任务")
    else:
        for i in range(2):
            print("        SKIP- ----- 今日账号", Accounts[i], "已完成" + name + "任务 跳过")

    _task_line(name + "任务结束")


def Itface_Quit(Hwnd):
    """
    检测是否有退出界面 有则esc解除
    :param Hwnd:    窗口句柄
    :return: None
    """
    check_stop()
    ctypes.windll.user32.SetForegroundWindow(Hwnd)
    _sleep_with_stop(0.5)
    # 注：此处退出界面条件可以极为苛刻 一般识别取值为0.006
    Range, Matchs = find_match_in_window(Hwnd, "./pic/courtyard/退出游戏.png", 0.01, 0)
    if Range:
        print("        INFO-", Matchs, "检测到退出界面")
        find_and_click_window(Hwnd, "./pic/courtyard/取消退出.png", 0.03, "取消退出", "取消退出失败")
        return 1
    else:
        print("        INFO-", Matchs, "未检测到退出界面")
        return 0


def Itface_Host(Hwnd):
    """
    检测是否处在主界面
    :param Hwnd:    窗口句柄
    :return: 成功 1 失败 0
    """

    def Host_check(Hwnd, Wait):
        for i in range(Wait):
            check_stop()
            ctypes.windll.user32.SetForegroundWindow(Hwnd)
            Range, Matchs = find_match_in_window(Hwnd, "./pic/courtyard/主界面.png", 0.05, 0)
            if Range:
                print("        INFO-", Matchs, "检测到进入庭院")
                return 1
            else:
                print("        INFO-", Matchs, "未检测到庭院界面")
                # 一键返回
                Range, Matchs = find_match_in_window(Hwnd, "./pic/common/一键返回庭院.png", 0.05, 0)
                Sleep_print(1)
                if Range:
                    click(Hwnd, Range, 1)
                    print("        INFO-", Matchs, "一键返回庭院")
                    Sleep_print(2)
                    Check = Host_check(Hwnd, 1)
                    if Check:
                        return 1
                else:
                    print("        INFO-", Matchs, "未发现一键返回庭院图标")
                Sleep_print(1)
        return 0

    current_state = "庭院界面"
    Wait = 3
    for step in range(30):
        check_stop()
        match current_state:
            case "庭院界面":
                Check = Host_check(Hwnd, Wait)
                if Check:
                    return 1
                else:
                    current_state = "检测协作"
            case "检测协作":
                # 检测协作
                Range, Matchs = find_match_in_window(Hwnd, "./pic/common/拒绝协作.png", 0.01, 0)
                Sleep_print(1)
                if Range:
                    click(Hwnd, Range, 1)
                    print("        INFO-", Matchs, "关闭协作")
                    Check = Host_check(Hwnd, 1)
                    if Check:
                        return 1
                    else:
                        current_state = "庭院界面"
                        Wait = 1
                else:
                    print("        INFO-", Matchs, "未发现协作")
                current_state = "检测弹窗"
            case "检测弹窗":
                # 检测弹窗
                Range, Matchs = find_match_in_window(Hwnd, "./pic/common/关闭.png", 0.01 + 0.01 * step, 0)
                Sleep_print(1)
                if Range:
                    click(Hwnd, Range, 1)
                    print("        INFO-", Matchs, "关闭弹窗")
                    Check = Host_check(Hwnd, 1)
                    if Check:
                        return 1
                    else:
                        current_state = "庭院界面"
                        Wait = 1
                else:
                    print("        INFO-", Matchs, "未发现弹窗")
                current_state = "检测退出标志1"

            case "检测退出标志1":
                Range, Matchs = find_match_in_window(Hwnd, "./pic/common/退出标志1.png", 0.05, 0)
                Sleep_print(1)
                if Range:
                    click(Hwnd, Range, 1)
                    print("        INFO-", Matchs, "点击退出标志1")
                    Check = Host_check(Hwnd, 1)
                    if Check:
                        return 1
                    else:
                        current_state = "庭院界面"
                        Wait = 1
                else:
                    print("        INFO-", Matchs, "未发现退出标志1")
                current_state = "检测退出标志2"

            case "检测退出标志2":
                Range, Matchs = find_match_in_window(Hwnd, "./pic/common/退出标志2.png", 0.05, 0)
                Sleep_print(1)
                if Range:
                    click(Hwnd, Range, 1)
                    print("        INFO-", Matchs, "点击退出标志2")
                    Check = Host_check(Hwnd, 1)
                    if Check:
                        return 1
                    else:
                        current_state = "庭院界面"
                        Wait = 1
                else:
                    print("        INFO-", Matchs, "未发现退出标志2")
                current_state = "Esc退出"

            case "Esc退出":
                for i in range(3):
                    # 若Esc未触发退出界面 则再尝试
                    if not Esc_print(Hwnd):
                        Sleep_print(1)
                        Check = Host_check(Hwnd, 1)
                        if Check:
                            return 1
                    else:
                        current_state = "庭院界面"
                        break
                current_state = "庭院界面"

    print("        STEP- vvvvv 状态机轮次耗尽")
    return 0


def Itface_scroll(Hwnd):
    """
    位于庭院时 检测并确保卷轴打开
    @param Hwnd:    窗口句柄
    @return:        1正常0异常
    """
    check_stop()
    # 检测是否位于庭院主界面
    ctypes.windll.user32.SetForegroundWindow(Hwnd)
    Itface_Host(Hwnd)

    # 检测底部卷轴是否展开
    Range, Matchs = find_match_in_window(Hwnd, "./pic/courtyard/式神录.png", 0.05, 0)
    if not Range:
        print("        INFO-", Matchs, "检测到卷轴尚未打开 点击打开卷轴")
        # 坐标法点击展开卷轴
        Range = ((1780, 970), (1910, 1120))
        click(Hwnd, Range, 2)

        Range, Matchs = find_match_in_window(Hwnd, "./pic/courtyard/式神录.png", 0.05, 0)
        if Range:
            print("        INFO-", Matchs, "检测到卷轴已经打开")
        else:
            print("        INFO-", Matchs, "打开卷轴失败")
            return 0
    else:
        print("        INFO-", Matchs, "检测到卷轴已经打开")
        return 1


def Itface_guild(Hwnd):
    """
    位于庭院时 进入阴阳寮界面
    @param Hwnd:    窗口句柄
    @return:        1正常0异常
    """
    check_stop()
    # 确保卷轴打开
    Itface_scroll(Hwnd)

    # 进入阴阳寮
    Range, Matchs = find_match_in_window(Hwnd, "./pic/guild/阴阳寮.png", 0.05, 0)
    if Range:
        click(Hwnd, Range, 1)
        print("        INFO-", Matchs, "进入阴阳寮")
        _sleep_with_stop(1)
        return 1
    else:
        print("        INFO-", Matchs, "进入阴阳寮失败")
        return 0


def Itface_daily(Hwnd):
    """
    循环检测多种外显的日常入口
    """
    Itface_Host(Hwnd)
    for i in range(1):
        if find_and_click_window(Hwnd, "./pic/courtyard/逢魔入口.png", 0.05, "进入逢魔入口", "未检测到逢魔入口"):
            break
        if find_and_click_window(Hwnd, "./pic/courtyard/斗技入口.png", 0.05, "进入斗技入口", "未检测到斗技入口"):
            break
        if find_and_click_window(Hwnd, "./pic/hunt/阴界之门入口.png", 0.05, "进入阴界之门入口", "未检测到阴界之门入口"):
            break
        if find_and_click_window(Hwnd, "./pic/courtyard/道馆入口.png", 0.05, "进入道馆入口", "未检测到道馆入口"):
            break
        if find_and_click_window(Hwnd, "./pic/courtyard/百鬼弈入口.png", 0.05, "进入百鬼弈入口", "未检测到百鬼弈入口"):
            break
        if find_and_click_window(Hwnd, "./pic/courtyard/狭间暗域入口.png", 0.05, "进入狭间暗域入口", "未检测到狭间暗域入口"):
            break
        if find_and_click_window(Hwnd, "./pic/courtyard/麒麟入口.png", 0.05, "进入麒麟入口", "未检测到麒麟入口"):
            break
        if find_and_click_window(Hwnd, "./pic/courtyard/宴会入口.png", 0.05, "进入宴会入口", "未检测到宴会入口"):
            break


def Itface_explore(Hwnd):
    """
    位于庭院时 进入探索界面
    param Hwnd:    窗口句柄
    """
    # 检测是否位于庭院主界面
    Itface_scroll(Hwnd)
    current_state = "庭院界面"
    for step in range(30):
        check_stop()
        Sleep_print(1)
        match current_state:
            case "庭院界面":
                Find = find_and_click_window(Hwnd, "./pic/courtyard/阴阳术.png", 0.05, "点击阴阳术图标", "未检测到阴阳术图标")
                if Find:
                    print("        STEP- vvvvv 跳转阴阳术界面")
                    current_state = "阴阳术界面"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"
            case "阴阳术界面":
                Find = find_and_click_window(Hwnd, "./pic/courtyard/御神.png", 0.05, "点击御神按钮", "未检测到御神按钮")
                if Find:
                    print("        STEP- vvvvv 跳转御神界面")
                    current_state = "御神界面"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"
            case "御神界面":
                Find = find_and_click_window(Hwnd, "./pic/courtyard/前往六道.png", 0.05, "点击前往六道按钮", "未检测到前往六道按钮")
                if Find:
                    print("        STEP- vvvvv 跳转六道界面")
                    current_state = "六道界面"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"
            case "六道界面":
                print("        INFO- -----点击退出区域")
                Sleep_print(1)
                Range = [(20, 105), (91, 175)]
                click(Hwnd, Range, 2)
                Range, Matchs = find_match_in_window(Hwnd, "./pic/digui/地鬼图标.png", 0.05, 0)
                if Range:
                    print("        INFO-", Matchs, "检测到地鬼入口 已进入探索界面")
                    return 1
                else:
                    print("        INFO-", Matchs, "未检测到地鬼入口 似乎未进入探索界面")
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"
            case "异常退出":
                Itface_Host(Hwnd)
                return 0


def Team_Preset(Hwnd, Preset_Group, Preset_name):
    """
    选择预设编组
    :param Hwnd:            窗口句柄
    :param Preset_name:     预设名称
    """
    Itface_scroll(Hwnd)
    current_state = "庭院卷轴界面"
    for step in range(30):
        check_stop()
        Sleep_print(1)
        match current_state:
            case "庭院卷轴界面":
                Find = find_and_click_window(Hwnd, "./pic/courtyard/式神录.png", 0.05, "点击式神录", "未检测到式神录")
                Sleep_print(1)
                if Find:
                    print("        STEP- vvvvv 跳转式神录界面")
                    current_state = "式神录界面"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"
            case "式神录界面":
                Find = find_and_click_window(Hwnd, "./pic/team/预设选项.png", 0.05, "点击预设选项", "未检测到预设选项")
                if Find:
                    print("        STEP- vvvvv 跳转队伍预设")
                    current_state = "队伍预设"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"
            case "队伍预设":
                Range, Matchs = find_match_in_window(Hwnd, f"./pic/team/{Preset_Group}.png", 0.01, 0)
                if Range:
                    Find = find_and_click_window(Hwnd, f"./pic/team/{Preset_Group}.png", 0.01, f"选择预设编组 {Preset_Group}", f"未检测到预设编组 {Preset_Group}")
                    if Find:
                        print("        STEP- vvvvv 跳转组内预设")
                        current_state = "组内预设"
                    else:
                        print("        STEP- vvvvv 跳转异常退出界面")
                        current_state = "异常退出"
                else:
                    print("        INFO-", Matchs, "似乎已经在预设组", Preset_Group, "中")
                    print("        STEP- vvvvv 跳转组内预设")
                    current_state = "组内预设"
            case "组内预设":
                Range, Matchs = find_match_in_window(Hwnd, f"./pic/team/{Preset_name}.png", 0.01, 0)
                if Range:
                    Find = find_and_click_window(Hwnd, f"./pic/team/{Preset_name}.png", 0.01, f"选择预设队伍 {Preset_name}", f"未检测到预设队伍 {Preset_name}")
                    if Find:
                        print("        STEP- vvvvv 跳转应用预设")
                        current_state = "应用预设"
                    else:
                        print("        STEP- vvvvv 跳转异常退出界面")
                        current_state = "异常退出"
                else:
                    print("        INFO-", Matchs, "似乎已经选中预设队伍", Preset_name)
                    print("        STEP- vvvvv 跳转应用预设")
                    current_state = "应用预设"
            case "应用预设":
                Find = find_and_click_window(Hwnd, "./pic/team/应用御魂预设.png", 0.03, "点击应用御魂预设", "未检测到应用御魂预设按钮")
                if Find:
                    Range, Matchs = find_match_in_window(Hwnd, "./pic/common/确定.png", 0.05, 0)
                    if Range:
                        click(Hwnd, Range, 0.5)
                        print("        INFO-", Matchs, "点击确认")
                    else:
                        print("        INFO-", Matchs, "未发现二次确认按钮 似乎已经是此配置")
                    if Find:
                        Range, Matchs = find_match_in_window(Hwnd, "./pic/common/确定.png", 0.05, 0)
                        if Range:
                            click(Hwnd, Range, 0.5)
                            print("        INFO-", Matchs, "点击确认更换御灵")
                        else:
                            print("        INFO-", Matchs, "未发现二次确认按钮 似乎已经是此配置")
                    print("        STEP- vvvvv 跳转结束界面")
                    current_state = "结束"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"
            case "结束":
                Esc_print(Hwnd)
                print("        STEP- vvvvv 御魂预设", f"{Preset_Group}", f"{Preset_name}" " 装配完成")
                return 1
            case "异常退出":
                Itface_Host(Hwnd)
                return 0
