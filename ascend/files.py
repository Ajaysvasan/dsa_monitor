import asyncio
import hashlib
import os
import re
import shutil
import time
from pathlib import Path
from .db import database, rows, event
from .repository import identify

LANG = {
    ".cpp": "C++",
    ".cc": "C++",
    ".cxx": "C++",
    ".java": "Java",
    ".py": "Python",
    ".js": "JavaScript",
    ".ts": "TypeScript",
    ".c": "C",
    ".rs": "Rust",
    ".go": "Go",
}


def scan(work):
    root = Path(work["path"])
    if not root.is_dir():
        raise ValueError("Directory is unavailable")
    exclude = set(work["exclusions"].split(","))
    extensions = set(work["extensions"].split(","))
    found = {}

    def failed(error):
        raise error

    for directory, dirs, names in os.walk(root, onerror=failed):
        dirs[:] = [d for d in dirs if d not in exclude and not d.startswith(".")]
        for name in names:
            p = Path(directory) / name
            if p.suffix.lower() not in extensions or p.is_symlink() or not p.is_file():
                continue
            st = p.stat()
            found[str(p.relative_to(root))] = (f"{st.st_dev}:{st.st_ino}", st.st_mtime)
    with database(True) as db:
        existing = rows(
            db, "SELECT * FROM files WHERE workspace_id=? AND present=1", (work["id"],)
        )
        by_path = {r["path"]: r for r in existing}
        missing = {}
        for r in existing:
            if r["path"] not in found:
                missing.setdefault(r["identity"], []).append(r)
                db.execute("UPDATE files SET present=0 WHERE id=?", (r["id"],))
        for path, (identity, mtime) in found.items():
            old = by_path.get(path)
            if old and old["modified"] == mtime and identity == old["identity"]:
                continue
            content = (root / path).read_bytes()
            digest = hashlib.sha256(content).hexdigest()
            candidates = missing.get(identity, [])
            renamed = (
                not old and len(candidates) == 1 and candidates[0]["hash"] == digest
            )
            if renamed:
                old = candidates.pop()
            if old:
                db.execute(
                    "UPDATE files SET path=?,identity=?,modified=?,hash=?,present=1 WHERE id=?",
                    (path, identity, mtime, digest, old["id"]),
                )
                action = "Moved" if renamed else "Modified"
            else:
                urls = set(
                    re.findall(
                        r"https?://(?:leetcode.com/problems/[\w-]+|codeforces.com/(?:contest/\d+/problem/\w+|problemset/problem/\d+/\w+)|atcoder.jp/contests/[\w-]+/tasks/\w+)",
                        content[:16000].decode(errors="replace"),
                    )
                )
                match = None
                detected_url = None
                if len(urls) == 1:
                    detected_url = identify(next(iter(urls)))[2]
                    match = db.execute(
                        "SELECT id FROM problems WHERE url=?",
                        (detected_url,),
                    ).fetchone()
                if (
                    not urls
                    and match is None
                    and work.get("filename_pattern")
                    and not re.search(rb"https?://", content[:16000])
                ):
                    prefix, suffix = work["filename_pattern"].split("{title}")
                    stem = Path(path).stem
                    if stem.startswith(prefix) and stem.endswith(suffix):
                        title = (
                            stem[len(prefix) : len(stem) - len(suffix)]
                            .replace("_", " ")
                            .replace("-", " ")
                        )
                        candidates = db.execute(
                            "SELECT id FROM problems WHERE title=? COLLATE NOCASE",
                            (title,),
                        ).fetchall()
                        match = candidates[0] if len(candidates) == 1 else None
                db.execute(
                    "INSERT INTO files(workspace_id,path,identity,language,discovered,modified,hash,problem_id,detected_url) VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        work["id"],
                        path,
                        identity,
                        LANG.get(Path(path).suffix.lower()),
                        time.time(),
                        mtime,
                        digest,
                        match[0] if match else None,
                        detected_url,
                    ),
                )
                action = "Discovered"
            event(db, "local", f"{action} · {path}")
        for group in missing.values():
            for r in group:
                event(db, "local", f"Removed · {r['path']}", r["problem_id"])


async def watch(work):
    proc = None
    reader = None
    changed = asyncio.Event()

    async def consume():
        while await proc.stdout.readline():
            changed.set()
        changed.set()

    try:
        if shutil.which("inotifywait"):
            proc = await asyncio.create_subprocess_exec(
                "inotifywait",
                "-q",
                "-m",
                "-r",
                "-e",
                "close_write,create,delete,move",
                "--format",
                "%e",
                "--",
                work["path"],
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            reader = asyncio.create_task(consume())
        while True:
            changed.clear()
            await asyncio.to_thread(scan, work)
            with database(True) as db:
                db.execute(
                    "UPDATE workspaces SET state=? WHERE id=?",
                    ("Watching" if proc else "Polling", work["id"]),
                )
            if proc:
                try:
                    await asyncio.wait_for(changed.wait(), 60)
                    if reader.done():
                        raise ValueError("Filesystem monitor stopped")
                    await asyncio.sleep(0.4)
                except TimeoutError:
                    pass
            else:
                await asyncio.sleep(30)
    except Exception as exc:
        with database(True) as db:
            db.execute(
                "UPDATE workspaces SET state=? WHERE id=?", (str(exc)[:180], work["id"])
            )
        await asyncio.sleep(30)
    finally:
        if reader:
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
        if proc and proc.returncode is None:
            proc.terminate()
            await proc.wait()
