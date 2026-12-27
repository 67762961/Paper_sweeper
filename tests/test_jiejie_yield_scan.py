# -*- coding: utf-8 -*-
"""寄养列表扫描与择优：六模板识别、12 项显式顺序、表外值刷新、读不出兜底。

这些逻辑全在 Task_Jiejieyangcheng 里，只依赖可替换的截图/匹配/读数/滚动原语。
重点覆盖：
1. 一趟扫完，六张模板共用同一帧；同一收益项后发现的候选覆盖前者（回滚更近）；
2. 显式顺序裁决，不按收益数值大小跨类型比较；
3. 已拿到不劣于某模板最好名次的候选时，跳过该模板剩下的行；
4. 表外值按类型记录，只有高于该类型表内候选（或该类型无候选）才刷新重扫一次；
5. 只有数字读不出才进入 Fallback；表外值是明确读到但不接受，不进 Fallback；
6. 滚动前鼠标要放回列表；滚动后复用 `Jiyang_after_scroll` 返回的帧。
"""

import numpy as np
import pytest

from libs import Task_Lib
from libs.Log_Lib import log_context
from app import Task_Jiejieyangcheng as Task


# ---------------------------------------------------------------- 假环境


@pytest.fixture(autouse=True)
def _task_log_context():
    with log_context(task="结界养成", account="master"):
        yield


class FakeList:
    """模拟寄养列表：每屏若干行，每行标注模板名与收益；收益 None 表示读不出。"""

    LIST_BOX = [[0, 0], [300, 200]]
    SHAPE = (300, 400, 3)

    def __init__(self, screens, ended=None, flip=None):
        self.screens = screens
        self.ended = ended or [False] * (len(screens) - 1) + [True]
        self.flip = flip or {}
        self.flip_step = {}
        self.screen_index = 0
        self.clicked = []
        self.opened = []
        self.open_clicks = 0
        self.click_waits = []
        self.screens_visited = []
        self.mouse = (500, 500)
        self.scroll_attempts = 0
        self.dead_scrolls = 0
        self.list_looks = 0
        self.sleeps = []
        self.trace = []
        self.seen_models = []

    def screenshot(self, Hwnd):
        self.trace.append(("shot", self.screen_index))
        img = np.zeros(self.SHAPE, dtype=np.uint8)
        img[:, :, 0] = (self.screen_index * 23 + 5) % 255
        img[:, :, 1] = (self.screen_index * 41 + 9) % 255
        return img

    def match_one(self, Img, models, Threshold):
        name = models[0][0]
        if name == "末尾":
            return [("末尾", [[0, 0], [1, 1]], 0.0)] if self.ended[self.screen_index] else []
        if name == "列表":
            self.list_looks += 1
            return [("列表", self.LIST_BOX, 0.0)]
        return []

    def match_all(self, Img, Model_path, Threshold, max_matches=10):
        card_name = Model_path.rsplit("/", 1)[-1].replace(".png", "")
        rows = []
        for i, (name, _value) in enumerate(self.screens[self.screen_index]):
            if name == card_name:
                rows.append([[0, 40 * i], [100, 40 * i + 30]])
        return rows

    def match_rows(self, Img, Models, Threshold, max_matches=8, origin_offset=None):
        names = [name for name, _pic in Models]
        self.seen_models.append(names)
        rows = []
        for i, (name, _value) in enumerate(self.screens[self.screen_index]):
            if name in names:
                rows.append((name, [[0, 40 * i], [100, 40 * i + 30]], 0.01))
        return rows

    def recheck(self, Img, row):
        """替身版 Jiyang_row_type：按 flip 表推进点开后的卡面变化。"""
        self.open_clicks = 0
        index = row[0][1] // 40
        key = (self.screen_index, index)
        if key not in self.flip:
            return self.screens[self.screen_index][index][0]
        seq = self.flip[key]
        step = self.flip_step.get(key, 0)
        self.flip_step[key] = step + 1
        return seq[min(step, len(seq) - 1)]

    def _in_list(self):
        (x0, y0), (x1, y1) = self.LIST_BOX
        x, y = self.mouse
        return x0 <= x <= x1 and y0 <= y <= y1

    def scroll(self, Hwnd, length):
        self.scroll_attempts += 1
        self.trace.append(("scroll", self.screen_index))
        if not self._in_list():
            self.dead_scrolls += 1
            return
        if length < 0:
            self.screen_index = min(self.screen_index + 1, len(self.screens) - 1)
            self.screens_visited.append(self.screen_index)
        elif length > 0:
            self.screen_index = max(self.screen_index - 1, 0)

    def move(self, Hwnd, Loc):
        cx = (Loc[0][0] + Loc[1][0]) // 2
        cy = (Loc[0][1] + Loc[1][1]) // 2
        self.mouse = (cx, cy)
        return self.mouse

    def click(self, Hwnd, Loc, Wait):
        self.move(Hwnd, Loc)
        spot = (self.screen_index, Loc[0][1] // 40)
        self.clicked.append(spot)
        self.click_waits.append(Wait)
        if self.open_clicks == 0:
            self.opened.append(spot)
        self.open_clicks += 1
        return 1

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.trace.append(("sleep", seconds))

    def read_yield(self, Img):
        screen, row = self.clicked[-1]
        return self.screens[screen][row][1]


@pytest.fixture()
def fake(monkeypatch):
    def build(screens, ended=None, flip=None):
        env = FakeList(screens, ended, flip)
        monkeypatch.setattr(Task, "screenshot_window", env.screenshot)
        monkeypatch.setattr(Task, "match_models_in_image", env.match_one)
        monkeypatch.setattr(Task, "match_models_in_image_all", env.match_all)
        monkeypatch.setattr(Task, "match_models_rows", env.match_rows)
        monkeypatch.setattr(Task, "Jiyang_row_type", env.recheck)
        monkeypatch.setattr(Task, "jiejie_read_yield", env.read_yield)
        monkeypatch.setattr(Task, "scroll_wheel", env.scroll)
        monkeypatch.setattr(Task, "move_to_range", env.move)
        monkeypatch.setattr(Task, "click", env.click)
        monkeypatch.setattr(Task, "sleep_quietly", env.sleep)
        return env

    return build


TAIKO = list(Task_Lib.JIEJIE_DEFAULT_PRIORITY)
DOUYU = list(Task_Lib.JIEJIE_PRIORITY_PRESETS["斗鱼优先"])
# 让「太鼓76」不是第一项，便于验证裁剪/早停不是按太鼓类型硬编码
MIXED = [
    "斗鱼151", "太鼓76", "太鼓67", "斗鱼143", "太鼓59", "斗鱼134",
    "太鼓50", "斗鱼126", "太鼓42", "斗鱼118", "斗鱼109", "斗鱼101",
]


# ------------------------------------------------------------ 选卡规则


def test_同一模板不同收益取顺序更靠前的(fake):
    env = fake([[("六星太鼓", 67), ("六星太鼓", 76)]])
    got = Task.Jiyang_scan_list("H", TAIKO)
    assert got["name"] == "六星太鼓" and got["value"] == 76
    assert env.opened == [(0, 0), (0, 1)]


def test_跨类型按显式顺序而不是数值大小(fake):
    env = fake([[("六星斗鱼", 151), ("六星太鼓", 67)]])
    got = Task.Jiyang_scan_list("H", TAIKO)
    assert got["name"] == "六星太鼓" and got["value"] == 67
    assert len(env.opened) == 2


def test_会扫描所有屏直到找到更靠前的候选(fake):
    env = fake([[("六星斗鱼", 118)], [("六星斗鱼", 151)]], ended=[False, True])
    got = Task.Jiyang_scan_list("H", TAIKO)
    assert got["name"] == "六星斗鱼" and got["value"] == 151
    assert got["scrolls"] == 1 and got["back"] == 0
    assert env.screens_visited == [1]


def test_选中较早屏时回滚步数按总滚动次数计算(fake):
    env = fake([[("六星斗鱼", 151)], [("六星斗鱼", 118)]], ended=[False, True])
    got = Task.Jiyang_scan_list("H", TAIKO)
    assert got["name"] == "六星斗鱼" and got["value"] == 151
    assert got["scrolls"] == 0 and got["back"] == 1
    assert env.screens_visited == [1]


def test_每行只打开一次但点击两次(fake):
    env = fake([[("六星太鼓", 67), ("六星太鼓", 76)]])
    Task.Jiyang_scan_list("H", TAIKO)
    assert env.opened == [(0, 0), (0, 1)]
    assert env.clicked == [(0, 0), (0, 0), (0, 1), (0, 1)]


def test_只有第一优先项命中才提前收工(fake):
    env = fake([[("六星斗鱼", 151), ("六星太鼓", 76), ("六星太鼓", 67)]])
    got = Task.Jiyang_scan_list("H", TAIKO)
    assert got["value"] == 76
    # 第三行同样是六星太鼓，但拿到第一项 太鼓76 后整趟立即结束
    assert env.opened == [(0, 0), (0, 1)]


def test_较低优先项命中后仍继续找更高优先项(fake):
    env = fake([[("六星斗鱼", 151)], [("六星太鼓", 76)]], ended=[False, True])
    got = Task.Jiyang_scan_list("H", TAIKO)
    assert got["value"] == 76
    assert env.opened == [(0, 0), (1, 0)]


def test_已有更优候选时跳过该模板剩余行(fake):
    # MIXED 中 斗鱼151 第 1，太鼓76 第 2，太鼓67 第 3；
    # 拿到太鼓76 后，六星太鼓不可能再超过它，下一行六星太鼓67 不再点开。
    env = fake([[("六星太鼓", 76), ("六星太鼓", 67)]])
    got = Task.Jiyang_scan_list("H", MIXED)
    assert got["value"] == 76
    assert env.opened == [(0, 0)]


def test_模板仍有更好可能收益时不跳过(fake):
    # 先看到 67（第 3），六星太鼓仍可能开出 76（第 2），所以必须继续点下一行
    env = fake([[("六星太鼓", 67), ("六星太鼓", 76)]])
    got = Task.Jiyang_scan_list("H", MIXED)
    assert got["value"] == 76
    assert env.opened == [(0, 0), (0, 1)]


def test_同一收益项来自六星或五星斗鱼时保留后发现的候选(fake):
    env = fake([[("五星斗鱼", 134)], [("六星斗鱼", 134)]], ended=[False, True])
    got = Task.Jiyang_scan_list("H", TAIKO)
    assert got["name"] == "六星斗鱼" and got["value"] == 134
    assert got["scrolls"] == 1 and got["back"] == 0


def test_无卡返回None(fake):
    fake([[]])
    assert Task.Jiyang_scan_list("H", TAIKO) is None


def test_读不出数字才进入兜底且尊重顺序(fake):
    env = fake([[("六星斗鱼", None), ("六星太鼓", None)]])
    got = Task.Jiyang_scan_list("H", TAIKO)
    assert got["name"] == "六星太鼓" and got["value"] is None
    assert len(env.opened) == 2


def test_全部读不出回退第一个命中模板(fake):
    env = fake([[("五星斗鱼", None), ("六星斗鱼", None)]])
    got = Task.Jiyang_scan_list("H", TAIKO)
    # 默认顺序先找斗鱼151→六星斗鱼；再找斗鱼134→六星/五星斗鱼
    assert got["name"] == "六星斗鱼" and got["value"] is None
    assert len(env.opened) == 2


# ------------------------------------------------------------ 表外值处理


def test_表外值不进兜底并触发一次刷新重扫(fake, monkeypatch):
    env = fake([[("六星斗鱼", 120)]])
    calls = []

    def refresh(Hwnd):
        calls.append(1)
        return False

    monkeypatch.setattr(Task, "Jiyang_refresh", refresh)
    got = Task.Jiyang_scan_list("H", TAIKO)
    assert got is None
    assert calls == [1]


def test_表外值高于同类型表内候选时刷新后重扫(fake, monkeypatch):
    env = fake([[("六星斗鱼", 120)]])
    calls = []

    def refresh(Hwnd):
        calls.append(1)
        env.screens[:] = [[("六星斗鱼", 151)]]
        env.screen_index = 0
        return True

    monkeypatch.setattr(Task, "Jiyang_refresh", refresh)
    got = Task.Jiyang_scan_list("H", TAIKO)
    assert got["name"] == "六星斗鱼" and got["value"] == 151
    assert calls == [1]


def test_表外值不高于已有同类型候选时不刷新(fake, monkeypatch):
    fake([[("六星斗鱼", 151), ("六星斗鱼", 120)]])
    monkeypatch.setattr(Task, "Jiyang_refresh", lambda Hwnd: (_ for _ in ()).throw(AssertionError("不应刷新")))
    got = Task.Jiyang_scan_list("H", TAIKO)
    assert got["name"] == "六星斗鱼" and got["value"] == 151


def test_共享预算已用完时表外值不再刷新(fake, monkeypatch):
    fake([[("六星斗鱼", 120)]])
    monkeypatch.setattr(Task, "Jiyang_refresh", lambda Hwnd: (_ for _ in ()).throw(AssertionError("预算已用完")))
    got = Task.Jiyang_scan_list("H", TAIKO, {"refresh": False})
    assert got is None


def test_表外值重扫最多一次不会无限递归(fake, monkeypatch):
    fake([[("六星斗鱼", 120)]])
    calls = []
    monkeypatch.setattr(Task, "Jiyang_refresh", lambda Hwnd: (calls.append(1) or True))
    got = Task.Jiyang_scan_list("H", TAIKO)
    assert got is None
    assert len(calls) == 1


def test_同类型无表内候选时表外值也触发刷新(fake, monkeypatch):
    fake([[("六星斗鱼", 120), ("六星太鼓", 76)]])
    calls = []
    monkeypatch.setattr(Task, "Jiyang_refresh", lambda Hwnd: (calls.append(1) or False))
    got = Task.Jiyang_scan_list("H", TAIKO)
    assert got["value"] == 76
    assert calls == [1]


# ------------------------------------------------------------ 复核与滚动


def test_点开时卡面变了按单行复核结果继续(fake):
    env = fake([[("六星太鼓", 118)]], flip={(0, 0): ["六星斗鱼"]})
    # 只做一次单行复核：不重新匹配整屏，直接按复核到的斗鱼继续读数。
    got = Task.Jiyang_scan_list("H", TAIKO)
    assert got["name"] == "六星斗鱼" and got["value"] == 118
    assert len(env.seen_models) == 1


def test_复核认不出时跳过该行(fake):
    env = fake([[("六星太鼓", 76), ("六星斗鱼", 151)]], flip={(0, 0): [None]})
    got = Task.Jiyang_scan_list("H", TAIKO)
    assert got["name"] == "六星斗鱼" and got["value"] == 151


def test_无卡行时滚动前把鼠标放回列表(fake):
    env = fake([[], [("六星斗鱼", 151)]], ended=[False, True])
    Task.Jiyang_scan_list("H", TAIKO)
    assert env.list_looks >= 1
    assert env.dead_scrolls == 0
    assert env.screens_visited == [1]


def test_滚动后直接复用after_scroll返回的帧(fake):
    env = fake([[("六星斗鱼", 118)], [("六星斗鱼", 151)]], ended=[False, True])
    Task.Jiyang_scan_list("H", TAIKO)
    shots = [entry[1] for entry in env.trace if entry[0] == "shot"]
    # 第 1 屏：首帧 + 复核 + 读数两次 = 4；滚后帧 = 1；第 2 屏：复核 + 读数两次 = 3。
    # 如果进入第 2 屏又为扫描重截首帧，这里会变成 9 次。
    assert len(shots) == 8
    assert shots == [0, 0, 0, 0, 1, 1, 1, 1]


# ------------------------------------------------------------ 复核裁剪与刷新


def test_row_type_crops_around_row(monkeypatch):
    seen = {}

    def fake_rows(Img, Models, Threshold, max_matches=8, origin_offset=None):
        seen["shape"] = Img.shape
        seen["offset"] = origin_offset
        seen["models"] = [name for name, _ in Models]
        return [("六星太鼓", [[0, 12], [100, 42]], 0.01)]

    monkeypatch.setattr(Task, "match_models_rows", fake_rows)
    img = np.zeros((300, 400, 3), dtype=np.uint8)
    row = [[10, 40], [110, 70]]

    assert Task.Jiyang_row_type(img, row) == "六星太鼓"
    assert seen["shape"][0] == (70 - 40) + 2 * Task.JIEJIE_RECHECK_MARGIN
    margin = Task.JIEJIE_RECHECK_MARGIN
    assert seen["offset"] == (max(0, 10 - margin), max(0, 40 - margin))
    assert seen["models"] == list(Task.JIEJIE_TEMPLATES)


def test_row_type_returns_none_when_no_match(monkeypatch):
    monkeypatch.setattr(Task, "match_models_rows", lambda *a, **k: [])
    img = np.zeros((300, 400, 3), dtype=np.uint8)
    assert Task.Jiyang_row_type(img, [[10, 40], [110, 70]]) is None


def test_row_type_rejects_far_row(monkeypatch):
    monkeypatch.setattr(
        Task, "match_models_rows", lambda *a, **k: [("六星太鼓", [[0, 60], [100, 90]], 0.01)]
    )
    img = np.zeros((300, 400, 3), dtype=np.uint8)
    assert Task.Jiyang_row_type(img, [[10, 40], [110, 70]]) is None


def test_refresh_clicks_cross_area_then_friend(monkeypatch):
    calls = []

    def fake_click(Hwnd, Model_path, Threshold, message_F, message_C):
        calls.append(Model_path)
        return True

    monkeypatch.setattr(Task, "find_and_click_window", fake_click)
    assert Task.Jiyang_refresh("H") is True
    assert calls == ["./pic/guild/跨区.png", "./pic/guild/好友.png"]


def test_refresh_stops_when_cross_area_missing(monkeypatch):
    calls = []
    monkeypatch.setattr(Task, "find_and_click_window", lambda *a: (calls.append(a[1]) or False))
    assert Task.Jiyang_refresh("H") is False
    assert calls == ["./pic/guild/跨区.png"]


def test_refresh_stops_when_friend_missing(monkeypatch):
    calls = []

    def fake_click(Hwnd, Model_path, Threshold, message_F, message_C):
        calls.append(Model_path)
        return Model_path.endswith("跨区.png")

    monkeypatch.setattr(Task, "find_and_click_window", fake_click)
    assert Task.Jiyang_refresh("H") is False
    assert calls == ["./pic/guild/跨区.png", "./pic/guild/好友.png"]


def test_startup_logs_list_twelve_priority_items(monkeypatch):
    settings = Task.load_jiejie_settings(None)
    expected_order = "结界卡放置顺序 " + "→".join(Task.jiejie_card_order(settings["card"]))
    priority_items = Task.normalize_jiejie_priority(settings["priority"])
    expected_priorities = [
        "寄养 " + "→".join(priority_items[start:start + 3])
        for start in range(0, len(priority_items), 3)
    ]

    messages = []
    monkeypatch.setattr(Task, "log_info", messages.append)
    monkeypatch.setattr(Task, "itface_host", lambda hwnd: None)
    Task.Jiejieyangcheng("不存在的状态", None)

    assert expected_order in messages
    assert [message for message in messages if message.startswith("寄养 ")] == expected_priorities


def test_每屏日志的屏号空格保持一致(fake, monkeypatch):
    messages = []

    def capture(message, **_kwargs):
        messages.append(message)

    monkeypatch.setattr(Task, "log_info", capture)
    fake(
        [[("五星斗鱼", 134), ("三星太鼓", None), ("六星斗鱼", 99)]],
        flip={(0, 0): ["六星斗鱼"]},
    )

    Task.Jiyang_scan_list("H", TAIKO)

    screen_logs = [message for message in messages if "屏" in message]
    assert any("按复核结果记" in message for message in screen_logs)
    assert any("收益读不出" in message for message in screen_logs)
    assert any("不在允许范围" in message for message in screen_logs)
    assert any("最高" in message for message in screen_logs)
    assert all(message.startswith("第 1 屏 ") for message in screen_logs), messages
