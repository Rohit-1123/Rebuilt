"""Score a model with the app's own decoder. From api/:

    uv run python ../ml/evaluate.py ../ml/data/run/model.onnx ../ml/data/<name>

A finding counts as right when its outline overlaps a labelled one by half (IoU 0.5). "Any type" ignores the damage
type; "same type" needs it to match. Choose SCORE_MIN on valid, then read test once.
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np

API = Path(__file__).resolve().parent.parent / "api"
sys.path.insert(0, str(API))
from app.detector.rfdetr import load  # noqa: E402


def iou(a: np.ndarray, b: np.ndarray) -> float:
    return (a & b).sum() / max(1, (a | b).sum())


def fill(points: np.ndarray, shape) -> np.ndarray:
    mask = np.zeros(shape, np.uint8)
    cv2.fillPoly(mask, [np.int32(points)], 1)
    return mask.astype(bool)


def tally(photos: list, score_min: float, typed: bool) -> tuple[int, int, int]:
    """(right, false alarms, missed), matching the surest findings first."""
    right = wrong = missed = 0
    for found, truth in photos:
        left = list(truth)
        for score, kind, mask in found:
            if score < score_min:
                continue
            options = [(iou(mask, t[1]), i) for i, t in enumerate(left) if not typed or t[0] == kind]
            best, i = max(options, default=(0, -1))
            if best >= 0.5:
                right += 1
                left.pop(i)
            else:
                wrong += 1
        missed += len(left)
    return right, wrong, missed


def main(model: Path, dataset: Path) -> None:
    detector = load(model, 0.05)
    for split in ("valid", "test"):
        data = json.loads((dataset / split / "_annotations.coco.json").read_text(encoding="utf-8"))
        names = {c["id"]: c["name"] for c in data["categories"]}
        photos = []
        for item in data["images"]:
            image = cv2.imread(str(dataset / split / item["file_name"]))
            shape = image.shape[:2]
            size = np.float32([shape[1], shape[0]])
            found = [(d.confidence, d.damage_type, fill(np.float32(d.polygon) * size, shape))
                     for d in detector.detect(image)]
            truth = [(names[a["category_id"]], fill(np.float32(a["segmentation"][0]).reshape(-1, 2), shape))
                     for a in data["annotations"] if a["image_id"] == item["id"]]
            photos.append((found, truth))
        print(f"\n{split}: {len(photos)} photos\nscore  any type: right wrong missed  F1   | same type: right wrong missed  F1")
        for score in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7):
            cells = []
            for typed in (False, True):
                r, w, m = tally(photos, score, typed)
                cells.append(f"{r:5} {w:5} {m:6}  {2 * r / max(1, 2 * r + w + m):.2f}")
            print(f"{score:.1f}              " + "  |             ".join(cells))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
