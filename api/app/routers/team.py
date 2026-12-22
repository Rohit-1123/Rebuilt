"""Members and roles. Owners manage everyone; managers manage inspectors. Nobody changes themselves."""
import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import hasher, manager, owned
from ..db import get_db
from ..models import LoginSession, User
from ..schemas import MemberIn, MemberOut, MemberPatch, NewPassword
from ..services import audit, plans

router = APIRouter(prefix="/members")


def allow(actor: User, *roles: str) -> None:
    if actor.role != "owner" and any(r != "inspector" for r in roles):
        raise HTTPException(403, "Only an owner can manage owners and managers.")


def target(db: Session, member_id: uuid.UUID, actor: User) -> User:
    member = owned(db, User, member_id, actor, lock=True)
    if not member.active:
        raise HTTPException(404, "Not found.")
    if member.id == actor.id:
        raise HTTPException(409, "You cannot change your own account here.")
    allow(actor, member.role)
    return member


def shown(member: User, password: str | None) -> NewPassword:
    return NewPassword(**MemberOut.model_validate(member).model_dump(), password=password)


@router.get("", response_model=list[MemberOut])
def members(user: User = Depends(manager), db: Session = Depends(get_db)):
    return db.scalars(select(User).where(User.org_id == user.org_id, User.active).order_by(User.email)).all()


@router.post("", response_model=NewPassword, status_code=201)
def add(body: MemberIn, user: User = Depends(manager), db: Session = Depends(get_db)):
    allow(user, body.role)
    plans.require_room(db, user.org_id, "members")
    password = secrets.token_urlsafe(12)
    member = User(org_id=user.org_id, email=body.email, role=body.role, password_hash=hasher.hash(password))
    db.add(member)
    try:
        db.flush()
    except IntegrityError:
        raise HTTPException(409, "That email already has an account.")
    audit.record(db, user, "member.added", member.id, role=member.role)
    db.commit()
    return shown(member, password)


@router.patch("/{member_id}", response_model=NewPassword)
def change(member_id: uuid.UUID, body: MemberPatch, user: User = Depends(manager), db: Session = Depends(get_db)):
    member, password = target(db, member_id, user), None
    if body.role:
        allow(user, body.role)
        audit.record(db, user, "member.role", member.id, before=member.role, after=body.role)
        member.role = body.role
    if body.reset_password:
        password = secrets.token_urlsafe(12)
        member.password_hash, member.recovery_hash = hasher.hash(password), None
        db.execute(delete(LoginSession).where(LoginSession.user_id == member.id))
        audit.record(db, user, "member.password_reset", member.id)
    db.commit()
    return shown(member, password)


@router.delete("/{member_id}", status_code=204)
def remove(member_id: uuid.UUID, user: User = Depends(manager), db: Session = Depends(get_db)):
    """The row stays (their inspections point at it) but the email and password are erased."""
    member = target(db, member_id, user)
    member.active, member.email, member.password_hash = False, f"removed-{member.id}@removed.invalid", "removed"
    member.recovery_hash = None
    db.execute(delete(LoginSession).where(LoginSession.user_id == member.id))
    audit.record(db, user, "member.removed", member.id)
    db.commit()
