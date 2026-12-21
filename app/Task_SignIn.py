from datetime import datetime, timedelta
from libs.Task_Lib import check_lasttime, run_accounts_task, ready_daily, ready_after
from libs.Step_Lib import ensure_window, itface_host, itface_scroll, press_esc
from libs.Device_Lib import wait_and_dismiss
from libs.Log_Lib import log_info
from libs.Basic_Lib import (
    find_match_in_window,
    find_and_click_window,
    click,
    read_config,
    write_config,
)


# 点击“消息邮件”的次数上限，避免邮件入口一直可见时无限循环
MAIL_CLICK_LIMIT = 10


def MainTask_Signin():
    """
    完成每日登录所有领取项
    @param Hwnd:    窗口句柄
    """

    MainTask_Mail()

    MainTask_Qiandao()

    MainTask_Fudai()

    MainTask_Zhiren()

    MainTask_mianfeilibao()

    MainTask_youqingdain()


def MainTask_Mail():
    """
    邮件主任务
    """
    run_accounts_task(
        "邮件领取", ready_after(1),
        work=lambda Account: Work_Mail(ensure_window(Account), Account),
    )


def Work_Mail(Hwnd, Account):
    """
    领取邮件奖励
    :param Hwnd:    窗口句柄
    :return:        1为正常 0为异常
    """
    itface_host(Hwnd)

    find_and_click_window(Hwnd, "./pic/signin/邮件.png", 0.05, "点击邮件", "未识别到邮件入口")

    # 检测邮箱界面
    if not find_and_click_window(Hwnd, "./pic/signin/邮箱.png", 0.1, "检测到进入邮箱", "进入邮箱异常"):
        itface_host(Hwnd)
        return 0

    # 检测是否有奖励未领取
    Range, Matchs = find_match_in_window(Hwnd, "./pic/signin/全部领取.png", 0.05, 0)

    # 没有奖励未领取 检测消息邮件 然后返回
    if not Range:
        log_info("没有奖励未领取", score=Matchs)
        # 检测消息邮件
        for i in range(MAIL_CLICK_LIMIT):
            if not find_and_click_window(Hwnd, "./pic/signin/消息邮件.png", 0.05, "发现消息邮件", "未发现消息邮件"):
                break
        else:
            Range, Matchs = find_match_in_window(Hwnd, "./pic/signin/消息邮件.png", 0.05, 0)
            if Range:
                log_info("等待消息邮件处理超时", score=Matchs)
                press_esc(Hwnd)
                wait_and_dismiss(1)
                itface_host(Hwnd)
                return 0

        press_esc(Hwnd)
        wait_and_dismiss(1)
        itface_host(Hwnd)
        return 1

    # 有奖励未领取
    else:
        log_info("有奖励未领取", score=Matchs)
        # 点击全部领取
        click(Hwnd, Range, 1)

        # 检测全部领取界面
        Range, Matchs = find_match_in_window(Hwnd, "./pic/signin/全部领取界面.png", 0.05, 0)
        if Range:
            log_info("检测到进入领取界面", score=Matchs)
        else:
            log_info("未正常领取", score=Matchs)
            wait_and_dismiss(1)
            itface_host(Hwnd)
            return 0

        # 点击确定
        find_and_click_window(Hwnd, "./pic/common/确定.png", 0.05, "点击确定", "未正常领取确认")
        wait_and_dismiss(2)
        # 检测领取
        Range, Matchs = find_match_in_window(Hwnd, "./pic/common/获得奖励.png", 0.05, 0)
        if Range:
            log_info("领取成功", score=Matchs)
            # 按下esc退出
            press_esc(Hwnd)
            wait_and_dismiss(2)

            # 检测万华牌
            Range, Matchs = find_match_in_window(Hwnd, "./pic/signin/万华牌跳过.png", 0.05, 0)
            if Range:
                click(Hwnd, Range, 1)
                log_info("领取万华牌", score=Matchs)
                find_and_click_window(Hwnd, "./pic/common/关闭.png", 0.05, "点击关闭", "未正常关闭万华牌")
            else:
                log_info("未检测到万华牌", score=Matchs)

            # 检测消息邮件
            for i in range(MAIL_CLICK_LIMIT):
                Find = find_and_click_window(Hwnd, "./pic/signin/消息邮件.png", 0.05, "点击消息邮件", "未发现消息邮件")
                if not Find:
                    break
            else:
                Range, Matchs = find_match_in_window(Hwnd, "./pic/signin/消息邮件.png", 0.05, 0)
                if Range:
                    log_info("等待消息邮件处理超时", score=Matchs)
                    press_esc(Hwnd)
                    wait_and_dismiss(1)
                    itface_host(Hwnd)
                    return 0

            press_esc(Hwnd)
            itface_host(Hwnd)
            return 1

        itface_host(Hwnd)
        return 0


def MainTask_Fudai():
    """
    福袋主任务
    """
    run_accounts_task(
        "福袋纸人", ready_daily,
        work=lambda Account: Fudai(ensure_window(Account), Account),
    )


def Fudai(Hwnd, Account):
    """
    每日福袋
    """
    itface_host(Hwnd)
    # 检测福袋小纸人
    if find_and_click_window(Hwnd, "./pic/signin/福袋小纸人.png", 0.05, "检测到福袋小纸人", "未检测到福袋小纸人"):
        # 点击福袋小人后检测领取状态
        Range, Matchs = find_match_in_window(Hwnd, "./pic/common/获得奖励.png", 0.05, 0)
        if Range:
            log_info("福袋领取成功", score=Matchs)
            press_esc(Hwnd)
            wait_and_dismiss(0.5)
            return 1
        else:
            log_info("福袋似乎未领取成功", score=Matchs)
            return 0
    else:
        return 0


def MainTask_Qiandao():
    """
    签到主任务
    """
    run_accounts_task(
        "每日一签", ready_daily,
        work=lambda Account: Qiandao(ensure_window(Account), Account),
    )


def Qiandao(Hwnd, Account):
    """
    每日签到
    """
    itface_host(Hwnd)
    Wait = 0
    for i in range(5):
        # 检测签小纸人
        if find_and_click_window(Hwnd, "./pic/signin/签到小纸人.png", 0.07, "检测到签到小纸人", "未检测到签到小纸人"):
            # 点击签到小人后
            Find, Matchs = find_match_in_window(Hwnd, "./pic/signin/每日一签.png", 0.05, 0)
            if Find:
                log_info("每日一签", score=Matchs)
                click(Hwnd, Find, 1)
                for i in range(2):
                    wait_and_dismiss(0.5)
                    Range, Matchs = find_match_in_window(Hwnd, "./pic/signin/解签小纸人.png", 0.05, 0)
                    if Range:
                        log_info("检测到解签小纸人 每日一签成功", score=Matchs)
                        press_esc(Hwnd)
                        wait_and_dismiss(0.5)
                        return 1
                    else:
                        log_info("未检测到解签小纸人", score=Matchs)
                        press_esc(Hwnd)
                        wait_and_dismiss(0.5)
                        Range, Matchs = find_match_in_window(Hwnd, "./pic/signin/解签小纸人.png", 0.05, 0)
                        if Range:
                            log_info("检测到解签小纸人 每日一签成功", score=Matchs)
                            press_esc(Hwnd)
                            wait_and_dismiss(0.5)
                            return 1
            else:
                log_info("未检测到每日一签界面", score=Matchs)
                itface_host(Hwnd)
                return 0
        else:
            wait_and_dismiss(0.1)
    return 0


def MainTask_Zhiren():
    """
    纸人奖励主任务
    """
    # 纸人奖励不写回时间，因此 ready=None（硬跑）+ write_back=False
    run_accounts_task(
        "纸人奖励", None,
        work=lambda Account: zhirenjiangli(ensure_window(Account)),
        write_back=False,
    )


def zhirenjiangli(Hwnd):
    """
    体力小纸人 勾玉小纸人 buff小纸人
    """
    itface_host(Hwnd)

    # 检测体力小纸人
    if find_and_click_window(Hwnd, "./pic/signin/体力小纸人.png", 0.07, "检测到体力小纸人", "未检测到体力小纸人"):
        Range, Matchs = find_match_in_window(Hwnd, "./pic/common/获得奖励.png", 0.05, 0)
        log_info("体力纸人领取成功", score=Matchs)

        press_esc(Hwnd)
        wait_and_dismiss(0.5)

    # 检测勾玉小纸人
    if find_and_click_window(Hwnd, "./pic/signin/勾玉小纸人.png", 0.07, "检测到勾玉小纸人", "未检测到勾玉小纸人"):
        Range, Matchs = find_match_in_window(Hwnd, "./pic/common/获得奖励.png", 0.05, 0)
        log_info("勾玉纸人领取成功", score=Matchs)

        press_esc(Hwnd)
        wait_and_dismiss(0.5)

    # 检测buff小纸人
    if find_and_click_window(Hwnd, "./pic/signin/BUFF小纸人.png", 0.07, "检测到BUFF小纸人", "未检测到BUFF小纸人"):
        Range, Matchs = find_match_in_window(Hwnd, "./pic/common/获得奖励.png", 0.05, 0)
        log_info("BUFF纸人领取成功", score=Matchs)

        press_esc(Hwnd)
        wait_and_dismiss(0.5)

    return 1


def MainTask_mianfeilibao():
    """
    商店免费礼包主任务
    """
    run_accounts_task(
        "免费礼包", ready_daily,
        work=lambda Account: mianfeilibao(ensure_window(Account), Account),
    )


def mianfeilibao(Hwnd, Account):
    """
    商店免费礼包
    """
    itface_host(Hwnd)
    # 开卷轴
    itface_scroll(Hwnd)
    for i in range(1):
        if not find_and_click_window(Hwnd, "./pic/signin/商店.png", 0.05, "进入商店", "未检测到商店"):
            break
        if not find_and_click_window(Hwnd, "./pic/signin/礼包屋.png", 0.05, "进入礼包屋", "未检测到礼包屋"):
            if not find_and_click_window(Hwnd, "./pic/signin/礼包屋1.png", 0.05, "进入礼包屋", "未检测到礼包屋"):
                break

        # 此步骤有时候可跳过
        find_and_click_window(Hwnd, "./pic/signin/日常.png", 0.05, "进入日常项", "未检测到日常项")

        if find_and_click_window(Hwnd, "./pic/signin/免费礼包.png", 0.05, "领取免费礼包", "未检测到免费礼包"):
            # 检测领取状态
            Range, Matchs = find_match_in_window(Hwnd, "./pic/common/获得奖励.png", 0.05, 0)
            if Range:
                log_info("免费礼包领取成功", score=Matchs)
                press_esc(Hwnd)
                wait_and_dismiss(0.5)
                # 返回庭院
                press_esc(Hwnd)
                wait_and_dismiss(0.5)
                press_esc(Hwnd)
                wait_and_dismiss(0.5)
                itface_host(Hwnd)
                return 1
            else:
                log_info("免费礼包似乎未领取成功", score=Matchs)
                press_esc(Hwnd)
                wait_and_dismiss(0.5)
                # 返回庭院
                press_esc(Hwnd)
                wait_and_dismiss(0.5)
                press_esc(Hwnd)
                wait_and_dismiss(0.5)
                return 0
    return 0


def MainTask_youqingdain():
    """
    友情点主任务
    """
    run_accounts_task(
        "送友情点", ready_daily,
        work=lambda Account: youqingdain(ensure_window(Account), Account),
    )


def youqingdain(Hwnd, Account):
    """
    每日友情点以及吉闻祝福
    """
    itface_host(Hwnd)
    # 开卷轴
    itface_scroll(Hwnd)
    current_state = "庭院"
    flag_jiwen = 0
    flag_youqingdian = 0
    for i in range(10):
        match current_state:
            case "庭院":
                Find = find_and_click_window(Hwnd, "./pic/signin/好友.png", 0.05, "进入好友界面", "未检测到好友界面")
                if Find:
                    current_state = "好友界面"
                    wait_and_dismiss(2)
                else:
                    current_state = "end"
            case "好友界面":
                if not flag_jiwen:
                    Find = find_and_click_window(Hwnd, "./pic/signin/吉闻.png", 0.05, "进入吉闻界面", "未检测到吉闻界面")
                    if Find:
                        current_state = "吉闻界面"
                    else:
                        current_state = "好友界面"
                else:
                    Find = find_and_click_window(Hwnd, "./pic/signin/友情点切换.png", 0.05, "进入友情点界面", "未检测到友情点界面")
                    if Find:
                        current_state = "友情点界面"
                    else:
                        current_state = "好友界面"
            case "吉闻界面":
                Find = find_and_click_window(Hwnd, "./pic/signin/一键祝福.png", 0.05, "一键祝福", "未检测到一键祝福")
                if Find:
                    current_state = "祝福界面"
                else:
                    current_state = "好友界面"
                    flag_jiwen = 1
                    press_esc(Hwnd)
                    wait_and_dismiss(0.5)
            case "祝福界面":
                find_and_click_window(Hwnd, "./pic/signin/祝福.png", 0.05, "祝福", "未检测到祝福")
                wait_and_dismiss(1)
                Find, Matchs = find_match_in_window(Hwnd, "./pic/common/获得奖励.png", 0.05, 0)
                if Find:
                    log_info("一键祝福成功", score=Matchs)
                    flag_jiwen = 1
                    press_esc(Hwnd)
                    wait_and_dismiss(0.5)
                    press_esc(Hwnd)
                    wait_and_dismiss(0.5)
                else:
                    log_info("一键祝福似乎未成功")
                    press_esc(Hwnd)
                    wait_and_dismiss(0.5)
                    Find = find_match_in_window(Hwnd, "./pic/signin/吉闻.png", 0.05, 0)
                    if not Find:
                        log_info("退出吉闻界面异常")
                        press_esc(Hwnd)
                        wait_and_dismiss(0.5)
                    else:
                        log_info("已正常退出吉闻界面")
                current_state = "好友界面"
            case "友情点界面":
                find_and_click_window(Hwnd, "./pic/signin/一键收取.png", 0.05, "一键收取", "未检测到一键收取")
                Find, Matchs = find_match_in_window(Hwnd, "./pic/common/获得奖励.png", 0.05, 0)
                if Find:
                    log_info("一键收取成功", score=Matchs)
                    flag_youqingdian = 1
                    press_esc(Hwnd)
                    wait_and_dismiss(0.5)
                    current_state = "end"
                else:
                    log_info("一键收取似乎未成功")
            case "end":
                if flag_youqingdian and flag_jiwen:
                    # 退至庭院
                    press_esc(Hwnd)
                    wait_and_dismiss(0.5)
                    itface_host(Hwnd)
                    return 1
    return 0
