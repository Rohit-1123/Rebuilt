import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import current_user, manager, owned
from ..db import get_db
from ..models import AuditEntry, Dispute, Finding, Inspection, Organisation, Photo, User, Vehicle, now
from ..schemas import (AuditOut, Dashboard, DisputeIn, DisputeOut, InspectionRow, InspectionSummary, Resolution)
from ..config import settings
from ..services import audit, images, plans

router = APIRouter()


def inspection_rows(db: Session, org_id, status: str | None, limit: int) -> list[InspectionRow]:
    q = (select(Inspection, Vehicle).join(Vehicle, Vehicle.id == Inspection.vehicle_id)
         .where(Inspection.org_id == org_id).order_by(Inspection.created_at.desc()).limit(limit))
    if status:
        q = q.where(Inspection.status == status)
    photos = images.front_photos(db, org_id, Inspection.id)
    return [InspectionRow(**InspectionSummary.model_validate(i).model_dump(), photo_id=photos.get(i.id),
                          plate=v.plate, make=v.make, model=v.model) for i, v in db.execute(q)]


@router.get("/dashboard", response_model=Dashboard)
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(model.org_id == user.org_id, *where))

    org = db.get(Organisation, user.org_id)
    return Dashboard(
        vehicles=count(Vehicle), drafts=count(Inspection, Inspection.status == "draft"),
        completed=count(Inspection, Inspection.status == "completed"),
        open_disputes=count(Dispute, Dispute.status == "open"),
        usage=plans.usage(db, user.org_id), limits=None if settings().billing == "off" else plans.PLANS[org.plan],
        recent=inspection_rows(db, user.org_id, None, 10))


@router.get("/inspections", response_model=list[InspectionRow])
def inspections(status: Literal["draft", "completed"] | None = None, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    # ponytail: newest 100, no paging
    return inspection_rows(db, user.org_id, status, 100)


@router.get("/disputes", response_model=list[DisputeOut])
def disputes(status: Literal["open", "resolved"] | None = None, user: User = Depends(current_user),
             db: Session = Depends(get_db)):
    q = select(Dispute).where(Dispute.org_id == user.org_id).order_by(Dispute.created_at.desc()).limit(200)
    return db.scalars(q.where(Dispute.status == status) if status else q).all()


@router.post("/inspections/{inspection_id}/disputes", response_model=DisputeOut, status_code=201)
def open_dispute(inspection_id: uuid.UUID, body: DisputeIn, user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    inspection = owned(db, Inspection, inspection_id, user)
    if inspection.status != "completed":
        raise HTTPException(409, "Only a completed inspection can be disputed.")
    if body.finding_id:
        finding = owned(db, Finding, body.finding_id, user)
        if owned(db, Photo, finding.photo_id, user).inspection_id != inspection.id:
            raise HTTPException(422, "That finding belongs to another inspection.")
    dispute = Dispute(org_id=user.org_id, inspection_id=inspection.id, created_by=user.id, **body.model_dump())
    db.add(dispute)
    db.flush()
    audit.record(db, user, "dispute.opened", dispute.id)
    db.commit()
    return dispute


@router.post("/disputes/{dispute_id}/resolve", response_model=DisputeOut)
def resolve(dispute_id: uuid.UUID, body: Resolution, user: User = Depends(manager), db: Session = Depends(get_db)):
    dispute = owned(db, Dispute, dispute_id, user, lock=True)
    if dispute.status != "open":
        raise HTTPException(409, "This dispute is already resolved.")
    dispute.status, dispute.resolution = "resolved", body.resolution
    dispute.resolved_by, dispute.resolved_at = user.id, now()
    audit.record(db, user, "dispute.resolved", dispute.id)
    db.commit()
    return dispute


@router.get("/audit", response_model=list[AuditOut])
def audit_log(offset: int = 0, user: User = Depends(manager), db: Session = Depends(get_db)):
    rows = db.execute(
        select(AuditEntry, User.email).outerjoin(User, User.id == AuditEntry.user_id)
        .where(AuditEntry.org_id == user.org_id)
        .order_by(AuditEntry.created_at.desc(), AuditEntry.id).limit(50).offset(max(offset, 0)))
    out = []
    for entry, email in rows:
        item = AuditOut.model_validate(entry)
        item.email = email
        out.append(item)
    return out
