# -*- coding: utf-8 -*-
"""基础库边界保护：match_model 的无效搜索区域与 write_image 的后缀编码。

全部用合成图和临时模板，不依赖真实截图、窗口句柄或游戏界面。
"""

import cv2
import numpy as np
import pytest

from libs import Basic_Lib
from libs.Log_Lib import log_context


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


@pytest.fixture(autouse=True)
def _basic_log_context():
    with log_context(task="基础库", account="master"):
        yield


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
        [(-100, -100), (-10, -10)],
        [(40, 40), (40, 40)],
    ],
    ids=["区域比模板矮", "区域比模板窄", "起止点写反", "完全在图外", "负坐标全在图外", "空区域"],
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

    monkeypatch.setattr(Basic_Lib, "_report_shot", fake_record_shot)

    box, score = Basic_Lib.match_model(scene, path, 0.05, False)

    assert (box, score) == (None, 1.0)
    assert len(calls) == 1
    args, kwargs = calls[0]
    assert kwargs == {"offset": None}
    assert len(args) == 6, "无框 miss 不应传坐标参数"
    img_arg, origin, model_arg, shot_score, threshold, hit = args
    assert np.array_equal(img_arg, scene)
    assert origin == "match_model"
    assert model_arg == path
    assert shot_score == 1.0
    assert threshold == 0.05
    assert hit is False


@pytest.mark.parametrize(
    ("search_range", "expected_offset"),
    [
        ([(10, 10), (20, 20)], (10, 10)),
        ([(-30, -20), (15, 20)], (0, 0)),
    ],
    ids=["裁剪起点为正", "起点为负按 0 记录"],
)
def test_match_model_impossible_size_shot_keeps_clip_offset(
    tmp_path, monkeypatch, search_range, expected_offset
):
    """带 search_range 的无有效区域分支也要把裁剪偏移交给截图记录，与正常路径一致。"""
    scene = _make_scene()
    model = scene[12:32, 40:60].copy()  # 20×20
    path = _write_png(tmp_path / "偏移.png", model)
    calls = []

    def fake_record_shot(*args, **kwargs):
        calls.append((args, kwargs))

    monkeypatch.setattr(Basic_Lib, "_report_shot", fake_record_shot)

    box, score = Basic_Lib.match_model(scene, path, 0.05, False, search_range=search_range)

    assert (box, score) == (None, 1.0)
    assert len(calls) == 1
    args, kwargs = calls[0]
    assert kwargs == {"offset": expected_offset}
    assert len(args) == 6, "无框 miss 不应传坐标参数"
    assert args[0].shape == scene.shape
    assert args[1] == "match_model"
    assert args[5] is False


# ------------------------------------------------------------ write_image 按后缀编码


def test_write_image_png_has_png_signature_and_roundtrips_losslessly(tmp_path):
    """.png 必须是真 PNG，并且读回像素与原图完全一致。"""
    frame = _make_scene(seed=7)
    target = tmp_path / "真图.png"

    assert Basic_Lib.write_image(target, frame) is True

    data = target.read_bytes()
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    assert not data.startswith(b"\xff\xd8")
    back = Basic_Lib.read_image(str(target))
    assert back is not None
    assert np.array_equal(back, frame)


def test_write_image_jpg_keeps_original_jpeg_encoding(tmp_path):
    """JPEG 路径的默认质量与自定义质量都仍和旧编码调用逐字节一致。"""
    frame = _make_scene(seed=8)
    default_target = tmp_path / "默认质量.jpg"
    custom_target = tmp_path / "自定义质量.jpg"

    assert Basic_Lib.write_image(default_target, frame) is True
    assert Basic_Lib.write_image(custom_target, frame, quality=63) is True

    assert default_target.read_bytes().startswith(b"\xff\xd8")
    ok, default_buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
    assert ok
    assert default_target.read_bytes() == default_buf.tobytes()
    ok, custom_buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 63])
    assert ok
    assert custom_target.read_bytes() == custom_buf.tobytes()


def test_write_image_supports_jpeg_and_uppercase_png_with_path(tmp_path):
    """兼容 .jpeg、大写 .PNG 与 pathlib.Path 路径。"""
    frame = _make_scene(seed=9)
    jpeg_target = tmp_path / "截图.jpeg"
    png_target = tmp_path / "截图.PNG"

    assert Basic_Lib.write_image(jpeg_target, frame) is True
    assert Basic_Lib.write_image(png_target, frame) is True

    assert jpeg_target.read_bytes().startswith(b"\xff\xd8")
    assert png_target.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    jpeg_back = Basic_Lib.read_image(str(jpeg_target))
    assert jpeg_back is not None and jpeg_back.shape == frame.shape
    assert np.array_equal(Basic_Lib.read_image(str(png_target)), frame)


@pytest.mark.parametrize("name", ["不支持.bmp", "没有后缀"])
def test_write_image_rejects_unsupported_suffix_without_writing(tmp_path, capsys, name):
    """未知后缀和无后缀不写盘，并打印原有风格的失败提示。"""
    target = tmp_path / name
    frame = _make_scene(seed=10)

    assert Basic_Lib.write_image(target, frame) is False

    assert not target.exists()
    output = capsys.readouterr().out
    assert "截图写盘失败:" in output
    assert "不支持的图片后缀:" in output


def test_write_image_missing_directory_still_returns_false(tmp_path, capsys):
    """保留原异常兜底：目录不存在时返回 False，不把异常抛给任务。"""
    target = tmp_path / "不存在目录" / "截图.png"

    assert Basic_Lib.write_image(target, _make_scene(seed=11)) is False
    assert "截图写盘失败:" in capsys.readouterr().out
