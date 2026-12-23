from datetime import datetime, time

import paths
from libs.Task_Lib import check_lasttime, ready_weekly, resolve_shared_accounts, run_shared_task
from libs.Log_Lib import (
    log_acct,
    log_context,
    log_info,
    log_skip,
    log_step,
    log_task,
    log_time,
    log_wait,
)
from libs.Step_Lib import (
    ensure_window,
    itface_host,
    press_esc,
    team_preset,
    itface_scroll,
    itface_explore,
)
from libs.Device_Lib import wait_and_dismiss
from libs.Basic_Lib import (
    find_match_in_window,
    find_and_click_window,
    read_config,
    write_config,
    move_to_range,
    scroll_wheel,
    click,
    find_match_in_window_range,
)


def _shared_pair():
    """主副账号取自 Setting.yml，与 Last_times.yml 中的账号顺序无关"""
    setting = read_config("./config/Setting.yml")
    return {0: setting["寮三十"]["主账号"], 1: setting["寮三十"]["副账号"]}


def FullTask_Thirty():
    """
    寮三十与真蛇主任务
    """
    MainTask_Thirty()

    # 真蛇为周更任务，仅工作日执行，时间窗与寮三十一致
    week_day = datetime.now().weekday()
    current_time = datetime.now()
    if week_day < 5 and time(9, 0) <= current_time.time() <= time(23, 00):
        log_info("今天是非周末", level=0)
        log_info("当前时间在9:00-23:00 开始执行真蛇任务", level=0)
        MainTask_Real_Snake()


def MainTask_Real_Snake():
    Accounts = resolve_shared_accounts(_shared_pair)
    if Accounts is None:
        return
    Account1 = Accounts[0]
    Account2 = Accounts[1]
    with log_context(task="真蛇"):
        # 窗口初始化也属于真蛇任务：先带 task，再按实际账号包一层，缺失窗口的提示才归属正确
        with log_context(account=Account1):
            Hwnd1 = ensure_window(Account1)
        with log_context(account=Account2):
            Hwnd2 = ensure_window(Account2)
        Hwnd = [Hwnd1, Hwnd2]
        for Account in [Account1, Account2]:
            with log_context(account=Account):
                log_acct(f"切换到 {Account} 账号")
                log_time(f"读取上次账号 {Account} 完成真蛇时间")
                Times_zhenshe = check_lasttime(Account, "真蛇")
                current_time = datetime.now()
                if ready_weekly(Times_zhenshe, current_time):
                    log_info("本周未完成真蛇任务 开始执行真蛇任务")
                    if Real_Snake("御魂装配", Hwnd, Accounts):
                        # 更新配置 写入当前时间
                        config = read_config(paths.LAST_TIMES)
                        Now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                        config[Account]["真蛇"] = Now
                        write_config(paths.LAST_TIMES, config)
                        log_time("本次真蛇完成时间")
                        log_time(Now)
                        log_task("真蛇任务完成")
                    else:
                        log_task("真蛇任务执行过程中出现错误 中断任务")
                else:
                    log_skip("本周已完成真蛇任务 跳过")

                Hwnd = [Hwnd2, Hwnd1]
                Accounts = [Account2, Account1]


def MainTask_Thirty():
    """
    寮三十主任务
    """
    def work(Pair):
        with log_context(account=Pair[0]):
            Hwnd1 = ensure_window(Pair[0])
        with log_context(account=Pair[1]):
            Hwnd2 = ensure_window(Pair[1])
        Hwnd = [Hwnd1, Hwnd2]
        return Task_Liao_30(Hwnd[0], Hwnd[1], Pair)

    run_shared_task(
        "寮三十", _shared_pair, work,
        window=(time(9, 0), time(23, 0)),
    )



def Task_Liao_30(Hwnd1, Hwnd2, Account):
    """
    挑战寮三十
    """
    config = read_config("./config/Setting.yml")
    today = datetime.now()
    week_day = today.weekday()
    week_list = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]
    log_time(f"今天是 {week_list[week_day]}", level=0)
    Fuben = config["寮三十"]["副本"][week_day]
    Times = config["寮三十"]["次数"][week_day]
    if Times == 0:
        log_info("副本次数为 0 次 无需执行寮三十任务", level=0)
        return 0

    Return = Yuhun(Hwnd1, Hwnd2, Account, Fuben, Times)

    return Return


def Yuhun(Hwnd1, Hwnd2, Account, Fuben, Times):
    """
    御魂副本寮三十
    """
    Hwnd = [Hwnd1, Hwnd2]
    current_state = "御魂装配"
    match Fuben:
        case "魂虚":
            log_info(f"选择魂虚副本 {Times} 次", level=0)
            Preset_Group, Preset_name = "副本编组", "魂虚编队"
            Fuben_Name = "虚无"
            Fuben_Group_Name = "御魂"
            Fuben_Group = "./pic/thirty/御魂副本组别.png"
            Fuben_Group_card = "./pic/thirty/御魂组别选项.png"
            Fuben_Img0 = "./pic/thirty/虚无副本图标0.png"
            Fuben_Img1 = "./pic/thirty/虚无副本图标1.png"
            Tuichutubiao = "./pic/thirty/退出.png"
            Zidongzhandoutubiao = "./pic/thirty/自动战斗图标.png"
            Buff = 1
        case "魂王":
            log_info(f"选择神罚副本 {Times} 次", level=0)
            Preset_Group, Preset_name = "副本编组", "魂王编队"
            Fuben_Name = "神罚"
            Fuben_Group_Name = "御魂"
            Fuben_Group = "./pic/thirty/御魂副本组别.png"
            Fuben_Group_card = "./pic/thirty/御魂组别选项.png"
            Fuben_Img0 = "./pic/thirty/神罚副本图标0.png"
            Fuben_Img1 = "./pic/thirty/神罚副本图标1.png"
            Tuichutubiao = "./pic/thirty/退出.png"
            Zidongzhandoutubiao = "./pic/thirty/自动战斗图标.png"
            Buff = 1
        case "魂海":
            log_info(f"选择魂海四副本 {Times} 次", level=0)
            Preset_Group, Preset_name = "副本编组", "魂海编队"
            Fuben_Name = "魂海"
            Fuben_Group_Name = "永生之海"
            Fuben_Group = "./pic/thirty/永生之海组别.png"
            Fuben_Group_card = "./pic/thirty/永生之海组别选项.png"
            Fuben_Img0 = "./pic/thirty/永生之海四副本图标0.png"
            Fuben_Img1 = "./pic/thirty/永生之海四副本图标1.png"
            Tuichutubiao = "./pic/thirty/退出2.png"
            Zidongzhandoutubiao = "./pic/thirty/自动战斗图标魂海.png"
            Buff = 0
        case "日蚀":
            log_info(f"选择日轮副本 {Times} 次", level=0)
            Preset_Group, Preset_name = "副本编组", "日轮编队"
            Fuben_Name = "日蚀"
            Fuben_Group_Name = "日轮之陨"
            Fuben_Group = "./pic/thirty/日轮副本组别.png"
            Fuben_Group_card = "./pic/thirty/日轮之陨组别选项.png"
            Fuben_Img0 = "./pic/thirty/日蚀副本图标0.png"
            Fuben_Img1 = "./pic/thirty/日蚀副本图标1.png"
            Tuichutubiao = "./pic/thirty/退出.png"
            Zidongzhandoutubiao = "./pic/thirty/自动战斗图标.png"
            Buff = 0
    for step in range(30):
        wait_and_dismiss(1)
        match current_state:
            case "御魂装配":
                for i in range(2):
                    with log_context(account=Account[i]):
                        log_acct(f"切换到 {Account[i]} 账号")
                        log_info(f"{Account[i]} 装配 {Preset_name}")
                        team_preset(Hwnd[i], Preset_Group, Preset_name)
                        itface_scroll(Hwnd[i])
                log_step("跳转庭院界面", level=0)
                current_state = "庭院界面"
            case "庭院界面":
                with log_context(account=Account[1]):
                    log_acct(f"切换到 {Account[1]} 账号")
                    Find = find_and_click_window(Hwnd[1], "./pic/thirty/组队图标.png", 0.05, "点击组队图标", "未找到组队图标")
                    if Find:
                        log_step("跳转组队界面")
                        current_state = "组队界面"
                    else:
                        log_step("跳转异常退出界面")
                        current_state = "异常退出"
            case "组队界面":
                with log_context(account=Account[1]):
                    Range, Matchs = find_match_in_window(Hwnd[1], Fuben_Group, 0.05, 0)
                    if Range:
                        log_info(f"正在 {Fuben_Group_Name} 副本组别内", score=Matchs)
                        log_step("跳转副本组别界面")
                        current_state = "副本组别界面"
                    else:
                        log_info(f"目前不正在 {Fuben_Group_Name} 副本组别内", score=Matchs)
                        for i in range(7):
                            Massage1 = "点击" + Fuben_Group_Name + "组别选项"
                            Massage2 = "未找到" + Fuben_Group_Name + "组别选项"
                            Find = find_and_click_window(Hwnd[1], Fuben_Group_card, 0.01, Massage1, Massage2)
                            find_and_click_window(Hwnd[1], Fuben_Group_card, 0.01, Massage1, Massage2)
                            if Find:
                                log_step("跳转副本组别界面")
                                current_state = "副本组别界面"
                                break
                            else:
                                Range, Matchs = find_match_in_window(Hwnd[1], "./pic/thirty/副本组别表头.png", 0.05, 0)
                                log_info("转到副本组别表头位置", score=Matchs)
                                move_to_range(Hwnd[1], Range)
                                if i <= 2:
                                    scroll_wheel(Hwnd[1], 3)
                                else:
                                    scroll_wheel(Hwnd[1], -1)
                        if not Find:
                            log_step("跳转异常退出界面")
                            current_state = "异常退出"
            case "副本组别界面":
                with log_context(account=Account[1]):
                    Range, Matchs = find_match_in_window(Hwnd[1], Fuben_Img0, 0.01, 0)
                    if Range:
                        log_info(f"正处在 {Fuben_Name} 副本内", score=Matchs)
                        log_step("跳转阴阳寮频道")
                        current_state = "阴阳寮频道"
                    else:
                        log_info(f"并未处在 {Fuben_Name} 副本内", score=Matchs)
                        for i in range(3):
                            Massage1 = "点击" + Fuben_Name + "副本图标"
                            Massage2 = "未找到" + Fuben_Name + "副本图标"
                            Find = find_and_click_window(Hwnd[1], Fuben_Img1, 0.01, Massage1, Massage2)
                            if Find:
                                log_step("跳转阴阳寮频道")
                                current_state = "阴阳寮频道"
                                break
                            else:
                                Range, Matchs = find_match_in_window(Hwnd[1], "./pic/thirty/副本表头.png", 0.05, 0)
                                log_info("转到副本表头位置", score=Matchs)
                                move_to_range(Hwnd[1], Range)
                                scroll_wheel(Hwnd[1], -5)
                        if not Find:
                            log_step("跳转异常退出界面")
                            current_state = "异常退出"
            case "阴阳寮频道":
                with log_context(account=Account[0]):
                    log_acct(f"切换到 {Account[0]} 账号")
                    itface_host(Hwnd[0])
                    Find = find_and_click_window(Hwnd[0], "./pic/thirty/频道.png", 0.05, "点击频道图标", "未找到频道图标")
                    if Find:
                        Find = find_and_click_window(Hwnd[0], "./pic/thirty/阴阳寮频道0.png", 0.05, "选择阴阳寮频道0", "未找到阴阳寮频道选项0 似乎已在其中")
                        Find = find_and_click_window(Hwnd[0], "./pic/thirty/阴阳寮频道1.png", 0.05, "选择阴阳寮频道1", "未找到阴阳寮频道选项1 似乎已在其中")
                        log_step("跳转创建队伍")
                        current_state = "创建队伍"
                    else:
                        log_step("跳转异常退出界面")
                        current_state = "异常退出"
            case "创建队伍":
                with log_context(account=Account[1]):
                    log_acct(f"切换到 {Account[1]} 账号")
                    Find = find_and_click_window(Hwnd[1], "./pic/thirty/创建队伍.png", 0.01, "点击创建队伍", "未找到创建队伍图标")
                    Range, Matchs = find_match_in_window(Hwnd[1], "./pic/thirty/邀请好友和寮成员.png", 0.01, 0)
                    if Range:
                        click(Hwnd[1], Range, 1)
                        log_info("选择邀请好友和寮成员", score=Matchs)
                    else:
                        log_info("已经选择邀请好友和寮成员", score=Matchs)
                    if Find:
                        find_and_click_window(Hwnd[1], "./pic/thirty/创建.png", 0.01, "点击创建", "未找到创建图标")
                        log_step("跳转加入队伍")
                        current_state = "加入队伍"
                    else:
                        log_step("跳转异常退出界面")
                        current_state = "异常退出"
            case "加入队伍":
                with log_context(account=Account[0]):
                    log_acct(f"切换到 {Account[0]} 账号")
                    Find = find_and_click_window(Hwnd[0], "./pic/thirty/点击加入.png", 0.03, "点击加入队伍", "未找到点击加入")
                    if Find:
                        if Buff:
                            log_step("跳转加成")
                            current_state = "加成"
                        else:
                            log_step("跳转小纸人设置")
                            current_state = "小纸人设置"
                    else:
                        log_step("跳转重新创建队伍")
                        current_state = "重新创建队伍"
            case "重新创建队伍":
                itface_host(Hwnd[0])
                with log_context(account=Account[1]):
                    log_acct(f"切换到 {Account[1]} 账号")
                    press_esc(Hwnd[1])
                    wait_and_dismiss(1)
                    Find = find_and_click_window(Hwnd[1], "./pic/common/确定.png", 0.03, "点击确定", "未找到确定图标")
                    itface_host(Hwnd[1])
                    if Find:
                        log_step("跳转庭院界面")
                        current_state = "庭院界面"
                    else:
                        log_step("跳转异常退出界面")
                        current_state = "异常退出"
            case "加成":
                for i in range(2):
                    with log_context(account=Account[i]):
                        log_acct(f"切换到 {Account[i]} 账号")
                        log_info(f"{Account[i]} 开启加成")
                        find_and_click_window(Hwnd[i], "./pic/thirty/加成.png", 0.05, "点击加成", "未找到加成图标")
                        Range, Matchs = find_match_in_window(Hwnd[i], "./pic/thirty/御魂加成区域.png", 0.05, 0)
                        if Range:
                            log_info("识别到加成区域", score=Matchs)
                            Find, Matchs = find_match_in_window_range(Hwnd[i], Range, "./pic/thirty/加成开启按钮.png", 0.05, 0)
                            click(Hwnd[i], Find, 1)
                            log_info("打开加成", score=Matchs)
                            find_and_click_window(Hwnd[i], "./pic/thirty/加成2.png", 0.05, "关闭加成面板", "关闭加成面板失败")
                        else:
                            find_and_click_window(Hwnd[i], "./pic/thirty/加成.png", 0.05, "点击加成", "未找到加成图标")
                if Range:
                    log_step("跳转小纸人设置", level=0)
                    current_state = "小纸人设置"
                else:
                    log_step("跳转异常退出界面", level=0)
                    current_state = "异常退出"
            case "小纸人设置":
                for i in range(2):
                    with log_context(account=Account[i]):
                        log_acct(f"切换到 {Account[i]} 账号")
                        find_and_click_window(Hwnd[i], "./pic/thirty/小纸人图标.png", 0.05, "点击小纸人图标", "未找到小纸人图标")
                        find_and_click_window(Hwnd[i], "./pic/thirty/花车图标.png", 0.05, "点击花车图标", "未找到花车图标")
                        find_and_click_window(Hwnd[i], "./pic/thirty/小纸人计数.png", 0.01, "点击小纸人计数", "未找到小纸人计数图标")
                        match Times:
                            case 1:
                                find_and_click_window(Hwnd[i], "./pic/thirty/小纸人计数1.png", 0.005, "点击小纸人计数1", "未找到小纸人计数1图标")
                                find_and_click_window(Hwnd[i], "./pic/thirty/小纸人计数确定.png", 0.01, "点击小纸人计数确定", "未找到小纸人计数确定图标")
                            case 30:
                                find_and_click_window(Hwnd[i], "./pic/thirty/小纸人计数3.png", 0.005, "点击小纸人计数3", "未找到小纸人计数3图标")
                                find_and_click_window(Hwnd[i], "./pic/thirty/小纸人计数0.png", 0.005, "点击小纸人计数0", "未找到小纸人计数0图标")
                                find_and_click_window(Hwnd[i], "./pic/thirty/小纸人计数确定.png", 0.01, "点击小纸人计数确定", "未找到小纸人计数确定图标")
                            case 50:
                                find_and_click_window(Hwnd[i], "./pic/thirty/小纸人计数5.png", 0.005, "点击小纸人计数5", "未找到小纸人计数5图标")
                                find_and_click_window(Hwnd[i], "./pic/thirty/小纸人计数0.png", 0.005, "点击小纸人计数0", "未找到小纸人计数0图标")
                                find_and_click_window(Hwnd[i], "./pic/thirty/小纸人计数确定.png", 0.01, "点击小纸人计数确定", "未找到小纸人计数确定图标")
                        Find = find_and_click_window(Hwnd[i], Tuichutubiao, 0.05, "点击退出", "未找到退出图标")
                        if Find:
                            log_step("跳转自动挑战")
                            current_state = "自动挑战"
                        else:
                            log_step("跳转异常退出界面")
                            current_state = "异常退出"
            case "自动挑战":
                for i in range(2):
                    with log_context(account=Account[i]):
                        log_acct(f"切换到 {Account[i]} 账号")
                        Find = find_and_click_window(Hwnd[i], Zidongzhandoutubiao, 0.05, "点击自动战斗", "未找到自动战斗图标")
                        Range, Matchs = find_match_in_window(Hwnd[i], "./pic/thirty/取消图标.png", 0.05, 0)
                        if Range:
                            log_info("取消继续计数", score=Matchs)
                            click(Hwnd[i], Range, 1)
                        else:
                            log_info("未检测到继续计数确认", score=Matchs)
                if Find:
                    log_step("跳转战斗", level=0)
                    current_state = "战斗"
                else:
                    log_step("跳转异常退出界面", level=0)
                    current_state = "异常退出"
            case "战斗":
                with log_context(account=Account[0]):
                    wait_and_dismiss(7)
                    find_and_click_window(Hwnd[0], "./pic/thirty/收起频道框.png", 0.05, "点击收起频道框", "未找到收起频道框图标")
                    log_info("开始等待战斗结束", score=Matchs)
                    wait_and_dismiss(30)
                    for Wait in range(120):
                        Range, Match = find_match_in_window(Hwnd[0], "./pic/thirty/取消图标.png", 0.05, 0)
                        if Range:
                            log_info("检测到结束", score=Match)
                            for i in range(2):
                                with log_context(account=Account[i]):
                                    log_acct(f"切换到 {Account[i]} 账号")
                                    find_and_click_window(Hwnd[i], "./pic/thirty/取消图标.png", 0.05, "点击取消继续", "未找到取消图标")
                            log_step("跳转结束界面")
                            current_state = "结束界面"
                            break
                        else:
                            log_info("未检测到结束", score=Match)
                            log_wait(f"等待准备 已等待 {(Wait + 1) * 0.5} 分钟")
                            wait_and_dismiss(30)
                    else:
                        log_step("等待战斗超时 跳转异常退出界面")
                        current_state = "异常退出"
            case "结束界面":
                with log_context(account=Account[1]):
                    log_acct(f"切换到 {Account[1]} 账号")
                    find_and_click_window(Hwnd[1], "./pic/thirty/取消图标.png", 0.05, "点击取消继续邀请", "未找到取消图标")
                    wait_and_dismiss(1)
                    for i in range(2):
                        with log_context(account=Account[i]):
                            log_acct(f"切换到 {Account[i]} 账号")
                            itface_host(Hwnd[i])
                            if Buff:
                                find_and_click_window(Hwnd[i], "./pic/thirty/庭院加成.png", 0.05, "点击加成", "未找到加成图标")
                                find_and_click_window(Hwnd[i], "./pic/thirty/关闭加成.png", 0.05, "点击关闭加成", "未找到关闭加成")
                                press_esc(Hwnd[i])
                                itface_host(Hwnd[i])
                    return 1
            case "异常退出":
                itface_host(Hwnd[0])
                itface_host(Hwnd[1])
                return 0
    log_step("状态机轮次耗尽", level=0)
    itface_host(Hwnd[0])
    itface_host(Hwnd[1])
    return 0


def Real_Snake(current_state, Hwnd, Account):
    """
    真蛇
    """
    for step in range(30):
        wait_and_dismiss(1)
        match current_state:
            case "御魂装配":
                for i in range(2):
                    with log_context(account=Account[i]):
                        log_acct(f"切换到 {Account[i]} 账号")
                        log_info(f"{Account[i]} 装配 真蛇编队")
                        team_preset(Hwnd[i], "日常编组", "真蛇编队")
                        itface_scroll(Hwnd[i])
                log_step("跳转探索界面", level=0)
                current_state = "探索界面"
            case "探索界面":
                with log_context(account=Account[0]):
                    log_acct(f"切换到 {Account[0]} 账号")
                    itface_explore(Hwnd[0])
                    Range, Match = find_match_in_window(Hwnd[0], "./pic/thirty/真蛇图标.png", 0.05, 0)
                    if Range:
                        log_info("检测到真蛇副本图标", score=Match)
                        click(Hwnd[0], Range, 1)
                        log_step("跳转阴阳寮频道")
                        current_state = "阴阳寮频道"
                    else:
                        log_info("未检测到真蛇副本图标 跳过真蛇任务", score=Match)
                        return 0
            case "阴阳寮频道":
                with log_context(account=Account[1]):
                    log_acct(f"切换到 {Account[1]} 账号")
                    itface_host(Hwnd[1])
                    Find = find_and_click_window(Hwnd[1], "./pic/thirty/频道.png", 0.05, "点击频道图标", "未找到频道图标")
                    if Find:
                        Find = find_and_click_window(Hwnd[1], "./pic/thirty/阴阳寮频道0.png", 0.05, "选择阴阳寮频道0", "未找到阴阳寮频道选项0 似乎已在其中")
                        Find = find_and_click_window(Hwnd[1], "./pic/thirty/阴阳寮频道1.png", 0.05, "选择阴阳寮频道1", "未找到阴阳寮频道选项1 似乎已在其中")
                        log_step("跳转创建队伍")
                        current_state = "创建队伍"
                    else:
                        log_step("跳转异常退出界面")
                        current_state = "异常退出"
            case "创建队伍":
                with log_context(account=Account[0]):
                    log_acct(f"切换到 {Account[0]} 账号")
                    find_and_click_window(Hwnd[0], "./pic/thirty/真蛇挑战图标.png", 0.05, "点击真蛇挑战图标", "未找到真蛇挑战图标")
                    find_and_click_window(Hwnd[0], "./pic/common/确定.png", 0.03, "点击确定", "未找到确定图标")
                    wait_and_dismiss(1)
                    Range, Matchs = find_match_in_window(Hwnd[0], "./pic/thirty/邀请好友和寮成员.png", 0.03, 0)
                    if Range:
                        click(Hwnd[1], Range, 1)
                        log_info("选择邀请好友和寮成员", score=Matchs)
                    else:
                        log_info("已经选择邀请好友和寮成员", score=Matchs)
                    find_and_click_window(Hwnd[0], "./pic/thirty/真蛇队伍创建图标.png", 0.01, "点击创建队伍", "未找到创建队伍图标")
                    log_step("跳转加入队伍")
                    current_state = "加入队伍"
            case "加入队伍":
                with log_context(account=Account[1]):
                    log_acct(f"切换到 {Account[1]} 账号")
                    Find = find_and_click_window(Hwnd[1], "./pic/thirty/点击加入.png", 0.03, "点击加入队伍", "未找到点击加入")
                    if Find:
                        find_and_click_window(Hwnd[1], "./pic/common/确定.png", 0.03, "点击确定", "未找到确定图标")
                        log_step("跳转准备挑战")
                        current_state = "准备挑战"
                    else:
                        log_step("跳转异常退出界面")
                        current_state = "异常退出"
            case "准备挑战":
                with log_context(account=Account[0]):
                    log_acct(f"切换到 {Account[0]} 账号")
                    find_and_click_window(Hwnd[0], "./pic/thirty/真蛇挑战.png", 0.03, "点击挑战", "未找到挑战图标")
                wait_and_dismiss(2)
                with log_context(account=Account[1]):
                    log_acct(f"切换到 {Account[1]} 账号")
                    find_and_click_window(Hwnd[1], "./pic/thirty/收起频道框.png", 0.05, "点击收起频道框", "未找到收起频道框图标")
                for i in range(2):
                    with log_context(account=Account[i]):
                        log_acct(f"切换到 {Account[i]} 账号")
                        find_and_click_window(Hwnd[i], "./pic/thirty/真蛇准备.png", 0.03, "点击准备", "未找到准备图标")
                wait_and_dismiss(1)
                log_step("跳转战斗阶段", level=0)
                current_state = "战斗阶段"
            case "战斗阶段":
                for i in range(2):
                    with log_context(account=Account[i]):
                        log_acct(f"切换到 {Account[i]} 账号")
                        find_and_click_window(Hwnd[i], "./pic/thirty/真蛇自动准备.png", 0.03, "点击自动准备", "未找到自动准备图标")
                with log_context(account=Account[0]):
                    log_info("开始等待战斗")
                    wait_and_dismiss(100)
                    for Wait in range(20):
                        Range, Match = find_match_in_window(Hwnd[0], "./pic/digui/战斗奖励.png", 0.05, 0)
                        if not Range:
                            Range, Match = find_match_in_window(Hwnd[0], "./pic/thirty/真蛇确定.png", 0.05, 0)
                        if Range:
                            log_info("检测到战斗奖励", score=Match)
                            log_step("跳转收取奖励阶段")
                            current_state = "收取奖励阶段"
                            break
                        else:
                            log_info("未检测到结束", score=Match)
                            log_wait(f"等待准备 已等待 {Wait * 10 + 100} 秒")
                            wait_and_dismiss(10)
                    else:
                        log_step("等待战斗奖励超时 跳转异常退出界面")
                        current_state = "异常退出"
            case "收取奖励阶段":
                for i in range(2):
                    with log_context(account=Account[i]):
                        log_acct(f"切换到 {Account[i]} 账号")
                        Find = find_and_click_window(Hwnd[i], "./pic/thirty/真蛇确定.png", 0.05, "点击确定", "未检测到确定图标")
                        if Find:
                            wait_and_dismiss(10)

                for i in range(2):
                    with log_context(account=Account[i]):
                        log_acct(f"切换到 {Account[i]} 账号")
                        Find = find_and_click_window(Hwnd[i], "./pic/digui/战斗奖励.png", 0.05, "点击战斗奖励", "未检测到战斗奖励图标")

                if Find:
                    log_step("跳转结束界面", level=0)
                    current_state = "结束界面"
                else:
                    log_step("跳转异常退出界面", level=0)
                    current_state = "异常退出"
            case "结束界面":
                for i in range(2):
                    with log_context(account=Account[i]):
                        log_acct(f"切换到 {Account[i]} 账号")
                        itface_host(Hwnd[i])
                return 1
            case "异常退出":
                itface_host(Hwnd[0])
                itface_host(Hwnd[1])
                return 0
    log_step("状态机轮次耗尽", level=0)
    itface_host(Hwnd[0])
    itface_host(Hwnd[1])
    return 0
