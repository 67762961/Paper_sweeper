# -*- coding: utf-8 -*-
"""N 卡兜底：用「两颗亮勾玉」当锚点找 N 卡 → 判 2 星、无「育」无「满」→ 取最左合格。

逻辑都在 Task_Jiejieyangcheng 的 judge_ncard / pick_ncard_candidate / pick_ncard_fallback 里，
只依赖截图与模板匹配两个可替换的原语，所以用合成画面验证「判得对不对、选得对不对」。
"""
import numpy as np
import pytest

from app import Task_Jiejieyangcheng as Task


@pytest.fixture(autouse=True)
def _silence_logs(monkeypatch):
    monkeypatch.setattr(Task, "log_info", lambda *args, **kwargs: None)


def _scene(cards, shape=(1000, 1400, 3)):
    """合成一张 N 卡列表画面：cards 是 [(ax, ay, stars, has_man, has_yu), ...]

    锚点是「两颗亮勾玉」模板框 [[ax, ay], [ax+62, ay+38]]；
    卡是叠着的，只画露出来的前 3 个勾玉槽。
    """
    img = np.zeros(shape, dtype=np.uint8)
    boxes = []
    for ax, ay, stars, has_man, has_yu in cards:
        for i in range(min(stars, 3)):
            x0 = ax + 5 + i * 22
            img[ay + 8:ay + 34, x0:x0 + 18] = (200, 0, 0)
        if has_man:
            # 「满」：真机位置，锚点 −236..−208 × −9..23 的左上角金色字
            img[ay - 236:ay - 208, ax - 9:ax + 23] = (0, 200, 255)
        if has_yu:
            # 「育」：锚点 −129..−30 × 70..165 的右侧中部青色字
            img[ay - 129:ay - 99, ax + 70:ax + 100] = (200, 200, 0)
        boxes.append([[ax, ay], [ax + 62, ay + 38]])
    return img, boxes


def test_judge_ncard_accepts_clean_two_star():
    img, boxes = _scene([(100, 700, 2, 0, 0)])

    info = Task.judge_ncard(img, boxes[0])

    assert info == {"stars": 2, "gold": 0, "cyan": 0, "ok": True}


@pytest.mark.parametrize("stars", [0, 1, 3])
def test_judge_ncard_rejects_other_stars(stars):
    img, boxes = _scene([(100, 700, stars, 0, 0)])

    info = Task.judge_ncard(img, boxes[0])

    assert info["stars"] == stars
    assert info["ok"] is False


def test_judge_ncard_rejects_man_and_yu():
    img, boxes = _scene([(100, 700, 2, 1, 0), (400, 700, 2, 0, 1)])

    man = Task.judge_ncard(img, boxes[0])
    yu = Task.judge_ncard(img, boxes[1])

    assert man["gold"] > Task.NCARD_GOLD_MIN and man["ok"] is False
    assert yu["cyan"] > Task.NCARD_CYAN_MIN and yu["ok"] is False


def test_judge_ncard_ignores_gold_outside_tight_roi():
    """旧的大 ROI 会扫到卡框金光，把真·2 星无满卡误判成「满」；收窄后要放行"""
    img, boxes = _scene([(100, 700, 2, 0, 0)])
    img[700 - 239:700 - 205, 100 - 33:100 - 20] = (0, 200, 255)  # 新 ROI 之外、旧 ROI 之内

    info = Task.judge_ncard(img, boxes[0])

    assert info["gold"] == 0 and info["ok"] is True


def test_judge_ncard_rejects_shifted_anchor_on_six_star_row():
    """6 星行末两个亮槽 + 后面一格暗槽也凑得出「亮亮暗」，偏移锚点不能算 2 星"""
    img, boxes = _scene([(100, 700, 2, 0, 0)])
    img[700 + 8:700 + 34, 100 + 5 - 22:100 + 23 - 22] = (200, 0, 0)  # 锚点左边再补一个亮槽

    info = Task.judge_ncard(img, boxes[0])

    assert info["ok"] is False


def test_pick_ncard_candidate_skips_and_takes_leftmost(monkeypatch):
    cards = [
        (100, 700, 3, 0, 0),   # 3 星 → 跳过
        (400, 700, 2, 0, 1),   # 有「育」→ 跳过
        (700, 700, 2, 0, 0),   # 2 星、干净 → 选它
        (1000, 700, 2, 0, 0),  # 也合格，但在它右边 → 不选
    ]
    img, boxes = _scene(cards)
    top = int(img.shape[0] * Task.DAMO_LIST_TOP)
    seen = {}

    def fake_match_all(sub, path, threshold, max_matches=10):
        seen["shape"] = sub.shape
        seen["path"] = path
        # 故意打乱顺序（右→左），并把坐标换成相对下半张图的
        return [[[b[0][0], b[0][1] - top], [b[1][0], b[1][1] - top]] for b in reversed(boxes)]

    monkeypatch.setattr(Task, "screenshot_window", lambda hwnd: img)
    monkeypatch.setattr(Task, "match_models_in_image_all", fake_match_all)

    box, info = Task.pick_ncard_candidate("hwnd")

    assert box == boxes[2]
    assert info["stars"] == 2
    assert seen["path"] == Task.NCARD_BAR_PIC
    # 只把素材列表那一段（窗口下部）送去匹配，育成池里的卡不会进来
    assert seen["shape"][0] == img.shape[0] - top


def test_pick_ncard_candidate_returns_none_when_nothing_qualified(monkeypatch):
    img, boxes = _scene([(100, 700, 3, 0, 0), (400, 700, 2, 1, 0)])
    top = int(img.shape[0] * Task.DAMO_LIST_TOP)

    def fake_match_all(sub, path, threshold, max_matches=10):
        return [[[b[0][0], b[0][1] - top], [b[1][0], b[1][1] - top]] for b in boxes]

    monkeypatch.setattr(Task, "screenshot_window", lambda hwnd: img)
    monkeypatch.setattr(Task, "match_models_in_image_all", fake_match_all)

    assert Task.pick_ncard_candidate("hwnd") == (None, None)


def _patch_fallback_io(monkeypatch):
    """把 pick_ncard_fallback 依赖的界面原语都桩掉，返回记录用的容器。"""
    trace = {"clicked": [], "matched": [], "scrolls": 0, "moves": 0}

    def fake_click_window(hwnd, path, *args, **kwargs):
        trace["clicked"].append(path)
        return True

    def fake_scroll(hwnd, notches):
        trace["scrolls"] += 1

    def fake_find_match(hwnd, path, *args, **kwargs):
        trace["matched"].append(path)
        return ([0, 0, 1, 1], 0.99)

    monkeypatch.setattr(Task, "find_and_click_window", fake_click_window)
    monkeypatch.setattr(Task, "wait_and_dismiss", lambda *args: None)
    monkeypatch.setattr(Task, "move_to_range", lambda *args: None)
    monkeypatch.setattr(Task, "scroll_wheel", fake_scroll)
    monkeypatch.setattr(Task, "find_match_in_window", fake_find_match)
    return trace


def test_pick_ncard_fallback_clicks_su_then_n_icon_and_scans(monkeypatch):
    trace = _patch_fallback_io(monkeypatch)
    picked_box = [[30, 700], [92, 738]]
    scans = 0

    def pick(hwnd):
        nonlocal scans
        scans += 1
        if scans == 2:
            return (picked_box, {"stars": 2})
        return (None, None)

    monkeypatch.setattr(Task, "pick_ncard_candidate", pick)

    assert Task.pick_ncard_fallback("hwnd") == (picked_box, {"stars": 2})
    # 先点左下角筛选按钮（素材态）→ 再点 N 图标 → 才进 N 卡列表
    assert trace["clicked"][0].endswith("素材按钮.png")
    assert trace["clicked"][1] == Task.NCARD_ICON_PIC
    assert scans == 2
    assert trace["scrolls"] == 1
    # 翻页锚点用两颗亮勾玉，不再用「育」字角标
    assert trace["matched"] == ["./pic/guild/素材按钮.png", "./pic/guild/翻页锚点.png"]


def test_pick_ncard_fallback_returns_none_when_filter_button_missing(monkeypatch):
    """左下角筛选按钮（素材、全部）都找不到 → 直接返回 None，不去找 N 图标。"""
    trace = _patch_fallback_io(monkeypatch)

    def fake_find_match(hwnd, path, *args, **kwargs):
        trace["matched"].append(path)
        return (None, 0.343)

    monkeypatch.setattr(Task, "find_match_in_window", fake_find_match)
    scans = 0

    def pick(hwnd):
        nonlocal scans
        scans += 1
        return (None, None)

    monkeypatch.setattr(Task, "pick_ncard_candidate", pick)

    assert Task.pick_ncard_fallback("hwnd") == (None, None)
    assert scans == 0
    assert trace["clicked"] == []
    assert trace["matched"] == ["./pic/guild/素材按钮.png", "./pic/guild/全部.png"]


def test_pick_ncard_fallback_clicks_all_when_filter_is_all(monkeypatch):
    """已开启 N 卡保护后重新进入育成：筛选按钮是「全部」，也能切到 N 卡列表。"""
    trace = _patch_fallback_io(monkeypatch)

    def fake_find_match(hwnd, path, *args, **kwargs):
        trace["matched"].append(path)
        if path.endswith("素材按钮.png"):
            return (None, 0.343)
        return ([0, 0, 1, 1], 0.99)

    monkeypatch.setattr(Task, "find_match_in_window", fake_find_match)
    picked_box = [[30, 700], [92, 738]]
    scans = 0

    def pick(hwnd):
        nonlocal scans
        scans += 1
        return (picked_box, {"stars": 2})

    monkeypatch.setattr(Task, "pick_ncard_candidate", pick)

    assert Task.pick_ncard_fallback("hwnd") == (picked_box, {"stars": 2})
    assert trace["clicked"] == ["./pic/guild/全部.png", Task.NCARD_ICON_PIC]
    assert trace["matched"] == ["./pic/guild/素材按钮.png", "./pic/guild/全部.png"]
    assert scans == 1


def test_pick_ncard_fallback_returns_none_when_n_icon_missing(monkeypatch):
    trace = _patch_fallback_io(monkeypatch)
    monkeypatch.setattr(
        Task, "find_and_click_window",
        lambda hwnd, path, *a, **k: trace["clicked"].append(path) or not path.endswith("N卡.png"),
    )
    scans = 0

    def pick(hwnd):
        nonlocal scans
        scans += 1
        return (None, None)

    monkeypatch.setattr(Task, "pick_ncard_candidate", pick)

    assert Task.pick_ncard_fallback("hwnd") == (None, None)
    assert scans == 0


def test_pick_ncard_fallback_gives_up_after_ten_rounds(monkeypatch):
    trace = _patch_fallback_io(monkeypatch)
    scans = 0

    def pick(hwnd):
        nonlocal scans
        scans += 1
        return (None, None)

    monkeypatch.setattr(Task, "pick_ncard_candidate", pick)

    assert Task.pick_ncard_fallback("hwnd") == (None, None)
    assert scans == 10
    assert trace["scrolls"] == 10
