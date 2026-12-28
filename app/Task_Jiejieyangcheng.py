from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

import numpy as np

from libs.Task_Lib import (
    check_lasttime,
    run_accounts_task,
    ready_after,
    load_jiejie_settings,
    normalize_jiejie_priority,
    jiejie_card_order,
    JIEJIE_CARD_LIST_PICS,
    JIEJIE_TEMPLATES,
    JIEJIE_TEMPLATE_PICS,
    jiejie_card_type,
    jiejie_card_yields,
    jiejie_item_type,
    jiejie_item_templates,
)
from libs.Log_Lib import log_info, log_step, log_wait
from libs.Step_Lib import ensure_window, itface_host, itface_guild, press_esc
from libs.Device_Lib import wait_and_dismiss, jiejie_read_yield
from libs.Basic_Lib import (
    check_stop,
    find_match_in_window,
    find_and_click_window,
    read_config,
    write_config,
    scroll_wheel,
    sleep_quietly,
    move_to_range,
    click,
    screenshot_window,
    match_models_in_image,
    match_models_in_image_all,
    match_models_rows,
)


class Outcome(Enum):
    """结界养成子任务的统一结局。"""

    DONE = "done"  # 该做的做了，并确认成功
    SKIP = "skip"  # 本来就不用做 / 没有对象（不是失败）
    FAILED = "failed"  # 该做（或在尝试）但没做成


@dataclass(frozen=True)
class Result:
    """子任务返回结果；detail 只给日志/诊断看，控制流只看 outcome。"""

    outcome: Outcome
    detail: str = ""


@dataclass
class NcardState:
    """同一次结界养成内共享的 N 卡保护状态。"""

    enabled: bool = False


def _ncard_state(value):
    """把旧 bool 参数或新的 NcardState 统一成 NcardState。"""
    if isinstance(value, NcardState):
        return value
    return NcardState(bool(value))


def MainTask_Jiejieyangcheng():
    """
    结界养成主任务
    """
    def work(Account):
        # 偶发卡顿可能让整趟失败，失败一次就从庭院重新整体再跑一次；
        # 第二次仍失败才交给 run_accounts_task 记失败。TaskStopped 是异常，不会触发重试。
        Hwnd = ensure_window(Account)
        if Jiejieyangcheng("庭院界面", Hwnd, Account):
            return True
        log_step("结界养成失败 从庭院重新再跑一次")
        return bool(Jiejieyangcheng("庭院界面", Hwnd, Account))

    run_accounts_task("结界养成", ready_after(6), work=work)


# 寄养列表每次滚动的档位（scroll_wheel 的单位是「滚轮格」，一屏约 4 行）。
# 取 4 格：比 6 格滚动幅度更小，相邻两屏仍有重叠。
JIEJIE_SCROLL_STEP = 4

# 滚完列表后等多久再截图。滚轮翻页之后游戏会重绘整列列表，
# 同一行的结界卡有可能被刷新成另一种（太鼓 ↔ 斗鱼）。
#
# 这里只等「滚轮生效」的时间，不等重绘完成：重绘慢的时候干等太拖时间
# （整趟下来要白等好几秒）。正确性改由「点开之后、读右侧数字之前
# 在原地复核一次类型」来保证（见 Jiyang_row_type）——复核发现卡面变了，
# 就按复核到的类型继续，不再整屏重新识别。
JIEJIE_SCROLL_WAIT = 0.2

# 点开一行之后、读右侧数字之前，在原地复核卡面类型时的裁切外扩像素。
# 稍外扩一点，容忍点击时列表的轻微位移。
JIEJIE_RECHECK_MARGIN = 12

# 点开列表里的一行要连点几次。
#
# 滚轮翻页后游戏会重绘整列列表，重绘那一瞬点下去会被吞掉，而落空不会报错：
# 左侧列表没选中任何行、右侧详情面板还停在上张卡上，于是收益被记到这一行名下。
# 复核类型只能兜住「类型变了」，兜不住「压根没点中」——这行刷新后若仍是
# 同一类型，复核也会判「一致」。第二次点击时重绘已经结束，一定点得中，
# 这就是改动前连点两次的原因。
JIEJIE_CLICK_TIMES = 2

# 两次点击之间的间隔（秒）。改动前的 1 秒偏长，而重绘基本在 0.3~0.5 秒内
# 结束，留 0.5 秒既够第二次点中，也不至于白等。
JIEJIE_CLICK_WAIT = 0.5

# 六张精确星级卡面：扫描与复核共用同一份模型
JIEJIE_MODELS = tuple((name, JIEJIE_TEMPLATE_PICS[name]) for name in JIEJIE_TEMPLATES)


def Jiejieyangcheng(current_state, Hwnd, Account=None):
    """
    结界养成主流程
    :param current_state:   起始界面状态
    :param Hwnd:            窗口句柄
    :param Account:         账号名，用于读取该账号的结界养成配置；
                            None 表示不区分账号，直接按默认值执行
    """
    # 配置在这里读一次往下传：本函数里 Jiejieka / Yucheng 各被调用两次，
    # 让子函数各读一遍不仅浪费，还会在用户中途改配置时前后不一致。
    settings = load_jiejie_settings(Account)
    for warning in settings["warnings"]:
        log_info(f"结界养成配置 {warning}")
    card_order = jiejie_card_order(settings["card"])
    priority_items = normalize_jiejie_priority(settings["priority"])
    log_info("结界卡放置顺序 " + "→".join(card_order))
    for start in range(0, len(priority_items), 3):
        log_info("寄养 " + "→".join(priority_items[start:start + 3]))

    # 同一账号本次结界养成里，两次育成和寄养共用一份 N 卡保护状态。
    ncard_state = NcardState()
    log_step("从{First_state}开始".format(First_state=current_state))
    for step in range(30):
        match current_state:
            case "庭院界面":
                if itface_guild(Hwnd):
                    log_step("跳转寮界面")
                    current_state = "寮界面"
                else:
                    log_step("跳转异常退出界面")
                    current_state = "异常退出"

            case "寮界面":
                Work_Salary(Hwnd)

                if find_and_click_window(Hwnd, "./pic/guild/结界.png", 0.05, "点击进入结界", "未检测到结界图标"):
                    wait_and_dismiss(2)  # 结界界面加载稍慢，点击后额外再等 2 秒
                    for _ in range(10):
                        check_stop()
                        Find, Matchs = find_match_in_window(Hwnd, "./pic/guild/式神育成.png", 0.05, 0)
                        if Find:
                            break
                        wait_and_dismiss(1)

                    if Find:
                        log_step("跳转结界界面")
                        current_state = "结界界面"
                    else:
                        log_step("跳转异常退出界面")
                        current_state = "异常退出"
                else:
                    log_step("跳转异常退出界面")
                    current_state = "异常退出"

            case "结界界面":
                # 领取寄养
                Jiyangjiangli(Hwnd)

                # 领取结界卡奖励（没看到奖励时会顺手点运行中，第 7 步仍会复核）
                Jiejiekajiangli(Hwnd)

                yucheng_result = Yucheng("结界界面", Hwnd, priority_items, ncard_state)
                if yucheng_result.outcome is Outcome.FAILED:
                    log_step("育成超时 跳转异常退出界面")
                    current_state = "异常退出"
                    continue

                # 领取体力食盒
                Tilishihe(Hwnd)

                # 经验酒壶 领取后育成
                if Jinyanjiuhu(Hwnd).outcome is Outcome.DONE:
                    yucheng_result = Yucheng("结界界面", Hwnd, priority_items, ncard_state)
                    if yucheng_result.outcome is Outcome.FAILED:
                        log_step("育成超时 跳转异常退出界面")
                        current_state = "异常退出"
                        continue

                # 领取体力食盒
                Tilishihe(Hwnd)

                # 放置结界卡：运行中由 Jiejieka 开头复核并返回 SKIP。
                # 它是最后一步，失败也不阻塞整趟，照常走「结束」回庭院。
                jieka_result = Jiejieka(Hwnd, card_order)
                if jieka_result.outcome is Outcome.FAILED:
                    log_info("放置结界卡失败 " + (jieka_result.detail or "未知原因"))
                log_step("跳转结束")
                current_state = "结束"

            case "结束":
                return 1 if itface_host(Hwnd) else 0

            case "异常退出":
                itface_host(Hwnd)
                return 0

    log_step("状态机轮次耗尽")
    itface_host(Hwnd)
    return 0


# ===== 工资 Work_Salary =====
def Work_Salary(Hwnd) -> Result:
    """
    阴阳寮工资和体力
    :param Hwnd:    窗口句柄
    :return:        任一工资 FAILED → FAILED；否则有 DONE → DONE；两笔都 SKIP → SKIP
    """
    wait_and_dismiss(2)  # 刚进寮界面时工资入口还没加载出来，先等 2 秒

    gold = Outcome.SKIP
    stamina = Outcome.SKIP

    # 金币工资：点工资入口 → 点领取 → 看到获得奖励才算成功
    if find_and_click_window(Hwnd, "./pic/guild/金币工资.png", 0.05, "点击工资", "未检测到工资"):
        if find_and_click_window(Hwnd, "./pic/guild/领取.png", 0.05, "领取工资", "领取工资异常"):
            Find, Matchs = find_match_in_window(Hwnd, "./pic/common/获得奖励.png", 0.05, 0)
            if Find:
                log_info("领取金币工资成功", score=Matchs)
                press_esc(Hwnd)
                wait_and_dismiss(1)
                gold = Outcome.DONE
            else:
                gold = Outcome.FAILED
        else:
            gold = Outcome.FAILED

        # 领取失败就把画面拉回寮界面；恢复不了就直接收尾，不再试体力
        if gold is Outcome.FAILED and not Salary_recover_guild(Hwnd):
            return Result(Outcome.FAILED, "金币工资领取失败，未能回到寮界面")

    # 体力工资：点完入口直接看获得奖励
    if find_and_click_window(Hwnd, "./pic/guild/体力工资.png", 0.05, "领取体力工资", "未检测到体力工资"):
        Find, Matchs = find_match_in_window(Hwnd, "./pic/common/获得奖励.png", 0.05, 0)
        if Find:
            log_info("领取体力工资成功", score=Matchs)
            press_esc(Hwnd)
            wait_and_dismiss(1)
            stamina = Outcome.DONE
        else:
            stamina = Outcome.FAILED
            if not Salary_recover_guild(Hwnd):
                return Result(Outcome.FAILED, "体力工资领取失败，未能回到寮界面")

    wait_and_dismiss(1)

    if gold is Outcome.FAILED or stamina is Outcome.FAILED:
        return Result(Outcome.FAILED, "金币工资领取失败" if gold is Outcome.FAILED else "体力工资领取失败")
    if gold is Outcome.DONE or stamina is Outcome.DONE:
        return Result(Outcome.DONE, "工资领取完成")
    return Result(Outcome.SKIP, "未检测到工资")


# ---- 工资恢复辅助：Salary_in_guild → Salary_recover_guild ----
def Salary_in_guild(Hwnd) -> bool:
    """工资恢复用：和 itface_guild 的到达标志一致，看到结界入口就算在寮界面。"""
    Find, _Matchs = find_match_in_window(Hwnd, "./pic/guild/结界.png", 0.05, 0)
    return bool(Find)


def Salary_recover_guild(Hwnd) -> bool:
    """
    工资领取 FAILED 后把画面拉回寮界面。
    在寮界面就不动；不在就按一次 Esc 再看；还不在就回庭院重新进一次阴阳寮。
    """
    if Salary_in_guild(Hwnd):
        return True
    press_esc(Hwnd)
    wait_and_dismiss(1)
    if Salary_in_guild(Hwnd):
        return True
    return bool(itface_guild(Hwnd))


# ===== 寄养奖励 Jiyangjiangli =====
def Jiyangjiangli(Hwnd) -> Result:
    """
    寄养奖励
    :param Hwnd:    窗口句柄
    :return:        没看到寄养经验 → SKIP；看到获得奖励 → DONE；否则 FAILED
    """
    # 检测寄养奖励
    if not find_and_click_window(Hwnd, "./pic/guild/寄养经验.png", 0.05, "检测到寄养奖励", "未检测到寄养奖励"):
        return Result(Outcome.SKIP, "未检测到寄养奖励")

    Find, Matchs = find_match_in_window(Hwnd, "./pic/common/获得奖励.png", 0.05, 0)
    if Find:
        log_info("寄养奖励领取成功", score=Matchs)
        wait_and_dismiss(1)
        press_esc(Hwnd)
        wait_and_dismiss(1)
        return Result(Outcome.DONE, "寄养奖励领取成功")

    log_info("寄养奖励领取失败", score=Matchs)
    # 恢复：不在结界界面就按一次 Esc 再看；还不在就如实说恢复不了
    Find, _Matchs = find_match_in_window(Hwnd, "./pic/guild/式神育成.png", 0.05, 0)
    if not Find:
        press_esc(Hwnd)
        wait_and_dismiss(1)
        Find, _Matchs = find_match_in_window(Hwnd, "./pic/guild/式神育成.png", 0.05, 0)
    if not Find:
        return Result(Outcome.FAILED, "寄养奖励领取失败，未能回到结界界面")
    return Result(Outcome.FAILED, "寄养奖励领取失败")


def Tilishihe(Hwnd) -> Result:
    def BackToJiejie():
        """失败后确认回到结界界面：不在就按一次 Esc 再看。"""
        Find, _Matchs = find_match_in_window(Hwnd, "./pic/guild/式神育成.png", 0.05, 0)
        if not Find:
            press_esc(Hwnd)
            wait_and_dismiss(1)
            Find, _Matchs = find_match_in_window(Hwnd, "./pic/guild/式神育成.png", 0.05, 0)
        return bool(Find)

    wait_and_dismiss(0.5)
    # 检测体力食盒
    if not find_and_click_window(Hwnd, "./pic/guild/体力食盒.png", 0.05, "检测到体力食盒", "未检测到体力食盒溢出"):
        return Result(Outcome.SKIP, "未检测到体力食盒")

    if not find_and_click_window(Hwnd, "./pic/guild/取出.png", 0.05, "取出体力食盒", "取出体力食盒异常"):
        if not BackToJiejie():
            return Result(Outcome.FAILED, "取出体力食盒异常，未能回到结界界面")
        return Result(Outcome.FAILED, "取出体力食盒异常")

    wait_and_dismiss(1)
    Find, Matchs = find_match_in_window(Hwnd, "./pic/common/获得奖励.png", 0.05, 0)
    if Find:
        log_info("体力食盒领取成功", score=Matchs)
        press_esc(Hwnd)
        wait_and_dismiss(1)
        press_esc(Hwnd)
        wait_and_dismiss(1)
        return Result(Outcome.DONE, "体力食盒领取成功")
    log_info("体力食盒领取失败", score=Matchs)
    if not BackToJiejie():
        return Result(Outcome.FAILED, "体力食盒领取失败，未能回到结界界面")
    return Result(Outcome.FAILED, "体力食盒领取失败")


def Jinyanjiuhu(Hwnd) -> Result:
    def Tiqu(HitLog) -> Result:
        """酒壶页里点提取。

        不检查点击返回值，只看页面情况并打不同日志供反查：
        进页面没看到提取按钮 → Esc 回结界界面后 FAILED；点完提取按钮还在 → 提取上限 SKIP；
        提取按钮消失（出现确定） → 未到上限，点确定后 DONE，主流程据此跑第二次育成。
        """
        Range, Matchs = find_match_in_window(Hwnd, "./pic/guild/提取.png", 0.05, 0)
        if not Range:
            log_info("未检测到提取按钮", score=Matchs)
            # 主流程不消费 FAILED，不按 Esc 会把后续步骤留在酒壶页上执行
            press_esc(Hwnd)
            wait_and_dismiss(1)
            return Result(Outcome.FAILED, "未检测到提取按钮")

        find_and_click_window(Hwnd, "./pic/guild/提取.png", 0.05, HitLog, HitLog + "失败")
        Range, Matchs = find_match_in_window(Hwnd, "./pic/guild/提取.png", 0.05, 0)
        if Range:
            press_esc(Hwnd)
            wait_and_dismiss(1)
            log_info("经验酒壶提取上限", score=Matchs)
            return Result(Outcome.SKIP, "经验酒壶提取上限")
        log_info("经验酒壶提取未到上限", score=Matchs)
        find_and_click_window(Hwnd, "./pic/guild/确定.png", 0.05, "育成有满级式神 强行提取", "经验酒壶提取成功")
        return Result(Outcome.DONE, "经验酒壶提取流程完成")

    wait_and_dismiss(1)
    # 满经验酒壶情况
    if find_and_click_window(Hwnd, "./pic/guild/经验酒壶满.png", 0.05, "检测到经验酒壶满", "经验酒壶未满"):
        return Tiqu("提取满的经验酒壶")
    # 不满经验酒壶情况
    if find_and_click_window(Hwnd, "./pic/guild/经验酒壶.png", 0.05, "检测到有经验酒壶", "未检测到经验酒壶"):
        return Tiqu("提取经验酒壶")
    return Result(Outcome.SKIP, "未检测到经验酒壶")


# ===== 结界卡奖励 Jiejiekajiangli =====
def Jiejiekajiangli(Hwnd) -> Result:
    """
    结界卡奖励（两种可点状态：结界卡奖励 / 结界卡运行中，点到哪个都算成功）
    :param Hwnd:    窗口句柄
    :return:        两种入口都没看到 → SKIP；点到其中一种 → DONE
    """
    wait_and_dismiss(1)
    # 状态一：结界卡奖励（可领）
    if find_and_click_window(Hwnd, "./pic/guild/结界卡奖励.png", 0.05, "检测到结界卡奖励 点击领取", "未检测到结界卡奖励"):
        return Result(Outcome.DONE, "结界卡奖励领取成功")
    # 状态二：结界卡运行中（也可点，点了同样算成功）
    if find_and_click_window(Hwnd, "./pic/guild/结界卡运行中.png", 0.05, "检测到结界卡依旧运行 点击领取", "未检测到结界卡依旧运行"):
        return Result(Outcome.DONE, "已点击结界卡运行中")
    return Result(Outcome.SKIP, "未检测到结界卡奖励入口")


def Jiejieka(Hwnd, card_order=("太鼓", "斗鱼")) -> Result:
    """
    放置结界卡
    :param Hwnd:        窗口句柄
    :param card_order:  结界卡的尝试顺序，来自配置「优先结界卡」，
                        默认值与改动前一致（优先太鼓，耗尽再斗鱼）
    """
    wait_and_dismiss(1)
    # 即使第 1 步刚点过「结界卡运行中」，这里仍按当前画面复核一次
    Find, Matchs = find_match_in_window(Hwnd, "./pic/guild/结界卡运行中.png", 0.05, 0)
    if Find:
        log_info("结界卡运行中，无需放置", score=Matchs)
        return Result(Outcome.SKIP, "结界卡运行中")

    # 进入结界卡界面
    for Wait in range(10):
        Find = find_and_click_window(Hwnd, "./pic/guild/结界卡.png", 0.07, "进入结界卡界面", "未进入结界卡界面")
        if Find:
            break
        else:
            log_wait("等待进入结界卡界面 已等待 {waittime} 秒".format(waittime=Wait + 1))
            wait_and_dismiss(1)
    else:
        log_step("进入结界卡界面超时 跳转异常退出界面")
        return Result(Outcome.FAILED, "进入结界卡界面超时")

    wait_and_dismiss(1)
    # 放置结界卡
    for i in range(1):
        Find, Matchs = find_match_in_window(Hwnd, "./pic/guild/结界卡槽.png", 0.05, 0)
        if not Find:
            log_info("结界卡未耗尽", score=Matchs)
            press_esc(Hwnd)
            wait_and_dismiss(0.5)
            return Result(Outcome.SKIP, "结界卡未耗尽")
        else:
            log_info("结界卡已经耗尽", score=Matchs)

            # 按配置的顺序逐张尝试：前一张没库存就换下一张，
            # 顺序由 Task_Lib.jiejie_card_order 决定，这里不再写死太鼓在前。
            placed = 0
            sorted_once = False
            for card in card_order:
                if not find_and_click_window(Hwnd, "./pic/guild/结界卡列表.png", 0.05, "打开结界卡列表", "打开结界卡列表异常"):
                    break
                if not find_and_click_window(Hwnd, JIEJIE_CARD_LIST_PICS[card], 0.05, "点击" + card + "列表", "点击" + card + "列表异常"):
                    log_info("未找到" + card + "页签 尝试下一张")
                    continue
                # 星级降序只需点一次：切家族不会重置排序（已确认真机行为），
                # 而重复点击是切换型按钮，第二次会把降序翻回升序拿到低星卡。
                if not sorted_once:
                    if not find_and_click_window(Hwnd, "./pic/guild/星级降序.png", 0.05, "点击星级降序", "点击星级降序异常"):
                        break
                    sorted_once = True
                if not find_and_click_window(Hwnd, "./pic/guild/首张结界卡.png", 0.05, "点击首张结界卡", "点击首张结界卡异常"):
                    log_info("没有可用的" + card + "结界卡 尝试下一张")
                    continue
                placed = 1
                break

            if not placed:
                log_info("配置的结界卡都没有库存 放弃放置")
                return Result(Outcome.FAILED, "配置的结界卡都没有库存")

            if not find_and_click_window(Hwnd, "./pic/guild/激活.png", 0.05, "点击激活", "点击激活异常"):
                return Result(Outcome.FAILED, "点击激活失败")
            Range, Matchs = find_match_in_window(Hwnd, "./pic/guild/邀请.png", 0.05, 0)
            if Range:
                log_info("结界卡激活成功", score=Matchs)
                wait_and_dismiss(1)
                press_esc(Hwnd)
                wait_and_dismiss(0.5)
                return Result(Outcome.DONE, "结界卡激活成功")
            else:
                log_info("结界卡激活失败", score=Matchs)
                return Result(Outcome.FAILED, "结界卡激活失败")


# ---- 素材列表选卡：脸模板定位 + 「育」/「满」角标 + 星级 ----
# 整卡模板带等级数字、右上花、绿经验条和勾玉，换一张卡这些都不一样，
# 所以定位只用「脸」这一块（160×145，由 208×216 的整卡模板裁出）：
# 同一张脸不管几级、几星、有没有「育」/「满」都能认出来。
DAMO_FACE_PIC = "./pic/guild/奉为达摩_脸.png"
DAMO_FACE_THRESHOLD = 0.15  # 实测真卡 0.02~0.07；寄养中的暗卡 0.24，进不了候选
DAMO_LIST_TOP = 0.66  # 素材列表在窗口下部；上面是育成池里的卡，不能一起搜
DAMO_GOLD_MIN = 50  # 左上角金色像素数 → 有「满」字（普通卡 0~2，满卡 100+）
DAMO_CYAN_MIN = 500  # 右侧青色像素数 → 有「育」字（普通卡 0，育卡约 3900）
DAMO_STAR_MIN = 0.15  # 勾玉槽蓝色占比 → 这一颗是亮的（亮 0.52~0.54，暗 0）
DAMO_STAR_SLOTS = tuple((36 + i * 22, 58 + i * 22) for i in range(6))  # 卡底 6 个勾玉槽（相对卡左）
DAMO_FACE_OFFSET = (25, 60)  # 脸框左上角相对卡框左上角的偏移（来自裁切时的 FX0/FY0）


def judge_damo_card(img, box):
    """判一张奉为达摩候选卡能不能放：有「满」/「育」不行，星级必须是 2 或 3

    :param img: 窗口截图（cv2 BGR）
    :param box: 脸模板框 [[左上x, 左上y], [右下x, 右下y]]
    :return: dict(stars=, gold=, cyan=, ok=)
    """
    H, W = img.shape[:2]
    Card_l = box[0][0] - DAMO_FACE_OFFSET[0]
    Card_t = box[0][1] - DAMO_FACE_OFFSET[1]

    def region(y0, y1, x0, x1):
        """按卡框相对坐标裁一块 ROI，越界自动夹到图内"""
        return img[max(0, Card_t + y0) : min(H, Card_t + y1), max(0, Card_l + x0) : min(W, Card_l + x1)].astype(int)

    # 「满」：左上角金色字
    Roi = region(0, 62, 0, 100)
    R, G, B = Roi[:, :, 2], Roi[:, :, 1], Roi[:, :, 0]
    Gold = int(((R > 180) & (G > 130) & (B < 110)).sum())

    # 「育」：右侧中部青色字。下界收到 190，避开卡底「经验」两个青色小字
    Roi = region(70, 190, 100, 208)
    R, G, B = Roi[:, :, 2], Roi[:, :, 1], Roi[:, :, 0]
    Cyan = int(((np.minimum(G, B) - R) > 70).sum())

    # 星级：卡底 6 个勾玉槽逐个看蓝色占比（相邻勾玉会粘在一起，不能数连通域）
    Stars = 0
    for X0, X1 in DAMO_STAR_SLOTS:
        Roi = region(242, 268, X0, X1)
        if Roi.size == 0:
            continue
        R, B = Roi[:, :, 2], Roi[:, :, 0]
        if float(((B > 120) & (B - R > 40)).mean()) > DAMO_STAR_MIN:
            Stars += 1

    return {
        "stars": Stars,
        "gold": Gold,
        "cyan": Cyan,
        "ok": Stars in (2, 3) and Gold <= DAMO_GOLD_MIN and Cyan <= DAMO_CYAN_MIN,
    }


def pick_damo_candidate(hwnd):
    """在素材列表里挑第一张能放的奉为达摩（2/3 星、没有「育」、没有「满」）

    一帧只截一次图：脸模板找出所有候选 → 逐张判角标和星级 → 从左到右取第一张合格的。
    :return: (Range, info)；没有合格候选时返回 (None, None)
    """
    Img = screenshot_window(hwnd)
    Top = int(Img.shape[0] * DAMO_LIST_TOP)
    Boxes = match_models_in_image_all(Img[Top:, :], DAMO_FACE_PIC, DAMO_FACE_THRESHOLD, 16)
    # match_models_in_image_all 按 y 排；同一行的候选再按 x 排，从左到右取第一张
    Boxes = [[[x0, y0 + Top], [x1, y1 + Top]] for (x0, y0), (x1, y1) in Boxes]
    Boxes.sort(key=lambda box: (box[0][1], box[0][0]))
    for Box in Boxes:
        Info = judge_damo_card(Img, Box)
        if Info["ok"]:
            return Box, Info
        log_info("跳过奉为达摩 {stars}星 满{gold} 育{cyan}".format(stars=Info["stars"], gold=Info["gold"], cyan=Info["cyan"]))
    return None, None


# ---- N 卡兜底：素材列表 10 轮翻不到合格奉为达摩时，切到 N 卡列表找 2 星未满的 N 卡 ----
# N 卡的脸各不相同，不能拿脸当模板；但每张卡底部都有同样的勾玉星级条，
# 而且卡是互相叠着排的，只露左边 4 个槽 —— 所以拿「最左两颗亮勾玉」当锚点。
NCARD_ICON_PIC = "./pic/guild/N卡.png"
NCARD_ICON_THRESHOLD = 0.15  # 实测 N 列表左下角 N 图标 0.103，次优 0.31
NCARD_BAR_PIC = "./pic/guild/N卡星级条.png"
NCARD_BAR_THRESHOLD = 0.18  # 实测真卡 0.00~0.09；同一张卡的灰槽错配 0.12~0.15
NCARD_STAR_MIN = 0.15  # 勾玉槽蓝色占比：亮 0.39~0.46，暗 0
NCARD_STAR_SLOTS = tuple((5 + i * 22, 23 + i * 22) for i in range(3))  # 锚点框内前 3 个槽的 x 范围
NCARD_GOLD_MIN = 60  # 左上角金色像素 → 「满」（真机实测普通 N 卡 20~23，满卡 272~279）
NCARD_CYAN_MIN = 500  # 右侧青色像素 → 「育」（普通 0~137，育卡 4500+）


def judge_ncard(img, box):
    """判一张 N 卡候选能不能放：必须 2 星、没有「育」、没有「满」

    :param img: 窗口截图（cv2 BGR）
    :param box: 「两颗亮勾玉」模板框 [[左上x, 左上y], [右下x, 右下y]]
    :return: dict(stars=, gold=, cyan=, ok=)
    """
    H, W = img.shape[:2]
    Anchor_l, Anchor_t = box[0][0], box[0][1]

    def region(y0, y1, x0, x1):
        """按锚点相对坐标裁一块 ROI，越界自动夹到图内"""
        return img[max(0, Anchor_t + y0) : min(H, Anchor_t + y1), max(0, Anchor_l + x0) : min(W, Anchor_l + x1)].astype(int)

    # 「满」：左上角金色字（相对锚点 −239..−205 × −20..29）
    # 真机 N 卡列表实测：普通卡 20~23，满卡 272~279。ROI 不能往上/往左扩，
    # 否则会扫到上一张卡的金字（普通 2 星卡也能量到 146，被误判成「满」）
    Roi = region(-239, -205, -20, 29)
    R, G, B = Roi[:, :, 2], Roi[:, :, 1], Roi[:, :, 0]
    Gold = int(((R > 180) & (G > 130) & (B < 110)).sum())

    # 「育」：右侧中部青色字（右界收到 165，避开隔壁卡的育标）
    Roi = region(-129, -30, 70, 165)
    R, G, B = Roi[:, :, 2], Roi[:, :, 1], Roi[:, :, 0]
    Cyan = int(((np.minimum(G, B) - R) > 70).sum())

    # 星级：只数前 3 个槽（后面被下一张卡盖住）。槽 1、2 亮、槽 3 暗 → 正好 2 星
    Lit = []
    for X0, X1 in NCARD_STAR_SLOTS:
        Roi = region(8, 34, X0, X1)
        if Roi.size == 0:
            Lit.append(False)
            continue
        R, B = Roi[:, :, 2], Roi[:, :, 0]
        Lit.append(float(((B > 120) & (B - R > 40)).mean()) > NCARD_STAR_MIN)
    # 锚点必须是这一排的第一个槽：左边的槽（若有）必须暗。
    # 6 星卡最后两个亮槽 + 后面一格暗槽也会凑出「亮亮暗」，不加这条会把偏移锚点误当 2 星
    Roi = region(8, 34, NCARD_STAR_SLOTS[0][0] - 22, NCARD_STAR_SLOTS[0][1] - 22)
    if Roi.size:
        R, B = Roi[:, :, 2], Roi[:, :, 0]
        Prev_lit = float(((B > 120) & (B - R > 40)).mean()) > NCARD_STAR_MIN
    else:
        Prev_lit = False
    Two_star = Lit[0] and Lit[1] and not Lit[2] and not Prev_lit

    return {
        "stars": sum(Lit),
        "gold": Gold,
        "cyan": Cyan,
        "ok": Two_star and Gold <= NCARD_GOLD_MIN and Cyan <= NCARD_CYAN_MIN,
    }


def pick_ncard_candidate(hwnd):
    """在 N 卡列表里挑第一张能放的 N 卡（2 星、没有「育」、没有「满」）

    一帧只截一次图：星级条模板找出所有候选 → 逐张复核前 3 个勾玉槽和角标 → 从左到右取第一张。
    :return: (Range, info)；没有合格候选时返回 (None, None)
    """
    Img = screenshot_window(hwnd)
    Top = int(Img.shape[0] * DAMO_LIST_TOP)
    Boxes = match_models_in_image_all(Img[Top:, :], NCARD_BAR_PIC, NCARD_BAR_THRESHOLD, 32)
    Boxes = [[[x0, y0 + Top], [x1, y1 + Top]] for (x0, y0), (x1, y1) in Boxes]
    Boxes.sort(key=lambda box: (box[0][1], box[0][0]))
    for Box in Boxes:
        Info = judge_ncard(Img, Box)
        if Info["ok"]:
            return Box, Info
        log_info("跳过N卡 {stars}星 满{gold} 育{cyan}".format(stars=Info["stars"], gold=Info["gold"], cyan=Info["cyan"]))
    return None, None


def scan_ncard_list(hwnd):
    """在当前已筛选为 N 卡的素材列表里翻 10 轮，找 2 星未满的 N 卡

    进入 N 卡保护后筛选一直停在 N 卡，再点「素材按钮」就找不到了，所以后续轮次直接扫当前列表。
    :return: (Range, info)；没有合格 N 卡时返回 (None, None)
    """
    for j in range(10):
        wait_and_dismiss(0.5)
        Range, Info = pick_ncard_candidate(hwnd)
        if Range:
            return Range, Info
        log_info("没有符合条件的N卡")
        Scroll_Range, Matchs = find_match_in_window(hwnd, "./pic/guild/翻页锚点.png", 0.05, 0)
        log_info("进入翻页区域", score=Matchs)
        move_to_range(hwnd, Scroll_Range)
        scroll_wheel(hwnd, -3)
    return None, None


def pick_ncard_fallback(hwnd):
    """素材列表 10 轮没找到合格奉为达摩 → 切到 N 卡列表，翻 10 轮找 2 星未满的 N 卡

    进入方式：点左下角筛选按钮打开下拉 → 点 N 图标 → 等 0.5 秒。
    首次从素材列表进入时筛选按钮显示「素材」；已开启 N 卡保护后重新进入育成时显示「全部」，
    两种起点都要能打开筛选菜单。
    :return: (Range, info)；没有合格 N 卡时返回 (None, None)
    """
    Filter_Pic = None
    Filter_Score = None
    for Pic in ("./pic/guild/素材按钮.png", "./pic/guild/全部.png"):
        Range, Matchs = find_match_in_window(hwnd, Pic, 0.05, 0)
        if Range:
            Filter_Pic = Pic
            Filter_Score = Matchs
            break
    if Filter_Pic is None:
        log_info("未检测到筛选按钮", score=Filter_Score)
        return None, None
    if not find_and_click_window(hwnd, Filter_Pic, 0.05, "点开筛选菜单", "未检测到筛选按钮"):
        return None, None
    wait_and_dismiss(0.5)
    if not find_and_click_window(hwnd, NCARD_ICON_PIC, NCARD_ICON_THRESHOLD, "切换到N卡列表", "未检测到N卡图标"):
        return None, None
    wait_and_dismiss(0.5)
    return scan_ncard_list(hwnd)


def Yucheng(current_state, Hwnd, priority_items=None, Ncard_Mode=None) -> Result:
    """
    结界育成
    :param current_state:   起始界面状态
    :param Hwnd:            窗口句柄
    :param priority_items:  寄养 12 项完整顺序；None 表示用默认顺序
    :param Ncard_Mode:      共享的 N 卡保护状态；None/False 关闭，True 开启
    """
    if priority_items is None:
        priority_items = normalize_jiejie_priority(None)
    Ncard_Mode = _ncard_state(Ncard_Mode)
    wait_and_dismiss(1)
    # 进入结界育成
    log_step("从{First_state}开始育成任务".format(First_state=current_state))
    # 奉为达摩 10 轮找不到就进 N 卡保护：之后有空位直接找 N 卡，不再回头找奉为达摩
    Ncard_List = False
    for step in range(30):
        match current_state:
            case "结界界面":
                for Wait in range(10):
                    Range, Matchs = find_match_in_window(Hwnd, "./pic/guild/式神育成.png", 0.05, 0)
                    if Range:
                        log_info("检测到结界育成界面", score=Matchs)
                        move_to_range(Hwnd, Range)
                        click(Hwnd, Range, 1)  # 点击内建点击后等待 1 秒
                        # 认到式神列表的「全部」按钮，才算确认进入了育成界面
                        Find, Matchs = find_match_in_window(Hwnd, "./pic/guild/全部.png", 0.05, 0)
                        if Find:
                            log_info("检测到式神列表全部按钮", score=Matchs)
                            log_step("跳转育成界面")
                            current_state = "育成界面"
                            break
                    log_wait("等待育成界面检测 已等待 {waittime} 秒".format(waittime=Wait + 1))
                    wait_and_dismiss(1)
                else:
                    log_step("跳转异常退出界面")
                    return Result(Outcome.FAILED, "进入育成界面超时")

            case "育成界面":
                # 放出满级式神
                for i in range(10):
                    if find_and_click_window(Hwnd, "./pic/guild/满级达摩.png", 0.07, "检测到有满级式神", "未检测到有满级式神"):
                        wait_and_dismiss(0.5)
                    else:
                        break
                        wait_and_dismiss(0.5)

                # 放入式神只看图标，不点击也不等
                Find, Matchs = find_match_in_window(Hwnd, "./pic/guild/放入式神.png", 0.05, 0)
                if Find:
                    log_info("检测到有空位", score=Matchs)
                    Range, Info = None, None
                    Search_Damo = False
                    if not Ncard_Mode.enabled:
                        Search_Damo = True
                        # 进入素材列表
                        if find_and_click_window(Hwnd, "./pic/guild/全部.png", 0.05, "进入全部式神列表", "正处在素材列表中"):
                            wait_and_dismiss(0.5)
                            find_and_click_window(Hwnd, "./pic/guild/素材.png", 0.05, "选择素材列表", "选择素材列表异常")

                        for j in range(10):
                            wait_and_dismiss(0.5)
                            Range, Info = pick_damo_candidate(Hwnd)
                            if Range:
                                break
                            log_info("没有符合条件的奉为达摩")
                            Scroll_Range, Matchs = find_match_in_window(Hwnd, "./pic/guild/翻页锚点.png", 0.05, 0)
                            log_info("进入翻页区域", score=Matchs)
                            move_to_range(Hwnd, Scroll_Range)
                            scroll_wheel(Hwnd, -3)

                        if Range:
                            log_info("放上去一个{stars}星奉为达摩".format(stars=Info["stars"]))
                        else:
                            # 10 轮翻完都没有合格奉为达摩 → 进 N 卡保护，后面不再找达摩
                            Ncard_Mode.enabled = True

                    if not Range:
                        # N 卡保护：第一次从素材列表点筛选切到 N 卡列表；
                        # 切过之后筛选一直停在 N 卡，后续轮次直接扫当前列表
                        if Ncard_List:
                            Range, Info = scan_ncard_list(Hwnd)
                        else:
                            Range, Info = pick_ncard_fallback(Hwnd)
                            Ncard_List = bool(Range)
                        if not Range:
                            # 这一轮找过奉为达摩才说「都找不到」；
                            # N 卡模式下直接扫列表失败只报 N 卡超时
                            if Search_Damo:
                                log_step("奉为达摩和N卡都找不到 跳转异常退出界面")
                                return Result(Outcome.FAILED, "奉为达摩和N卡都找不到")
                            log_step("N卡列表查找超时 跳转异常退出界面")
                            return Result(Outcome.FAILED, "N卡列表查找超时")
                        log_info("放上去一个{stars}星N卡".format(stars=Info["stars"]))
                    move_to_range(Hwnd, Range)
                    click(Hwnd, Range, 1)
                else:
                    log_info("育成池已经放满", score=Matchs)
                    log_step("跳转寄养任务")
                    current_state = "寄养任务"

            case "寄养任务":
                Find = find_and_click_window(Hwnd, "./pic/guild/寄养入口.png", 0.05, "检测到寄养空位", "已经有寄养")
                if Find:
                    # 12 项寄养顺序在 Jiyang 内部一趟扫完再统一裁决，
                    # 所以这里只调一次，不再按优先级逐个重扫全表。
                    jiyang_result = Jiyang("寄养列表", Hwnd, priority_items, Ncard_Mode)

                    if jiyang_result.outcome is Outcome.DONE:
                        log_step("结束育成")
                        wait_and_dismiss(1)
                        press_esc(Hwnd)
                        wait_and_dismiss(1)
                        return Result(Outcome.DONE, "育成完成")
                    else:
                        log_step("跳转异常退出界面")
                        wait_and_dismiss(1)
                        return Result(
                            Outcome.FAILED,
                            "寄养失败：" + (jiyang_result.detail or "未知原因"),
                        )
                else:
                    log_step("结束育成")
                    wait_and_dismiss(1)
                    press_esc(Hwnd)
                    wait_and_dismiss(1)
                    return Result(Outcome.DONE, "育成完成")

            case _:
                log_step("未知状态 {state}".format(state=current_state))
                return Result(Outcome.FAILED, "未知状态：{state}".format(state=current_state))

    log_step("状态机轮次耗尽")
    return Result(Outcome.FAILED, "状态机轮次耗尽")


def Jiyang_template_rank(card_name, priority_items):
    """该模板在当前顺序里可能取得的最靠前名次（0 起）；未知模板返回 None"""
    card_type = jiejie_card_type(card_name)
    if not card_type:
        return None
    allowed = {f"{card_type}{value}" for value in jiejie_card_yields(card_name)}
    ranks = [index for index, item in enumerate(priority_items) if item in allowed]
    return min(ranks) if ranks else None


def Jiyang_pruned(Best, card_name, priority_items):
    """已有候选是否已不劣于该模板的最好可能名次

    只要 Best 里存在名次 <= 该模板最好可能名次的候选，这张模板剩下的行
    就不必再点——它不可能赢过已有候选。类型无关：顺序本身就是唯一裁判。
    """
    best_rank = Jiyang_template_rank(card_name, priority_items)
    if best_rank is None or not Best:
        return False
    for item in Best:
        try:
            rank = priority_items.index(item)
        except ValueError:
            continue
        if rank <= best_rank:
            return True
    return False


def Jiyang_type_best(Best, card_name):
    """同类型里已经读到的最好成绩，一个都没有则返回 None

    Best 的键现在是收益项 ID（如 ``斗鱼134``），这里只用于日志展示；
    真正的裁决看 ``priority_items`` 的显式顺序。
    """
    card_type = jiejie_card_type(card_name)
    Top = None
    for item, Found in Best.items():
        if card_type and jiejie_item_type(item) != card_type:
            continue
        if Found["value"] is None:
            continue
        if Top is None or Found["value"] > Top["value"]:
            Top = Found
    return Top


def Jiyang_pick(Best, Fallback, priority_items):
    """按 12 项显式顺序取第一个可用候选

    先按顺序找有数字的 Best；都没有数字时，再把每个模板命中映射到它在当前
    顺序里最靠前的允许收益项，取第一个命中的模板。
    """
    for item in priority_items:
        if item in Best:
            return Best[item], False
    for item in priority_items:
        for card_name in jiejie_item_templates(item):
            if card_name in Fallback:
                return Fallback[card_name], True
    return None, False


def Jiyang_read_panel(Hwnd):
    """读右侧面板的收益数字，等两帧一致再返回

    数字是滚动动画，点开后立刻截图会截到中间帧。所以读两次，
    两次一致才算数；不一致再等一帧，仍不一致就当作读不出。
    """
    First = jiejie_read_yield(screenshot_window(Hwnd))
    sleep_quietly(0.15)
    Second = jiejie_read_yield(screenshot_window(Hwnd))
    if First == Second:
        return First
    sleep_quietly(0.2)
    Third = jiejie_read_yield(screenshot_window(Hwnd))
    return Third if Third == Second else None


def Jiyang_after_scroll(Hwnd):
    """滚完之后等一小会儿再截图，等滚轮生效

    滚轮翻页之后游戏会重绘整列列表，同一行有可能被刷新成另一种卡面
    （太鼓 ↔ 斗鱼）。这里**不等重绘做完**——重绘慢的时候干等太拖时间
    （整趟下来白等好几秒）。正确性交给「点开之后、读数字之前
    在原地复核一次类型」（见 Jiyang_row_type）：复核发现卡面变了，
    就按复核到的类型继续，不再整屏重新识别。

    :return: 滚动之后的整窗截图（调用方直接用它，不必再截一次）
    """
    sleep_quietly(JIEJIE_SCROLL_WAIT)
    return screenshot_window(Hwnd)


def Jiyang_row_type(Img, row):
    """在原来那一行原地重新判一次卡面类型

    只裁这一行附近（外扩 `JIEJIE_RECHECK_MARGIN` 像素），六张模板一起送进
    `match_models_rows` 做行内裁决，与扫描时用的是同一把尺子。
    裁得窄有两个好处：一是快，二是不会把右侧详情面板里那张放大卡面
    也当成列表里的一行。

    :param row: 扫描时记下的匹配框 [[左上x, 左上y], [右下x, 右下y]]
    :return:    这一带的卡面类型；那一带已经认不出卡时返回 None
    """
    Margin = JIEJIE_RECHECK_MARGIN
    X0 = max(0, row[0][0] - Margin)
    Y0 = max(0, row[0][1] - Margin)
    X1 = min(Img.shape[1], row[1][0] + Margin)
    Y1 = min(Img.shape[0], row[1][1] + Margin)
    if X1 - X0 < 8 or Y1 - Y0 < 8:
        return None

    Models = list(JIEJIE_MODELS)
    # 传 (X0, Y0)：这一帧是裁过的，调试截图要靠这个偏移知道它在整屏的哪里
    Found = match_models_rows(Img[Y0:Y1, X0:X1], Models, 0.05, max_matches=8, origin_offset=(X0, Y0))
    if not Found:
        return None

    # 裁切后的坐标是相对裁切块的，先加回偏移再跟原行比纵向中心。
    # 取离原行最近的那一条，避免裁切块边缘带进来的邻行冒充。
    Target = (row[0][1] + row[1][1]) / 2.0
    Near_name, Near_gap = None, None
    for name, box, _score in Found:
        Center = ((box[0][1] + Y0) + (box[1][1] + Y0)) / 2.0
        Gap = abs(Center - Target)
        if Near_gap is None or Gap < Near_gap:
            Near_name, Near_gap = name, Gap
    # 偏离超过一行高，说明这一行已经不在原处（列表滚了或整屏换了内容）
    if Near_gap > (row[1][1] - row[0][1]):
        return None
    return Near_name


def Jiyang_click_row(Hwnd, row):
    """点开列表里的一行：连点 `JIEJIE_CLICK_TIMES` 次，间隔 `JIEJIE_CLICK_WAIT`

    为什么要点两次：滚轮翻页后游戏会重绘整列列表，重绘那一瞬点下去会被
    吞掉，而落空**不会报错**——左侧没选中任何行、右侧详情面板还停在
    上一张卡上，于是 `Jiyang_read_panel` 读到的是上一张卡的收益。
    第二次点击时重绘已经结束，一定点得中。

    `click` 内部自己会 `move_to_range`，这里不必再移一次鼠标。

    扫描与回滚（`Jiyang_goto`）共用这一个原语：两条路径都会落空，
    而回滚落空的后果更重——它返回 True 之后紧接着就是点「进入结界」，
    把上一张卡的数字误认成目标行就等于寄养错卡。
    """
    for _ in range(JIEJIE_CLICK_TIMES):
        click(Hwnd, row, JIEJIE_CLICK_WAIT)


def Jiyang_scan_list(Hwnd, priority_items, retry_budget=None):
    """一趟扫完全表：每屏同时试六张模板，点开读数，按 12 项显式顺序择优

    :param retry_budget: 可选 ``{"refresh": bool}``，与调用方共享一次刷新重扫预算；
                         直接调用时不传，则本次调用自带一次预算。
    :return: {"name", "value", "scrolls", "row", "pic", "back"} 或 None
             scrolls 是从列表顶部向下滚了几次，row 是该行的匹配框
    """
    priority_items = normalize_jiejie_priority(priority_items)
    if retry_budget is None:
        retry_budget = {"refresh": True}

    Best = {}       # 收益项 ID -> 最优候选（数字读得出且在该模板允许范围内）
    Fallback = {}   # 模板名 -> 第一个命中（数字读不出时的兜底）
    Out_of_table = {}  # 类型 -> 读到的表外最高值
    Scrolls = 0
    # 滚完之后的那一帧由 Jiyang_after_scroll 交回来，下一屏直接用它，
    # 省掉一次重复截图。
    Img = None
    Models = list(JIEJIE_MODELS)
    Pic_of = {card_name: card_pic for card_name, card_pic in Models}

    # 100 次是兜底，不是「预计要扫 100 屏」：万一到底判定失效，
    # 也不会变成死循环。与改动前的轮次上限一致。
    for screen in range(100):
        if Img is None:
            Img = screenshot_window(Hwnd)

        Clicked_here = False
        Stop = False
        # 六张模板一起送进 match_models_rows，由它按行聚类、行内比分数裁决。
        # 必须一起参与裁决：少送一张，行内竞争就不公平，剩下的模板可能
        # 把这张卡认成别的类型。
        Rows = []
        for card_name, row, _score in match_models_rows(Img, Models, 0.05, max_matches=8):
            Rows.append((row[0][1], card_name, Pic_of[card_name], row))

        # 从上到下依次点，与人的阅读顺序一致，也避免上下反复跳
        Rows.sort(key=lambda item: item[0])

        for _y, card_name, card_pic, row in Rows:
            # 已有候选的名次不劣于该模板的最好可能名次：剩下的行不必再点。
            if Jiyang_pruned(Best, card_name, priority_items):
                continue

            # 连点两次：重绘那一瞬的点击会被吞掉，而且落空不报错
            # （右侧面板还停在上张卡上），第二次点击时重绘已结束。
            Jiyang_click_row(Hwnd, row)
            Clicked_here = True

            # 点开之后、读右侧数字之前，在原地再认一次这一行是什么卡。
            Now = Jiyang_row_type(screenshot_window(Hwnd), row)
            if Now != card_name:
                # 复核不一致时按复核到的类型继续，不再整屏重新识别。
                # 认不出卡就跳过这一行，总比把这张卡整行丢掉强。
                log_info("第 {n} 屏 {old}→{new} 按复核结果记".format(n=screen + 1, old=card_name, new=Now or "认不出"))
                if Now is None:
                    continue
                card_name = Now
                card_pic = Pic_of.get(Now, card_pic)

            Value = Jiyang_read_panel(Hwnd)
            if Value is None:
                # 只有「读不出」才进入兜底；表外数字是明确读到了但不属于这张模板。
                Fallback.setdefault(
                    card_name,
                    {"name": card_name, "value": None, "scrolls": Scrolls, "row": row, "pic": card_pic},
                )
                log_info("第 {n} 屏 {name} 收益读不出，跳过".format(n=screen + 1, name=card_name))
                continue

            card_type = jiejie_card_type(card_name)
            if Value not in jiejie_card_yields(card_name):
                if card_type:
                    Out_of_table[card_type] = max(Out_of_table.get(card_type, -1), Value)
                log_info("第 {n} 屏 {name} 收益 {v} 不在允许范围，按未识别处理".format(
                    n=screen + 1, name=card_name, v=Value))
                continue

            item = f"{card_type}{Value}"
            # 同一收益项来自多张模板时保留后发现的候选：离列表底部更近，
            # 回滚步数更少。不同收益项各记各的，最终按顺序裁决。
            Best[item] = {
                "name": card_name,
                "value": Value,
                "scrolls": Scrolls,
                "row": row,
                "pic": card_pic,
            }

            # 报一下同类型目前最高，方便对着日志判断这张卡有没有希望胜出。
            Top = Jiyang_type_best(Best, card_name)
            if Top is None:
                log_info("第 {n} 屏 {name} 收益 {v}".format(n=screen + 1, name=card_name, v=Value))
            else:
                log_info("第 {n} 屏 {name} 收益 {v} 最高{top}".format(
                    n=screen + 1, name=card_name, v=Value, top=Top["value"]))

            if priority_items[0] in Best:
                log_info("{item} 已拿到顺序第 1 项，收工".format(item=priority_items[0]))
                Stop = True
                break

        if Stop:
            break

        # 到底判定：寄养列表末尾.png 命中的是「有头像但没有结界卡图」的空白格子，
        # 与有卡行的得分差一个数量级。必须放在处理完本屏候选之后：
        # 列表不满一屏时首页就露出空白格，若先判到底，第一屏的卡会被跳过。
        End_hit = match_models_in_image(Img, [("末尾", "./pic/guild/寄养列表末尾.png")], 0.001)
        if End_hit:
            log_info("已经到寄养列表末尾", score=End_hit[0][2])
            break

        # 滚动前要保证鼠标落在列表上：pyautogui.scroll 是发给鼠标位置的，
        # 鼠标若停在页签或详情面板上，滚轮不会作用到列表，画面不动会被误当成「到底」。
        if not Clicked_here:
            List_hit = match_models_in_image(Img, [("列表", "./pic/guild/寄养列表.png")], 0.05)
            if List_hit:
                move_to_range(Hwnd, List_hit[0][1])

        scroll_wheel(Hwnd, -JIEJIE_SCROLL_STEP)
        # 滚完只等一下滚轮生效，不等列表重绘：重绘途中若把某一行换了卡面，
        # 点开之后的原地复核会把它纠回来。交回来的那一帧就是下一屏要用的画面。
        Img = Jiyang_after_scroll(Hwnd)
        Scrolls += 1

    # 表外值处理：只有同类型表外最高值高于该类型当前表内候选（或该类型还
    # 没有表内候选）才值得刷新重扫。与回滚失败共用 retry_budget 的一次预算。
    Trigger = False
    for card_type, max_out in Out_of_table.items():
        in_values = [
            rec["value"] for item, rec in Best.items()
            if jiejie_item_type(item) == card_type and rec.get("value") is not None
        ]
        if not in_values or max_out > max(in_values):
            Trigger = True
            break
    if Trigger and retry_budget.get("refresh", False):
        retry_budget["refresh"] = False
        log_info("出现高于同类型表内候选的表外收益，刷新列表后重扫一次")
        if Jiyang_refresh(Hwnd):
            return Jiyang_scan_list(Hwnd, priority_items, retry_budget)
        log_info("刷新列表失败，继续按已有表内候选选择")

    Selected, Fell_back = Jiyang_pick(Best, Fallback, priority_items)
    if Selected is None:
        return None

    # 扫完之后紧接着报一次最终选择，紧跟在「已经到寄养列表末尾」下面，
    # 这样日志一眼就能看到「扫到头了，最后选的是哪张、值多少」。
    if Selected["value"] is None:
        log_info("扫完 当前选中 {name} 收益读不出".format(name=Selected["name"]))
    else:
        log_info("扫完 当前选中 {name} 收益 {v}".format(name=Selected["name"], v=Selected["value"]))
    if Fell_back:
        log_info("{name} 一个数字都没读出 回退成第一个命中".format(name=Selected["name"]))

    # 扫完停在底部，回滚要向上滚「总次数 - 目标那一屏的次数」次。
    Selected["back"] = max(0, Scrolls - Selected["scrolls"])
    return Selected


def Jiyang_goto(Hwnd, Target):
    """从列表底部向上滚回目标那一屏，复核类型与数字后再确认

    扫描时从顶部一路向下滚，滚到目标那一屏时记下了当时滚了几次（scrolls）。
    扫完停在底部，所以要向上滚「总次数 - 目标次数」次才能回到目标屏。
    落点不靠绝对坐标，靠模板重新定位。

    类型复核固定使用全部六张模板一起参与裁决，避免别的卡在目标模板上蒙混过关。
    :return: True 表示已经点中目标行；False 表示回滚后对不上
    """
    Steps = Target.get("back", 0)
    if Steps:
        # 与扫描时同理：滚轮作用在鼠标位置，先把它放回列表上，
        # 否则鼠标停在详情面板上，回滚是滚不动的。
        # 归位只需要做一次——滚动不会移动鼠标，只要第一下落在列表上，
        # 后面几轮就都还在列表上。
        List_hit = match_models_in_image(screenshot_window(Hwnd), [("列表", "./pic/guild/寄养列表.png")], 0.05)
        if List_hit:
            move_to_range(Hwnd, List_hit[0][1])
    for _ in range(Steps):
        scroll_wheel(Hwnd, JIEJIE_SCROLL_STEP)
        sleep_quietly(0.1)
    if Steps:
        # 回滚也是滚动，同样会重绘。这里只等滚轮生效，落点对不对
        # 交给下面点开后的复核——与扫描时同一套判据。
        Img = Jiyang_after_scroll(Hwnd)
    else:
        Img = screenshot_window(Hwnd)

    Hits = match_models_in_image_all(Img, Target["pic"], 0.05, 8)
    if not Hits:
        Hits = [Target["row"]]

    for row in Hits:
        # 与扫描同一条点击路径，同样会落空，所以同样连点两次。
        # 这里比扫描更不能容忍落空：下面一旦返回 True，紧接着就是点
        # 「进入结界」——把上一张卡的数字误认成目标行就等于寄养错卡。
        Jiyang_click_row(Hwnd, row)
        # 重绘没做完时，定位到的这一行可能已经不是目标卡了。
        # 点开之后先认一次类型，类型对不上就不必再读数字，
        # 继续试下一个候选行（不直接放弃：候选可能不止一行）。
        Now = Jiyang_row_type(screenshot_window(Hwnd), row)
        if Now != Target["name"]:
            continue
        Value = Jiyang_read_panel(Hwnd)
        if Value is None:
            continue
        if Target["value"] is None or Value == Target["value"]:
            log_info("回滚复核通过 收益 {v}".format(v=Value))
            return True

    log_info("回滚复核未通过")
    return False


def Jiyang_refresh(Hwnd):
    """点「跨区」→「好友」刷新寄养列表，顺带把列表带回顶部

    只在「回滚复核失败、要重扫」这一条路上用。复核失败说明列表在扫描
    期间被好友改动过（撤卡 / 新加卡），此时列表停在底部，直接重扫等于
    从半中间开始。点这两下既刷新内容，也把列表带回顶部。

    正常流程不刷新：整个流程只进一次列表，进来时本来就在顶部，
    少点两次也就少一次「刷新导致位置对不上」的机会。

    :return: True 表示两步都点到了
    """
    if not find_and_click_window(Hwnd, "./pic/guild/跨区.png", 0.05, "点击跨区", "点击跨区异常"):
        return False
    sleep_quietly(2)
    if not find_and_click_window(Hwnd, "./pic/guild/好友.png", 0.05, "点击好友", "点击好友异常"):
        return False
    sleep_quietly(1)
    return True


def Jiyang(current_state, Hwnd, priority_items, Ncard_Mode=None) -> Result:
    Ncard_Mode = _ncard_state(Ncard_Mode)
    log_step("从{First_state}开始寄养任务".format(First_state=current_state))
    if Ncard_Mode.enabled:
        log_info("N卡保护已开启 跳过奉为达摩直接找N卡")
    for step in range(30):
        wait_and_dismiss(1)
        match current_state:
            case "结界界面":
                for Wait in range(10):
                    Find = find_and_click_window(Hwnd, "./pic/guild/式神育成.png", 0.05, "检测到进入结界育成界面", "未检测到进入结界育成界面")
                    if Find:
                        log_step("跳转育成界面")
                        current_state = "育成界面"
                        break
                    else:
                        log_wait("等待育成界面检测 已等待 {waittime} 秒".format(waittime=Wait + 1))
                        wait_and_dismiss(1)
                if not Find:
                    log_step("跳转异常退出界面")
                    wait_and_dismiss(1)
                    return Result(Outcome.FAILED, "进入育成界面超时")

            case "育成界面":
                Find = find_and_click_window(Hwnd, "./pic/guild/寄养入口.png", 0.05, "检测到寄养空位", "已经有寄养")
                if Find:
                    log_step("跳转寄养列表")
                    current_state = "寄养列表"
                else:
                    log_step("寄养任务完成")
                    return Result(Outcome.DONE, "寄养任务完成")

            case "寄养列表":
                # 整个流程只进一次列表，进来时列表本来就是从顶部开始的，
                # 所以不需要再点「跨区」→「好友」刷新一次：那一步只是为了
                # 让列表回到顶部，而这里没有「回到顶部」的需求。
                # 少点两次，也就少一次「刷新导致列表内容变化、扫描位置对不上」的机会。
                # 表外值重扫与回滚复核失败重扫共用这一次刷新预算，最多刷新一次。
                Retry = {"refresh": True}
                Selected = Jiyang_scan_list(Hwnd, priority_items, Retry)
                if Selected is None:
                    log_info("当前寄养顺序没有可用结界卡")
                    return Result(Outcome.FAILED, "当前寄养顺序没有可用结界卡")

                # 回滚到选中那一行并进入。回滚后必须复核类型与数字，
                # 因为扫描期间列表可能被好友改动（撤掉结界卡 / 新加入）。
                if not Jiyang_goto(Hwnd, Selected):
                    if not Retry["refresh"]:
                        log_info("回滚复核失败，刷新重试已用完，放弃本次寄养")
                        return Result(Outcome.FAILED, "回滚复核失败，刷新重试已用完，放弃本次寄养")
                    # 复核失败说明列表在扫描期间被改动过，而扫描已经停在底部。
                    # 直接重扫等于从半中间开始，所以先点「跨区」→「好友」：
                    # 既刷新内容，也把列表带回顶部，重扫才有意义。
                    Retry["refresh"] = False
                    log_info("回滚复核失败，刷新列表后重扫一次")
                    if not Jiyang_refresh(Hwnd):
                        log_info("刷新列表失败，放弃本次寄养")
                        return Result(Outcome.FAILED, "刷新列表失败，放弃本次寄养")
                    Selected = Jiyang_scan_list(Hwnd, priority_items, Retry)
                    if Selected is None:
                        log_info("重扫后仍没有可用结界卡")
                        return Result(Outcome.FAILED, "重扫后仍没有可用结界卡")
                    if not Jiyang_goto(Hwnd, Selected):
                        log_info("重扫后仍无法定位，放弃本次寄养")
                        return Result(Outcome.FAILED, "重扫后仍无法定位，放弃本次寄养")

                log_info("选中 {name} 收益 {value}".format(name=Selected["name"], value=Selected["value"]))
                if find_and_click_window(Hwnd, "./pic/guild/进入结界.png", 0.05, "点击进入结界", "点击进入结界异常"):
                    wait_and_dismiss(2)
                    log_step("跳转寄养结界")
                    current_state = "寄养结界"
                else:
                    log_step("跳转异常退出界面")
                    wait_and_dismiss(1)
                    return Result(Outcome.FAILED, "点击进入结界失败")

            case "寄养结界":
                # 有寄养位只看图标，不点击也不等
                Find, Matchs = find_match_in_window(Hwnd, "./pic/guild/有寄养位.png", 0.05, 0)
                if not Find:
                    log_info("结界已被占用", score=Matchs)
                    press_esc(Hwnd)
                    wait_and_dismiss(0.5)
                    press_esc(Hwnd)
                    wait_and_dismiss(2)
                    current_state = "结界界面"
                    continue
                else:
                    log_info("有寄养位", score=Matchs)
                    Range, Info = None, None
                    if Ncard_Mode.enabled:
                        # 已进 N 卡保护：筛选按钮是「全部」态，直接点开下拉切 N 卡列表，不再绕素材列表
                        if not find_and_click_window(Hwnd, "./pic/guild/全部.png", 0.05, "点开筛选菜单", "未检测到筛选按钮"):
                            log_step("未检测到筛选按钮 跳转异常退出界面")
                            return Result(Outcome.FAILED, "未检测到筛选按钮")
                        wait_and_dismiss(0.5)
                        if not find_and_click_window(Hwnd, NCARD_ICON_PIC, NCARD_ICON_THRESHOLD, "切换到N卡列表", "未检测到N卡图标"):
                            log_step("未检测到N卡图标 跳转异常退出界面")
                            return Result(Outcome.FAILED, "未检测到N卡图标")
                        wait_and_dismiss(0.5)
                        Range, Info = scan_ncard_list(Hwnd)
                        if not Range:
                            log_step("N卡列表查找超时 跳转异常退出界面")
                            return Result(Outcome.FAILED, "N卡列表查找超时")
                        log_info("放上去一个{stars}星N卡".format(stars=Info["stars"]))
                    else:
                        # 进入素材列表
                        if find_and_click_window(Hwnd, "./pic/guild/全部.png", 0.05, "进入全部式神列表", "正处在素材列表中"):
                            wait_and_dismiss(0.5)
                            find_and_click_window(Hwnd, "./pic/guild/素材.png", 0.05, "选择素材列表", "选择素材列表异常")

                        for j in range(10):
                            Range, Info = pick_damo_candidate(Hwnd)
                            if Range:
                                break
                            log_info("没有符合条件的奉为达摩")
                            Scroll_Range, Matchs = find_match_in_window(Hwnd, "./pic/guild/翻页锚点.png", 0.05, 0)
                            log_info("进入翻页区域", score=Matchs)
                            move_to_range(Hwnd, Scroll_Range)
                            scroll_wheel(Hwnd, -3)

                        if Range:
                            log_info("放上去一个{stars}星奉为达摩".format(stars=Info["stars"]))

                        if not Range:
                            # 10 轮没找到奉为达摩 → 打开共享的 N 卡保护，直接切 N 卡列表兜底
                            Ncard_Mode.enabled = True
                            Range, Info = pick_ncard_fallback(Hwnd)
                            if not Range:
                                log_step("奉为达摩和N卡都找不到 跳转异常退出界面")
                                return Result(Outcome.FAILED, "奉为达摩和N卡都找不到")
                            log_info("放上去一个{stars}星N卡".format(stars=Info["stars"]))
                    move_to_range(Hwnd, Range)
                    click(Hwnd, Range, 1)
                    find_and_click_window(Hwnd, "./pic/guild/确定.png", 0.05, "点击确定", "点击确定异常")
                    press_esc(Hwnd)
                    wait_and_dismiss(2)
                    press_esc(Hwnd)
                    wait_and_dismiss(2)
                    current_state = "结界界面"
                    continue

    log_step("状态机轮次耗尽")
    return Result(Outcome.FAILED, "状态机轮次耗尽")
