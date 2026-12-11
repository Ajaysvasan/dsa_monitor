import asyncio
import base64
import json
import sqlite3
import re
import tempfile
import time
import zipfile
from xml.etree import ElementTree
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
from fastapi import FastAPI, Body, Request
from fastapi.responses import StreamingResponse, JSONResponse, Response, FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, Field
from . import analytics, training, sheets, platforms
from datetime import datetime
from .db import location, initialize, database, rows, prefs, event, backup
import logging
from .maintenance import scheduled_backup
from .history import HistoricalSubmission, import_history
from .files import watch, LANG
from .repository import Problem, save_problem, STATES

workers = {}


async def scheduler():
    last_maintenance = 0
    try:
        while True:
            with database(True) as db:
                training.expire(db)
                accounts = rows(
                    db,
                    "SELECT * FROM accounts WHERE enabled=1 AND next_run<=?",
                    (time.time(),),
                )
                spaces = rows(db, "SELECT * FROM workspaces")
            for kind, items, func in [
                ("account", accounts, platforms.sync),
                ("directory", spaces, watch),
            ]:
                for record in items:
                    key = (kind, record["id"])
                    if key not in workers or workers[key].done():
                        workers[key] = asyncio.create_task(func(record))
            if time.monotonic() - last_maintenance >= 60:
                last_maintenance = time.monotonic()
                try:
                    await asyncio.to_thread(scheduled_backup)
                except (ValueError, OSError, sqlite3.Error):
                    logging.getLogger("ascend.maintenance").exception(
                        "Scheduled backup failed"
                    )
            await asyncio.sleep(1)
    finally:
        for task in workers.values():
            task.cancel()
        await asyncio.gather(*workers.values(), return_exceptions=True)
        workers.clear()


@asynccontextmanager
async def lifespan(app):
    initialize()
    with database(True) as db:
        db.execute("UPDATE accounts SET next_run=0 WHERE failures=0")
        db.execute("UPDATE workspaces SET state='Reconciling'")
    task = asyncio.create_task(scheduler())
    yield
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


app = FastAPI(title="Ascend", lifespan=lifespan)
app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver"],
)


@app.middleware("http")
async def origin_check(request, call_next):
    origin = request.headers.get("origin")
    if (
        request.method not in ("GET", "HEAD", "OPTIONS")
        and origin
        and urlsplit(origin).netloc != request.headers.get("host")
    ):
        return JSONResponse({"detail": "Cross-origin write rejected"}, status_code=403)
    return await call_next(request)


@app.exception_handler(ValueError)
@app.exception_handler(sqlite3.IntegrityError)
async def invalid(request, exc):
    return JSONResponse({"detail": str(exc)}, status_code=422)


@app.get("/api/state")
def state():
    with database() as db:
        evidence = analytics.summary(db)
        week = datetime.now(
            ZoneInfo(prefs(db).get("timezone", "Asia/Kolkata"))
        ).strftime("%G-W%V")
        return dict(
            total_solved=db.execute(
                """SELECT count(*) FROM problems p WHERE p.status='Solved' OR p.declared_status='Solved' OR EXISTS(SELECT 1 FROM submissions WHERE problem_id=p.id AND verdict='AC') OR EXISTS(SELECT 1 FROM attempts WHERE problem_id=p.id AND result IN ('Independent','With hints','With editorial'))"""
            ).fetchone()[0],
            latest_submissions=rows(
                db,
                "SELECT s.*,p.title FROM submissions s JOIN problems p ON p.id=s.problem_id ORDER BY stamp DESC LIMIT 5",
            ),
            week_solved=evidence["first_solved"]["week"].get(week, 0),
            problems=rows(
                db,
                "SELECT p.*,(SELECT count(*) FROM attempts WHERE problem_id=p.id) attempt_count,(SELECT max(start) FROM attempts WHERE problem_id=p.id) last_attempt,(SELECT max(end-start) FROM attempts WHERE problem_id=p.id AND end IS NOT NULL) duration FROM problems p ORDER BY id DESC",
            ),
            collections=rows(
                db,
                "SELECT c.*,count(m.problem_id) size,count(CASE WHEN p.status='Solved' THEN 1 END) solved FROM collections c LEFT JOIN members m ON c.id=m.collection_id LEFT JOIN problems p ON p.id=m.problem_id GROUP BY c.id",
            ),
            members=rows(db, "SELECT * FROM members"),
            accounts=rows(db, "SELECT * FROM accounts"),
            workspaces=rows(db, "SELECT * FROM workspaces"),
            files=rows(db, "SELECT * FROM files ORDER BY discovered DESC"),
            open=rows(
                db,
                "SELECT a.*,p.title FROM attempts a JOIN problems p ON a.problem_id=p.id WHERE end IS NULL",
            ),
            contests=rows(db, "SELECT * FROM contests ORDER BY id DESC"),
            stash=rows(db, "SELECT problem_id FROM stash"),
            events=rows(
                db, "SELECT * FROM events ORDER BY stamp DESC,id DESC LIMIT 200"
            ),
            prefs=prefs(db),
            analytics=evidence,
            limits=platforms.LIMITATIONS,
        )


@app.get("/api/stream")
async def stream(request: Request):
    async def updates():
        conn = sqlite3.connect(location())
        try:
            previous = None
            ticks = 0
            while not await request.is_disconnected():
                version = conn.execute("PRAGMA data_version").fetchone()[0]
                if version != previous:
                    yield f"data: {version}\n\n"
                    previous = version
                elif ticks % 15 == 0:
                    yield ": keepalive\n\n"
                ticks += 1
                await asyncio.sleep(1)
        finally:
            conn.close()

    return StreamingResponse(
        updates(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


@app.get("/api/analytics")
def metrics(
    start: float = 0, end: float | None = None, difficulty: str = "", source: str = ""
):
    with database() as db:
        return analytics.summary(db, start, end, difficulty, source)


@app.get("/api/events")
def activity(
    kind: str = "",
    problem: int | None = None,
    contest: int | None = None,
    start: float = 0,
    end: float = 1e15,
):
    with database() as db:
        return rows(
            db,
            "SELECT * FROM events WHERE (?='' OR kind=?) AND (? IS NULL OR problem_id=?) AND (? IS NULL OR contest_id=?) AND stamp BETWEEN ? AND ? ORDER BY stamp DESC,id DESC",
            (kind, kind, problem, problem, contest, contest, start, end),
        )


@app.put("/api/settings")
def settings(data: dict = Body()):
    if "navigation" in data:
        keys = data["navigation"].split(",")
        assigned = list(filter(None, keys))
        if (
            len(keys) != 10
            or len(set(assigned)) != len(assigned)
            or any(not re.fullmatch("[a-z]", k) for k in assigned)
        ):
            raise ValueError(
                "Provide ten comma-separated navigation keys. Each assigned key must be a unique lowercase letter."
            )
    for key, low, high in [
        ("backup_days", 0, 365),
        ("backup_keep", 1, 100),
        ("font", 11, 20),
        ("minutes", 1, 10080),
        ("count", 1, 200),
    ]:
        if key in data and not low <= int(data[key]) <= high:
            raise ValueError(f"{key} must be between {low} and {high}")
    if "timezone" in data:
        try:
            ZoneInfo(data["timezone"])
        except (ValueError, KeyError):
            raise ValueError("Unknown IANA timezone")
    if "weights" in data and (
        not isinstance(data["weights"], dict)
        or any(
            not isinstance(x, (float, int)) or not 0 <= x <= 100
            for x in data["weights"].values()
        )
    ):
        raise ValueError("Weights must be numbers between 0 and 100")
    with database(True) as db:
        db.executemany(
            "INSERT OR REPLACE INTO preferences VALUES(?,?)",
            [(k, json.dumps(v)) for k, v in data.items()],
        )


@app.post("/api/problems")
def add_problem(p: Problem):
    with database(True) as db:
        return save_problem(db, p)


@app.get("/api/search")
def search(q: str):
    tokens = re.findall(r"\w+", q)[:32]
    if not tokens:
        return []
    query = " AND ".join('"' + t + '"*' for t in tokens)
    with database() as db:
        return rows(
            db,
            "SELECT rowid id FROM problem_search WHERE problem_search MATCH ? ORDER BY rank",
            (query,),
        )


@app.get("/api/problems/{pid}")
def detail(pid: int):
    with database() as db:
        return dict(
            equivalents=rows(
                db,
                "SELECT * FROM equivalent_problems WHERE left_id=? OR right_id=?",
                (pid, pid),
            ),
            attempts=rows(
                db,
                "SELECT * FROM attempts WHERE problem_id=? ORDER BY start DESC",
                (pid,),
            ),
            submissions=rows(
                db,
                "SELECT * FROM submissions WHERE problem_id=? ORDER BY stamp DESC",
                (pid,),
            ),
            stash=rows(db, "SELECT details FROM stash WHERE problem_id=?", (pid,)),
        )


@app.patch("/api/problems/{pid}")
def edit_problem(pid: int, p: Problem):
    if p.status not in STATES:
        raise ValueError("Invalid status")
    with database(True) as db:
        before = db.execute("SELECT * FROM problems WHERE id=?", (pid,)).fetchone()
        if not before:
            raise ValueError("Problem missing")
        db.execute(
            "UPDATE problems SET title=?,status=?,topics=?,notes=?,statement=?,difficulty=?,priority=? WHERE id=?",
            (
                p.title,
                p.status,
                p.topics,
                p.notes,
                p.statement,
                p.difficulty,
                p.priority,
                pid,
            ),
        )
        db.execute("UPDATE problems SET declared_status=? WHERE id=?", (p.status, pid))
        event(
            db,
            "edit",
            f"Edited {p.title} · previous metadata {json.dumps(dict(before))}",
            pid,
        )


@app.put("/api/stash/{pid}")
def stash(pid: int, data: dict[str, str], due: float | None = None):
    with database(True) as db:
        db.execute("INSERT OR REPLACE INTO stash VALUES(?,?)", (pid, json.dumps(data)))
        if due:
            db.execute("UPDATE problems SET due=? WHERE id=?", (due, pid))
        event(db, "revision", "Saved stash notes", pid)


class Collection(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    notes: str = ""
    tags: str = ""
    preferences: str = "{}"

    def model_post_init(self, context):
        rules = json.loads(self.preferences)
        if not isinstance(rules, dict) or set(rules) - {
            "minutes",
            "count",
            "mode",
            "difficulty",
            "min_priority",
        }:
            raise ValueError(
                "Collection preferences accept minutes, count, mode, difficulty and min_priority"
            )
        training.Rules(**rules)


@app.post("/api/collections")
def collection(c: Collection):
    with database(True) as db:
        return db.execute(
            "INSERT INTO collections(name,notes,tags,preferences) VALUES(?,?,?,?)",
            tuple(c.model_dump().values()),
        ).lastrowid


@app.put("/api/collections/{cid}")
def rename(cid: int, c: Collection):
    with database(True) as db:
        db.execute(
            "UPDATE collections SET name=?,notes=?,tags=?,preferences=? WHERE id=?",
            (*c.model_dump().values(), cid),
        )


@app.delete("/api/collections/{cid}")
def remove(cid: int):
    with database(True) as db:
        db.execute("DELETE FROM collections WHERE id=?", (cid,))


@app.put("/api/collections/{cid}/{pid}")
def member(cid: int, pid: int, remove: bool = False):
    with database(True) as db:
        db.execute(
            (
                "DELETE FROM members WHERE collection_id=? AND problem_id=?"
                if remove
                else "INSERT OR IGNORE INTO members VALUES(?,?)"
            ),
            (cid, pid),
        )


class Sheet(BaseModel):
    filename: str
    content: str = Field(max_length=11_000_000)
    name: str = "Imported sheet"
    mapping: dict[str, str] = {}


@app.post("/api/sheets/{action}")
def sheet(action: str, s: Sheet):
    try:
        data = sheets.parse(s.filename, base64.b64decode(s.content, validate=True))
    except (OSError, KeyError, zipfile.BadZipFile, ElementTree.ParseError) as exc:
        raise ValueError("Unreadable spreadsheet file") from exc
    if action == "preview":
        return dict(columns=list(data[0]), sample=data[:3], count=len(data))
    if action != "import":
        raise ValueError("Unknown sheet action")
    with database(True) as db:
        return sheets.import_rows(db, s.name, data, s.mapping)


@app.get("/api/export/collection/{cid}/{fmt}")
def collection_export(cid: int, fmt: str):
    with database() as db:
        return Response(
            sheets.export_sheet(db, cid, fmt),
            headers={
                "Content-Disposition": f'attachment; filename="collection-{cid}.{fmt}"'
            },
        )


@app.get("/api/export/{kind}")
def export(kind: str):
    with database() as db:
        if kind == "analytics":
            data = analytics.summary(db)
        elif kind == "contests":
            data = [
                training.report(db, c[0]) for c in db.execute("SELECT id FROM contests")
            ]
        elif kind == "revision":
            data = rows(db, "SELECT * FROM attempts WHERE source='revision'")
        elif kind in ("problems", "attempts", "submissions", "events"):
            data = rows(db, f"SELECT * FROM {kind}")
        else:
            raise ValueError("Unknown export")
        return Response(
            json.dumps(data, indent=2),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{kind}.json"'},
        )


@app.get("/api/backup")
def download_backup():
    with tempfile.NamedTemporaryFile(delete=False) as f:
        path = Path(f.name)
    backup(path)
    return FileResponse(
        path, filename="ascend-backup.db", background=BackgroundTask(path.unlink)
    )


class Account(BaseModel):
    platform: str
    handle: str
    interval: int = Field(default=300, ge=60, le=86400)


@app.post("/api/accounts")
def account(a: Account):
    username = platforms.handle(a.platform, a.handle.strip())
    with database(True) as db:
        db.execute(
            """INSERT INTO accounts(platform,handle,interval) VALUES(?,?,?) ON CONFLICT(platform,handle) DO UPDATE SET enabled=1,interval=excluded.interval,next_run=0""",
            (a.platform, username, a.interval),
        )


@app.post("/api/accounts/{aid}/{action}")
async def manage_account(aid: int, action: str):
    task = workers.get(("account", aid))
    if task and not task.done():
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    with database(True) as db:
        if action == "disconnect":
            db.execute(
                "UPDATE accounts SET enabled=0,message=? WHERE id=?",
                ("Disconnected", aid),
            )
        elif action in ("sync", "full"):
            db.execute(
                "UPDATE accounts SET next_run=0,checkpoint=CASE WHEN ? THEN 0 ELSE checkpoint END WHERE id=?",
                (action == "full", aid),
            )
        else:
            raise ValueError("Unknown account action")


class Workspace(BaseModel):
    path: str
    exclusions: str = ".git,node_modules,build,.venv,target"
    extensions: str = ",".join(LANG)
    filename_pattern: str = ""


@app.post("/api/workspaces")
async def workspace(w: Workspace):
    path = Path(w.path).expanduser().resolve()
    if (
        not path.is_dir()
        or path == Path("/")
        or not set(w.extensions.split(",")) <= set(LANG)
    ):
        raise ValueError("Choose a readable source directory and supported extensions")
    if w.filename_pattern and w.filename_pattern.count("{title}") != 1:
        raise ValueError("Filename convention must contain one {title} token")
    with database(True) as db:
        wid = db.execute(
            """INSERT INTO workspaces(path,exclusions,extensions,filename_pattern) VALUES(?,?,?,?) ON CONFLICT(path) DO UPDATE SET exclusions=excluded.exclusions,extensions=excluded.extensions,filename_pattern=excluded.filename_pattern RETURNING id""",
            (str(path), w.exclusions, w.extensions, w.filename_pattern),
        ).fetchone()[0]
    task = workers.get(("directory", wid))
    if task:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


@app.put("/api/files/{fid}")
def link_file(fid: int, pid: int | None = None, ignore: bool = False):
    with database(True) as db:
        db.execute(
            "UPDATE files SET problem_id=?,ignored=? WHERE id=?", (pid, ignore, fid)
        )


@app.get("/api/files/{fid}/source")
def source(fid: int):
    with database() as db:
        r = db.execute(
            "SELECT w.path root,f.path,f.hash FROM files f JOIN workspaces w ON w.id=f.workspace_id WHERE f.id=? AND present=1",
            (fid,),
        ).fetchone()
        if not r:
            raise ValueError("File unavailable")
        p = Path(r["root"]) / r["path"]
        if p.resolve() != p or not p.is_file() or p.suffix.lower() not in LANG:
            raise ValueError("File path has changed")
        with p.open("rb") as f:
            return f.read(256000).decode(errors="replace")


@app.post("/api/attempts/{pid}")
def begin(pid: int, contest: int | None = None):
    with database(True) as db:
        return training.begin(db, pid, cid=contest)


@app.put("/api/attempts/{aid}")
def finish(aid: int, f: training.Finish):
    with database(True) as db:
        training.finish(db, aid, f)


@app.post("/api/revision")
def revise(r: training.Rules):
    with database(True) as db:
        pid = training.choose(db, r.model_copy(update={"count": 1}))[0]["id"]
        return training.begin(db, pid, "revision")


@app.post("/api/contests")
def contest(r: training.Rules):
    with database(True) as db:
        return training.create_contest(db, r)


@app.get("/api/contests/{cid}")
def contest_report(cid: int):
    with database(True) as db:
        training.expire(db)
        return training.report(db, cid)


@app.post("/api/contests/{cid}/{action}")
def end_contest(cid: int, action: str):
    if action not in ("finish", "abandon"):
        raise ValueError("Unknown contest action")
    with database(True) as db:
        training.expire(db)
        changed = db.execute(
            "UPDATE contests SET end=?,state=? WHERE id=? AND state='Active'",
            (time.time(), "Finished" if action == "finish" else "Abandoned", cid),
        )
        if changed.rowcount:
            training.expire(db)
            event(db, "gym", action.title() + " contest", contest=cid)


@app.post("/api/history/{aid}")
def historical_import(aid: int, data: list[HistoricalSubmission]):
    with database(True) as db:
        import_history(db, aid, data)


@app.put("/api/equivalence/{left}/{right}")
def equivalent(left: int, right: int):
    with database(True) as db:
        db.execute(
            "INSERT OR IGNORE INTO equivalent_problems VALUES(?,?)",
            tuple(sorted([left, right])),
        )
        event(db, "edit", f"Linked equivalent problem {right}", left)


dist = Path(__file__).resolve().parents[1] / "frontend/dist"
if dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True), name="workspace")
