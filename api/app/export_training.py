"""Reviewed inspections as a COCO dataset for ml/train.py:  python -m app.export_training <new folder>

Run it with the app closed. Uses completed inspections only, with the outlines as people left them. Each vehicle stays
in one split. Boxes confirmed over faces and plates are blurred; photos nobody checked for them are skipped.
"""
import hashlib
import json
import sys
from pathlib import Path

from sqlalchemy import select

from . import storage
from .db import factory
from .detector.base import DAMAGE_TYPES
from .models import DetectionRun, Finding, Inspection, Photo
from .services import images, report


def split(vehicle_id) -> str:
    n = hashlib.sha256(str(vehicle_id).encode()).digest()[0]
    return "test" if n < 26 else "valid" if n < 64 else "train"  # about 10 / 15 / 75 %


def export(target: Path) -> dict[str, int]:
    out = {s: {"images": [], "annotations": [], "categories": [
        {"id": i, "name": t, "supercategory": "none"} for i, t in enumerate(DAMAGE_TYPES)]}
        for s in ("train", "valid", "test")}
    target.mkdir(parents=True)  # refuses to mix with an older export
    for name in out:
        (target / name).mkdir()
    with factory()() as db:
        invented = select(DetectionRun.photo_id).where(DetectionRun.model_name == "mock")
        rows = db.execute(select(Photo, Inspection.vehicle_id).join(Inspection, Inspection.id == Photo.inspection_id)
                          .where(Inspection.status == "completed", Photo.redaction_confirmed_at.is_not(None),
                                 Photo.id.not_in(invented)).order_by(Photo.id)).all()
        for photo, vehicle_id in rows:
            name = split(vehicle_id)
            data, image_id, file = out[name], len(out[name]["images"]), f"{photo.id}.jpg"
            image = report.blur(images.decode(storage.get(photo.storage_key)), photo.redactions)
            (target / name / file).write_bytes(images.encode_jpeg(image))
            data["images"].append({"id": image_id, "file_name": file, "width": photo.width, "height": photo.height})
            for f in db.scalars(select(Finding).where(Finding.photo_id == photo.id,
                                                      Finding.review_status != "deleted")):
                xs, ys = [x * photo.width for x, _ in f.polygon], [y * photo.height for _, y in f.polygon]
                area = abs(sum(xs[i - 1] * ys[i] - xs[i] * ys[i - 1] for i in range(len(xs)))) / 2
                data["annotations"].append({
                    "id": len(data["annotations"]), "image_id": image_id, "iscrowd": 0, "area": area,
                    "category_id": DAMAGE_TYPES.index(f.damage_type),
                    "segmentation": [[v for point in zip(xs, ys) for v in point]],
                    "bbox": [min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)]})
    for name, data in out.items():
        (target / name / "_annotations.coco.json").write_text(json.dumps(data), encoding="utf-8")
    return {name: len(data["images"]) for name, data in out.items()}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    from dev import database

    database()
    print(export(Path(sys.argv[1])))
