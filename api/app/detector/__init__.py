from ..config import settings
from .base import DAMAGE_TYPES, Detection, Detector
from .mock import MockDetector


def get_detector() -> Detector:
    # A trained RF-DETR adapter is added here once a model exists.
    if settings().detector == "mock":
        return MockDetector()
    raise ValueError(f"unknown detector: {settings().detector}")
