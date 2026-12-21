"""Data deletion: rows go first, then their files, so a failed commit never loses a file."""
import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import storage
from ..models import Photo, Report

log = logging.getLogger(__name__)


def file_keys(db: Session, org_id, inspection_ids: list | None = None) -> list[str]:
    keys = []
    for model in (Photo, Report):
        q = select(model.storage_key).where(model.org_id == org_id)
        if inspection_ids is not None:
            q = q.where(model.inspection_id.in_(inspection_ids))
        keys += db.scalars(q).all()
    return keys


def delete_files(keys: list[str]) -> None:
    for key in keys:
        try:
            storage.delete(key)
        except Exception:
            log.exception("could not delete file %s; remove it by hand", key)
