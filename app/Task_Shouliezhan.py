from datetime import datetime, time
from libs.Lib import (
    Find_windows,
    Itface_daily,
    check_lasttime,
    Esc_print,
    Team_Preset,
    Itface_Host,
    run_accounts_task,
    ready_daily,
)
from libs.Device_Lib import wait_and_dismiss
from libs.Basic_Lib import (
    find_match_in_window,
    find_and_click_window,
    read_config,
    write_config,
    scroll_wheel,
)


def MainTask_Shouliezhan():
    """
    狩猎战主任务
    """
    print("        ")
    print("TASK- ----- 开始狩猎战任务 ----------------------------------------------------------------")
    current_time = datetime.now()
    today = datetime.now()
    week_day = today.weekday()
    week_list = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
    if week_day >= 4:
        print("TASK- ----- 今天是", week_list[week_day], "进行阴界之门任务")
        MainTask_Yingjiezhimen()
    else:
        print("TASK- ----- 今天是", week_list[week_day], "进行麒麟狩猎战任务")
        MainTask_Qilin()


def MainTask_Qilin():
    """
    麒麟狩猎战主任务
    """
    run_accounts_task(
        "狩猎战", ready_daily,
        work=lambda Account: Task_Qilin(Find_windows(Account), Account),
        window=(time(9, 0), time(23, 0)),
    )


def Task_Qilin(Hwnd, Account):
    current_state = "御魂装配"
    for step in range(120):
        wait_and_dismiss(1)
        match current_state:
            case "御魂装配":
                print("        INFO- ----- 装配麒麟编队")
                Team_Preset(Hwnd, "日常编组", "麒麟编队")
                print("        STEP- vvvvv 跳转庭院界面")
                current_state = "庭院界面"

            case "庭院界面":
                print("        INFO- ----- 前往麒麟界面")
                Itface_daily(Hwnd)
                for Wait in range(5):
                    Find = find_and_click_window(Hwnd, "./pic/hunt/麒麟图标.png", 0.05, "点击麒麟图标", "未检测到麒麟图标")
                    if Find:
                        find_and_click_window(Hwnd, "./pic/hunt/前往.png", 0.05, "点击前往图标", "未检测到前往图标")
                        print("        STEP- vvvvv 跳转麒麟界面")
                        current_state = "麒麟界面"
                        break
                    else:
                        scroll_wheel(Hwnd, -1)
                if not Find:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"

            case "麒麟界面":
                Find = find_and_click_window(Hwnd, "./pic/hunt/麒麟挑战.png", 0.05, "点击挑战麒麟", "未检测到挑战麒麟图标")
                if Find:
                    wait_and_dismiss(2)
                    find_and_click_window(Hwnd, "./pic/digui/准备.png", 0.05, "点击准备图标", "未检测到准备图标")
                    print("        STEP- vvvvv 跳转战斗界面")
                    current_state = "战斗界面"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"

            case "战斗界面":
                Waiting = 60 * 4
                print("        INFO- 等待", Waiting, "秒后开始检测结束")
                wait_and_dismiss(Waiting)
                for Wait in range(120):
                    Range, Match = find_match_in_window(Hwnd, "./pic/hunt/胜利太鼓.png", 0.05, 0)
                    if Range:
                        print("        STEP- vvvvv 跳转结束界面")
                        current_state = "结束界面"
                        break
                    else:
                        print("        INFO-", Match, "未检测到结束")
                        print("        WAIT- wwwww 等待准备 已等待 {waittime} 秒".format(waittime=Waiting + Wait * 5))
                        wait_and_dismiss(5)
                    if Wait == Waiting - 1:
                        print("        INFO- 等待轮耗尽 尝试再次进入等待轮")
                        current_state = "战斗界面"

            case "结束界面":
                print("        TASK- ----- 麒麟狩猎战完成")
                Find = find_and_click_window(Hwnd, "./pic/hunt/胜利太鼓.png", 0.05, "点击胜利太鼓图标", "未检测到胜利太鼓图标")
                wait_and_dismiss(1)
                Itface_Host(Hwnd)
                return 1

            case "异常退出":
                Itface_Host(Hwnd)
                return 0

    print("        STEP- vvvvv 状态机轮次耗尽")
    return 0


def MainTask_Yingjiezhimen():
    """
    阴界之门主任务
    """
    run_accounts_task(
        "狩猎战", ready_daily,
        work=lambda Account: Task_Yingjiezhimen(Find_windows(Account), Account),
        window=(time(17, 0), time(23, 0)),
    )


def Task_Yingjiezhimen(Hwnd, Account):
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
                print("        INFO- ----- 前往阴界之门界面")
                Itface_daily(Hwnd)
                scroll_wheel(Hwnd, -3)
                Find = find_and_click_window(Hwnd, "./pic/hunt/阴界之门图标.png", 0.05, "点击阴界之门图标", "未检测到阴界之门图标")
                if Find:
                    find_and_click_window(Hwnd, "./pic/hunt/前往.png", 0.05, "点击前往图标", "未检测到前往图标")
                    print("        STEP- vvvvv 跳转阴界之门界面")
                    current_state = "阴界之门界面"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"

            case "阴界之门界面":
                find_and_click_window(Hwnd, "./pic/hunt/攻打阴界之门.png", 0.05, "点击攻打阴界之门", "未检测到攻打阴界之门图标")
                wait_and_dismiss(2)
                find_and_click_window(Hwnd, "./pic/hunt/挑战.png", 0.05, "点击挑战图标", "未检测到挑战图标")
                wait_and_dismiss(2)
                find_and_click_window(Hwnd, "./pic/common/确定.png", 0.05, "点击确定图标", "未检测到确定图标")
                wait_and_dismiss(2)
                print("        STEP- vvvvv 跳转组队界面")
                current_state = "组队界面"

            case "组队界面":
                Find = find_and_click_window(Hwnd, "./pic/hunt/组队界面挑战图标.png", 0.05, "点击挑战", "未检测到挑战图标")
                if Find:
                    print("        STEP- vvvvv 跳转战斗界面")
                    current_state = "战斗界面"
                    wait_and_dismiss(2)
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"

            case "战斗界面":
                Find = find_and_click_window(Hwnd, "./pic/digui/准备.png", 0.05, "点击准备", "未检测到准备图标")
                if Find:
                    print("        STEP- vvvvv 跳转战斗界面")
                    current_state = "等待结束"
                else:
                    print("        STEP- vvvvv 跳转异常退出界面")
                    current_state = "异常退出"

            case "等待结束":
                Waiting = 100
                print("        INFO- 等待", Waiting, "秒后开始检测结束")
                wait_and_dismiss(Waiting)
                for Wait in range(120):
                    Range, Match = find_match_in_window(Hwnd, "./pic/hunt/胜利太鼓.png", 0.05, 0)
                    if Range:
                        print("        STEP- vvvvv 跳转结束界面")
                        current_state = "结束界面"
                        break
                    else:
                        print("        INFO-", Match, "未检测到结束")
                        print("        WAIT- wwwww 等待准备 已等待 {waittime} 秒".format(waittime=Waiting + Wait * 5))
                        wait_and_dismiss(5)
                    if Wait == Waiting - 1:
                        print("        INFO- 等待轮耗尽 尝试再次进入等待轮")
                        current_state = "等待结束"

            case "结束界面":
                print("        TASK- ----- 阴界之门狩猎战完成")
                Find = find_and_click_window(Hwnd, "./pic/hunt/胜利太鼓.png", 0.05, "点击胜利太鼓图标", "未检测到胜利太鼓图标")
                wait_and_dismiss(1)
                Itface_Host(Hwnd)
                return 1

            case "异常退出":
                Itface_Host(Hwnd)
                return 0

    print("        STEP- vvvvv 状态机轮次耗尽")
    return 0
