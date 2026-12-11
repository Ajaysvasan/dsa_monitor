import json
import os
import sqlite3
import time
from contextlib import contextmanager, closing
from pathlib import Path


def location():
    base = Path(os.getenv("XDG_DATA_HOME", Path.home() / ".local/share"))
    return Path(os.getenv("ASCEND_DB", base / "ascend/ascend.db")).expanduser()


@contextmanager
def database(write=False):
    with closing(sqlite3.connect(location(), timeout=15)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        with db:
            yield db


def initialize():
    path = location()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        scripts = sorted(Path(__file__).with_name("migrations").glob("*.sql"))
        if version > len(scripts):
            raise ValueError("Database requires a newer Ascend version")
        for i, script in enumerate(scripts, 1):
            if i > version:
                db.executescript(
                    f"BEGIN IMMEDIATE;{script.read_text()}\nPRAGMA user_version={i};COMMIT;"
                )
        if not version:
            root = Path(
                os.getenv("ASCEND_WORKSPACE", "~/Documents/DSA_in_cpp")
            ).expanduser()
            if root.is_dir():
                db.execute(
                    "INSERT INTO workspaces(path) VALUES(?)", (str(root.resolve()),)
                )
                db.commit()


def rows(db, sql, args=()):
    return [dict(r) for r in db.execute(sql, args)]


def event(db, kind, message, problem=None, contest=None, stamp=None):
    db.execute(
        "INSERT INTO events(stamp,kind,message,problem_id,contest_id) VALUES(?,?,?,?,?)",
        (time.time() if stamp is None else stamp, kind, message, problem, contest),
    )


def prefs(db):
    return {
        r["key"]: json.loads(r["value"])
        for r in db.execute("SELECT * FROM preferences")
    }


def backup(path):
    with closing(sqlite3.connect(location())) as src, closing(
        sqlite3.connect(path)
    ) as dest:
        src.backup(dest)
