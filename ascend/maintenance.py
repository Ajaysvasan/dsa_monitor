import os
import time
from pathlib import Path
from .db import database, prefs, backup, location


def scheduled_backup():
    with database() as db:
        config = prefs(db)
    days = int(config.get("backup_days", 0))
    if days <= 0:
        return
    folder = location().parent / "backups"
    folder.mkdir(mode=0o700, exist_ok=True)
    copies = sorted(folder.glob("ascend-auto-*.db"))
    if copies and time.time() - copies[-1].stat().st_mtime < days * 86400:
        return
    temp = folder / "in-progress.tmp"
    backup(temp)
    temp.replace(folder / f"ascend-auto-{time.time_ns()}.db")
    for old in sorted(folder.glob("ascend-auto-*.db"))[
        : -int(config.get("backup_keep", 7))
    ]:
        old.unlink()
