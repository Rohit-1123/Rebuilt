"""The RF-DETR decoding, against a stand-in for the ONNX session."""
import json
from types import SimpleNamespace

import numpy as np
import pytest

from app.config import settings
from app.detector import BUNDLED, get_detector
from app.detector.rfdetr import RFDetrDetector

META = {"task": "segment", "input_shape": [1, 3, 8, 8], "input_name": "input", "means": [0.5] * 3,
        "stds": [0.5] * 3, "class_names": ["damage", "dent", "glass shatter"],
        "outputs": {"pred_boxes": "dets", "pred_logits": "labels", "pred_masks": "masks"},
        "class_id_to_name": {"0": "damage", "1": "dent", "2": "glass shatter"}}


class Session:
    def __init__(self, meta):
        self.meta = meta

    def get_modelmeta(self):
        return SimpleNamespace(custom_metadata_map={"rfdetr_inference": json.dumps(self.meta)})

    def run(self, outputs, feed):
        assert outputs == ["labels", "masks"]
        assert feed["input"].shape == (1, 3, 8, 8) and np.allclose(feed["input"][0, :, 0, 0], [-1, -1, 1])
        logits = np.full((1, 3, 4), -9.0)
        logits[0, 0, 2] = 3  # glass, confident
        logits[0, 1, 1] = 1  # dent, less so
        logits[0, 2, 3] = 9  # the background slot must be ignored
        logits[0, 2, 0] = 9  # and so must a class the app does not have
        masks = np.full((1, 3, 10, 10), -5.0, np.float32)
        masks[0, 0, 0:5, 0:5] = 5  # top left quarter
        masks[0, 1, 5:, 5:] = 5  # bottom right quarter
        masks[0, 2] = 5
        return logits, masks


def test_decodes_classes_scores_and_outlines():
    image = np.zeros((100, 200, 3), np.uint8)
    image[:] = (255, 0, 0)  # blue in BGR, so the last RGB channel is high
    found = RFDetrDetector(Session(META), "v", 0.5).detect(image)
    assert [(d.damage_type, d.confidence) for d in found] == [("broken_glass", 0.95), ("dent", 0.73)]
    xs, ys = zip(*found[0].polygon)
    assert max(xs) == pytest.approx(0.5, abs=0.03) and max(ys) == pytest.approx(0.5, abs=0.05) and min(xs) == 0
    xs, ys = zip(*found[1].polygon)
    assert min(xs) == pytest.approx(0.5, abs=0.03) and max(ys) == pytest.approx(0.99, abs=0.02)


def test_refuses_a_model_with_no_damage_classes():
    with pytest.raises(ValueError, match="damage type"):
        RFDetrDetector(Session(META | {"class_id_to_name": {"0": "person"}}), "v", 0.5)


def test_without_a_model_nothing_is_invented(monkeypatch, tmp_path):
    monkeypatch.setattr(settings(), "detector", "")
    monkeypatch.setattr(settings(), "model_path", tmp_path / "missing.onnx")
    assert get_detector().name == "none"
    pointer = tmp_path / "pointer.onnx"
    pointer.write_text("version https://git-lfs.github.com/spec/v1")
    monkeypatch.setattr(settings(), "model_path", pointer)
    assert get_detector().name == "none" and get_detector().detect(np.zeros((8, 8, 3), np.uint8)) == []


def test_the_bundled_model_loads_and_runs(monkeypatch):
    if BUNDLED.stat().st_size < 1000:
        pytest.skip("model not fetched: run git lfs pull")
    monkeypatch.setattr(settings(), "detector", "")
    monkeypatch.setattr(settings(), "model_path", BUNDLED)
    detector = get_detector()
    assert detector.name == "rfdetr" and set(detector.types.values()) >= {"collision_damage", "dent", "scratch"}
    assert detector.detect(np.zeros((700, 900, 3), np.uint8)) == []
