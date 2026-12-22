import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import storage
from ..auth import current_user, owned
from ..db import get_db
from ..models import Comparison, ComparisonItem, Finding, Inspection, Photo, User
from ..schemas import ANGLES, ComparisonOut, ItemOut, ItemPatch
from ..services import audit, compare, images

router = APIRouter()


def out(db: Session, comparison: Comparison) -> ComparisonOut:
    items = db.scalars(select(ComparisonItem).where(ComparisonItem.comparison_id == comparison.id)
                       .order_by(ComparisonItem.angle, ComparisonItem.created_at)).all()
    return ComparisonOut(id=comparison.id, pickup_id=comparison.pickup_id, return_id=comparison.return_id,
                         items=[ItemOut.model_validate(i) for i in items])


@router.post("/inspections/{inspection_id}/comparison", response_model=ComparisonOut)
def create(inspection_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ret = owned(db, Inspection, inspection_id, user, lock=True)
    if ret.kind != "return" or ret.status != "completed":
        raise HTTPException(409, "Complete the return inspection first.")
    existing = db.scalar(select(Comparison).where(Comparison.return_id == ret.id))
    if existing:
        return out(db, existing)
    comparison = Comparison(org_id=user.org_id, pickup_id=ret.pickup_id, return_id=ret.id)
    db.add(comparison)
    db.flush()

    photos = {(p.inspection_id, p.angle): p for p in db.scalars(
        select(Photo).where(Photo.org_id == user.org_id, Photo.inspection_id.in_([ret.id, ret.pickup_id])))}

    def findings(photo):
        return [] if photo is None else db.scalars(select(Finding).where(Finding.photo_id == photo.id, Finding.review_status != "deleted")
                          .order_by(Finding.created_at, Finding.id)).all()

    for angle in ANGLES:
        before, after = photos.get((ret.pickup_id, angle)), photos.get((ret.id, angle))
        pickup_findings, return_findings = findings(before), findings(after)
        if not pickup_findings and not return_findings:
            continue
        if before and after:
            pairs = compare.match(pickup_findings, return_findings,
                                  compare.align(images.decode(storage.get(before.storage_key)),
                                                images.decode(storage.get(after.storage_key))))
        else:  # an extra photo taken only once
            pairs = compare.match(pickup_findings, return_findings, None,
                                  f"There is no {'return' if before else 'pickup'} photo of this area.")
        for p_id, r_id, verdict, reason, score in pairs:
            db.add(ComparisonItem(org_id=user.org_id, comparison_id=comparison.id, angle=angle,
                                  pickup_finding_id=p_id, return_finding_id=r_id, verdict=verdict,
                                  reason=reason, overlap=score))
    audit.record(db, user, "comparison.created", comparison.id)
    db.commit()
    return out(db, comparison)


@router.get("/comparisons/{comparison_id}", response_model=ComparisonOut)
def get(comparison_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return out(db, owned(db, Comparison, comparison_id, user))


@router.patch("/comparison-items/{item_id}", response_model=ItemOut)
def decide(item_id: uuid.UUID, body: ItemPatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = owned(db, ComparisonItem, item_id, user)
    audit.record(db, user, "comparison.verdict", item.id, before=item.verdict, after=body.verdict)
    item.verdict, item.decided_by = body.verdict, user.id
    db.commit()
    return item
