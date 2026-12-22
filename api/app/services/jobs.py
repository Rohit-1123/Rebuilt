"""Background detection. RQ when REDIS_URL is set, otherwise one thread (one photo at a time)."""
import logging
import uuid
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select

from .. import storage
from ..config import settings
from ..db import factory, set_tenant
from ..detector import get_detector
from ..models import DetectionRun, Finding, Photo
from .images import decode

log = logging.getLogger(__name__)
_pool = ThreadPoolExecutor(max_workers=1)


def enqueue(run_id: uuid.UUID) -> None:
    if settings().redis_url:
        from redis import Redis
        from rq import Queue

        Queue("detection", connection=Redis.from_url(settings().redis_url)).enqueue(run_detection, run_id)
    else:
        _pool.submit(run_detection, run_id)


def requeue_pending() -> None:
    """The thread queue is lost on restart, so pick up anything still marked queued."""
    with factory()() as db:
        for run_id in db.scalars(select(DetectionRun.id).where(DetectionRun.status == "queued")):
            enqueue(run_id)


def run_detection(run_id: uuid.UUID) -> None:
    with factory()() as db:
        run = db.get(DetectionRun, run_id)
        # Lock the photo before the run. A retake locks them in that order; the reverse order deadlocks.
        photo = run and db.get(Photo, run.photo_id, with_for_update={"read": True, "key_share": True})
        if photo is None:
            return  # photo was retaken
        db.refresh(run, with_for_update=True)
        if run.status != "queued":
            return  # the job was delivered twice
        set_tenant(db, run.org_id)
        try:
            detector = get_detector()
            for d in detector.detect(decode(storage.get(photo.storage_key))):
                db.add(Finding(org_id=run.org_id, photo_id=photo.id, run_id=run.id, damage_type=d.damage_type,
                               polygon=d.polygon, confidence=d.confidence, source="model",
                               model_version=detector.version))
            run.status = "done"
            db.commit()
        except Exception:
            log.exception("detection failed for run %s", run_id)
            db.rollback()
            run = db.get(DetectionRun, run_id)
            if run:
                run.status, run.error = "failed", "Detection failed. Try again."
                db.commit()
