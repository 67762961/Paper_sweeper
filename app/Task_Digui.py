from datetime import datetime, time
from libs.Lib import (
    Find_windows,
    Itface_Host,
    Itface_explore,
    check_lasttime,
    Esc_print,
    Team_Preset,
    run_accounts_task,
    ready_daily,
)
from libs.Device_Lib import wait_and_dismiss
from libs.Basic_Lib import find_match_in_window, find_and_click_window, read_config, write_config


def MainTask_Digui():
    """
    地域鬼王主任务
    """
    run_accounts_task(
        "地域鬼王", ready_daily,
        work=lambda Account: Diyuguiwang("探索界面", Find_windows(Account)),
        window=(time(12, 0), time(23, 50)),
    )


def Diyuguiwang(current_state, Hwnd):
    """
    挑战地域鬼王
    """
    print("        INFO- ----- 装配结界编队")
    Team_Preset(Hwnd, "日常编组", "结界编队")

    print("        INFO- ----- 前往地鬼界面")
    Itface_explore(Hwnd)

    # 地鬼计数器
    flag_digui = 1
    print("        STEP- vvvvv 从{First_state}开始".format(First_state=current_state))
    for step in range(30):
        wait_and_dismiss(1)
        match current_state:
            case "探索界面":
                Find = find_and_click_window(Hwnd, "./pic/digui/地鬼图标.png", 0.05, "进入地鬼界面", "未检测到地鬼图标")
                if Find:
                    print("        STEP- vvvvv 跳转地鬼界面")
                    current_state = "地鬼界面"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"

            case "地鬼界面":
                if flag_digui <= 3:
                    Find = find_and_click_window(Hwnd, "./pic/digui/筛选.png", 0.05, "点击筛选", "未检测到筛选图标 似乎已经在筛选中")
                    if Find:
                        print("        STEP- vvvvv 跳转筛选界面")
                        current_state = "筛选界面"
                    else:
                        print("        STEP- vvvvv 跳转筛选界面")
                        current_state = "筛选界面"
                else:
                    print("        STEP- vvvvv 跳转结束状态")
                    current_state = "结束"

            case "筛选界面":
                find_and_click_window(Hwnd, "./pic/digui/热门.png", 0.01, "点击热门", "似乎已经在热门选项中")
                wait_and_dismiss(1)
                match flag_digui:
                    case 1:
                        Find = find_and_click_window(Hwnd, "./pic/digui/第一个.png", 0.05, "点击第一个", "似乎无法挑战第一热门鬼王")
                    case 2:
                        Find = find_and_click_window(Hwnd, "./pic/digui/第二个.png", 0.05, "点击第二个", "似乎无法挑战第二热门鬼王")
                    case 3:
                        Find = find_and_click_window(Hwnd, "./pic/digui/第三个.png", 0.05, "点击第三个", "似乎无法挑战第三热门鬼王")

                wait_and_dismiss(1)
                Range, Matchs = find_match_in_window(Hwnd, "./pic/digui/最新.png", 0.01, 0)
                if Range:
                    print("        INFO-", Matchs, "检测到最新栏 似乎无法挑战热门")
                    find_and_click_window(Hwnd, "./pic/digui/最新.png", 0.01, "点击最新", "点击最新失败")
                    Find = find_and_click_window(Hwnd, "./pic/digui/最新挑战.png", 0.03, "点击最新挑战", "未检测到最新挑战图标")
                    if Find:
                        print("        STEP- vvvvv 跳转挑战界面")
                        current_state = "挑战界面"
                    else:
                        print("        STEP- vvvvv 似乎已经无挑战次数 跳转结束")
                        wait_and_dismiss(1)
                        Esc_print(Hwnd)
                        wait_and_dismiss(1)
                        current_state = "结束"
                else:
                    print("        INFO-", Matchs, "未检测到最新栏 似乎可以挑战热门")
                    if Find:
                        print("        STEP- vvvvv 跳转挑战界面")
                        current_state = "挑战界面"
                    else:
                        print("        STEP- vvvvv 跳转异常退出界面")
                        current_state = "异常退出"

            case "挑战界面":
                Find = find_and_click_window(Hwnd, "./pic/digui/挑战.png", 0.05, "点击开始挑战", "未检测到挑战图标")
                if Find:
                    print("        STEP- vvvvv 预设阵容界面")
                    current_state = "预设阵容界面"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"

            case "预设阵容界面":
                for i in range(1):
                    wait_and_dismiss(1)
                    if not find_and_click_window(Hwnd, "./pic/team/预设登陆.png", 0.05, "点击预设", "未检测预设图标"):
                        if not find_and_click_window(Hwnd, "./pic/team/预设登陆1.png", 0.05, "再次尝试点击预设", "依旧未检测预设图标"):
                            print("        STEP- vvvvv 跳转异常退出界面")
                            current_state = "异常退出"
                            break

                    find_and_click_window(Hwnd, "./pic/team/日常编组按钮.png", 0.05, "点击日常编组", "似乎已经在日常编组中")

                    if not find_and_click_window(Hwnd, "./pic/team/结界队出战.png", 0.05, "点结界队", "未检测到结界队图标"):
                        print("        STEP- vvvvv 跳转异常退出界面")
                        current_state = "异常退出"
                        break

                    if find_and_click_window(Hwnd, "./pic/team/出战.png", 0.05, "点击出战", "未检测到出战图标"):
                        print("        STEP- vvvvv 跳转战斗准备阶段")
                        current_state = "战斗准备阶段"

                    else:
                        print("        STEP- vvvvv 跳转异常退出界面")
                        current_state = "异常退出"

            case "战斗准备阶段":
                for Wait in range(10):
                    Find = find_and_click_window(Hwnd, "./pic/digui/准备.png", 0.07, "点击准备", "未检测到准备图标")
                    if Find:
                        wait_and_dismiss(1)
                        find_and_click_window(Hwnd, "./pic/digui/准备.png", 0.07, "再次点击准备", "未检测到准备图标")
                        print("        STEP- vvvvv 跳转战斗阶段")
                        current_state = "战斗阶段"
                        break
                    else:
                        print("        WAIT- wwwww 等待准备 已等待 {waittime} 秒".format(waittime=Wait + 1))
                        wait_and_dismiss(1)
                if not Find:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"

            case "战斗阶段":
                wait_and_dismiss(10)
                for Wait in range(60):
                    if find_and_click_window(Hwnd, "./pic/digui/胜利.png", 0.05, "点击胜利", "似乎战斗未结束"):
                        wait_and_dismiss(1)
                        Find = find_and_click_window(Hwnd, "./pic/digui/战斗奖励.png", 0.05, "点击战斗奖励", "未检测到战斗奖励图标")
                        if Find:
                            flag_digui += 1
                            wait_and_dismiss(2)
                            Esc_print(Hwnd)
                            print("        STEP- vvvvv 跳转地鬼界面")
                            current_state = "地鬼界面"
                        else:
                            print("        STEP- vvvvv 跳转异常退出界面")
                            current_state = "异常退出"
                        break
                    else:
                        print("        WAIT- wwwww 等待战斗 已等待 {waittime} 秒".format(waittime=Wait * 5 + 10))
                        wait_and_dismiss(5)

            case "结束":
                find_and_click_window(Hwnd, "./pic/digui/今日挑战.png", 0.05, "点击今日挑战", "未检测到今日挑战图标")
                Range, Matchs = find_match_in_window(Hwnd, "./pic/digui/未选择.png", 0.05, 0)
                if Range:
                    print("        INFO-", Matchs, "发现仍然有鬼王挑战次数 继续讨伐地域鬼王")
                    return Diyuguiwang("地鬼界面", Hwnd)
                else:
                    print("        INFO-", Matchs, "似乎已无地域鬼王讨伐次数 任务结束")
                    # 任务结束
                    Itface_Host(Hwnd)
                    return 1

            case "异常退出":
                # 错误结束
                Itface_Host(Hwnd)
                return 0
