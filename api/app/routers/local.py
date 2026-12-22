"""Things that only make sense when the app runs on the user's own PC (settings().local_app)."""
import threading
import uuid

from fastapi import APIRouter, Depends, HTTPException
from reportlab.graphics.barcode.qrencoder import QRCode, QRErrorCorrectLevel
from sqlalchemy.orm import Session

from .. import backup, phone
from ..auth import current_user, owned, owner
from ..config import settings
from ..db import get_db
from ..models import Inspection, User
from ..schemas import BackupOut, PhoneLink
from ..services import audit


def local_only() -> None:
    if not settings().local_app:
        raise HTTPException(404, "Not found.")


router = APIRouter(dependencies=[Depends(local_only)])
_backing_up = threading.Lock()


@router.post("/backup", response_model=BackupOut)
def make_backup(user: User = Depends(owner), db: Session = Depends(get_db)):
    """Written to this PC's disk and never sent: it holds every organisation in the database."""
    if not _backing_up.acquire(blocking=False):
        raise HTTPException(409, "A backup is already being made.")
    try:
        audit.record(db, user, "backup.created")
        db.commit()
        path = backup.backup()
    finally:
        _backing_up.release()
    return BackupOut(path=str(path), size=path.stat().st_size)


def qr_path(text: str) -> tuple[int, str]:
    """(modules per side, SVG path) for a QR code."""
    code = QRCode(None, QRErrorCorrectLevel.M)
    code.addData(text)
    code.make()
    size = code.getModuleCount()
    return size, "".join(f"M{c} {r}h1v1h-1z" for r in range(size) for c in range(size) if code.isDark(r, c))


@router.post("/inspections/{inspection_id}/phone", response_model=PhoneLink)
def use_phone(inspection_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if owned(db, Inspection, inspection_id, user).status != "draft":
        raise HTTPException(409, "This inspection is completed and can no longer change.")
    url = phone.pair(user, inspection_id)
    size, path = qr_path(url)
    audit.record(db, user, "phone.linked", inspection_id)
    db.commit()
    return PhoneLink(url=url, minutes=phone.MINUTES, qr_size=size, qr_path=path)


@router.delete("/inspections/{inspection_id}/phone", status_code=204)
def stop_phone(inspection_id: uuid.UUID, user: User = Depends(current_user), db: Session = Depends(get_db)):
    owned(db, Inspection, inspection_id, user)
    phone.unpair(inspection_id)
