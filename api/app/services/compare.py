"""Pickup/return matching: align the two photos, then measure how much damage outlines overlap."""
import cv2
import numpy as np

MASK = 512
SAME = 0.3  # overlap at or above this is the same damage
NONE = 0.05  # overlap below this is no match


def align(pickup: np.ndarray, ret: np.ndarray) -> np.ndarray | None:
    """Homography mapping return coordinates to pickup coordinates (both 0-1), or None if unreliable.

    ponytail: one flat homography for a curved car body; use dense matching if real photos need it.
    """
    orb = cv2.ORB_create(3000)
    a = cv2.resize(cv2.cvtColor(ret, cv2.COLOR_BGR2GRAY), (1000, 1000))
    b = cv2.resize(cv2.cvtColor(pickup, cv2.COLOR_BGR2GRAY), (1000, 1000))
    ka, da = orb.detectAndCompute(a, None)
    kb, db = orb.detectAndCompute(b, None)
    if da is None or db is None:
        return None
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(da, db, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
    if len(good) < 30:
        return None
    src = np.float32([ka[m.queryIdx].pt for m in good]) / 1000
    dst = np.float32([kb[m.trainIdx].pt for m in good]) / 1000
    h, inliers = cv2.findHomography(src, dst, cv2.RANSAC, 0.01)
    if h is None or int(inliers.sum()) < 30 or inliers.mean() < 0.3:
        return None
    return h


def warp(polygon: list, h: np.ndarray) -> list:
    return cv2.perspectiveTransform(np.float32([polygon]), h)[0].tolist()


def overlap(a: list, b: list) -> float:
    """Intersection over union of two 0-1 polygons."""
    def mask(p):
        m = np.zeros((MASK, MASK), np.uint8)
        cv2.fillPoly(m, [np.int32(np.clip(p, -1, 2) * np.float32(MASK))], 1)
        return m

    ma, mb = mask(a), mask(b)
    union = int((ma | mb).sum())
    return int((ma & mb).sum()) / union if union else 0.0


def match(pickup: list, ret: list, h: np.ndarray | None,
          why: str = "The two photos could not be lined up.") -> list[tuple]:
    """pickup/ret are findings of one angle. Returns (pickup_id, return_id, verdict, reason, overlap)."""
    if h is None:
        return ([(None, r.id, "uncertain", why, None) for r in ret]
                + [(p.id, None, "uncertain", why, None) for p in pickup])
    warps = [warp(r.polygon, h) for r in ret]
    scored = [(overlap(p.polygon, w), i, p) for i, w in enumerate(warps) for p in pickup]
    # Pair the strongest matches first, so list order cannot hand one mark's pickup record to another.
    scored.sort(key=lambda s: (s[0] >= SAME and s[2].damage_type == ret[s[1]].damage_type, s[0]), reverse=True)
    pairs, used = {}, set()
    for score, i, p in scored:
        if score >= NONE and i not in pairs and p.id not in used:
            pairs[i] = score, p
            used.add(p.id)
    out = []
    for i, (r, warped) in enumerate(zip(ret, warps)):
        best, p = pairs.get(i, (0.0, None))
        if p and best >= SAME and p.damage_type == r.damage_type:
            out.append((p.id, r.id, "existing", "Matches damage recorded at pickup.", best))
        elif p:
            out.append((p.id, r.id, "uncertain", "Partly matches pickup damage, or the type differs.", best))
        elif any(not (0 <= x <= 1 and 0 <= y <= 1) for x, y in warped):
            out.append((None, r.id, "uncertain", "This area is outside the pickup photo.", None))
        else:
            out.append((None, r.id, "possibly_new", "No matching damage at pickup.", None))
    out += [(p.id, None, "uncertain", "Recorded at pickup but not found at return.", None)
            for p in pickup if p.id not in used]
    return out
