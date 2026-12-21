"""MOCK: invents outlines from a hash of the pixels. It does not look for damage."""
import hashlib

import numpy as np

from .base import DAMAGE_TYPES, Detection


class MockDetector:
    name = "mock"
    version = "mock-0"

    def detect(self, image: np.ndarray) -> list[Detection]:
        h = hashlib.sha256(image.tobytes()).digest()
        x, y = 0.15 + h[0] / 255 * 0.5, 0.2 + h[1] / 255 * 0.4
        polygon = [[x, y], [x + 0.18, y + 0.02], [x + 0.15, y + 0.14], [x + 0.02, y + 0.11]]
        return [Detection(DAMAGE_TYPES[h[2] % len(DAMAGE_TYPES)],
                          [[round(a, 4), round(b, 4)] for a, b in polygon],
                          round(0.4 + h[3] / 255 * 0.5, 2))]
