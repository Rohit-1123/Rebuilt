"""Rewrite a Roboflow COCO export with the app's damage types:  python ml/prepare.py <export> ml/data/<name>

Classes that mean the same thing are merged, unknown ones are dropped, and so are photos left without an outline:
in a damage dataset those are unlabelled damage, not undamaged cars.
"""
import json
import shutil
import sys
from pathlib import Path

from check_dataset import TYPES, check, damage_type


def prepare(source: Path, target: Path) -> None:
    splits = {s: json.loads((source / s / "_annotations.coco.json").read_text(encoding="utf-8"))
              for s in ("train", "valid", "test") if (source / s).is_dir()}
    present = {damage_type(c["name"]) for d in splits.values() for c in d["categories"]}
    ids = {t: i for i, t in enumerate(t for t in TYPES if t in present)}
    for split, data in splits.items():
        names = {c["id"]: damage_type(c["name"]) for c in data["categories"]}
        kept = [a | {"category_id": ids[names[a["category_id"]]]} for a in data["annotations"]
                if names[a["category_id"]] and a.get("segmentation")]
        used = {a["image_id"] for a in kept}
        images = [i for i in data["images"] if i["id"] in used]
        (target / split).mkdir(parents=True, exist_ok=True)
        for image in images:
            shutil.copy(source / split / image["file_name"], target / split)
        out = data | {"images": images, "annotations": kept,
                      "categories": [{"id": i, "name": t, "supercategory": "none"} for t, i in ids.items()]}
        (target / split / "_annotations.coco.json").write_text(json.dumps(out), encoding="utf-8")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
    found, totals = check(Path(sys.argv[2]))
    for split, per_type in totals.items():
        print(split, dict(per_type))
    print("\n".join(found) or "No problems found.")
