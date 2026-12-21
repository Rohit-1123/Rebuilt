from sqlalchemy.orm import Session

from ..models import AuditEntry


def record(db: Session, actor, action: str, target=None, **detail) -> None:
    """Added to the caller's transaction, so the entry exists exactly when the change does."""
    db.add(AuditEntry(org_id=actor.org_id, user_id=actor.id, action=action,
                      target_id=str(target) if target else None, detail=detail))
