"""Create a first organisation and owner: python -m app.seed (reads SEED_EMAIL, SEED_PASSWORD)."""
import os
import secrets
import uuid

from sqlalchemy import select

from .auth import hasher
from .db import factory
from .models import Organisation, User


def create(db, org_name: str, email: str, password: str, plan: str = "free") -> User:
    org_id = uuid.uuid4()
    db.add(Organisation(org_id=org_id, name=org_name, plan=plan))
    db.flush()
    user = User(org_id=org_id, email=email.lower(), password_hash=hasher.hash(password), role="owner")
    db.add(user)
    db.commit()
    return user


def seed() -> None:
    email = os.environ.get("SEED_EMAIL", "inspector@example.com").lower()
    with factory()() as db:
        if db.scalar(select(User).where(User.email == email)):
            return
        password = os.environ.get("SEED_PASSWORD") or secrets.token_urlsafe(9)
        create(db, "My organisation", email, password)
        print(f"\nCreated sign-in (shown once):  {email}  /  {password}\n", flush=True)


if __name__ == "__main__":
    seed()
