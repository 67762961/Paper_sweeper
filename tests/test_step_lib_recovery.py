# -*- coding: utf-8 -*-
"""Step_Lib 卷轴返回值的纯逻辑用例（假匹配，不碰真实窗口）。"""

from types import SimpleNamespace

from libs import Step_Lib

SCROLL = "./pic/courtyard/式神录.png"
HIT = ([(0, 0), (10, 10)], 0.99)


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
