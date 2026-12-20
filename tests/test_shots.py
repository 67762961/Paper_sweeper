# -*- coding: utf-8 -*-
"""匹配原语向 RunSession 上报截图事件的集成测试。

使用合成图，不碰游戏窗口。自动截图是否写盘、写哪张、怎样画框，
统一由活动的 RunSession 按 shot_mode 决定；没有会话时原语保持无操作。
"""

import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from libs import Basic_Lib
from libs.Basic_Lib import TaskStopped
from libs.Run_Lib import RunSession


@pytest.fixture(autouse=True)
def _clean_shot_sink():
    previous = Basic_Lib.set_shot_sink(None)
    yield
    Basic_Lib.set_shot_sink(previous)


@pytest.fixture()
def scene_and_template(tmp_path):
    """随机场景 + 原样裁片（必定命中）+ 压暗裁片（差一点点的未命中）。"""
    rng = np.random.default_rng(3)
    scene = rng.integers(0, 60, size=(240, 320, 3), dtype=np.uint8)
    cv2.rectangle(scene, (40, 50), (90, 90), (200, 180, 120), -1)
    patch = scene[50:90, 40:90].copy()

    hit_path = tmp_path / "确定.png"
    ok, buf = cv2.imencode(".png", patch)
    assert ok
    hit_path.write_bytes(buf.tobytes())

    dimmed = np.clip(patch.astype(int) - 40, 0, 255).astype(np.uint8)
    miss_path = tmp_path / "接近.png"
    ok, buf = cv2.imencode(".png", dimmed)
    assert ok
    miss_path.write_bytes(buf.tobytes())

    Basic_Lib.clear_template_cache()
    return scene, str(hit_path), str(miss_path)


def _session(tmp_path, mode):
    return RunSession("script", "shot_test", shot_mode=mode, logs_root=str(tmp_path / "logs"))


def _rows(run):
    lines = Path(run.index_path).read_text(encoding="utf-8").splitlines()
    return [line.split("\t") for line in lines[1:] if line]


def _shots(run):
    return sorted(Path(run.run_dir).glob("*.jpg"))


def test_off档不保存自动图但照常出报告(tmp_path, scene_and_template):
    scene, hit, miss = scene_and_template
    with _session(tmp_path, "off") as run:
        Basic_Lib.match_model(scene, hit, 0.05, False)
        Basic_Lib.match_model(scene, miss, 0.05, False)

    assert _rows(run) == []
    assert _shots(run) == []
    meta = json.loads(Path(run.meta_path).read_text(encoding="utf-8"))
    assert meta["shot_count"] == 0
    assert Path(run.report_path).is_file()


def test_all档_match_model_命中与未命中各一张(tmp_path, scene_and_template):
    scene, hit, miss = scene_and_template
    with _session(tmp_path, "all") as run:
        Basic_Lib.match_model(scene, hit, 0.05, False)
        Basic_Lib.match_model(scene, miss, 0.05, False)

    rows = _rows(run)
    assert len(rows) == 2
    assert [row[2] for row in rows] == ["hit", "miss"]
    assert all(row[3] == "match_model" for row in rows)
    assert all(row[6] == "0.05" for row in rows)
    assert float(rows[1][5]) > 0.05, "未命中那张的得分必须真高过阈值"
    assert len(_shots(run)) == 2


def test_miss档只存未命中(tmp_path, scene_and_template):
    scene, hit, miss = scene_and_template
    with _session(tmp_path, "miss") as run:
        Basic_Lib.match_model(scene, hit, 0.05, False)
        Basic_Lib.match_model(scene, miss, 0.05, False)

    rows = _rows(run)
    assert len(rows) == 1
    assert rows[0][2] == "miss"
    assert len(_shots(run)) == 1


def test_models_in_image_未命中记最像的分数(tmp_path, scene_and_template):
    scene, _hit, miss = scene_and_template
    with _session(tmp_path, "all") as run:
        assert Basic_Lib.match_models_in_image(scene, [("确定", miss)], 0.05) == []

    cols = _rows(run)[0]
    assert cols[2] == "miss"
    assert cols[3] == "models_in_image"
    assert cols[4] == "确定"
    assert 0.05 < float(cols[5]) < 1.0, "应记下最像那张的真实分数"


def test_models_in_image_命中时记真实分数(tmp_path, scene_and_template):
    scene, _hit, near = scene_and_template
    with _session(tmp_path, "all") as run:
        assert Basic_Lib.match_models_in_image(scene, [("接近", near)], 0.2) != []

    cols = _rows(run)[0]
    assert cols[2] == "hit"
    assert 0.05 < float(cols[5]) < 0.2


def test_一次原语调用只出一张图(tmp_path, scene_and_template):
    scene, hit, _miss = scene_and_template
    with _session(tmp_path, "all") as run:
        Basic_Lib.match_models_in_image(scene, [("A", hit), ("B", hit)], 0.05)

    assert len(_rows(run)) == 1
    assert len(_shots(run)) == 1


def test_models_all_存的是没涂黑的原始帧(tmp_path, scene_and_template):
    scene, hit, _miss = scene_and_template
    scene = scene.copy()
    scene[150:190, 40:90] = scene[50:90, 40:90]
    with _session(tmp_path, "all") as run:
        results = Basic_Lib.match_models_in_image_all(scene, hit, 0.05)
        assert len(results) >= 2

    rows = _rows(run)
    assert len(rows) == 1
    assert rows[0][3] == "models_all"
    shot = Basic_Lib.read_image(str(_shots(run)[0]))
    assert shot[70, 65].max() > 100, "命中区域不该是黑的"
    assert shot[170, 65].max() > 100, "第二个命中区域同样不该被涂黑"


def test_models_rows_把所有命中行画在一起(tmp_path, scene_and_template):
    scene, hit, _miss = scene_and_template
    scene = scene.copy()
    scene[150:190, 40:90] = scene[50:90, 40:90]
    with _session(tmp_path, "all") as run:
        results = Basic_Lib.match_models_rows(scene, [("确定", hit)], 0.05)
        assert len(results) >= 2

    shot = Basic_Lib.read_image(str(_shots(run)[0]))
    red = ((shot[:, :, 2] > 200) & (shot[:, :, 0] < 60) & (shot[:, :, 1] < 60))
    ys = np.where(red.any(axis=1))[0]
    assert len(ys) > 0
    assert ys.min() < 120 and ys.max() > 120, "上下两行的框都要画上"


def test_models_rows_记下裁剪偏移(tmp_path, scene_and_template):
    scene, hit, _miss = scene_and_template
    with _session(tmp_path, "all") as run:
        Basic_Lib.match_models_rows(scene[40:140, 30:150], [("确定", hit)], 0.05,
                                    origin_offset=(30, 40))

    cols = _rows(run)[0]
    assert cols[8] == "30,40"
    shot = Basic_Lib.read_image(str(_shots(run)[0]))
    assert shot.shape[0:2] == (100, 120)


def test_models_rows_不传偏移时记横线(tmp_path, scene_and_template):
    scene, hit, _miss = scene_and_template
    with _session(tmp_path, "all") as run:
        Basic_Lib.match_models_rows(scene, [("确定", hit)], 0.05)

    assert _rows(run)[0][8] == "-"


def test_会话结束后恢复上一个接收器(tmp_path):
    before = Basic_Lib.get_shot_sink()
    with _session(tmp_path, "all"):
        assert Basic_Lib.get_shot_sink() is not before
    assert Basic_Lib.get_shot_sink() is before


def test_没有会话时上报是无操作():
    assert Basic_Lib.get_shot_sink() is None
    Basic_Lib._report_shot(
        np.zeros((20, 30, 3), dtype=np.uint8), "match_model", "x.png", 0.3, 0.05, True
    )


def test_接收器的TaskStopped不能被吞掉():
    def raising(*args, **kwargs):
        raise TaskStopped()

    previous = Basic_Lib.set_shot_sink(raising)
    try:
        with pytest.raises(TaskStopped):
            Basic_Lib._report_shot(
                np.zeros((20, 30, 3), dtype=np.uint8), "match_model", "x.png", 0.3, 0.05, True
            )
    finally:
        Basic_Lib.set_shot_sink(previous)


def test_GUI完整运行按shot_mode决定是否保存自动图(tmp_path, monkeypatch, scene_and_template):
    from app import main

    scene, hit, _miss = scene_and_template

    class MatchTask:
        key = "match"
        title = "匹配测试"

        def entry(self):
            box, _score = Basic_Lib.match_model(scene, hit, 0.05, False)
            assert box is not None

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(main, "TASK_REGISTRY", (MatchTask(),))
    monkeypatch.setattr(main, "read_task_switches", lambda: {})
    monkeypatch.setattr(main, "check_stop", lambda: None)

    assert main.Full_operation(shot_mode="off") == {
        "stopped": False,
        "executed": 1,
        "skipped": 0,
    }
    off_metas = list((tmp_path / "logs").rglob("run.json"))
    assert len(off_metas) == 1
    off_meta = json.loads(off_metas[0].read_text(encoding="utf-8"))
    assert off_meta["outcome"] == "completed"
    assert off_meta["shot_count"] == 0
    assert (off_metas[0].parent / "index.md").is_file()
    assert not list((tmp_path / "logs").rglob("*.jpg"))

    assert main.Full_operation(shot_mode="all") == {
        "stopped": False,
        "executed": 1,
        "skipped": 0,
    }
    all_metas = list((tmp_path / "logs").rglob("run.json"))
    new_metas = [path for path in all_metas if path not in off_metas]
    assert len(new_metas) == 1
    all_meta = json.loads(new_metas[0].read_text(encoding="utf-8"))
    assert all_meta["outcome"] == "completed"
    assert all_meta["shot_count"] == 1
    assert len(list(new_metas[0].parent.glob("*.jpg"))) == 1
