from datetime import datetime, time
from libs.Log_Lib import log_info
from libs.Task_Lib import check_lasttime, run_accounts_task, ready_daily
from libs.Step_Lib import ensure_window, itface_daily, itface_host, press_esc
from libs.Device_Lib import wait_and_dismiss
from libs.Basic_Lib import find_match_in_window, find_and_click_window, read_config, write_config


# 点击“现世逢魔”的次数上限，避免“逢魔次数”模板一直可见时无限循环
FENGMO_CLICK_LIMIT = 50


def MainTask_Fengmo():
    """
    逢魔之时主任务
    """
    run_accounts_task(
        "逢魔之时", ready_daily,
        work=lambda Account: Task_Fengmo(ensure_window(Account), Account),
        window=(time(17, 0), time(21, 50)),
    )


def Task_Fengmo(Hwnd, Account):
    """
    有关逢魔之时相关任务
    :param Hwnd:    窗口句柄
    :param Account: 账号
    """
    log_info("前往逢魔界面")
    itface_daily(Hwnd)
    Range = find_and_click_window(Hwnd, "./pic/fengmo/逢魔图标.png", 0.05, "点击逢魔图标", "未检测到逢魔图标")
    Range = find_and_click_window(Hwnd, "./pic/courtyard/前往.png", 0.05, "点击前往", "未检测到前往图标")
    if Range:
        wait_and_dismiss(3)
        # 先点封魔再打boss
        if not meirifengmo(Hwnd):
            itface_host(Hwnd)
            return 0
        if fengmoboss(Hwnd):
            return 1
        ######################################################################################################################
        # 此处进入了打boss场景 应添加后续战斗完成的处理


def meirifengmo(Hwnd):
    for i in range(3):
        Find, Matchs = find_match_in_window(Hwnd, "./pic/fengmo/定位.png", 0.06, 0)
        if Find:
            log_info("已进入逢魔地图界面", score=Matchs)
            break
        else:
            log_info("未进入逢魔地图界面 等待10s", score=Matchs)
            wait_and_dismiss(10)
    else:
        log_info("未进入逢魔地图界面")
        return False

    # 点四下逢魔
    for i in range(FENGMO_CLICK_LIMIT):
        Range, Matchs = find_match_in_window(Hwnd, "./pic/fengmo/逢魔次数.png", 0.03, 0)
        if Range:
            log_info("还有逢魔次数", score=Matchs)
            find_and_click_window(Hwnd, "./pic/fengmo/现世逢魔.png", 0.07, "点击现世逢魔", "未检测到现世逢魔图标")
            wait_and_dismiss(2.5)
        else:
            log_info("逢魔次数耗尽", score=Matchs)
            break
    else:
        Range, Matchs = find_match_in_window(Hwnd, "./pic/fengmo/逢魔次数.png", 0.03, 0)
        if Range:
            log_info("等待逢魔次数耗尽超时 返回庭院", score=Matchs)
            return False

    # 领取逢魔奖励
    for i in range(3):
        flag = find_and_click_window(Hwnd, "./pic/fengmo/逢魔奖励.png", 0.05, "点击逢魔奖励", "未检测到现世逢魔奖励")
        if flag:
            Range, Matchs = find_match_in_window(Hwnd, "./pic/common/获得奖励.png", 0.05, 0)
            if Range:
                log_info("逢魔奖励领取成功", score=Matchs)
                wait_and_dismiss(2)
                press_esc(Hwnd)
                break
            else:
                log_info("逢魔奖励领取失败", score=Matchs)
        else:
            for j in range(10):
                Range, Matchs = find_match_in_window(Hwnd, "./pic/fengmo/逢魔奖励已领取.png", 0.05, 0)
                if Range:
                    log_info("逢魔奖励已经被领取", score=Matchs)
                    break
                else:
                    log_info("逢魔奖励未正确领取", score=Matchs)
                    wait_and_dismiss(0.5)
            break
    return True


def fengmoboss(Hwnd):
    """
    封魔打boss
    """
    # 初始化
    wait_and_dismiss(1)
    flag_boss = 1
    flag_Ji = True
    found_battle_scene = False
    find_and_click_window(Hwnd, "./pic/fengmo/定位.png", 0.05, "点击定位", "未检测到定位图标")

    # 找boss循环
    for p in range(4):
        for i in range(2):
            # 优先打逢魔-极
            if flag_Ji:
                Range = find_and_click_window(Hwnd, "./pic/fengmo/逢魔极.png", 0.05, "点击逢魔-极", "未检测到逢魔-极图标")
                if Range:
                    flag_boss = 1
                    wait_and_dismiss(1)
                    break
            else:
                # 封魔-极检索失败则转为打首领
                if find_and_click_window(Hwnd, "./pic/fengmo/首领.png", 0.05, "点击首领", "未检测到首领图标"):
                    flag_boss = 0
                    wait_and_dismiss(1)
                    break

        # 集结 简化为只识别一次
        for i in range(1):
            if flag_boss:
                Range = find_and_click_window(Hwnd, "./pic/fengmo/集结.png", 0.05, "点击集结", "未检测到集结图标")
            else:
                Range = find_and_click_window(Hwnd, "./pic/fengmo/集结0.png", 0.05, "点击集结", "未检测到集结图标")

            wait_and_dismiss(1)

            if Range:
                if flag_boss:
                    find_and_click_window(Hwnd, "./pic/fengmo/集结挑战.png", 0.05, "点击集结挑战", "未检测到集结挑战")
                else:
                    find_and_click_window(Hwnd, "./pic/fengmo/集结挑战1.png", 0.05, "点击集结挑战", "未检测到集结挑战")
                wait_and_dismiss(3)
                Range, Matchs = find_match_in_window(Hwnd, "./pic/fengmo/阵容预设.png", 0.05, 0)
                if Range:
                    log_info("已经进入备战场景", score=Matchs)
                    found_battle_scene = True
                    return 1
                else:
                    log_info("未进入备战场景", score=Matchs)
                    press_esc(Hwnd)
                    wait_and_dismiss(0.5)
                    p = 0

        # 两次寻找封魔-极无果就改换首领
        if p == 1:
            flag_Ji = False

    return 0
