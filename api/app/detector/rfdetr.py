"""RF-DETR segmentation model, exported to ONNX by ml/train.py.

Class names, output names and normalisation come from the metadata rfdetr writes into the file, so a retrained
model needs no code change. Decoding follows rfdetr 1.13 (export/_runtime/decode.py and models/postprocess.py).
"""
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

from .base import DAMAGE_TYPES, Detection

# Common labelling names for the app's damage types.
ALIASES = {"glass_shatter": "broken_glass", "lamp_broken": "broken_lamp", "tire_flat": "tyre_damage",
           "tyre_flat": "tyre_damage", "flat_tire": "tyre_damage", "flat_tyre": "tyre_damage",
           "tire_damage": "tyre_damage",
           "front_end_damage": "collision_damage", "rear_end_damage": "collision_damage",
           "side_impact_damage": "collision_damage"}


def damage_type(name: str) -> str | None:
    key = name.strip().lower().replace(" ", "_").replace("-", "_")
    key = ALIASES.get(key, key)
    return key if key in DAMAGE_TYPES else None


def outline(logits: np.ndarray, width: int, height: int) -> list | None:
    """The largest region of one mask as at most 200 points, in fractions of the image."""
    mask = (cv2.resize(logits, (width, height), interpolation=cv2.INTER_LINEAR) > 0).astype(np.uint8)
    contours = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
    if not contours:
        return None
    contour = max(contours, key=cv2.contourArea)
    step = 0.003 * cv2.arcLength(contour, True)
    points = cv2.approxPolyDP(contour, step, True)
    while len(points) > 200:
        step *= 2
        points = cv2.approxPolyDP(contour, step, True)
    if len(points) < 3:
        return None
    return [[round(float(x) / width, 4), round(float(y) / height, 4)] for x, y in points[:, 0]]


class RFDetrDetector:
    name = "rfdetr"

    def __init__(self, session, version: str, score_min: float):
        self.session, self.version, self.score_min = session, version, score_min
        raw = session.get_modelmeta().custom_metadata_map.get("rfdetr_inference")
        if not raw:
            raise ValueError("The model file has no rfdetr metadata. Export it with ml/train.py.")
        meta = json.loads(raw)
        if meta["task"] != "segment":
            raise ValueError("The model must be a segmentation model.")
        self.meta = meta
        names = meta.get("class_id_to_name") or dict(enumerate(meta["class_names"]))
        # Output slots without a name (background, unused id 0) are never read. So are classes the app
        # does not have, such as the parent class Roboflow adds to its COCO exports.
        self.types = {int(slot): damage_type(n) for slot, n in names.items() if damage_type(n)}
        if not self.types:
            raise ValueError(f"None of the model's classes is a damage type: {list(names.values())}")

    def detect(self, image: np.ndarray) -> list[Detection]:
        meta = self.meta
        _, _, rows, cols = meta["input_shape"]
        pixels = cv2.cvtColor(image, cv2.COLOR_BGR2RGB).astype(np.float32) / 255
        pixels = cv2.resize(pixels, (cols, rows), interpolation=cv2.INTER_LINEAR)
        pixels = (pixels - np.float32(meta["means"])) / np.float32(meta["stds"])
        logits, masks = self.session.run(
            [meta["outputs"]["pred_logits"], meta["outputs"]["pred_masks"]],
            {meta["input_name"]: pixels.transpose(2, 0, 1)[None]})

        slots = list(self.types)
        scores = 1 / (1 + np.exp(-np.clip(logits[0][:, slots], -88, 88)))  # queries x classes
        # ponytail: one class per outline, so a person never reviews the same shape twice.
        best, score = scores.argmax(axis=1), scores.max(axis=1)
        found = []
        for query in np.argsort(-score, kind="stable"):
            if score[query] <= self.score_min:
                break
            polygon = outline(masks[0][query], image.shape[1], image.shape[0])
            if polygon:
                found.append(Detection(self.types[slots[best[query]]], polygon, round(float(score[query]), 2)))
        return found


def load(path: Path, score_min: float) -> RFDetrDetector:
    import onnxruntime

    if not path.is_file():
        raise ValueError(f"No model file at {path}")
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()[:8]
    session = onnxruntime.InferenceSession(str(path), providers=["CPUExecutionProvider"])
    return RFDetrDetector(session, f"rfdetr-{digest}", score_min)
