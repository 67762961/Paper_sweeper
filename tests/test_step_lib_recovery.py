# -*- coding: utf-8 -*-
"""Step_Lib 庭院复位与卷轴返回值的纯逻辑用例（假匹配，不碰真实窗口）。"""

from types import SimpleNamespace

import pytest

from libs import Step_Lib
from libs.Basic_Lib import TaskStopped
from libs.Log_Lib import log_context


@pytest.fixture(autouse=True)
def _step_log_context():
    with log_context(task="界面测试", account="master"):
        yield

SCROLL = "./pic/courtyard/式神录.png"
HIT = ([(0, 0), (10, 10)], 0.99)
GUILD_ICON = "./pic/guild/阴阳寮.png"
GUILD_ENTRY = "./pic/guild/结界.png"
GUILD_CLOSE = "./pic/guild/关闭弹窗.png"

MAIN = "./pic/courtyard/主界面.png"
RETURN = "./pic/common/一键返回庭院.png"
DECLINE = "./pic/common/拒绝协作.png"
CLOSE = "./pic/common/关闭.png"
EXIT1 = "./pic/common/退出标志1.png"
EXIT2 = "./pic/common/退出标志2.png"
_HOST_PATHS = {
    "主界面": MAIN,
    "一键返回庭院": RETURN,
    "拒绝协作": DECLINE,
    "关闭": CLOSE,
    "退出标志1": EXIT1,
    "退出标志2": EXIT2,
}
_HOST_ORDER = ("主界面", "一键返回庭院", "拒绝协作", "关闭", "退出标志1", "退出标志2")
_BOXES = {
    name: [(index * 20, index * 20), (index * 20 + 10, index * 20 + 10)]
    for index, name in enumerate(_HOST_ORDER)
}
_BOX_TO_NAME = {tuple(map(tuple, box)): name for name, box in _BOXES.items()}


def _patch_scroll(monkeypatch, results, host_result=1):
    """替身 itface_scroll 的窗口 / 匹配依赖，返回事件、宿主调用与点击记录。"""
    events = []
    host_calls = []
    clicks = []
    queue = list(results)

    def fake_host(hwnd):
        host_calls.append(hwnd)
        return host_result

    def fake_match(hwnd, path, threshold, show_flag):
        events.append(path)
        assert path == SCROLL
        return queue.pop(0)

    def fake_click(hwnd, loc, wait):
        clicks.append(loc)

    monkeypatch.setattr(Step_Lib, "check_stop", lambda: None)
    monkeypatch.setattr(
        Step_Lib,
        "ctypes",
        SimpleNamespace(
            windll=SimpleNamespace(
                user32=SimpleNamespace(SetForegroundWindow=lambda hwnd: 1)
            )
        ),
    )
    monkeypatch.setattr(Step_Lib, "itface_host", fake_host)
    monkeypatch.setattr(Step_Lib, "find_match_in_window", fake_match)
    monkeypatch.setattr(Step_Lib, "click", fake_click)
    return events, host_calls, clicks


def test_itface_scroll_展开成功后返回1(monkeypatch):
    events, host_calls, clicks = _patch_scroll(monkeypatch, [(None, 0), HIT])

    assert Step_Lib.itface_scroll(1234) == 1
    assert host_calls == [1234]
    assert events == [SCROLL, SCROLL]
    assert clicks == [((1780, 970), (1910, 1120))]


def test_itface_scroll_展开失败返回0(monkeypatch):
    events, host_calls, clicks = _patch_scroll(monkeypatch, [(None, 0), (None, 0)])

    assert Step_Lib.itface_scroll(1234) == 0
    assert host_calls == [1234]
    assert events == [SCROLL, SCROLL]
    assert len(clicks) == 1


def test_itface_scroll_卷轴已打开返回1(monkeypatch):
    events, host_calls, clicks = _patch_scroll(monkeypatch, [HIT])

    assert Step_Lib.itface_scroll(1234) == 1
    assert host_calls == [1234]
    assert events == [SCROLL]
    assert clicks == []


def _patch_guild(monkeypatch, scroll_result, click_results, match_results):
    """替身 itface_guild 的依赖，记录卷轴、点击、匹配与等待的顺序。"""
    events = []
    clicks = iter(click_results)
    matches = iter(match_results)

    def fake_scroll(hwnd):
        events.append(("scroll", hwnd))
        return scroll_result

    def fake_click(hwnd, path, threshold, message_ok, message_fail):
        events.append(("click", path))
        return next(clicks)

    def fake_match(hwnd, path, threshold, show_flag):
        events.append(("match", path))
        return next(matches)

    def fake_wait(seconds):
        events.append(("wait", seconds))

    monkeypatch.setattr(Step_Lib, "check_stop", lambda: None)
    monkeypatch.setattr(Step_Lib, "itface_scroll", fake_scroll)
    monkeypatch.setattr(Step_Lib, "find_and_click_window", fake_click)
    monkeypatch.setattr(Step_Lib, "find_match_in_window", fake_match)
    monkeypatch.setattr(Step_Lib, "wait_and_dismiss", fake_wait)
    return events


def test_itface_guild_卷轴打开失败返回0(monkeypatch):
    events = _patch_guild(monkeypatch, 0, [], [])

    assert Step_Lib.itface_guild(1234) == 0
    assert events == [("scroll", 1234)]


def test_itface_guild_进入阴阳寮后看到结界入口返回1(monkeypatch):
    events = _patch_guild(monkeypatch, 1, [1], [HIT])

    assert Step_Lib.itface_guild(1234) == 1
    assert events == [
        ("scroll", 1234),
        ("click", GUILD_ICON),
        ("match", GUILD_ENTRY),
    ]


def test_itface_guild_弹窗关闭后重试成功(monkeypatch):
    events = _patch_guild(monkeypatch, 1, [1, 1], [(None, 0.1), HIT])

    assert Step_Lib.itface_guild(1234) == 1
    assert events == [
        ("scroll", 1234),
        ("click", GUILD_ICON),
        ("match", GUILD_ENTRY),
        ("click", GUILD_CLOSE),
        ("wait", 1),
        ("match", GUILD_ENTRY),
    ]


def test_itface_guild_阴阳寮入口未找到返回0(monkeypatch):
    events = _patch_guild(monkeypatch, 1, [0], [])

    assert Step_Lib.itface_guild(1234) == 0
    assert events == [("scroll", 1234), ("click", GUILD_ICON)]


def test_itface_guild_结界入口等待耗尽返回0(monkeypatch, capsys):
    events = _patch_guild(
        monkeypatch,
        1,
        [1] + [0] * 10,
        [(None, 0.1)] * 10,
    )

    assert Step_Lib.itface_guild(1234) == 0
    assert [event for event in events if event[0] == "match"] == [
        ("match", GUILD_ENTRY)
    ] * 10
    assert [event for event in events if event[0] == "wait"] == [("wait", 1)] * 10
    assert "进入寮界面超时" in capsys.readouterr().out


class _HostHarness:
    """itface_host 的假窗口：按帧给分，记录每次截图 / 匹配 / 动作。"""

    def __init__(self, frames, esc_results):
        self.frames = frames
        self.esc_results = list(esc_results)
        self.shots = []
        self.match_calls = []
        self.clicks = []
        self.esc_calls = []
        self.waits = []
        self.events = []
        self._next_frame = 0

    def screenshot(self, hwnd):
        assert self._next_frame < len(self.frames), "截图次数超出测试预设"
        img = self.frames[self._next_frame]
        self.events.append(("shot", self._next_frame))
        self._next_frame += 1
        self.shots.append(img)
        return img

    def match(self, img, models, threshold, return_best=False):
        assert len(models) == 1
        name, path = models[0]
        assert path == _HOST_PATHS[name]
        self.match_calls.append((img, name, threshold))
        score = img.get(name)
        hits = [] if score is None or score > threshold else [(name, _BOXES[name], score)]
        if not return_best:
            return hits
        best = None if score is None else (score, name, _BOXES[name])
        return hits, best

    def click(self, hwnd, box, wait):
        name = _BOX_TO_NAME[tuple(map(tuple, box))]
        self.clicks.append((name, wait))
        self.events.append(("click", name, wait))

    def press_esc(self, hwnd):
        self.esc_calls.append(hwnd)
        assert self.esc_results, "Esc 调用次数超出测试预设"
        result = self.esc_results.pop(0)
        self.events.append(("esc", result))
        return result

    def wait(self, seconds):
        self.waits.append(seconds)
        self.events.append(("wait", seconds))


def _patch_host(monkeypatch, frames, esc_results=None):
    """把 itface_host 的窗口 / 截图 / 匹配 / 键鼠依赖全换成假实现。"""
    if esc_results is None:
        esc_results = [0] * len(frames)
    harness = _HostHarness(frames, esc_results)
    monkeypatch.setattr(
        Step_Lib,
        "ctypes",
        SimpleNamespace(
            windll=SimpleNamespace(
                user32=SimpleNamespace(SetForegroundWindow=lambda hwnd: 1)
            )
        ),
    )
    monkeypatch.setattr(Step_Lib, "check_stop", lambda: None)
    monkeypatch.setattr(Step_Lib, "screenshot_window", harness.screenshot)
    monkeypatch.setattr(Step_Lib, "match_models_in_image", harness.match)
    monkeypatch.setattr(Step_Lib, "click", harness.click)
    monkeypatch.setattr(Step_Lib, "press_esc", harness.press_esc)
    monkeypatch.setattr(Step_Lib, "wait_and_dismiss", harness.wait)

    def forbidden(*args, **kwargs):
        raise AssertionError("itface_host 不能再走会重截图的 find_match_in_window")

    monkeypatch.setattr(Step_Lib, "find_match_in_window", forbidden)
    return harness


def test_itface_host_首帧主界面立即返回(monkeypatch):
    frames = [{"主界面": 0.001, "关闭": 0.0}]
    harness = _patch_host(monkeypatch, frames)

    assert Step_Lib.itface_host(1234) == 1
    assert len(harness.shots) == 1
    assert [name for _img, name, _threshold in harness.match_calls] == ["主界面"]
    assert harness.match_calls[0][2] == pytest.approx(0.05)
    assert harness.clicks == []
    assert harness.esc_calls == []
    assert harness.waits == []


def test_itface_host_未命中日志带主界面分数(monkeypatch, capsys):
    """未命中时也打印主界面最佳分数，而不是只有固定文案"""
    frames = [{"主界面": 0.1893}, {"主界面": 0.0}]
    harness = _patch_host(monkeypatch, frames, esc_results=[1])

    assert Step_Lib.itface_host(1234) == 1
    out = capsys.readouterr().out
    assert any("INFO 0.189" in line and "未检测到庭院界面" in line for line in out.splitlines())
    assert harness.esc_calls == [1234]
    assert harness.clicks == []


@pytest.mark.parametrize("name", ["一键返回庭院", "拒绝协作", "关闭", "退出标志1", "退出标志2"])
def test_itface_host_候选命中后点击并下轮确认主界面(monkeypatch, name):
    frames = [{name: 0.0}, {"主界面": 0.0}]
    harness = _patch_host(monkeypatch, frames)

    assert Step_Lib.itface_host(1234) == 1
    assert harness.clicks == [(name, 1)]
    assert len(harness.shots) == 2
    assert harness.waits == ([2] if name == "一键返回庭院" else [])
    assert harness.events[-1] == ("shot", 1)


def test_itface_host_同帧全候选按优先级逐个点再Esc(monkeypatch):
    all_hits = {name: 0.0 for name in _HOST_ORDER[1:]}
    frames = [dict(all_hits) for _ in range(6)] + [{"主界面": 0.0}]
    harness = _patch_host(monkeypatch, frames, esc_results=[0])

    assert Step_Lib.itface_host(1234) == 1
    assert [name for name, _wait in harness.clicks] == list(_HOST_ORDER[1:])
    assert all(wait == 1 for _name, wait in harness.clicks)
    assert harness.waits == [2, 1]
    assert len(harness.esc_calls) == 1
    assert len(harness.shots) == 7
    assert harness.events[:4] == [
        ("shot", 0),
        ("click", "一键返回庭院", 1),
        ("wait", 2),
        ("shot", 1),
    ]
    assert harness.events[-4:] == [
        ("shot", 5),
        ("esc", 0),
        ("wait", 1),
        ("shot", 6),
    ]


@pytest.mark.parametrize("esc_result,expected_waits", [(0, [1]), (1, [])])
def test_itface_host_无候选按Esc并按返回值决定等待(monkeypatch, esc_result, expected_waits):
    frames = [{}, {"主界面": 0.0}]
    harness = _patch_host(monkeypatch, frames, esc_results=[esc_result])

    assert Step_Lib.itface_host(1234) == 1
    assert harness.esc_calls == [1234]
    assert harness.waits == expected_waits
    assert harness.clicks == []
    assert len(harness.shots) == 2
    assert harness.events == [
        ("shot", 0),
        ("esc", esc_result),
        *([("wait", 1)] if expected_waits else []),
        ("shot", 1),
    ]


def test_itface_host_每轮只截一帧且各候选用各自阈值(monkeypatch):
    frames = [{}, {}, {}, {"主界面": 0.0}]
    harness = _patch_host(monkeypatch, frames)

    assert Step_Lib.itface_host(1234) == 1
    assert len(harness.shots) == 4
    assert len(harness.match_calls) == 3 * 6 + 1

    for round_index in range(3):
        calls = harness.match_calls[round_index * 6:(round_index + 1) * 6]
        assert [name for _img, name, _threshold in calls] == list(_HOST_ORDER)
        assert all(img is frames[round_index] for img, _name, _threshold in calls)
        expected = {
            "主界面": 0.05,
            "一键返回庭院": 0.05,
            "拒绝协作": 0.01,
            "关闭": 0.01 + 0.01 * round_index,
            "退出标志1": 0.05,
            "退出标志2": 0.05,
        }
        for _img, name, threshold in calls:
            assert threshold == pytest.approx(expected[name])

    assert harness.match_calls[-1][0] is frames[3]
    assert harness.match_calls[-1][1:] == ("主界面", 0.05)


def test_itface_host_关闭阈值随轮次递增且Esc不清零(monkeypatch):
    frames = [{"关闭": 0.015}, {"关闭": 0.015}, {"主界面": 0.0}]
    harness = _patch_host(monkeypatch, frames, esc_results=[1])

    assert Step_Lib.itface_host(1234) == 1
    assert harness.clicks == [("关闭", 1)]
    assert harness.esc_calls == [1234]
    assert harness.waits == []
    close_thresholds = [threshold for _img, name, threshold in harness.match_calls if name == "关闭"]
    assert close_thresholds == [pytest.approx(0.01), pytest.approx(0.02)]


def test_itface_host_关闭同周期不重复且Esc后清tried可再点(monkeypatch):
    frames = [{"关闭": 0.0}, {"关闭": 0.0}, {"关闭": 0.0}, {"主界面": 0.0}]
    harness = _patch_host(monkeypatch, frames, esc_results=[0])

    assert Step_Lib.itface_host(1234) == 1
    assert harness.clicks == [("关闭", 1), ("关闭", 1)]
    assert harness.esc_calls == [1234]
    assert harness.waits == [1]
    assert len(harness.shots) == 4
    close_thresholds = [threshold for _img, name, threshold in harness.match_calls if name == "关闭"]
    assert close_thresholds == [pytest.approx(0.01), pytest.approx(0.02), pytest.approx(0.03)]


def test_itface_host_30轮耗尽返回0(monkeypatch, capsys):
    frames = [{} for _ in range(30)]
    harness = _patch_host(monkeypatch, frames, esc_results=[0] * 30)

    assert Step_Lib.itface_host(1234) == 0
    assert len(harness.shots) == 30
    assert len(harness.esc_calls) == 30
    assert harness.clicks == []
    assert harness.waits == [1] * 30
    out = capsys.readouterr().out
    assert any("STEP -----" in line and "状态机轮次耗尽" in line for line in out.splitlines())


def test_itface_host_检查中断直接抛出(monkeypatch):
    frames = [{}, {"主界面": 0.0}]
    harness = _patch_host(monkeypatch, frames, esc_results=[0])
    calls = {"n": 0}

    def stop_on_second_check():
        calls["n"] += 1
        if calls["n"] == 2:
            raise TaskStopped()

    monkeypatch.setattr(Step_Lib, "check_stop", stop_on_second_check)

    with pytest.raises(TaskStopped):
        Step_Lib.itface_host(1234)

    assert len(harness.shots) == 1
    assert len(harness.esc_calls) == 1
    assert harness.clicks == []
