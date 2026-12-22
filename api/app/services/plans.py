"""Plan limits. Monthly usage is counted from the audit log, so deleting data does not refund it."""
import uuid

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import AuditEntry, Organisation, User, Vehicle, now

PLANS = {
    "free": {"vehicles": 3, "inspections_per_month": 10, "members": 2},
    "pro": {"vehicles": 50, "inspections_per_month": 500, "members": 10},
    "business": {"vehicles": 1000, "inspections_per_month": 20000, "members": 200},
}


def usage(db: Session, org_id: uuid.UUID) -> dict:
    month = now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    def count(model, *where):
        return db.scalar(select(func.count()).select_from(model).where(model.org_id == org_id, *where))

    return {
        "vehicles": count(Vehicle),
        "inspections_per_month": count(AuditEntry, AuditEntry.action == "inspection.created",
                                       AuditEntry.created_at >= month),
        "members": count(User, User.active),
    }


def require_room(db: Session, org_id: uuid.UUID, what: str) -> None:
    if settings().billing == "off":
        return  # nothing is being sold, so nothing is limited
    # Locking the organisation row stops two requests both taking the last place.
    org = db.scalar(select(Organisation).where(Organisation.org_id == org_id).with_for_update())
    limit = PLANS[org.plan][what]
    if usage(db, org_id)[what] >= limit:
        label = what.replace("_per_month", " this month").replace("_", " ")
        raise HTTPException(402, f"Your {org.plan} plan allows {limit} {label}. Ask the owner to upgrade.")
