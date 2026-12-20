import os
import datetime
from dataclasses import dataclass
from typing import Callable

import paths
# 中断相关的 request_stop / reset_stop / stop_requested 在此重新导出，
# 供 GUI 层只依赖 app.main 而不必直接 import libs 各层
from libs.Log_Lib import log_info, log_main, log_quit, log_skip, log_task
from libs.Step_Lib import ensure_window
from libs.Basic_Lib import (
    TaskStopped,
    check_stop,
    read_config,
    reset_stop,
    stop_requested,
    request_stop,
    write_config,
)
from libs.Run_Lib import RunSession
from libs.Task_Lib import read_accounts
from app.Task_SignIn import MainTask_Signin
from app.Task_Fengmo import MainTask_Fengmo
from app.Task_Digui import MainTask_Digui
from app.Task_Jiejieyangcheng import MainTask_Jiejieyangcheng
from app.Task_Thirty import FullTask_Thirty
from app.Task_JiejieFight import MainTask_JiejieFight
from app.Task_Shouliezhan import MainTask_Shouliezhan


@dataclass(frozen=True)
class TaskEntry:
    """单个可运行任务条目：左侧卡片、整跑顺序与状态键的唯一事实源"""

    key: str                         # 内部标识，用于卡片点击与单任务日志命名
    title: str                       # 卡片主标题
    desc: str                        # 卡片副标题，说明该任务覆盖的业务
    entry: Callable[[], None]        # 任务入口函数（与整跑一致）
    lasttime_keys: tuple             # Last_times.yml 中对应的完成时间键（取最新值展示）
    today_keys: tuple = ()           # 判定「今日是否已完成」的键；为空表示与 lasttime_keys 相同

    @property
    def label(self):
        return f"{self.key}({self.title})"

    @property
    def check_keys(self):
        """参与今日完成判定的状态键"""
        return self.today_keys or self.lasttime_keys


# 顺序即「完整运行」的执行顺序，新增任务必须登记到这里
TASK_REGISTRY = (
    TaskEntry(
        "signin",
        "登录收菜",
        "邮件·每日一签·福袋·纸人·礼包·友情点",
        MainTask_Signin,
        ("邮件领取", "每日一签", "福袋纸人", "免费礼包", "送友情点"),
    ),
    TaskEntry(
        "jiejieyangcheng",
        "结界养成",
        "工资体力·寄养·结界卡·育成·食盒酒壶",
        MainTask_Jiejieyangcheng,
        ("结界养成",),
    ),
    TaskEntry(
        "digui",
        "地域鬼王",
        "探索→六道→地鬼挑战",
        MainTask_Digui,
        ("地域鬼王",),
    ),
    TaskEntry(
        "thirty",
        "寮三十 / 真蛇",
        "双账号协作刷本 + 非周末真蛇",
        FullTask_Thirty,
        ("寮三十", "真蛇"),
        # 真蛇是周更，不参与「今日已完成」判定，只看寮三十
        ("寮三十",),
    ),
    TaskEntry(
        "jiejiefight",
        "结界突破",
        "按勋章阈值开打·支持退出次数",
        MainTask_JiejieFight,
        ("结界突破",),
    ),
    TaskEntry(
        "shouliezhan",
        "狩猎战 / 阴界",
        "周一至周四麒麟·周五至周日阴界之门",
        MainTask_Shouliezhan,
        ("狩猎战",),
    ),
    TaskEntry(
        "fengmo",
        "逢魔之时",
        "庭院日常入口进入逢魔",
        MainTask_Fengmo,
        ("逢魔之时",),
    ),
)


def get_task(task_key):
    """按 key 查找任务条目，未登记时返回 None"""
    for task in TASK_REGISTRY:
        if task.key == task_key:
            return task
    return None


def _parse_time(value):
    """把 Last_times.yml 中的时间字符串转为 datetime，无法解析时返回 None"""
    if not value:
        return None
    try:
        return datetime.datetime.strptime(str(value), "%Y-%m-%d %H:%M:%S")
    except ValueError:
        return None


def read_completions():
    """一次读取 Last_times.yml，返回 {账号: {任务键: datetime}}；只读，不创建也不写盘

    会顺带触发一次旧布局迁移（config/Last_times.yml -> state/），
    这样 GUI 启动时读到的是迁移后的历史，而不是一片空白。
    """
    paths.ensure_state_dir()
    config_data = read_config(paths.LAST_TIMES) or {}
    if not isinstance(config_data, dict):
        # 根节点是列表、字符串等合法 YAML 时 read_config 会原样返回；
        # 只读路径按空历史处理，不写盘也不备份，真正执行任务时由 check_lasttime 修复。
        return {}
    completions = {}
    for account, account_data in config_data.items():
        if not isinstance(account_data, dict):
            continue
        completions[account] = {}
        for key, value in account_data.items():
            moment = _parse_time(value)
            if moment is not None:
                completions[account][key] = moment
    return completions


def latest_completion(entry, completions=None):
    """取该任务在所有有效账号、所有状态键中的最新完成时间，没有记录时返回 None"""
    completions = read_completions() if completions is None else completions
    latest = None
    for account in read_accounts():
        account_data = completions.get(account)
        if not isinstance(account_data, dict):
            continue
        for key in entry.lasttime_keys:
            moment = account_data.get(key)
            if moment is not None and (latest is None or moment > latest):
                latest = moment
    return latest


def completion_snapshot(entries=None):
    """记录各任务当前最新完成时间，用于运行后判断是否真正推进"""
    completions = read_completions()
    entries = TASK_REGISTRY if entries is None else entries
    return {entry.key: latest_completion(entry, completions) for entry in entries}


def completion_advanced(before, after):
    """对比快照，返回 {任务key: 是否比运行前更新}（无法判断时按未更新处理）"""
    advanced = {}
    for key, moment in after.items():
        previous = before.get(key)
        advanced[key] = moment is not None and (previous is None or moment > previous)
    return advanced


def entry_done_today(entry, completions=None, today=None):
    """该任务参与今日判定的状态键，是否在所有有效账号上都已有今天的完成记录"""
    completions = read_completions() if completions is None else completions
    today = today or datetime.date.today()
    keys = entry.check_keys
    accounts = read_accounts()
    if not keys or not accounts:
        return False

    for account in accounts:
        account_data = completions.get(account)
        if not isinstance(account_data, dict):
            return False
        # 每个状态键都必须在每个有效账号上都有今天的记录，缺一个即视为今日未完成
        for key in keys:
            moment = account_data.get(key)
            if moment is None or moment.date() != today:
                return False
    return True


# ---- 任务开关（左侧行最右的开关，决定该任务是否参与「完整运行」）----

GUI_STATE_PATH = paths.GUI_STATE
TASK_SWITCH_SECTION = "任务开关"


def read_task_switches():
    """读取任务开关；文件或键缺失时默认全部开启（只读，不创建文件）"""
    paths.ensure_state_dir()
    config_data = read_config(GUI_STATE_PATH) or {}
    section = config_data.get(TASK_SWITCH_SECTION)
    if not isinstance(section, dict):
        section = {}
    return {task.key: bool(section.get(task.key, True)) for task in TASK_REGISTRY}


def is_task_enabled(task_key, switches=None):
    """判断某个任务是否参与「完整运行」"""
    switches = read_task_switches() if switches is None else switches
    return switches.get(task_key, True)


def enabled_task_keys(switches=None):
    """参与「完整运行」的任务 key，顺序与注册表一致"""
    switches = read_task_switches() if switches is None else switches
    return [task.key for task in TASK_REGISTRY if switches.get(task.key, True)]


def set_task_switch(task_key, enabled):
    """把单个任务开关写入 state/Gui_state.yml，写入成功返回 True"""
    if get_task(task_key) is None:
        return False
    try:
        paths.ensure_state_dir()
        os.makedirs(os.path.dirname(GUI_STATE_PATH), exist_ok=True)
        config_data = read_config(GUI_STATE_PATH) or {}
        section = config_data.get(TASK_SWITCH_SECTION)
        if not isinstance(section, dict):
            config_data[TASK_SWITCH_SECTION] = {}
            section = config_data[TASK_SWITCH_SECTION]
        section[task_key] = bool(enabled)
        write_config(GUI_STATE_PATH, config_data)
        return True
    except Exception as error:
        log_task(f"保存任务开关失败: {error}", level=0)
        return False


def Full_operation(console_signal=None, *, shot_mode="off"):
    """完整运行：按 TASK_REGISTRY 顺序执行未被左侧开关关闭的任务

    返回 {"stopped": 是否被用户中断, "executed": 实际执行数, "skipped": 跳过数}。
    中断由 Basic_Lib 的检查点抛出 TaskStopped，这里统一收尾，任务层不感知。
    本次运行的日志、检查与截图由 RunSession 收进同一个运行包。
    """
    result = {"stopped": False, "executed": 0, "skipped": 0}
    with RunSession("gui", "full", text_callback=console_signal, shot_mode=shot_mode) as run:
        log_main("完整运行流程开始", level=0)
        switches = read_task_switches()
        try:
            for task in TASK_REGISTRY:
                # 任务之间也检查一次：上一步收尾后用户可能已按下中断
                check_stop()
                if not switches.get(task.key, True):
                    log_skip(f"任务 {task.title} 已在左侧关闭 跳过", level=0)
                    result["skipped"] += 1
                    continue
                task.entry()
                result["executed"] += 1
        except TaskStopped:
            result["stopped"] = True
            run.mark_stopped()
            log_quit("收到中断指令 已停止当前任务 回到待机", level=0)

        if result["skipped"]:
            if result["executed"] == 0 and not result["stopped"]:
                log_skip("所有任务均已在左侧关闭 本次完整运行没有执行任何任务", level=0)
            elif not result["stopped"]:
                log_info(
                    f"跳过 {result['skipped']} 项已关闭任务 "
                    f"实际执行 {result['executed']} 项",
                    level=0,
                )
        if result["stopped"]:
            log_main(f"完整运行被中断 已完成 {result['executed']} 项", level=0)
        else:
            log_main("完整运行流程结束", level=0)
    return result


def Single_operation(task_key, console_signal=None, *, shot_mode="off"):
    """单任务运行：只执行 TASK_REGISTRY 中指定的一个任务，冷却与时间窗照常生效"""
    task = get_task(task_key)
    if task is None:
        log_task(f"未登记的任务 {task_key} 已忽略", level=0)
        return {"key": task_key, "ok": False, "reason": "unknown_task", "stopped": False}

    stopped = False
    with RunSession("gui", task.key, text_callback=console_signal, shot_mode=shot_mode) as run:
        log_main(f"单任务运行开始：{task.title}", level=0)
        try:
            task.entry()
        except TaskStopped:
            stopped = True
            run.mark_stopped()
            log_quit("收到中断指令 已停止当前任务 回到待机", level=0)
        if stopped:
            log_main(f"单任务运行被中断：{task.title}", level=0)
        else:
            log_main(f"单任务运行结束：{task.title}", level=0)

    return {"key": task.key, "ok": not stopped, "reason": None, "stopped": stopped}
