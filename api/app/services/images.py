import os

os.environ.setdefault("OPENCV_IO_MAX_IMAGE_PIXELS", str(50_000_000))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from ..config import settings  # noqa: E402

MAX_SIDE = 2048


def decode(data: bytes) -> np.ndarray | None:
    """BGR image with EXIF rotation applied, or None if the bytes are not a readable image."""
    if not data:
        return None
    try:
        return cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    except cv2.error:
        return None


def shrink(image: np.ndarray, max_side: int = MAX_SIDE) -> np.ndarray:
    scale = max_side / max(image.shape[:2])
    return image if scale >= 1 else cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)


def encode_jpeg(image: np.ndarray) -> bytes:
    """Re-encoding also drops EXIF metadata, including GPS position."""
    return cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 90])[1].tobytes()


def quality(image: np.ndarray) -> tuple[float, float, list[str]]:
    s = settings()
    # Score at a fixed size so thresholds mean the same on every camera.
    gray = cv2.cvtColor(shrink(image, 1024), cv2.COLOR_BGR2GRAY)
    blur, light = float(cv2.Laplacian(gray, cv2.CV_64F).var()), float(gray.mean())
    problems = []
    if min(image.shape[:2]) < s.min_side:
        problems.append("The photo is too small. Use the full camera resolution.")
    if blur < s.blur_min:
        problems.append("The photo is blurry. Hold still and tap to focus.")
    if light < s.dark_max:
        problems.append("The photo is too dark. Add light or move the vehicle.")
    elif light > s.bright_min:
        problems.append("The photo is too bright. Avoid direct glare.")
    return blur, light, problems
