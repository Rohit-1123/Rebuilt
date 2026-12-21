"""Run the API for local development: starts a portable PostgreSQL if DATABASE_URL is not set."""
import os
import time

import uvicorn
from alembic import command
from alembic.config import Config

from app.config import DATA, ROOT, settings

_server = None  # keeps the portable PostgreSQL running as long as this process


def database() -> None:
    global _server
    if settings().database_url:
        return
    import pgserver
    import psycopg

    DATA.mkdir(parents=True, exist_ok=True)
    # After a force-close on Windows, PostgreSQL can look alive for a few seconds before dying, and its crash
    # recovery can take far longer than pgserver's 10 second start timeout. So probe, and keep trying.
    for attempt in range(30):
        try:
            if _server is None:
                _server = pgserver.get_server(DATA / "pg")
            else:
                _server.ensure_postgres_running()
            with psycopg.connect(_server.get_uri(), connect_timeout=5) as connection:
                connection.execute("SELECT 1")
            break
        except Exception as error:
            if attempt == 29:
                raise
            print(f"Waiting for PostgreSQL ({type(error).__name__})", flush=True)
            time.sleep(3)
    os.environ["DATABASE_URL"] = _server.get_uri()
    settings.cache_clear()


if __name__ == "__main__":
    os.chdir(ROOT)
    if "billing" not in settings().model_fields_set:
        os.environ["BILLING"] = "simulated"
        settings.cache_clear()
    database()
    command.upgrade(Config("alembic.ini"), "head")
    # The installed app has no console to show a generated password, so people sign up in the app instead.
    if not os.environ.get("REBUILT_NO_SEED"):
        from app.seed import seed

        seed()
    uvicorn.run("app.main:app", 
                # The Next.js proxy forwards a client-supplied X-Forwarded-For unchanged, so do not trust it.
                host="127.0.0.1", port=int(os.environ.get("API_PORT", 8000)), proxy_headers=False)
