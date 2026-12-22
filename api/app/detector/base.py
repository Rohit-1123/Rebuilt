from dataclasses import dataclass
from typing import Protocol

import numpy as np

DAMAGE_TYPES = ("scratch", "dent", "crack", "broken_glass", "broken_lamp", "tyre_damage",
                "collision_damage")


@dataclass(frozen=True)
class Detection:
    damage_type: str
    polygon: list[list[float]]  # fractions of the image, 0-1
    confidence: float


class Detector(Protocol):
    name: str
    version: str

    def detect(self, image: np.ndarray) -> list[Detection]: ...
