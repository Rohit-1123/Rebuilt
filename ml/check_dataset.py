"""Check a COCO segmentation export before training:  python ml/check_dataset.py ml/data/<export>"""
import json
import sys
from collections import Counter
from pathlib import Path

TYPES = ("scratch", "dent", "crack", "broken_glass", "broken_lamp", "tyre_damage", "collision_damage")
ALIASES = {"glass_shatter": "broken_glass", "lamp_broken": "broken_lamp", "tire_flat": "tyre_damage",
           "tyre_flat": "tyre_damage", "flat_tire": "tyre_damage", "flat_tyre": "tyre_damage",
           "tire_damage": "tyre_damage",
           "front_end_damage": "collision_damage", "rear_end_damage": "collision_damage",
           "side_impact_damage": "collision_damage"}  # keep in step with api/app/detector/rfdetr.py


def damage_type(name: str) -> str | None:
    key = name.strip().lower().replace(" ", "_").replace("-", "_")
    key = ALIASES.get(key, key)
    return key if key in TYPES else None


def check(root: Path) -> tuple[list[str], dict]:
    """Returns (problems, {split: {damage type: count}})."""
    problems, counts, seen = [], {}, {}
    for split in ("train", "valid", "test"):
        file = root / split / "_annotations.coco.json"
        if not file.is_file():
            if split != "test":
                problems.append(f"missing {split}/_annotations.coco.json")
            continue
        data = json.loads(file.read_text(encoding="utf-8"))
        names = {c["id"]: c["name"] for c in data["categories"]}
        used = Counter(a["category_id"] for a in data["annotations"])
        for id_ in used:
            if not damage_type(names[id_]):
                problems.append(f"{split}: class '{names[id_]}' is not one of the app's damage types")
        if boxes := sum(1 for a in data["annotations"] if not a.get("segmentation")):
            problems.append(f"{split}: {boxes} annotations have no outline (boxes only)")
        for image in data["images"]:
            if not (root / split / image["file_name"]).is_file():
                problems.append(f"{split}: missing image {image['file_name']}")
            # Roboflow names augmented copies <original>.rf.<hash>.jpg; a copy in two splits inflates scores.
            original = image["file_name"].split(".rf.")[0]
            if seen.setdefault(original, split) != split:
                problems.append(f"{original} is in both {seen[original]} and {split}")
        counts[split] = Counter({damage_type(names[i]): n for i, n in used.items() if damage_type(names[i])})
    if "train" in counts:
        problems += [f"train has no examples of {t}" for t in TYPES if not counts["train"][t]]
    return problems, counts


if __name__ == "__main__":
    found, totals = check(Path(sys.argv[1]))
    for split, per_type in totals.items():
        print(split, dict(per_type))
    print("\n".join(found[:40]) or "No problems found.")
    sys.exit(1 if found else 0)
