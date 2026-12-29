"""任务编排层（L4）：账号任务/共享任务编排、冷却时间窗、结界设置规则。

依赖 libs.Basic_Lib 与 libs.Log_Lib；不依赖界面步骤层。
"""

from datetime import datetime, timedelta
import os
import paths
import ruamel.yaml
from ruamel.yaml.comments import CommentedMap
from libs.Basic_Lib import _backup_corrupt_config, check_stop, read_config, write_config
from libs.Log_Lib import (
    log_acct,
    log_context,
    log_eror,
    log_info,
    log_skip,
    log_task,
    log_time,
    log_wait,
)


def _ensure_lasttime_account(config, account):
    """确保 Last_times 的顶层与账号节点都是可写映射，返回 (config, 账号节点)"""
    if not isinstance(config, dict):
        config = CommentedMap()
    account_node = config.get(account)
    if not isinstance(account_node, dict):
        account_node = CommentedMap()
        config[account] = account_node
    return config, account_node


def _save_lasttime_config(yaml, config, file_path):
    """按 check_lasttime 的 ruamel 配置落盘，保留引号与缩进"""
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            yaml.dump(config, f)
        log_info("配置已更新并保存", level=0)
    except Exception as e:
        log_eror(f"保存配置失败: {e}", level=0)


def _new_lasttime_yaml():
    """创建 Last_times 专用的 ruamel YAML 配置，保留引号与缩进"""
    yaml = ruamel.yaml.YAML()
    yaml.preserve_quotes = True
    yaml.indent(mapping=2, sequence=4, offset=2)
    return yaml


def _reset_corrupt_lasttime(file_path, error):
    """备份损坏文件后返回空配置"""
    backup_path = _backup_corrupt_config(file_path)
    log_wait("配置文件格式错误，将重置为初始值", level=0)
    if backup_path:
        log_wait(f"原文件已备份: {backup_path}", level=0)
    else:
        log_wait("备份失败，原文件内容将丢失", level=0)
    reason = str(error).splitlines()[0] if str(error) else type(error).__name__
    log_wait(f"原因: {reason}", level=0)
    return CommentedMap()


def _load_lasttime_config(file_path):
    """加载 Last_times；语法损坏或根节点非映射时先备份再重置，返回 (yaml, config)"""
    yaml = _new_lasttime_yaml()
    if not os.path.exists(file_path):
        return yaml, CommentedMap()

    try:
        with open(file_path, "r", encoding="utf-8") as file:
            content = file.read().strip()
    except (OSError, UnicodeDecodeError) as error:
        return yaml, _reset_corrupt_lasttime(file_path, error)

    if not content:
        return yaml, CommentedMap()

    try:
        config = yaml.load(content)
    except ruamel.yaml.YAMLError as error:
        reason = str(error).splitlines()[0] if str(error) else type(error).__name__
        log_wait(f"读取配置文件失败: {reason}", level=0)
        return yaml, _reset_corrupt_lasttime(file_path, error)

    if config is None:
        return yaml, CommentedMap()
    if not isinstance(config, dict):
        return yaml, _reset_corrupt_lasttime(
            file_path, f"根节点类型为 {type(config).__name__}，应为映射"
        )
    if not isinstance(config, CommentedMap):
        config = CommentedMap(config)
    return yaml, config


def check_lasttime(account, times_name):
    """
    检测上次运行的时间 如果文件或配置不存在则自动创建
    使用ruamel.yaml处理YAML格式配置文件

    配置损坏时会重置为初始值，但重置前会把原文件备份成 .corrupt-*.bak，
    避免用户的历史记录被静默清空。
    旧格式（账号节点是单个时间字符串）会规范化为 {任务键: 旧时间} 并立即落盘。
    """
    file_path = paths.LAST_TIMES

    # 确保状态目录存在（同时把旧布局 config/Last_times.yml 迁过来）
    paths.ensure_state_dir()
    config_dir = os.path.dirname(file_path)
    if config_dir and not os.path.exists(config_dir):
        try:
            os.makedirs(config_dir, exist_ok=True)
            log_info(f"创建配置目录: {config_dir}", level=0)
        except OSError as e:
            log_eror(f"无法创建目录 {config_dir}: {e}", level=0)
            return datetime(2000, 1, 1, 0, 0)

    # 文件不存在时沿用原提示；实际落盘统一在下面初始化账号后完成
    if not os.path.exists(file_path):
        log_info(f"配置文件不存在 创建新文件: {file_path}", level=0)
    yaml, config = _load_lasttime_config(file_path)

    # 旧标量账号节点包成当前任务的时间映射，并在本次调用中立即持久化
    migrated = False
    if account in config and not isinstance(config[account], dict):
        config[account] = CommentedMap({times_name: config[account]})
        migrated = True

    # 确保账号节点存在且是映射
    config, account_node = _ensure_lasttime_account(config, account)

    Times_need_str = account_node.get(times_name, None)

    # 解析时间字符串
    if Times_need_str is not None:
        try:
            Times_need = datetime.fromisoformat(Times_need_str)
        except (ValueError, TypeError):
            log_info(f"时间格式错误: {Times_need_str}，将使用默认时间", level=0)
            Times_need = None
    else:
        Times_need = None

    if Times_need is not None:
        with log_context(task=times_name, account=account):
            log_time(Times_need.strftime("%Y-%m-%d %H:%M:%S"))
        if migrated:
            _save_lasttime_config(yaml, config, file_path)
        return Times_need
    else:
        with log_context(task=times_name, account=account):
            log_time("没有记录上次时间 已重置初始化值")
        Initial_time = datetime(2000, 1, 1, 0, 0)
        account_node[times_name] = Initial_time.isoformat()
        _save_lasttime_config(yaml, config, file_path)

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
JIEJIE_KEY_PRIORITY = "寄养优先级"   # 12 项完整顺序，越靠左越优先

JIEJIE_CARD_OPTIONS = ("太鼓", "斗鱼")

# 唯一数据源：模板名 -> (类型, 该卡面允许的收益值)
# 六星斗鱼 143/126 来自 2026-12 日志统计，其余口径见 PLAN.md。
JIEJIE_CARD_TABLE = {
    "六星太鼓": ("太鼓", (76, 67)),
    "五星太鼓": ("太鼓", (67, 59)),
    "四星太鼓": ("太鼓", (59, 50)),
    "三星太鼓": ("太鼓", (50, 42)),
    "六星斗鱼": ("斗鱼", (151, 143, 134, 126, 118)),
    "五星斗鱼": ("斗鱼", (134, 126, 118, 109, 101)),
}
JIEJIE_TEMPLATES = tuple(JIEJIE_CARD_TABLE)
JIEJIE_TEMPLATE_PICS = {
    name: f"./pic/guild/{name}.png" for name in JIEJIE_TEMPLATES
}

# 旧四档名只用于识别并迁移旧配置；新配置不再保存档位名
JIEJIE_LEGACY_PRIORITY_OPTIONS = ("六星太鼓", "六星斗鱼", "五星太鼓", "五星斗鱼")


def _jiejie_build_yield_options():
    """按「类型内收益从高到低」生成 12 个顺序项 ID（太鼓在前）"""
    options = []
    for card_type, yields in JIEJIE_CARD_TABLE.values():
        for value in yields:
            item = f"{card_type}{value}"
            if item not in options:
                options.append(item)
    return tuple(options)


JIEJIE_YIELD_OPTIONS = _jiejie_build_yield_options()
JIEJIE_PRIORITY_COUNT = len(JIEJIE_YIELD_OPTIONS)
# 兼容旧命名：现在同样是 12 个收益项 ID
JIEJIE_PRIORITY_OPTIONS = JIEJIE_YIELD_OPTIONS


def jiejie_item_type(item):
    """取顺序项的类型：``斗鱼134`` → ``斗鱼``；非法项返回空串"""
    if not isinstance(item, str) or item not in JIEJIE_YIELD_OPTIONS:
        return ""
    for card_type in JIEJIE_CARD_OPTIONS:
        if item.startswith(card_type):
            return card_type
    return ""


def jiejie_item_value(item):
    """取顺序项的收益数字：``斗鱼134`` → 134；非法项返回 None"""
    card_type = jiejie_item_type(item)
    if not card_type:
        return None
    try:
        return int(item[len(card_type):])
    except ValueError:
        return None


def jiejie_card_type(card_name):
    """模板名 → 类型：``六星太鼓`` → ``太鼓``；未知模板返回空串"""
    entry = JIEJIE_CARD_TABLE.get(str(card_name))
    return entry[0] if entry else ""


def jiejie_card_yields(card_name):
    """模板名 → 允许的收益元组；未知模板返回空元组"""
    entry = JIEJIE_CARD_TABLE.get(str(card_name))
    return entry[1] if entry else ()


def jiejie_item_templates(item):
    """一个收益项可由哪些模板产出（按模板表顺序）"""
    if item not in JIEJIE_YIELD_OPTIONS:
        return ()
    card_type = jiejie_item_type(item)
    value = jiejie_item_value(item)
    return tuple(
        name
        for name, (template_type, yields) in JIEJIE_CARD_TABLE.items()
        if template_type == card_type and value in yields
    )


def _jiejie_preset(first_type):
    first = [item for item in JIEJIE_YIELD_OPTIONS if jiejie_item_type(item) == first_type]
    rest = [item for item in JIEJIE_YIELD_OPTIONS if jiejie_item_type(item) != first_type]
    return tuple(first + rest)


JIEJIE_PRIORITY_PRESETS = {
    "太鼓优先": _jiejie_preset("太鼓"),
    "斗鱼优先": _jiejie_preset("斗鱼"),
}
JIEJIE_PRESET_NAMES = tuple(JIEJIE_PRIORITY_PRESETS)
JIEJIE_DEFAULT_PRIORITY = JIEJIE_PRIORITY_PRESETS["太鼓优先"]

# 默认值：优先放置太鼓，寄养按 太鼓优先 的 12 项顺序
JIEJIE_DEFAULT_CARD = "太鼓"

# 结界卡池的列表页签（放置结界卡时按优先顺序点开）
JIEJIE_CARD_LIST_PICS = {
    "太鼓": "./pic/guild/太鼓列表.png",
    "斗鱼": "./pic/guild/斗鱼列表.png",
}


def jiejie_priority_preset(priority):
    """完整顺序恰好等于某个预设时返回预设名，否则返回 None"""
    if not isinstance(priority, (list, tuple)):
        return None
    values = tuple(priority)
    for name, preset in JIEJIE_PRIORITY_PRESETS.items():
        if values == preset:
            return name
    return None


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
    """把「寄养优先级」修成 12 个收益项的一个完整排列

    - ``None`` / 缺失：静默返回默认「太鼓优先」。
    - 旧四档列表（元素全在旧 4 个档位名里）：按首项类型迁移到太鼓优先/斗鱼优先并提示。
    - 新列表：保留合法项并去重，非法项与重复项丢弃，再按默认顺序补齐缺失项。
    """
    if values is None:
        return list(JIEJIE_DEFAULT_PRIORITY)
    if not isinstance(values, (list, tuple)):
        if warnings is not None:
            warnings.append(
                f"「{JIEJIE_KEY_PRIORITY}」不是列表，已按默认值执行"
            )
        return list(JIEJIE_DEFAULT_PRIORITY)
    items = list(values)
    if not items:
        if warnings is not None:
            warnings.append(
                f"「{JIEJIE_KEY_PRIORITY}」为空，已按默认值执行"
            )
        return list(JIEJIE_DEFAULT_PRIORITY)

    # 旧四档配置迁移：旧列表无法与新 12 项逐项等价，按首项类型选预设。
    if all(isinstance(item, str) and item in JIEJIE_LEGACY_PRIORITY_OPTIONS for item in items):
        first_type = "太鼓" if "太鼓" in items[0] else "斗鱼"
        preset_name = f"{first_type}优先"
        if warnings is not None:
            warnings.append(
                f"旧四档「{JIEJIE_KEY_PRIORITY}」已按首项类型迁移为「{preset_name}」"
            )
        return list(JIEJIE_PRIORITY_PRESETS[preset_name])

    if len(items) != JIEJIE_PRIORITY_COUNT and warnings is not None:
        warnings.append(
            f"「{JIEJIE_KEY_PRIORITY}」应为 {JIEJIE_PRIORITY_COUNT} 项，"
            f"实际 {len(items)} 项，已按 {JIEJIE_PRIORITY_COUNT} 项补齐"
        )

    result = []
    taken = set()
    for index, value in enumerate(items):
        if not isinstance(value, str) or value not in JIEJIE_YIELD_OPTIONS:
            if warnings is not None:
                warnings.append(
                    f"寄养优先级第 {index + 1} 项 {value!r} 不受支持，已按顺序补默认值"
                )
            continue
        if value in taken:
            if warnings is not None:
                warnings.append(
                    f"寄养优先级第 {index + 1} 项 {value!r} 与更靠前的项重复，已忽略"
                )
            continue
        result.append(value)
        taken.add(value)

    for option in JIEJIE_DEFAULT_PRIORITY:
        if option not in taken:
            result.append(option)
            taken.add(option)
    return result


def jiejie_card_order(card):
    """两张结界卡的尝试顺序：优先的那张在前

    :param card: ``太鼓`` 或 ``斗鱼``（非法值按默认的太鼓处理）
    :return:     二元组，如 ``("太鼓", "斗鱼")``
    """
    first = normalize_jiejie_card(card)
    rest = [option for option in JIEJIE_CARD_OPTIONS if option != first]
    return (first, rest[0])


def load_jiejie_settings(account=None, path=None):
    """读取某账号的结界养成配置；任何异常都回落默认值，绝不抛

    默认值就是本次改动之前写死的行为，所以老配置（没有「结界养成」段）
    跑起来与以前完全一致。

    :param Account: 账号名（「结界养成」段的子键，与「启动项」同名）；
                    None 表示不区分账号，直接取默认值
    :param path:    配置文件路径，默认 ``config/Setting.yml``
    :return:        ``{"card": str, "priority": list[str], "warnings": [str]}``
                    其中 ``priority`` 恒为 12 个收益项 ID 的完整排列
    """
    warnings = []
    try:
        config = read_config(path or paths.SETTING)
    except Exception as error:      # read_config 已兜住常见异常，这里只是不信任
        config = {}
        warnings.append(f"读取结界养成配置失败：{error}")

    section = config.get(JIEJIE_SECTION) if isinstance(config, dict) else None
    account_config = None
    if isinstance(section, dict) and account is not None:
        account_config = section.get(account)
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
    """读取 Setting.yml.启动项 中登记的账号列表，保持配置中的顺序"""
    config_data = read_config(paths.SETTING)
    if not isinstance(config_data, dict):
        return []
    launch_items = config_data.get("启动项") or {}
    if not isinstance(launch_items, dict):
        return []
    return list(launch_items.keys())


def ready_daily(last_time, now):
    """当日未完成才执行：上次完成时间不是今天"""
    return last_time.date() != now.date()


def ready_weekly(last_time, now):
    """本周未完成才执行：按 ISO 年 + 周序号比较（跨年同周号不算同一周）

    只认「上次完成 → 现在」的正向时间：上次时间在未来（时钟回拨或手改状态）
    时视为未到执行时间，不放行。
    """
    return last_time <= now and last_time.isocalendar()[:2] != now.isocalendar()[:2]


def ready_after(hours):
    """距上次完成满 N 小时才执行（工厂函数）

    只认「上次完成 → 现在」的正向时间差：上次时间在未来（时钟回拨或手改状态）
    时视为未满冷却，不放行。

    :param hours: 冷却小时数
    :return:      准入判断函数，带 hours 属性供 skip_text 生成文案
    """

    def check(last_time, now):
        return now - last_time >= timedelta(hours=hours)

    check.hours = hours
    return check


def skip_text(name, ready):
    """按准入策略生成 SKIP 日志文案

    :param name:  任务名
    :param ready: 准入判断函数（ready_daily / ready_weekly / ready_after 的产物）
    """
    if ready is ready_daily:
        return "今日已完成" + name + "任务 跳过"
    if ready is ready_weekly:
        return "本周已完成" + name + "任务 跳过"
    hours = getattr(ready, "hours", None)
    if hours:
        hours_cn = {1: "一小时", 6: "六小时"}.get(hours, str(hours) + "小时")
        return name + "任务时间间隔未满" + hours_cn + " 跳过"
    return name + "任务未到执行时间 跳过"


def write_task_time(account, times_name):
    """把某账号某任务的成功时间写回 Last_times.yml

    :param Account:    账号名（Last_times.yml 的顶层键）
    :param Times_name: 任务键（如「逢魔之时」「邮件领取」）
    :return:           写入的时间字符串，便于调用方记录 TIME 日志
    """
    paths.ensure_state_dir()
    _yaml, config = _load_lasttime_config(paths.LAST_TIMES)
    Now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    config, account_node = _ensure_lasttime_account(config, account)
    account_node[times_name] = Now
    write_config(paths.LAST_TIMES, config)
    return Now


# ---- 单账号任务的固定流程 ----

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
    with log_context(task=name):
        log_task("开始" + name + "任务", level=0)
        accounts = read_accounts()
        if not accounts:
            log_task("未配置账号，请检查 Setting.yml 的 启动项", level=0)
            log_task(name + "任务结束", level=0)
            return

        if ready is not None:
            # ---- 按需跑：时间窗 + 读上次时间 + 冷却判断 ----
            now = datetime.now()
            if window is not None:
                if not (window[0] <= now.time() <= window[1]):
                    log_task("当前时间不在" + _fmt_window(window) + "之间 跳过", level=0)
                    log_task(name + "任务结束", level=0)
                    return
                log_task(
                    _fmt_window(window) + " 开始执行" + name + "任务",
                    level=0,
                )

            for Account in accounts:
                check_stop()
                with log_context(account=Account):
                    log_acct(f"切换到 {Account} 账号")
                    log_time(f"读取上次账号 {Account} 完成{name}任务时间")
                    last_time = check_lasttime(Account, name)
                    now = datetime.now()
                    if ready(last_time, now):
                        if work(Account):
                            Now = write_task_time(Account, name) if write_back else None
                            if write_back:
                                log_time(f"本次{name}完成时间")
                                log_time(str(Now))
                            else:
                                # 不写回的任务（如纸人奖励）只打印时间，不打印"本次…完成时间"
                                log_time(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
                            log_task(f"{name}任务完成")
                        else:
                            log_task(f"{name}任务执行过程中出现错误 中断任务")
                    else:
                        log_skip(skip_text(name, ready))
        else:
            # ---- 硬跑：不读上次时间，直接执行 ----
            for Account in accounts:
                check_stop()
                with log_context(account=Account):
                    log_acct(f"切换到 {Account} 账号")
                    if work(Account):
                        Now = write_task_time(Account, name) if write_back else None
                        if write_back:
                            log_time(f"本次{name}完成时间")
                            log_time(str(Now))
                        else:
                            # 不写回的任务（如纸人奖励）只打印时间，不打印"本次…完成时间"
                            log_time(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
                        log_task(f"{name}任务完成")
                    else:
                        log_task(f"{name}任务执行过程中出现错误 中断任务")

        log_task(name + "任务结束", level=0)


# ---- 双账号协作任务的固定流程 ----


def write_task_time_pair(accounts, times_name):
    """把同一时间写回多个账号（一次读、全部写、一次存）

    :param Accounts:   账号容器，支持 Accounts[0] / Accounts[1] 索引
                       （list 或 dict 均可，与 Task_Liao_30 的参数形式保持一致）
    :param Times_name: 任务键
    :return:           写入的时间字符串
    """
    paths.ensure_state_dir()
    _yaml, config = _load_lasttime_config(paths.LAST_TIMES)
    Now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    for i in range(len(accounts)):
        config, account_node = _ensure_lasttime_account(config, accounts[i])
        account_node[times_name] = Now
    write_config(paths.LAST_TIMES, config)
    return Now


def resolve_shared_accounts(pair):
    """取主副账号并校验；无效时输出提示并返回 None"""
    try:
        Pair = pair()
        accounts = [Pair[0], Pair[1]]
    except (KeyError, IndexError, TypeError):
        log_task("未配置有效的主副账号，请检查 Setting.yml 的 启动项", level=0)
        return None

    if (
        not all(isinstance(account, str) and account for account in accounts)
        or accounts[0] == accounts[1]
    ):
        log_task("主副账号配置无效，请检查 Setting.yml 的 启动项", level=0)
        return None

    registered = set(read_accounts())
    missing = [account for account in accounts if account not in registered]
    if missing:
        log_task(
            "主副账号未在 Setting.yml 的 启动项 中登记: " + "、".join(missing),
            level=0,
        )
        return None
    return accounts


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
    with log_context(task=name):
        log_task("开始" + name + "任务", level=0)

        now = datetime.now()
        if window is not None:
            if not (window[0] <= now.time() <= window[1]):
                log_task("时间不在" + _fmt_window(window) + "之间 跳过", level=0)
                log_task(name + "任务结束", level=0)
                return
            log_task(
                _fmt_window(window) + " 可以执行" + name + "任务",
                level=0,
            )

        # 先确定配置的主副账号，再用它们判断「该不该跑」
        Accounts = resolve_shared_accounts(pair)
        if Accounts is None:
            log_task(name + "任务结束", level=0)
            return
        Pair = {0: Accounts[0], 1: Accounts[1]}

        Flag = {}
        for i in range(2):
            check_stop()
            with log_context(account=Accounts[i]):
                log_time(f"读取上次账号 {Accounts[i]} 完成{name}任务时间")
                last_time = check_lasttime(Accounts[i], name)
            Flag[i] = now.date() == last_time.date()

        if not (Flag[0] and Flag[1]):
            log_task("开始执行" + name + "任务", level=0)
            # 共享业务可能先调 wait_and_dismiss / ensure_window 这类无账号参数的公共函数；
            # 默认记在主账号下，业务内显式 log_context(account=...) 覆盖后仍会回到这里。
            with log_context(account=Accounts[0]):
                if work(Pair):
                    Now = write_task_time_pair(Pair, name)
                    log_time(f"本次{name}完成时间", level=0)
                    log_time(str(Now), level=0)
                    log_task(f"{name}任务完成", level=0)
                else:
                    log_task(f"{name}任务执行过程中出现错误 中断任务", level=0)
        else:
            for i in range(2):
                with log_context(account=Accounts[i]):
                    log_skip(f"今日账号 {Accounts[i]} 已完成{name}任务 跳过")

        log_task(name + "任务结束", level=0)
