from functools import lru_cache
from pathlib import Path

from ..config import DATA, settings
from .base import DAMAGE_TYPES, Detection, Detector
from . import rfdetr
from .mock import MockDetector


class NoModel:
    """No trained model: find nothing, and people mark the damage by hand."""
    name = version = "none"

    def detect(self, image):
        return []


BUNDLED = Path(__file__).with_name("model.onnx")
_load = lru_cache(maxsize=1)(rfdetr.load)  # reading the model takes seconds; do it once


def get_detector() -> Detector:
    """The trained model if its file is there. The mock only when DETECTOR=mock asks for it."""
    s = settings()
    path = s.model_path or next((p for p in (DATA / "model.onnx", BUNDLED) if p.is_file()), BUNDLED)
    # Without Git LFS, a checkout holds a pointer of about 130 bytes instead of the model.
    usable = path.is_file() and path.stat().st_size > 1000
    name = s.detector or ("rfdetr" if usable else "none")
    if name == "none":
        return NoModel()
    if name == "mock":
        return MockDetector()
    if name == "rfdetr":
        return _load(path, s.score_min)
    raise ValueError(f"unknown detector: {name}")
