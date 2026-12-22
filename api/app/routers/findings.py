"""Human review. Every change is recorded; deleting only marks the finding."""
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..auth import current_user, owned
from ..db import get_db
from ..models import Finding, FindingEvent, Photo, User
from ..schemas import Assessment, FindingIn, FindingOut, FindingPatch
from ..services import audit
from .inspections import draft

router = APIRouter()


def snapshot(f: Finding) -> dict:
    return {"damage_type": f.damage_type, "polygon": f.polygon, "severity": f.severity, "repair_cost": f.repair_cost}


def record(db: Session, finding: Finding, user: User, action: str, before: dict | None):
    db.add(FindingEvent(org_id=user.org_id, finding_id=finding.id, user_id=user.id, action=action,
                        before=before, after=None if action == "deleted" else snapshot(finding)))
    audit.record(db, user, f"finding.{action}", finding.id)


def editable(db: Session, finding_id: uuid.UUID, user: User) -> Finding:
    finding = owned(db, Finding, finding_id, user)
    draft(db, owned(db, Photo, finding.photo_id, user).inspection_id, user)
    db.refresh(finding)
    if finding.review_status == "deleted":
        raise HTTPException(404, "Not found.")
    return finding


@router.post("/photos/{photo_id}/findings", response_model=FindingOut, status_code=201)
def add(photo_id: uuid.UUID, body: FindingIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    photo = owned(db, Photo, photo_id, user)
    draft(db, photo.inspection_id, user)
    finding = Finding(org_id=user.org_id, photo_id=photo.id, source="manual", model_version="manual",
                      review_status="accepted", reviewed_by=user.id, **body.model_dump(mode="json"))
    db.add(finding)
    db.flush()
    record(db, finding, user, "added", None)
    db.commit()
    return finding


@router.patch("/findings/{finding_id}", response_model=FindingOut)
def review(finding_id: uuid.UUID, body: FindingPatch, user: User = Depends(current_user),
           db: Session = Depends(get_db)):
    """An empty body accepts the finding as it is; changed fields correct it."""
    finding = editable(db, finding_id, user)
    before = snapshot(finding)
    for field, value in body.model_dump(mode="json", exclude_none=True).items():
        setattr(finding, field, value)
    action = "corrected" if snapshot(finding) != before else "accepted"
    if not (action == "accepted" and finding.review_status == "corrected"):
        finding.review_status = action
    finding.reviewed_by = user.id
    record(db, finding, user, action, before)
    db.commit()
    return finding


@router.put("/findings/{finding_id}/assessment", response_model=FindingOut)
def assess(finding_id: uuid.UUID, body: Assessment, user: User = Depends(current_user),
           db: Session = Depends(get_db)):
    """Allowed after completion too: repair quotes come later. The outline and type stay frozen, and every
    change is in the review history."""
    finding = owned(db, Finding, finding_id, user, lock=True)
    if finding.review_status == "deleted":
        raise HTTPException(404, "Not found.")
    if finding.review_status == "pending":
        raise HTTPException(409, "Review this finding first.")
    before = snapshot(finding)
    finding.severity, finding.repair_cost = body.severity, body.repair_cost
    if snapshot(finding) != before:
        record(db, finding, user, "assessed", before)
    db.commit()
    return finding


@router.delete("/findings/{finding_id}", status_code=204)
def remove(finding_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    finding = editable(db, finding_id, user)
    record(db, finding, user, "deleted", snapshot(finding))
    finding.review_status, finding.reviewed_by = "deleted", user.id
    db.commit()
