# -*- coding: utf-8 -*-
"""育成/寄养素材列表选奉为达摩：脸模板找候选 → 判「育」/「满」/星级 → 取最左合格。

逻辑都在 Task_Jiejieyangcheng 的 judge_damo_card / pick_damo_candidate 里，
只依赖截图与模板匹配两个可替换的原语，所以用合成画面验证「判得对不对、选得对不对」。
"""
import numpy as np
import pytest

from app import Task_Jiejieyangcheng as Task


@pytest.fixture(autouse=True)
def _silence_logs(monkeypatch):
    monkeypatch.setattr(Task, "log_info", lambda *args, **kwargs: None)


def _scene(cards, shape=(1000, 1400, 3)):
    """合成一张素材列表画面：cards 是 [(card_l, card_t, stars, has_man, has_yu), ...]

    :return: (img, [脸模板框, ...])，脸模板框是 [[x0, y0], [x1, y1]]
    """
    img = np.zeros(shape, dtype=np.uint8)
    boxes = []
    for card_l, card_t, stars, has_man, has_yu in cards:
        if has_man:
            # 「满」：左上角金色字（ROI 是 card_t..card_t+62 × card_l..card_l+100）
            img[card_t:card_t + 20, card_l:card_l + 20] = (0, 200, 255)
        if has_yu:
            # 「育」：右侧中部青色字（ROI 是 card_t+70..+190 × card_l+100..+208）
            img[card_t + 70:card_t + 100, card_l + 100:card_l + 130] = (200, 200, 0)
        for i in range(stars):
            # 勾玉槽：卡底 6 个，槽宽 22
            x0 = card_l + 36 + i * 22
            img[card_t + 242:card_t + 268, x0:x0 + 22] = (200, 0, 0)
        bx, by = card_l + 25, card_t + 60
        boxes.append([[bx, by], [bx + 160, by + 145]])
    return img, boxes


@pytest.mark.parametrize("stars", [2, 3])
def test_judge_damo_card_accepts_2_and_3_stars(stars):
    img, boxes = _scene([(100, 700, stars, 0, 0)])

    info = Task.judge_damo_card(img, boxes[0])

    assert info["stars"] == stars
    assert info["gold"] == 0 and info["cyan"] == 0
    assert info["ok"] is True


@pytest.mark.parametrize("stars", [0, 1, 4, 5, 6])
def test_judge_damo_card_rejects_other_stars(stars):
    img, boxes = _scene([(100, 700, stars, 0, 0)])

    info = Task.judge_damo_card(img, boxes[0])

    assert info["stars"] == stars
    assert info["ok"] is False


def test_judge_damo_card_rejects_man_and_yu():
    img, boxes = _scene([(100, 700, 2, 1, 0), (400, 700, 2, 0, 1)])

    man = Task.judge_damo_card(img, boxes[0])
    yu = Task.judge_damo_card(img, boxes[1])

    assert man["gold"] > Task.DAMO_GOLD_MIN and man["ok"] is False
    assert yu["cyan"] > Task.DAMO_CYAN_MIN and yu["ok"] is False


def test_pick_damo_candidate_skips_and_takes_leftmost(monkeypatch):
    cards = [
        (100, 700, 4, 0, 0),   # 4 星 → 跳过
        (400, 700, 2, 0, 1),   # 有「育」→ 跳过
        (700, 700, 3, 0, 0),   # 3 星、干净 → 选它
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

    box, info = Task.pick_damo_candidate("hwnd")

    assert box == boxes[2]
    assert info["stars"] == 3
    assert seen["path"] == Task.DAMO_FACE_PIC
    # 只把素材列表那一段（窗口下部）送去匹配，育成池里的卡不会进来
    assert seen["shape"][0] == img.shape[0] - top


def test_pick_damo_candidate_returns_none_when_nothing_qualified(monkeypatch):
    img, boxes = _scene([(100, 700, 4, 0, 0), (400, 700, 2, 1, 0)])
    top = int(img.shape[0] * Task.DAMO_LIST_TOP)

    def fake_match_all(sub, path, threshold, max_matches=10):
        return [[[b[0][0], b[0][1] - top], [b[1][0], b[1][1] - top]] for b in boxes]

    monkeypatch.setattr(Task, "screenshot_window", lambda hwnd: img)
    monkeypatch.setattr(Task, "match_models_in_image_all", fake_match_all)

    assert Task.pick_damo_candidate("hwnd") == (None, None)
