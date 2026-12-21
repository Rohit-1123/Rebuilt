import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import COOKIE, current_user, hasher, token_hash, verify
from ..config import settings
from ..db import get_db
from ..models import LoginSession, Organisation, User, now
from ..schemas import Login, Me, PasswordChange, Signup
from ..seed import create
from ..services import audit, limits

router = APIRouter(prefix="/auth")


def me_out(db: Session, user: User) -> Me:
    org = db.get(Organisation, user.org_id)
    return Me(id=user.id, email=user.email, role=user.role, organisation=org.name, plan=org.plan)


def start_session(db: Session, user: User, response: Response) -> None:
    token, age = secrets.token_urlsafe(32), timedelta(hours=settings().session_hours)
    db.add(LoginSession(org_id=user.org_id, user_id=user.id, token_hash=token_hash(token), expires_at=now() + age))
    audit.record(db, user, "auth.login")
    db.commit()
    response.set_cookie(COOKIE, token, max_age=int(age.total_seconds()), httponly=True, samesite="lax",
                        secure=settings().cookie_secure)


@router.post("/signup", response_model=Me, status_code=201)
def signup(body: Signup, request: Request, response: Response, db: Session = Depends(get_db)):
    if not settings().signup_enabled:
        raise HTTPException(403, "Sign-up is closed.")
    limits.hit(f"signup:{limits.client_ip(request)}", 20, 3600)
    try:
        user = create(db, body.organisation, body.email.strip(), body.password)
    except IntegrityError:
        raise HTTPException(409, "That email already has an account.")
    start_session(db, user, response)
    return me_out(db, user)


@router.post("/login", response_model=Me)
def login(body: Login, request: Request, response: Response, db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    limits.hit(f"login-ip:{limits.client_ip(request)}", 100, 300)
    limits.hit(f"login:{email}", 10, 300)
    user = db.scalar(select(User).where(User.email == email))
    if not verify(user, body.password):
        if user:
            audit.record(db, user, "auth.login_failed")
            db.commit()
        raise HTTPException(401, "Wrong email or password.")
    start_session(db, user, response)
    return me_out(db, user)


@router.post("/password", status_code=204)
def change_password(body: PasswordChange, request: Request, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    limits.hit(f"password:{user.id}", 10, 300)
    if not verify(user, body.current):
        raise HTTPException(403, "Your current password is wrong.")
    user = db.get(User, user.id)
    user.password_hash = hasher.hash(body.new)
    # Sign out every other device.
    db.execute(delete(LoginSession).where(LoginSession.user_id == user.id,
                                          LoginSession.token_hash != token_hash(request.cookies[COOKIE])))
    audit.record(db, user, "auth.password_changed")
    db.commit()


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    if token := request.cookies.get(COOKIE):
        db.execute(delete(LoginSession).where(LoginSession.token_hash == token_hash(token)))
        db.commit()
    response.delete_cookie(COOKIE)


@router.get("/me", response_model=Me)
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return me_out(db, user)
