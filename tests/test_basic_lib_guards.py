# -*- coding: utf-8 -*-
"""基础库边界保护：match_model 的无效搜索区域。

全部用合成图和临时模板，不依赖真实截图、窗口句柄或游戏界面。
"""

import cv2
import numpy as np
import pytest

from libs import Basic_Lib


def _make_scene(seed=0):
    """造一张有纹理的背景，让正常模板匹配有唯一解。"""
    rng = np.random.default_rng(seed)
    scene = rng.integers(0, 256, size=(80, 100, 3), dtype=np.uint8)
    cv2.rectangle(scene, (10, 12), (33, 31), (240, 120, 30), -1)
    return scene


def _write_png(path, img):
    """把合成图写成 PNG 模板并返回字符串路径。"""
    ok, buf = cv2.imencode(".png", img)
    assert ok
    path.write_bytes(buf.tobytes())
    return str(path)


@pytest.fixture(autouse=True)
def _reset_template_cache():
    Basic_Lib.reset_stop()
    Basic_Lib.clear_template_cache()
    yield
    Basic_Lib.clear_template_cache()
    Basic_Lib.reset_stop()


# ------------------------------------------------------------ match_model 尺寸保护


@pytest.mark.parametrize(
    ("scene_shape", "template_shape"),
    [((30, 80, 3), (50, 20, 3)), ((80, 30, 3), (20, 50, 3))],
    ids=["整图比模板矮", "整图比模板窄"],
)
def test_match_model_whole_image_too_small_returns_miss(tmp_path, scene_shape, template_shape):
    """整张图装不下模板时返回未命中，不能把不可能尺寸交给 OpenCV。"""
    scene = _make_scene()[:scene_shape[0], :scene_shape[1]].copy()
    model = np.full(template_shape, 128, dtype=np.uint8)
    path = _write_png(tmp_path / "过小.png", model)

    box, score = Basic_Lib.match_model(scene, path, 0.05, False)

    assert box is None
    assert score == 1.0
    assert isinstance(score, float)


@pytest.mark.parametrize(
    "search_range",
    [
        [(10, 10), (50, 25)],
        [(10, 10), (25, 70)],
        [(80, 60), (20, 20)],
        [(200, 200), (250, 250)],
        [(40, 40), (40, 40)],
    ],
    ids=["区域比模板矮", "区域比模板窄", "起止点写反", "完全在图外", "空区域"],
)
def test_match_model_clipped_region_too_small_returns_miss(tmp_path, search_range):
    """整图够大但裁剪区域装不下模板时，同样按未命中处理。"""
    scene = _make_scene()
    model = scene[12:32, 40:60].copy()  # 20×20
    path = _write_png(tmp_path / "模板.png", model)

    box, score = Basic_Lib.match_model(scene, path, 0.05, False, search_range=search_range)

    assert box is None
    assert score == 1.0
    assert isinstance(score, float)


def test_match_model_equal_size_region_still_matches(tmp_path):
    """正边界：模板刚好等于裁剪区域大小，仍然可以命中。"""
    scene = _make_scene()
    model = scene[20:40, 30:50].copy()
    path = _write_png(tmp_path / "等大.png", model)

    box, score = Basic_Lib.match_model(
        scene, path, 0.05, False, search_range=[(30, 20), (50, 40)]
    )

    assert box == [(30, 20), (50, 40)]
    assert score <= 0.05
    assert isinstance(score, float)


def test_match_model_normal_search_range_still_matches(tmp_path):
    """正常尺寸的 search_range 命中坐标、阈值和得分类型都不变。"""
    scene = _make_scene()
    model = scene[12:32, 40:60].copy()
    path = _write_png(tmp_path / "正常.png", model)

    box, score = Basic_Lib.match_model(
        scene, path, 0.05, False, search_range=[(35, 5), (70, 40)]
    )

    assert box == [(40, 12), (60, 32)]
    assert score <= 0.05
    assert isinstance(score, float)


def test_match_model_whole_image_normal_hit_still_works(tmp_path):
    """不传 search_range 的正常全图匹配路径保持原样。"""
    scene = _make_scene()
    model = scene[12:32, 40:60].copy()
    path = _write_png(tmp_path / "全图.png", model)

    box, score = Basic_Lib.match_model(scene, path, 0.05, False)

    assert box == [(40, 12), (60, 32)]
    assert score <= 0.05


def test_match_model_missing_template_still_raises(tmp_path):
    """尺寸保护不能吞掉模板文件缺失错误。"""
    scene = np.zeros((10, 10, 3), dtype=np.uint8)
    missing = str(tmp_path / "不存在.png")

    with pytest.raises((ValueError, FileNotFoundError)):
        Basic_Lib.match_model(scene, missing, 0.05, False)


def test_match_model_impossible_size_records_boxless_miss_shot(tmp_path, monkeypatch):
    """无有效区域的分支也要按调试约定留一张无框 miss 截图记录。"""
    scene = _make_scene()[:30, :30].copy()
    model = np.full((50, 50, 3), 128, dtype=np.uint8)
    path = _write_png(tmp_path / "miss.png", model)
    calls = []

    def fake_record_shot(*args, **kwargs):
        calls.append((args, kwargs))

    monkeypatch.setattr(Basic_Lib, "_record_shot", fake_record_shot)

    box, score = Basic_Lib.match_model(scene, path, 0.05, False)

    assert (box, score) == (None, 1.0)
    assert len(calls) == 1
    args, kwargs = calls[0]
    assert kwargs == {}
    assert len(args) == 6, "无框 miss 不应传坐标参数"
    img_arg, origin, model_arg, shot_score, threshold, hit = args
    assert np.array_equal(img_arg, scene)
    assert origin == "match_model"
    assert model_arg == path
    assert shot_score == 1.0
    assert threshold == 0.05
    assert hit is False
