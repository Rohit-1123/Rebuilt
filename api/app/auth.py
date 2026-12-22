import hashlib

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error, InvalidHashError
from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db, set_tenant
from .models import LoginSession, User, now
from .services import limits

COOKIE = "session"
hasher = PasswordHasher()
_DUMMY = hasher.hash("not a real password")


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def verify(user: User | None, password: str) -> bool:
    try:
        # Hash even for unknown emails so response time does not reveal them.
        hasher.verify(user.password_hash if user else _DUMMY, password)
    except (Argon2Error, InvalidHashError):  # removed members have no real hash
        return False
    return user is not None and user.active


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE)
    user = token and db.scalar(
        select(User).join(LoginSession, LoginSession.user_id == User.id)
        .where(LoginSession.token_hash == token_hash(token), LoginSession.expires_at > now(), User.active))
    if not user:
        raise HTTPException(401, "Sign in to continue.")
    limits.hit(f"user:{user.id}", settings().rate_per_minute, 60)
    set_tenant(db, user.org_id)
    return user


def require(*roles: str):
    def check(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Your role does not allow this.")
        return user

    return check


manager = require("owner", "manager")
owner = require("owner")


def owned(db: Session, model, id_, user: User, *, lock: bool = False):
    """The only way routes load a record by id: filtered by organisation, 404 otherwise."""
    q = select(model).where(model.id == id_, model.org_id == user.org_id)
    row = db.scalar(q.with_for_update() if lock else q)
    if not row:
        raise HTTPException(404, "Not found.")
    return row
