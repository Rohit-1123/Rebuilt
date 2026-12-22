"""Health and metrics for monitoring."""
import secrets
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..detector import get_detector
from ..models import DetectionRun

router = APIRouter()
requests: Counter = Counter()  # by status class; per process, reset on restart


@router.get("/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        if settings().redis_url:
            from redis import Redis

            Redis.from_url(settings().redis_url, socket_timeout=2).ping()
    except Exception:
        raise HTTPException(503, "A backing service is unavailable.")
    return {"status": "ok", "detector": get_detector().name}


@router.get("/metrics", response_class=PlainTextResponse)
def metrics(request: Request, db: Session = Depends(get_db)):
    token = settings().metrics_token
    given = request.headers.get("authorization", "")
    if not token or not secrets.compare_digest(given.encode(), f"Bearer {token}".encode()):
        raise HTTPException(404, "Not found.")
    lines = [f'rebuilt_requests_total{{status="{k}"}} {v}' for k, v in sorted(requests.items())]
    runs = dict(db.execute(select(DetectionRun.status, func.count()).group_by(DetectionRun.status)).all())
    lines += [f'rebuilt_detection_runs{{status="{s}"}} {runs.get(s, 0)}' for s in ("queued", "done", "failed")]
    return "\n".join(lines) + "\n"
