from functools import lru_cache

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from .config import settings

APP_ROLE = "rebuilt_app"  # cannot bypass row-level security; created by migration 0002


@lru_cache
def factory() -> sessionmaker[Session]:
    url = settings().database_url.replace("postgresql://", "postgresql+psycopg://", 1)
    return sessionmaker(create_engine(url, pool_pre_ping=True), expire_on_commit=False)


def get_db():
    with factory()() as session:
        yield session


def _restrict(connection, org_id: str) -> None:
    connection.execute(text(f"SET LOCAL ROLE {APP_ROLE}"))
    connection.execute(text("SELECT set_config('app.org_id', :org, true)"), {"org": org_id})


@event.listens_for(Session, "after_begin")
def _reapply(session, transaction, connection):
    if org_id := session.info.get("org_id"):
        _restrict(connection, org_id)


def set_tenant(db: Session, org_id) -> None:
    """From here on this session can only see and change one organisation's rows."""
    db.info["org_id"] = str(org_id)
    if db.in_transaction():
        _restrict(db.connection(), str(org_id))
