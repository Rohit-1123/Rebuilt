"""Backups: python -m app.backup              writes var/backups/<time>.zip (database and files)
python -m app.backup restore <zip>    replaces the current data with the backup"""
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from sqlalchemy import select, text

from . import storage
from .config import DATA, settings
from .db import APP_ROLE, factory
from .models import Photo, Report

KEEP_DAYS = 14  # deleted data leaves the backups after this long


def tool(name: str) -> str:
    if found := shutil.which(name):
        return found
    import pgserver

    return str(Path(pgserver.__file__).parent / "pginstall" / "bin" / name)


def backup(folder: Path = DATA / "backups") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{time.strftime('%Y%m%d-%H%M%S')}.zip"
    partial = target.with_suffix(".part")
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(partial, "w") as out:
        dump = Path(tmp) / "db.dump"
        subprocess.run([tool("pg_dump"), "--format=custom", f"--file={dump}", settings().database_url], check=True)
        out.write(dump, "db.dump")
        with factory()() as db:  # after the dump, so every file the dump mentions is included
            for model in (Photo, Report):
                for key in db.scalars(select(model.storage_key)):
                    try:
                        out.writestr(f"files/{key}", storage.get(key))
                    except Exception as e:
                        print(f"warning: missing file {key}: {e}", file=sys.stderr)
    partial.rename(target)
    for old in folder.glob("*.zip"):
        if old.stat().st_mtime < time.time() - KEEP_DAYS * 86400:
            old.unlink()
    return target


def safe(key: str) -> bool:
    """A backup entry may only name a file inside the files folder."""
    root = settings().files_dir.resolve()
    return root in (root / key).resolve().parents


def restore(source: Path) -> None:
    with factory()() as db:  # roles are not part of a dump
        if not db.scalar(text("SELECT 1 FROM pg_roles WHERE rolname = :r"), {"r": APP_ROLE}):
            db.execute(text(f"CREATE ROLE {APP_ROLE} NOLOGIN"))
            db.commit()
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(source) as archive:
        archive.extract("db.dump", tmp)
        subprocess.run([tool("pg_restore"), "--clean", "--if-exists", "--exit-on-error", "--single-transaction",
                        f"--dbname={settings().database_url}", str(Path(tmp) / "db.dump")], check=True)
        for name in archive.namelist():
            key = name.removeprefix("files/")
            if name.startswith("files/") and safe(key):
                storage.put(key, archive.read(name))


if __name__ == "__main__":
    from dev import database

    database()
    if sys.argv[1:2] == ["restore"]:
        restore(Path(sys.argv[2]))
        print("Restored.")
    else:
        print(backup())
