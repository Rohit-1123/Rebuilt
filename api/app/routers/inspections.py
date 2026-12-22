import hashlib
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import storage
from ..auth import current_user, manager, owned
from ..db import get_db
from ..detector import get_detector
from ..models import Comparison, DetectionRun, Finding, Inspection, Photo, User, Vehicle, now
from ..schemas import (ANGLES, EXTRAS, SIDES, Angle, FindingOut, Handover, InspectionIn, InspectionOut, PhotoOut,
                       SignatureIn)
from ..services import audit, cleanup, images, jobs, plans

router = APIRouter()
MAX_UPLOAD = 15 * 1024 * 1024


def latest_runs(db: Session, photo_ids: list) -> dict:
    runs = db.scalars(select(DetectionRun).where(DetectionRun.photo_id.in_(photo_ids))
                      .order_by(DetectionRun.created_at))
    return {r.photo_id: r for r in runs}


def detail(db: Session, inspection: Inspection) -> InspectionOut:
    photos = db.scalars(select(Photo).where(Photo.inspection_id == inspection.id)).all()
    ids = [p.id for p in photos]
    runs = latest_runs(db, ids)
    findings = db.scalars(select(Finding).where(Finding.photo_id.in_(ids), Finding.review_status != "deleted")
                          .order_by(Finding.created_at, Finding.id)).all()
    out = []
    for photo in sorted(photos, key=lambda p: ANGLES.index(p.angle)):
        item, run = PhotoOut.model_validate(photo), runs[photo.id]
        item.detection_status, item.detection_error = run.status, run.error
        item.model_version, item.mock = run.model_version, run.model_name == "mock"
        item.by_hand = run.model_name == "none"
        item.findings = [FindingOut.model_validate(f) for f in findings if f.photo_id == photo.id]
        out.append(item)
    comparison_id = db.scalar(select(Comparison.id).where(Comparison.return_id == inspection.id))
    own = {name: getattr(inspection, name) for name in InspectionOut.model_fields if hasattr(inspection, name)}
    return InspectionOut(**own, photos=out, comparison_id=comparison_id)


def draft(db: Session, inspection_id: uuid.UUID, user: User) -> Inspection:
    """Lock the inspection row so a change cannot race with completing it."""
    inspection = owned(db, Inspection, inspection_id, user, lock=True)
    if inspection.status != "draft":
        raise HTTPException(409, "This inspection is completed and can no longer change.")
    return inspection


def new_run(db: Session, photo: Photo) -> DetectionRun:
    detector = get_detector()
    run = DetectionRun(org_id=photo.org_id, photo_id=photo.id,
                       model_name=detector.name, model_version=detector.version)
    db.add(run)
    return run


@router.post("/inspections", response_model=InspectionOut, status_code=201)
def create(body: InspectionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned(db, Vehicle, body.vehicle_id, user)
    same_customer = {}
    if body.pickup_id:
        pickup = owned(db, Inspection, body.pickup_id, user)
        if pickup.vehicle_id != body.vehicle_id or pickup.kind != "pickup" or pickup.status != "completed":
            raise HTTPException(422, "Choose a completed pickup inspection of this vehicle.")
        same_customer = {"customer_name": pickup.customer_name, "booking_ref": pickup.booking_ref}
    plans.require_room(db, user.org_id, "inspections_per_month")
    inspection = Inspection(org_id=user.org_id, created_by=user.id, **body.model_dump(), **same_customer)
    db.add(inspection)
    db.flush()
    audit.record(db, user, "inspection.created", inspection.id)
    db.commit()
    return detail(db, inspection)


@router.get("/inspections/{inspection_id}", response_model=InspectionOut)
def get(inspection_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return detail(db, owned(db, Inspection, inspection_id, user))


@router.put("/inspections/{inspection_id}/handover", response_model=InspectionOut)
def handover(inspection_id: uuid.UUID, body: Handover, user: User = Depends(current_user),
             db: Session = Depends(get_db)):
    inspection = draft(db, inspection_id, user)
    for name, value in body.model_dump().items():
        setattr(inspection, name, None if value == "" else value)
    audit.record(db, user, "inspection.handover", inspection.id)
    db.commit()
    return detail(db, inspection)


@router.post("/inspections/{inspection_id}/signature", response_model=InspectionOut)
def sign(inspection_id: uuid.UUID, body: SignatureIn, user: User = Depends(current_user),
         db: Session = Depends(get_db)):
    """Signed once, after completion, so what the customer signed cannot change afterwards."""
    inspection = owned(db, Inspection, inspection_id, user, lock=True)
    if inspection.status != "completed":
        raise HTTPException(409, "Complete the inspection before it is signed.")
    if inspection.signed_at:
        raise HTTPException(409, "This inspection is already signed.")
    inspection.signature = body.model_dump(mode="json")["strokes"]
    inspection.signed_name, inspection.signed_at = body.name, now()
    audit.record(db, user, "inspection.signed", inspection.id)
    db.commit()
    return detail(db, inspection)


@router.put("/inspections/{inspection_id}/photos/{angle}", response_model=InspectionOut)
def upload(inspection_id: uuid.UUID, angle: Angle, file: UploadFile, force: bool = False,
           user: User = Depends(current_user), db: Session = Depends(get_db)):
    inspection = draft(db, inspection_id, user)
    data = file.file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "The photo is larger than 15 MB.")
    image = images.decode(data)
    if image is None:
        raise HTTPException(422, "That file is not a readable photo.")
    blur, light, problems = images.quality(image)
    if problems and not force:
        raise HTTPException(422, {"message": "Retake this photo.", "problems": problems})
    image = images.shrink(image)
    jpeg = images.encode_jpeg(image)

    old = db.scalar(select(Photo).where(Photo.inspection_id == inspection.id, Photo.angle == angle))
    old_key = old.storage_key if old else None
    if old:  # database cascades remove its runs and findings
        db.execute(delete(Photo).where(Photo.id == old.id))
    photo_id = uuid.uuid4()
    photo = Photo(id=photo_id, org_id=user.org_id, inspection_id=inspection.id, angle=angle,
                  storage_key=f"{user.org_id}/photos/{photo_id}.jpg", sha256=hashlib.sha256(jpeg).hexdigest(),
                  width=image.shape[1], height=image.shape[0], blur_score=blur, brightness=light,
                  quality_overridden=bool(problems))
    storage.put(photo.storage_key, jpeg)
    db.add(photo)
    db.flush()
    run = new_run(db, photo)
    audit.record(db, user, "photo.uploaded", photo.id, angle=angle, override=bool(problems))
    db.commit()
    if old_key:
        storage.delete(old_key)
    jobs.enqueue(run.id)
    db.expire_all()
    return detail(db, inspection)


@router.delete("/inspections/{inspection_id}/photos/{angle}", response_model=InspectionOut)
def remove_extra(inspection_id: uuid.UUID, angle: Angle, user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    """The four sides can only be retaken; extra photos can be removed."""
    inspection = draft(db, inspection_id, user)
    if angle not in EXTRAS:
        raise HTTPException(409, "Retake this photo instead of removing it.")
    photo = db.scalar(select(Photo).where(Photo.inspection_id == inspection.id, Photo.angle == angle))
    if not photo:
        raise HTTPException(404, "Not found.")
    key = photo.storage_key
    db.delete(photo)
    audit.record(db, user, "photo.removed", photo.id, angle=angle)
    db.commit()
    cleanup.delete_files([key])
    return detail(db, inspection)


@router.get("/photos/{photo_id}/image")
def image(photo_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    photo = owned(db, Photo, photo_id, user)
    return Response(storage.get(photo.storage_key), media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=3600"})


@router.post("/photos/{photo_id}/detect", status_code=202)
def retry(photo_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    photo = owned(db, Photo, photo_id, user)
    draft(db, photo.inspection_id, user)
    if latest_runs(db, [photo.id])[photo.id].status != "failed":
        raise HTTPException(409, "Detection has not failed for this photo.")
    run = new_run(db, photo)
    db.commit()
    jobs.enqueue(run.id)


@router.post("/inspections/{inspection_id}/complete", response_model=InspectionOut)
def complete(inspection_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    inspection = draft(db, inspection_id, user)
    result = detail(db, inspection)
    if not {p.angle for p in result.photos}.issuperset(SIDES):
        raise HTTPException(409, "Take all four photos first.")
    if any(p.detection_status != "done" for p in result.photos):
        raise HTTPException(409, "Detection has not finished for every photo.")
    if any(f.review_status == "pending" for p in result.photos for f in p.findings):
        raise HTTPException(409, "Review every finding first.")
    inspection.status, inspection.completed_at = "completed", now()
    audit.record(db, user, "inspection.completed", inspection.id)
    db.commit()
    return detail(db, inspection)


@router.delete("/inspections/{inspection_id}", status_code=204)
def remove(inspection_id: uuid.UUID, user: User = Depends(manager), db: Session = Depends(get_db)):
    inspection = owned(db, Inspection, inspection_id, user, lock=True)
    if db.scalar(select(Inspection.id).where(Inspection.pickup_id == inspection.id).limit(1)):
        raise HTTPException(409, "Delete the return inspection for this pickup first.")
    keys = cleanup.file_keys(db, user.org_id, [inspection.id])
    db.delete(inspection)
    audit.record(db, user, "inspection.deleted", inspection.id)
    db.commit()
    cleanup.delete_files(keys)
