from datetime import datetime, time, timedelta
from libs.Lib import (
    Find_windows,
    Itface_Host,
    Itface_explore,
    check_lasttime,
    Esc_print,
    Team_Preset,
    run_accounts_task,
    ready_after,
)
from libs.Device_Lib import wait_and_dismiss
from libs.Basic_Lib import (
    find_match_in_window,
    find_and_click_window,
    read_config,
    write_config,
    move_to_range,
    click,
    find_multiple_matches_in_window,
)


def MainTask_JiejieFight(hard_run=False):
    """
    结界突破主任务

    :param hard_run: True  硬跑：不读上次时间、不判断冷却与时间窗，直接执行
                     False 按需跑：遵守 1 小时冷却与 7:00-23:00 时间窗
    """
    run_accounts_task(
        "结界突破",
        None if hard_run else ready_after(1),
        work=lambda Account: JiejieFight(Find_windows(Account), Account),
        window=None if hard_run else (time(7, 0), time(23, 0)),
    )





def JiejieFight(Hwnd, Account):

    config = read_config("./config/Setting.yml")
    Num_tui = config["结界突破"][Account]["退出次数"]
    Num_Start = config["结界突破"][Account]["开打勋章"]
    print("        TASK- ----- 读取", Account, "配置为 打 9 退", Num_tui)
    print("        TASK- ----- 满", Num_Start, "勋章开打")

    current_state = "御魂装配"
    for step in range(120):
        wait_and_dismiss(1)
        match current_state:
            case "御魂装配":
                print("        INFO- ----- 装配结界编队")
                Team_Preset(Hwnd, "日常编组", "结界编队")
                print("        STEP- vvvvv 跳转庭院界面")
                current_state = "庭院界面"

            case "庭院界面":
                print("        INFO- ----- 前往结界突破界面")
                Itface_explore(Hwnd)
                Find = find_and_click_window(Hwnd, "./pic/breakthrough/结界突破图标.png", 0.05, "点击结界图标", "未检测到结界图标")
                if Find:
                    print("        STEP- vvvvv 跳转结界突破界面")
                    current_state = "结界突破界面"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"

            case "结界突破界面":
                Flag_Skip = False
                Num, Range, Matchs = find_multiple_matches_in_window(Hwnd, "./pic/breakthrough/已攻破结界.png", 0.07, 0)
                if Num < 8:
                    print("        INFO- ----- 检测到", Num, "个已攻破结界 继续挑战未攻破结界")
                    if Num == 0:
                        Num, Range, Matchs = find_multiple_matches_in_window(Hwnd, "./pic/breakthrough/勋章.png", 0.03, 0, 45)
                        print("        INFO- ----- 检测到", Num, "个勋章")
                        if Num < Num_Start:
                            Find = find_and_click_window(Hwnd, "./pic/breakthrough/刷新.png", 0.05, "点击刷新图标", "未检测到刷新图标")
                            if Find:
                                find_and_click_window(Hwnd, "./pic/common/确定.png", 0.05, "点击确定", "未检测到确定图标")
                                print("        STEP- vvvvv 跳转结界突破界面")
                                current_state = "结界突破界面"
                                Flag_Skip = True
                            else:
                                print("        INFO- ----- 勋章少于", Num_Start, "个 跳过结界突破任务")

                                find_and_click_window(Hwnd, "./pic/common/关闭.png", 0.05, "关闭结界突破界面", "未检测到关闭图标")
                                Itface_Host(Hwnd)
                                return 0
                        else:
                            print("        INFO- ----- 勋章充足 继续结界突破任务")
                            wait_and_dismiss(1)
                            print("        STEP- vvvvv 跳转正常战斗界面")
                            current_state = "正常战斗界面"
                    else:
                        print("        STEP- vvvvv 跳转正常战斗界面")
                        current_state = "正常战斗界面"
                else:
                    print("        INFO- ----- 检测到", Num, "个已攻破结界 准备", Num_tui, "次退出")
                    print("        STEP- vvvvv 跳转退战斗界面")
                    current_state = "退战斗界面"

                wait_and_dismiss(1)

                if not Flag_Skip:
                    Range, Matchs = find_match_in_window(Hwnd, "./pic/breakthrough/目标结界.png", 0.005, 0)
                    if Range:
                        print("        INFO-", Matchs, "发现目标结界 准备战斗")
                        move_to_range(Hwnd, Range)
                        click(Hwnd, Range, 0.5)
                        Find = find_and_click_window(Hwnd, "./pic/breakthrough/进攻.png", 0.05, "点击进攻", "未检测到进攻图标")
                        wait_and_dismiss(1)
                        Range, Matchs = find_match_in_window(Hwnd, "./pic/breakthrough/进攻.png", 0.05, 0)
                        if Range:
                            print("        INFO-", Matchs, "进攻按钮点击失败 似乎已经无结界挑战券")
                            print("        STEP- vvvvv 跳转结束")
                            current_state = "结束"
                    else:
                        print("        STEP- vvvvv 跳转异常退出界面")
                        current_state = "异常退出"

            case "正常战斗界面":
                wait_and_dismiss(10)
                for Wait in range(60):
                    Range, Match = find_match_in_window(Hwnd, "./pic/breakthrough/结束奖励.png", 0.01, 0)
                    if Range:
                        print("        INFO-", Matchs, "点击结束奖励")
                        move_to_range(Hwnd, Range)
                        click(Hwnd, Range, 1)
                        print("        STEP- vvvvv 跳转战斗结束界面")
                        current_state = "战斗结束界面"
                        break
                    else:
                        print("        INFO-", Matchs, "未检测到结束奖励")
                        print("        WAIT- wwwww 等待准备 已等待 {waittime} 秒".format(waittime=Wait * 5 + 10))
                        wait_and_dismiss(5)
                if not Find:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"

            case "战斗结束界面":
                Range, Match = find_match_in_window(Hwnd, "./pic/breakthrough/结束奖励.png", 0.01, 0)
                if Range:
                    print("        INFO-", Matchs, "点击结束奖励")
                    move_to_range(Hwnd, Range)
                    click(Hwnd, Range, 0.5)
                else:
                    print("        INFO-", Matchs, "未检测到结束奖励")
                    print("        STEP- vvvvv 跳转结界突破界面")
                    current_state = "结界突破界面"

            case "退战斗界面":
                for times in range(Num_tui):
                    print("        INFO- ----- 第", times + 1, "次退出")
                    for wait in range(10):
                        wait_and_dismiss(0.5)
                        Esc_print(Hwnd)
                        wait_and_dismiss(0.5)
                        Find = find_and_click_window(Hwnd, "./pic/common/确定.png", 0.05, "点击确定", "未检测到确定按钮")
                        if Find:
                            break

                    for wait in range(10):
                        wait_and_dismiss(3)
                        Range, Matchs = find_match_in_window(Hwnd, "./pic/breakthrough/再次挑战.png", 0.05, 0)
                        if Range:
                            print("        INFO- ----- 发现再次挑战按钮 点击")
                            click(Hwnd, Range, 1)
                            break
                        else:
                            print("        INFO- ----- 未发现再次挑战按钮 继续等待 已等待 {waittime} 秒".format(waittime=wait + 3))

                    wait_and_dismiss(1)
                    Range, Matchs = find_match_in_window(Hwnd, "./pic/common/确定.png", 0.05, 0)
                    if Range:
                        print("        INFO- ----- 出现再次挑战二次确认弹框 点击确认")
                        find_and_click_window(Hwnd, "./pic/breakthrough/今日不再提醒.png", 0.05, "点击今日不再提醒", "未检测到今日不再提醒")
                        find_and_click_window(Hwnd, "./pic/common/确定.png", 0.05, "点击确定", "未检测到确定按钮")
                    else:
                        print("        INFO- ----- 未出现再次挑战二次确认弹框")
                print("        INFO- ----- ", Num_tui, "次退出完成")
                print("        STEP- vvvvv 跳转正常战斗界面")
                current_state = "正常战斗界面"

            case "异常退出":
                Itface_Host(Hwnd)
                return 0

            case "结束":
                Esc_print(Hwnd)
                wait_and_dismiss(1)
                Esc_print(Hwnd)
                wait_and_dismiss(2)
                Itface_Host(Hwnd)
                return 1

    print("        STEP- vvvvv 状态机轮次耗尽")
    return 0
