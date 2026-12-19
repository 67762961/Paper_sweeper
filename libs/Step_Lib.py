"""界面步骤层（L3）：登录、界面状态机（庭院/探索/寮/日常…）、队伍预设。

依赖 libs.Basic_Lib 与 libs.Device_Lib。
"""

import win32gui
import ctypes
import pydirectinput
import paths
import subprocess
from libs.Basic_Lib import (
    _sleep_with_stop,
    check_stop,
    click,
    find_and_click_window,
    find_match_in_window,
    match_models_in_image,
    read_config,
    screenshot_window,
)
from libs.Device_Lib import find_window, wait_and_dismiss


def press_esc(hwnd):
    check_stop()
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    _sleep_with_stop(0.1)
    pydirectinput.press("esc")
    _sleep_with_stop(0.1)
    print("        QUIT- ccccc 按Esc退出")
    return itface_quit(hwnd)


def ensure_window(title, attempts=3):
    """
    确保游戏窗口存在：先找窗口，找不到才启动游戏并重试
    :param title:    窗口标题
    :param attempts: 最多尝试几轮，默认 3（原递归无上限，改为有上限的循环）
    :return:         找到的窗口句柄；尝试耗尽仍未找到返回 None
    """
    for _ in range(attempts):
        check_stop()
        hwnd = find_window(title)
        if hwnd:
            return hwnd
        print("        INFO- ----- 未检测到窗口", title, "正在尝试启动游戏")
        log_in(title)
    return find_window(title)


def log_in(title):
    check_stop()
    config = read_config(paths.SETTING)
    launch_cmd = config["启动项"][title]["启动命令"]
    subprocess.Popen(launch_cmd, shell=True)
    print("        INFO- -----", title, "正在启动")
    _sleep_with_stop(25)
    Hwnd = find_window(title)
    if not Hwnd:
        print("        INFO- -----", title, "启动后仍未检测到窗口")
        return None

    for Wait in range(100):
        check_stop()
        Range, Matchs = find_match_in_window(Hwnd, "./pic/common/适龄提示标.png", 0.03, 0)
        if Range:
            wait_and_dismiss(1)
            print("        INFO-", Matchs, "检测到适龄提示界面 点击进入游戏")
            click(Hwnd, [(830, 940), (1085, 1010)], 1)
            wait_and_dismiss(1)
            Range, Matchs = find_match_in_window(Hwnd, "./pic/common/适龄提示标.png", 0.03, 0)
            if not Range:
                print("        INFO-", Matchs, "未检测到适龄提示界面 已经进入游戏")
                wait_and_dismiss(5)
                return 1
        else:
            print("        INFO-", Matchs, "未检测到适龄提示界面")
            print("        WAIT- wwwww 等待准备 已等待 {waittime} 秒".format(waittime=Wait * 1 + 20))
            wait_and_dismiss(1)


def itface_quit(hwnd):
    """
    检测是否有退出界面 有则esc解除
    :param Hwnd:    窗口句柄
    :return: None
    """
    check_stop()
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    _sleep_with_stop(0.5)
    # 注：此处退出界面条件可以极为苛刻 一般识别取值为0.006
    Range, Matchs = find_match_in_window(hwnd, "./pic/courtyard/退出游戏.png", 0.01, 0)
    if Range:
        print("        INFO-", Matchs, "检测到退出界面")
        find_and_click_window(hwnd, "./pic/courtyard/取消退出.png", 0.03, "取消退出", "取消退出失败")
        return 1
    else:
        print("        INFO-", Matchs, "未检测到退出界面")
        return 0


_HOST_MAIN = "./pic/courtyard/主界面.png"
_HOST_MAIN_THRESHOLD = 0.05
_HOST_MAX_ROUNDS = 30
# (候选名, 模板路径, 固定阈值)；固定阈值为 None 表示「关闭」按整体轮次递增。
_HOST_CANDIDATES = (
    ("一键返回庭院", "./pic/common/一键返回庭院.png", 0.05),
    ("拒绝协作", "./pic/common/拒绝协作.png", 0.01),
    ("关闭", "./pic/common/关闭.png", None),
    ("退出标志1", "./pic/common/退出标志1.png", 0.05),
    ("退出标志2", "./pic/common/退出标志2.png", 0.05),
)
_HOST_HIT_LOGS = {
    "一键返回庭院": "一键返回庭院",
    "拒绝协作": "关闭协作",
    "关闭": "关闭弹窗",
    "退出标志1": "点击退出标志1",
    "退出标志2": "点击退出标志2",
}


def _host_threshold(fixed_threshold, round_index):
    """取候选阈值：「关闭」没有固定阈值，按整体轮次逐轮放宽。"""
    if fixed_threshold is not None:
        return fixed_threshold
    return 0.01 + 0.01 * round_index


def itface_host(hwnd):
    """
    检测是否处在主界面；每轮只截一帧，同帧按优先级判断主界面和候选按钮。
    :param Hwnd:    窗口句柄
    :return: 成功 1 失败 0
    """
    tried = set()
    for round_index in range(_HOST_MAX_ROUNDS):
        check_stop()
        ctypes.windll.user32.SetForegroundWindow(hwnd)
        img = screenshot_window(hwnd)

        main_hits, main_best = match_models_in_image(
            img, [("主界面", _HOST_MAIN)], _HOST_MAIN_THRESHOLD, return_best=True
        )
        if main_hits:
            print("        INFO-", main_hits[0][2], "检测到进入庭院")
            return 1
        if main_best is None:
            print("        INFO- 未检测到庭院界面")
        else:
            print("        INFO-", round(main_best[0], 3), "未检测到庭院界面")

        hits = {}
        for name, path, fixed_threshold in _HOST_CANDIDATES:
            threshold = _host_threshold(fixed_threshold, round_index)
            candidate_hits = match_models_in_image(img, [(name, path)], threshold)
            if candidate_hits:
                hits[name] = candidate_hits[0]

        picked = None
        for name, _path, _fixed_threshold in _HOST_CANDIDATES:
            if name in hits and name not in tried:
                picked = hits[name]
                break

        if picked is None:
            pressed = press_esc(hwnd)
            tried.clear()
            if not pressed:
                wait_and_dismiss(1)
            continue

        name, box, score = picked
        click(hwnd, box, 1)
        tried.add(name)
        print("        INFO-", score, _HOST_HIT_LOGS[name])
        if name == "一键返回庭院":
            wait_and_dismiss(2)

    print("        STEP- vvvvv 状态机轮次耗尽")
    return 0


def itface_scroll(hwnd):
    """
    位于庭院时 检测并确保卷轴打开
    @param Hwnd:    窗口句柄
    @return:        1正常0异常
    """
    check_stop()
    # 检测是否位于庭院主界面
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    itface_host(hwnd)

    # 检测底部卷轴是否展开
    Range, Matchs = find_match_in_window(hwnd, "./pic/courtyard/式神录.png", 0.05, 0)
    if not Range:
        print("        INFO-", Matchs, "检测到卷轴尚未打开 点击打开卷轴")
        # 坐标法点击展开卷轴
        Range = ((1780, 970), (1910, 1120))
        click(hwnd, Range, 2)

        Range, Matchs = find_match_in_window(hwnd, "./pic/courtyard/式神录.png", 0.05, 0)
        if Range:
            print("        INFO-", Matchs, "检测到卷轴已经打开")
            return 1
        else:
            print("        INFO-", Matchs, "打开卷轴失败")
            return 0
    else:
        print("        INFO-", Matchs, "检测到卷轴已经打开")
        return 1


def itface_guild(hwnd):
    """
    位于庭院时 进入阴阳寮界面
    @param Hwnd:    窗口句柄
    @return:        1正常0异常
    """
    check_stop()
    # 确保卷轴打开
    itface_scroll(hwnd)

    # 进入阴阳寮
    Range, Matchs = find_match_in_window(hwnd, "./pic/guild/阴阳寮.png", 0.05, 0)
    if Range:
        click(hwnd, Range, 1)
        print("        INFO-", Matchs, "进入阴阳寮")
        _sleep_with_stop(1)
        return 1
    else:
        print("        INFO-", Matchs, "进入阴阳寮失败")
        return 0


def itface_daily(hwnd):
    """
    循环检测多种外显的日常入口
    """
    itface_host(hwnd)
    for i in range(1):
        if find_and_click_window(hwnd, "./pic/courtyard/逢魔入口.png", 0.05, "进入逢魔入口", "未检测到逢魔入口"):
            break
        if find_and_click_window(hwnd, "./pic/courtyard/斗技入口.png", 0.05, "进入斗技入口", "未检测到斗技入口"):
            break
        if find_and_click_window(hwnd, "./pic/hunt/阴界之门入口.png", 0.05, "进入阴界之门入口", "未检测到阴界之门入口"):
            break
        if find_and_click_window(hwnd, "./pic/courtyard/道馆入口.png", 0.05, "进入道馆入口", "未检测到道馆入口"):
            break
        if find_and_click_window(hwnd, "./pic/courtyard/百鬼弈入口.png", 0.05, "进入百鬼弈入口", "未检测到百鬼弈入口"):
            break
        if find_and_click_window(hwnd, "./pic/courtyard/狭间暗域入口.png", 0.05, "进入狭间暗域入口", "未检测到狭间暗域入口"):
            break
        if find_and_click_window(hwnd, "./pic/courtyard/麒麟入口.png", 0.05, "进入麒麟入口", "未检测到麒麟入口"):
            break
        if find_and_click_window(hwnd, "./pic/courtyard/宴会入口.png", 0.05, "进入宴会入口", "未检测到宴会入口"):
            break


def itface_explore(hwnd):
    """
    位于庭院时 进入探索界面
    param Hwnd:    窗口句柄
    """
    # 检测是否位于庭院主界面
    itface_scroll(hwnd)
    current_state = "庭院界面"
    for step in range(30):
        check_stop()
        wait_and_dismiss(1)
        match current_state:
            case "庭院界面":
                Find = find_and_click_window(hwnd, "./pic/courtyard/阴阳术.png", 0.05, "点击阴阳术图标", "未检测到阴阳术图标")
                if Find:
                    print("        STEP- vvvvv 跳转阴阳术界面")
                    current_state = "阴阳术界面"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"
            case "阴阳术界面":
                Find = find_and_click_window(hwnd, "./pic/courtyard/御神.png", 0.05, "点击御神按钮", "未检测到御神按钮")
                if Find:
                    print("        STEP- vvvvv 跳转御神界面")
                    current_state = "御神界面"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"
            case "御神界面":
                Find = find_and_click_window(hwnd, "./pic/courtyard/前往六道.png", 0.05, "点击前往六道按钮", "未检测到前往六道按钮")
                if Find:
                    print("        STEP- vvvvv 跳转六道界面")
                    current_state = "六道界面"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"
            case "六道界面":
                print("        INFO- -----点击退出区域")
                wait_and_dismiss(1)
                Range = [(20, 105), (91, 175)]
                click(hwnd, Range, 2)
                Range, Matchs = find_match_in_window(hwnd, "./pic/digui/地鬼图标.png", 0.05, 0)
                if Range:
                    print("        INFO-", Matchs, "检测到地鬼入口 已进入探索界面")
                    return 1
                else:
                    print("        INFO-", Matchs, "未检测到地鬼入口 似乎未进入探索界面")
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"
            case "异常退出":
                itface_host(hwnd)
                return 0


def team_preset(hwnd, preset_group, preset_name):
    """
    选择预设编组
    :param Hwnd:            窗口句柄
    :param Preset_name:     预设名称
    """
    itface_scroll(hwnd)
    current_state = "庭院卷轴界面"
    for step in range(30):
        check_stop()
        wait_and_dismiss(1)
        match current_state:
            case "庭院卷轴界面":
                Find = find_and_click_window(hwnd, "./pic/courtyard/式神录.png", 0.05, "点击式神录", "未检测到式神录")
                wait_and_dismiss(1)
                if Find:
                    print("        STEP- vvvvv 跳转式神录界面")
                    current_state = "式神录界面"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"
            case "式神录界面":
                Find = find_and_click_window(hwnd, "./pic/team/预设选项.png", 0.05, "点击预设选项", "未检测到预设选项")
                if Find:
                    print("        STEP- vvvvv 跳转队伍预设")
                    current_state = "队伍预设"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"
            case "队伍预设":
                Range, Matchs = find_match_in_window(hwnd, f"./pic/team/{preset_group}.png", 0.01, 0)
                if Range:
                    Find = find_and_click_window(hwnd, f"./pic/team/{preset_group}.png", 0.01, f"选择预设编组 {preset_group}", f"未检测到预设编组 {preset_group}")
                    if Find:
                        print("        STEP- vvvvv 跳转组内预设")
                        current_state = "组内预设"
                    else:
                        print("        STEP- vvvvv 跳转异常退出界面")
                        current_state = "异常退出"
                else:
                    print("        INFO-", Matchs, "似乎已经在预设组", preset_group, "中")
                    print("        STEP- vvvvv 跳转组内预设")
                    current_state = "组内预设"
            case "组内预设":
                Range, Matchs = find_match_in_window(hwnd, f"./pic/team/{preset_name}.png", 0.01, 0)
                if Range:
                    Find = find_and_click_window(hwnd, f"./pic/team/{preset_name}.png", 0.01, f"选择预设队伍 {preset_name}", f"未检测到预设队伍 {preset_name}")
                    if Find:
                        print("        STEP- vvvvv 跳转应用预设")
                        current_state = "应用预设"
                    else:
                        print("        STEP- vvvvv 跳转异常退出界面")
                        current_state = "异常退出"
                else:
                    print("        INFO-", Matchs, "似乎已经选中预设队伍", preset_name)
                    print("        STEP- vvvvv 跳转应用预设")
                    current_state = "应用预设"
            case "应用预设":
                Find = find_and_click_window(hwnd, "./pic/team/应用御魂预设.png", 0.03, "点击应用御魂预设", "未检测到应用御魂预设按钮")
                if Find:
                    Range, Matchs = find_match_in_window(hwnd, "./pic/common/确定.png", 0.05, 0)
                    if Range:
                        click(hwnd, Range, 0.5)
                        print("        INFO-", Matchs, "点击确认")
                    else:
                        print("        INFO-", Matchs, "未发现二次确认按钮 似乎已经是此配置")
                    if Find:
                        Range, Matchs = find_match_in_window(hwnd, "./pic/common/确定.png", 0.05, 0)
                        if Range:
                            click(hwnd, Range, 0.5)
                            print("        INFO-", Matchs, "点击确认更换御灵")
                        else:
                            print("        INFO-", Matchs, "未发现二次确认按钮 似乎已经是此配置")
                    print("        STEP- vvvvv 跳转结束界面")
                    current_state = "结束"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"
            case "结束":
                press_esc(hwnd)
                print("        STEP- vvvvv 御魂预设", f"{preset_group}", f"{preset_name}" " 装配完成")
                return 1
            case "异常退出":
                itface_host(hwnd)
                return 0
