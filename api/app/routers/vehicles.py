import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import current_user, manager, owned
from ..db import get_db
from ..models import Inspection, User, Vehicle
from ..schemas import InspectionSummary, VehicleDetail, VehicleIn, VehicleOut
from ..services import audit, cleanup, images, plans

router = APIRouter(prefix="/vehicles")


@router.get("", response_model=list[VehicleOut])
def list_vehicles(user: User = Depends(current_user), db: Session = Depends(get_db)):
    # ponytail: no paging; add it with the Stage 2 dashboard.
    photos = images.front_photos(db, user.org_id, Inspection.vehicle_id)
    rows = db.scalars(select(Vehicle).where(Vehicle.org_id == user.org_id).order_by(Vehicle.plate))
    return [VehicleOut.model_validate(v).model_copy(update={"photo_id": photos.get(v.id)}) for v in rows]


@router.post("", response_model=VehicleOut, status_code=201)
def add_vehicle(body: VehicleIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    plans.require_room(db, user.org_id, "vehicles")
    vehicle = Vehicle(org_id=user.org_id, **body.model_dump() | {"plate": body.plate.upper()})
    db.add(vehicle)
    try:
        db.flush()
        audit.record(db, user, "vehicle.created", vehicle.id)
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "A vehicle with this plate already exists.")
    return vehicle


@router.get("/{vehicle_id}", response_model=VehicleDetail)
def get_vehicle(vehicle_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    vehicle = owned(db, Vehicle, vehicle_id, user)
    inspections = db.scalars(select(Inspection)
                             .where(Inspection.org_id == user.org_id, Inspection.vehicle_id == vehicle.id)
                             .order_by(Inspection.created_at.desc())).all()
    photos = images.front_photos(db, user.org_id, Inspection.vehicle_id)
    return VehicleDetail(**VehicleOut.model_validate(vehicle).model_dump() | {"photo_id": photos.get(vehicle.id)},
                         inspections=[InspectionSummary.model_validate(i) for i in inspections])


@router.delete("/{vehicle_id}", status_code=204)
def delete_vehicle(vehicle_id: uuid.UUID, user: User = Depends(manager), db: Session = Depends(get_db)):
    """Removes the vehicle with all its inspections, photos, findings and reports."""
    vehicle = owned(db, Vehicle, vehicle_id, user, lock=True)
    ids = db.scalars(select(Inspection.id).where(Inspection.vehicle_id == vehicle.id)).all()
    keys = cleanup.file_keys(db, user.org_id, ids)
    db.delete(vehicle)
    audit.record(db, user, "vehicle.deleted", vehicle.id, inspections=len(ids))
    db.commit()
    cleanup.delete_files(keys)
