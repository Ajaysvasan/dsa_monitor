"""Own the single-process worker lock during serving and offline restore."""

import argparse
import fcntl
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path
import uvicorn
from .db import backup, initialize, location


@contextmanager
def exclusive():
    path = location()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.with_suffix(".lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("Stop the running Ascend server first") from exc
        yield


def restore(source):
    source = Path(source).expanduser().resolve(strict=True)
    if source == location().resolve():
        raise ValueError("Choose a separate backup file")
    initialize()
    with closing(
        sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)
    ) as src, closing(sqlite3.connect(location())) as dest:
        src.execute("PRAGMA trusted_schema=OFF")
        if (
            src.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
            or src.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Backup failed integrity checks")
        schema = "SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"
        if (
            src.execute(schema).fetchall() != dest.execute(schema).fetchall()
            or src.execute("PRAGMA user_version").fetchone()
            != dest.execute("PRAGMA user_version").fetchone()
        ):
            raise ValueError("Backup schema must match this version of Ascend")
        saved = location().with_name(f"pre-restore-{time.time_ns()}.db")
        backup(saved)
        src.backup(dest)
        return saved


def main():
    p = argparse.ArgumentParser()
    p.add_argument("command", nargs="?", default="serve", choices=["serve", "restore"])
    p.add_argument("file", nargs="?")
    p.add_argument("--port", type=int, default=8765)
    args = p.parse_args()
    with exclusive():
        if args.command == "restore":
            if not args.file:
                p.error("restore requires a backup file")
            print("Restored. Previous state saved to", restore(args.file))
        else:
            uvicorn.run("ascend.api:app", host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
