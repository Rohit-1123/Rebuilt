"""Drawn test photos with known damage. Run from api/:  uv run python ../samples/make.py

These are drawings, not photographs: they exercise the app, and say nothing about real damage detection.
truth.json holds each damage outline as fractions of the image.
"""
import json
import struct
from pathlib import Path

import cv2
import numpy as np

OUT = Path(__file__).resolve().parent
W, H = 1600, 1200
RED, DARK, GLASS = (40, 40, 185), (35, 35, 35), (150, 120, 90)


def pts(*p):
    return np.array(p, np.int32)


def scene(seed):
    """A textured wall and ground, so the two visits have something to line up on."""
    rng = np.random.default_rng(seed)
    image = np.full((H, W, 3), (170, 180, 185), np.uint8)
    for y in range(0, 700, 70):
        for x in range(-70 * (y // 70 % 2), W, 150):
            shade = int(rng.integers(-35, 35))
            cv2.rectangle(image, (x + 4, y + 4), (x + 146, y + 66), (110 + shade, 130 + shade, 160 + shade), -1)
    image[700:] = (105, 105, 105)
    for _ in range(2500):
        x, y, g = int(rng.integers(0, W)), int(rng.integers(700, H)), int(rng.integers(50, 190))
        cv2.circle(image, (x, y), int(rng.integers(2, 7)), (g, g, g), -1)
    return image


def wheel(image, x, y):
    cv2.circle(image, (x, y), 130, DARK, -1)
    cv2.circle(image, (x, y), 75, (190, 190, 190), -1)
    for a in range(0, 360, 72):
        r = np.radians(a)
        cv2.line(image, (x, y), (int(x + 70 * np.cos(r)), int(y + 70 * np.sin(r))), (90, 90, 90), 14)


def plate(image, x, y):
    cv2.rectangle(image, (x, y), (x + 260, y + 70), (240, 240, 240), -1)
    cv2.rectangle(image, (x, y), (x + 260, y + 70), DARK, 3)
    cv2.putText(image, "TEST 1234", (x + 18, y + 49), cv2.FONT_HERSHEY_SIMPLEX, 1.3, DARK, 3)


def side(image):
    cv2.fillPoly(image, [pts((140, 880), (150, 680), (260, 610), (460, 590), (640, 400), (1090, 400), (1290, 600),
                             (1470, 640), (1480, 880))], RED)
    cv2.fillPoly(image, [pts((540, 585), (670, 440), (830, 440), (830, 585))], GLASS)
    cv2.fillPoly(image, [pts((870, 440), (1060, 440), (1200, 585), (870, 585))], GLASS)
    for x in (850, 1210):
        cv2.line(image, (x, 600), (x, 860), (25, 25, 120), 4)
    wheel(image, 400, 880)
    wheel(image, 1200, 880)


def end(image, rear):
    cv2.fillPoly(image, [pts((370, 920), (370, 620), (510, 380), (1090, 380), (1230, 620), (1230, 920))], RED)
    cv2.fillPoly(image, [pts((450, 590), (550, 420), (1050, 420), (1150, 590))], GLASS)
    for x in (400, 1050):
        cv2.rectangle(image, (x, 660), (x + 150, 740), (30, 30, 230) if rear else (200, 240, 250), -1)
        cv2.rectangle(image, (x, 920), (x + 150, 1020), DARK, -1)
    cv2.rectangle(image, (370, 800), (1230, 860), DARK, -1)
    plate(image, 670, 700)


def damage(image, kind, box):
    """Draw damage inside box (pixels) and return its outline as fractions."""
    x, y, w, h = box
    rng = np.random.default_rng(x * y)
    if kind == "scratch":
        for i in range(5):
            cv2.line(image, (x + i * 9, y + h - i * 7), (x + w - 40 + i * 9, y + i * 7), (215, 215, 225), 3)
    elif kind == "dent":
        for i, c in enumerate(((25, 25, 130), (30, 30, 150), (55, 55, 205))):
            cv2.ellipse(image, (x + w // 2 + i * 6, y + h // 2 + i * 5), (w // 2 - i * 18, h // 2 - i * 14),
                        0, 0, 360, c, -1)
    else:  # crack or broken glass: jagged lines from the middle
        for _ in range(11):
            end_ = (int(x + rng.integers(0, w)), int(y + rng.integers(0, h)))
            mid = ((x + w // 2 + end_[0]) // 2 + 12, (y + h // 2 + end_[1]) // 2 - 8)
            cv2.polylines(image, [pts((x + w // 2, y + h // 2), mid, end_)], False, (245, 245, 245), 2)
    return {"damage_type": kind,
            "polygon": [[round(a / W, 4), round(b / H, 4)] for a, b in
                        ((x, y), (x + w, y), (x + w, y + h), (x, y + h))]}


# Damage present at both visits, then damage that appears only at return.
BEFORE = {"front": [("scratch", (850, 870, 250, 40))], "left": [("dent", (900, 660, 200, 150))]}
NEW = {"back": [("crack", (700, 440, 220, 130))], "left": [("scratch", (520, 660, 240, 100))],
       "right": [("dent", (500, 650, 200, 140))]}


def shot(angle, visit):
    image = scene({"front": 1, "back": 2, "left": 3, "right": 4}[angle])
    if angle in ("left", "right"):
        side(image)
    else:
        end(image, angle == "back")
    if angle == "left":  # a bystander, to be blurred out in the report
        cv2.circle(image, (110, 330), 75, (140, 175, 225), -1)
        for x in (85, 135):
            cv2.circle(image, (x, 310), 9, DARK, -1)
        cv2.ellipse(image, (110, 360), (35, 15), 0, 0, 180, DARK, 5)
    listed = BEFORE.get(angle, []) + (NEW.get(angle, []) if visit == "return" else [])
    truth = [damage(image, kind, box) | {"new": (kind, box) in NEW.get(angle, [])} for kind, box in listed]
    if angle == "right":
        image = cv2.flip(image, 1)
        for t in truth:
            t["polygon"] = [[round(1 - x, 4), y] for x, y in t["polygon"]]
    if visit == "return":  # the inspector stands somewhere slightly different, in different light
        src = np.float32([[0, 0], [W, 0], [W, H], [0, H]])
        dst = np.float32([[35, 20], [W - 15, -10], [W + 20, H - 25], [-10, H + 15]])
        m = cv2.getPerspectiveTransform(src, dst)
        image = cv2.convertScaleAbs(cv2.warpPerspective(image, m, (W, H), borderMode=cv2.BORDER_REFLECT), alpha=0.92)
        for t in truth:
            moved = cv2.perspectiveTransform(np.float32([t["polygon"]]) * np.float32([W, H]), m)[0] / [W, H]
            t["polygon"] = [[round(float(x), 4), round(float(y), 4)] for x, y in moved]
    return image, truth


def save(path, image, quality=92):
    path.parent.mkdir(parents=True, exist_ok=True)
    assert cv2.imwrite(str(path), image, [cv2.IMWRITE_JPEG_QUALITY, quality])


def main():
    truth = {}
    for visit in ("pickup", "return"):
        for angle in ("front", "back", "left", "right"):
            image, truth[f"{visit}/{angle}"] = shot(angle, visit)
            save(OUT / visit / f"{angle}.jpg", image)
    good = shot("front", "pickup")[0]
    bad = OUT / "bad"
    save(bad / "blurry.jpg", cv2.GaussianBlur(good, (0, 0), 12))
    save(bad / "dark.jpg", cv2.convertScaleAbs(good, alpha=0.2))
    save(bad / "bright.jpg", cv2.convertScaleAbs(good, alpha=0.3, beta=200))
    save(bad / "small.jpg", cv2.resize(good, (640, 480)))
    (bad / "not-a-photo.jpg").write_text("this is not a photo")
    # Sideways pixels with an EXIF "rotate 90" tag, as phones save portrait shots.
    jpeg = cv2.imencode(".jpg", cv2.rotate(good, cv2.ROTATE_90_COUNTERCLOCKWISE))[1].tobytes()
    tiff = b"II*\0" + struct.pack("<IHHHIII", 8, 1, 0x0112, 3, 1, 6, 0)
    (bad / "exif-rotated.jpg").write_bytes(
        jpeg[:2] + b"\xff\xe1" + struct.pack(">H", len(tiff) + 8) + b"Exif\0\0" + tiff + jpeg[2:])
    # 81 megapixels in a small file: must be refused.
    save(bad / "too-many-pixels.jpg", np.full((9000, 9000, 3), 128, np.uint8), 30)
    (OUT / "truth.json").write_text(json.dumps(truth, indent=1))
    print("wrote", sum(1 for _ in OUT.rglob("*.jpg")), "images to", OUT)


if __name__ == "__main__":
    main()
