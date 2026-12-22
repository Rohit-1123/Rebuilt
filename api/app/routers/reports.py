import uuid

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import storage
from ..auth import current_user, owned
from ..db import get_db
from ..models import (Comparison, ComparisonItem, DetectionRun, Finding, FindingEvent, Inspection, Photo, Report,
                      Organisation, User, Vehicle, now)
from ..schemas import ANGLES, RedactionsIn, ReportOut
from ..services import audit, report

router = APIRouter()


@router.put("/photos/{photo_id}/redactions", status_code=204)
def redact(photo_id: uuid.UUID, body: RedactionsIn, user: User = Depends(current_user),
           db: Session = Depends(get_db)):
    """Saving confirms that every face and plate on this photo is covered (or that there are none)."""
    photo = owned(db, Photo, photo_id, user, lock=True)
    photo.redactions = [r.model_dump(mode="json") for r in body.redactions]
    photo.redaction_confirmed_by, photo.redaction_confirmed_at = user.id, now()
    audit.record(db, user, "redaction.confirmed", photo.id, boxes=len(body.redactions))
    db.commit()


@router.post("/inspections/{inspection_id}/report", response_model=ReportOut, status_code=201)
def create(inspection_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    inspection = owned(db, Inspection, inspection_id, user)
    if inspection.status != "completed":
        raise HTTPException(409, "Complete the inspection first.")
    photos = sorted(db.scalars(select(Photo).where(Photo.inspection_id == inspection.id)),
                    key=lambda p: ANGLES.index(p.angle))
    if any(p.redaction_confirmed_at is None for p in photos):
        raise HTTPException(409, "Check the face and plate blurring on every photo first.")
    ids = [p.id for p in photos]
    findings = db.scalars(select(Finding).where(Finding.photo_id.in_(ids))
                          .order_by(Finding.created_at, Finding.id)).all()
    events = db.scalars(select(FindingEvent).where(FindingEvent.finding_id.in_([f.id for f in findings]))
                        .order_by(FindingEvent.created_at)).all()
    comparison = db.scalar(select(Comparison).where(Comparison.return_id == inspection.id))
    verdicts = {}
    if comparison:
        for item in db.scalars(select(ComparisonItem).where(ComparisonItem.comparison_id == comparison.id)):
            if item.return_finding_id:
                verdicts[item.return_finding_id] = item.verdict
    mock = db.scalar(select(DetectionRun.id).where(DetectionRun.photo_id.in_(ids),
                                                   DetectionRun.model_name == "mock").limit(1)) is not None
    pdf = report.build(
        owned(db, Vehicle, inspection.vehicle_id, user), inspection,
        [(p, storage.get(p.storage_key),
          [f for f in findings if f.photo_id == p.id and f.review_status != "deleted"]) for p in photos],
        events, verdicts, mock, db.get(Organisation, user.org_id).currency)
    report_id = uuid.uuid4()
    row = Report(id=report_id, org_id=user.org_id, inspection_id=inspection.id,
                 storage_key=f"{user.org_id}/reports/{report_id}.pdf")
    storage.put(row.storage_key, pdf)
    db.add(row)
    audit.record(db, user, "report.created", row.id)
    db.commit()
    return row


@router.get("/reports/{report_id}")
def download(report_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = owned(db, Report, report_id, user)
    audit.record(db, user, "report.downloaded", row.id)
    db.commit()
    return Response(storage.get(row.storage_key), media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="rebuilt-{row.id}.pdf"'})
