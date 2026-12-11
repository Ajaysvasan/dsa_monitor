import asyncio
import json
import sqlite3
import time
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from ascend import platforms, training, analytics, sheets
from ascend.api import app
from ascend.cli import restore
from ascend.db import database, initialize, backup, location, rows
from ascend.files import scan, watch
from ascend.repository import Problem, save_problem
from ascend.history import import_history, HistoricalSubmission


@pytest.fixture(autouse=True)
def sandbox(tmp_path, monkeypatch):
    monkeypatch.setenv("ASCEND_DB", str(tmp_path / "state/ascend.db"))
    root = tmp_path / "solutions"
    root.mkdir()
    monkeypatch.setenv("ASCEND_WORKSPACE", str(root))
    initialize()
    return root


def problem(db, title="Edit distance", **kw):
    return save_problem(db, Problem(title=title, **kw))


def test_migrate_restore(tmp_path):
    initialize()
    with database(True) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 4
        problem(db)
    b = tmp_path / "backup.db"
    backup(b)
    with database(True) as db:
        problem(db, "Extra")
    saved = restore(b)
    assert saved.exists()
    with database() as db:
        assert len(rows(db, "select * from problems")) == 1
    with pytest.raises(ValueError):
        restore(location())


def test_files(sandbox):
    with database() as db:
        w = rows(db, "select * from workspaces")[0]
    a = sandbox / "a.cpp"
    a.write_text("int main(){}")
    scan(w)
    a.rename(sandbox / "b.cpp")
    scan(w)
    with database(True) as db:
        r = rows(db, "select * from files")[0]
        assert r["id"] == 1 and r["path"] == "b.cpp" and not r["problem_id"]
        pid = problem(db)
        db.execute("update files set problem_id=?", (pid,))
        training.begin(db, pid)
    (sandbox / "b.cpp").unlink()
    scan(w)
    with database() as db:
        assert db.execute("select present from files").fetchone()[0] == 0
        assert db.execute("select count(*) from attempts").fetchone()[0] == 1


def test_running_watcher(sandbox):
    with database() as db:
        w = rows(db, "select * from workspaces")[0]

    async def exercise():
        task = asyncio.create_task(watch(w))
        try:
            await asyncio.sleep(0.2)
            (sandbox / "new.py").write_text("pass")
            for _ in range(50):
                await asyncio.sleep(0.1)
                with database() as db:
                    if db.execute("select 1 from files").fetchone():
                        return
            pytest.fail("No create event")
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    asyncio.run(exercise())


@pytest.mark.parametrize("fmt", ["csv", "xlsx", "json"])
def test_import_export(fmt):
    with database(True) as db:
        url = "https://leetcode.com/problems/edit-distance/"
        pid = problem(db, url=url)
        aid = training.begin(db, pid)
        training.finish(db, aid, training.Finish(result="Independent"))
        cid = sheets.import_rows(
            db,
            "First",
            [{"Task": "Edit distance", "Link": url + "description/"}],
            {"title": "Task", "url": "Link"},
        )
        data = (
            json.dumps([{"title": "Edit distance", "url": url}]).encode()
            if fmt == "json"
            else sheets.export_sheet(db, cid, fmt)
        )
        records = sheets.parse(
            "sheet." + fmt, data.encode() if isinstance(data, str) else data
        )
        sheets.import_rows(db, "Second", records, {"title": "title", "url": "url"})
        assert db.execute("select count(*) from problems").fetchone()[0] == 1
        db.execute("delete from collections where id=?", (cid,))
        assert db.execute("select count(*) from members").fetchone()[0] == 1
        assert db.execute("select result from attempts").fetchone()[0] == "Independent"


def test_time_window_and_revision():
    with database(True) as db:
        url = "https://leetcode.com/problems/graphs/"
        pid = problem(db, url=url, status="Solved")
        cid = training.create_contest(
            db, training.Rules(count=1, mode="Blind revision")
        )
        r = training.report(db, cid)
        assert "topics" not in r["problems"][0]
        db.execute(
            'update contests set start=start-60, end=start-1,state="Finished" where id=?',
            (cid,),
        )
        start = int(r["start"])
        acc = {
            "id": db.execute(
                "insert into accounts(platform,handle) values('LeetCode','test')"
            ).lastrowid,
            "platform": "LeetCode",
        }
        s = dict(sid=1, stamp=start - 100, url=url, title="Graphs", verdict="AC")
        platforms.ingest(db, acc, s)
        assert training.report(db, cid)["score"] == 0
        s.update(sid=2, stamp=start - 15)
        platforms.ingest(db, acc, s)
        platforms.ingest(db, acc, s)
        assert training.report(db, cid)["score"] == 100
        assert db.execute("select count(*) from submissions").fetchone()[0] == 2
        assert analytics.summary(db)["independent"] == {"value": None, "n": 0}
        assert (
            training.choose(db, training.Rules(count=1, mode="Blind revision"))[0]["id"]
            == pid
        )
    initialize()
    with database() as db:
        assert training.report(db, cid)["deadline"] == r["deadline"]


def test_analytics_and_unseen():
    with database(True) as db:
        pid = problem(db, status="Unattempted")
        problem(db, "Unknown")
        rules = training.Rules(count=1, mode="Unseen challenge")
        assert training.choose(db, rules)[0]["id"] == pid
        aid = training.begin(db, pid, "revision")
        db.execute("update attempts set start=start-120 where id=?", (aid,))
        training.finish(db, aid, training.Finish(result="With hints"))
        m = analytics.summary(db)
        assert m["median"] == pytest.approx(2, abs=0.01) and m["unseen"]["value"] == 100
        assert m["retention"] == {"value": 0, "n": 1}
        with pytest.raises(ValueError):
            training.choose(db, rules)


@pytest.mark.parametrize(
    "name,user,batch",
    [
        (
            "Codeforces",
            "https://codeforces.com/profile/test",
            {
                "status": "OK",
                "result": [
                    {
                        "id": 1,
                        "problem": {"contestId": 3, "index": "A", "name": "Graphs"},
                        "creationTimeSeconds": 120,
                        "verdict": "OK",
                    }
                ],
            },
        ),
        (
            "AtCoder",
            "https://atcoder.jp/users/test",
            [
                {
                    "id": 1,
                    "epoch_second": 120,
                    "problem_id": "abc_a",
                    "contest_id": "abc",
                    "language": "C++",
                    "result": "AC",
                }
            ],
        ),
        (
            "LeetCode",
            "https://leetcode.com/u/test/",
            {
                "data": {
                    "matchedUser": {"username": "test"},
                    "recentAcSubmissionList": [
                        {
                            "id": "1",
                            "timestamp": "120",
                            "title": "Graphs",
                            "titleSlug": "graphs",
                        }
                    ],
                }
            },
        ),
    ],
)
def test_normalize(monkeypatch, name, user, batch):
    async def response(*args, **kw):
        return batch

    monkeypatch.setattr(platforms, "request", response)

    async def collect():
        return [
            p
            async for p in platforms.ADAPTERS[name](
                None, platforms.handle(name, user), 0
            )
        ]

    pages = asyncio.run(collect())
    assert len(pages[0]) == 1 and pages[0][0]["stamp"] == 120


def test_incremental_checkpoint(monkeypatch):
    seen = []

    async def adapter(client, user, since):
        seen.append(since)
        yield [
            dict(
                sid=1,
                title="First",
                stamp=200000,
                url="https://leetcode.com/problems/first/",
                verdict="AC",
            )
        ]

    monkeypatch.setitem(platforms.ADAPTERS, "LeetCode", adapter)
    with database(True) as db:
        db.execute("insert into accounts(platform,handle) values('LeetCode','test')")
    for _ in range(2):
        with database() as db:
            acc = rows(db, "select * from accounts")[0]
        asyncio.run(platforms.sync(acc))
    assert seen == [0, 200000 - 86400]
    with database() as db:
        assert len(rows(db, "select * from submissions")) == 1


def test_api_restart(sandbox):
    (sandbox / "existing.cpp").write_text("int n;")
    with TestClient(app) as client:
        assert (
            client.post(
                "/api/problems", json={"title": "DP", "status": "Unattempted"}
            ).status_code
            == 200
        )
        cid = client.post("/api/contests", json={"count": 1, "minutes": 60}).json()
        deadline = client.get(f"/api/contests/{cid}").json()["deadline"]
        assert client.get("/api/backup").content.startswith(b"SQLite format 3")
        assert (
            client.post(
                "/api/problems",
                headers={"Origin": "https://example.org"},
                json={"title": "foreign"},
            ).status_code
            == 403
        )
    (sandbox / "offline.cpp").write_text("int y;")
    with TestClient(app) as client:
        for _ in range(50):
            if len(client.get("/api/state").json()["files"]) == 2:
                break
            time.sleep(0.05)
        assert len(client.get("/api/state").json()["files"]) == 2
        assert client.get(f"/api/contests/{cid}").json()["deadline"] == deadline
        assert client.get("/").status_code == 200


def test_failed_page_retries_without_moving_cursor(monkeypatch):
    async def failing(client, user, since):
        yield [
            dict(
                sid=22,
                title="Stored page",
                stamp=202000,
                url="https://leetcode.com/problems/stored-page/",
                verdict="AC",
            )
        ]
        raise ValueError("Platform failed on next page")

    monkeypatch.setitem(platforms.ADAPTERS, "LeetCode", failing)
    with database(True) as db:
        db.execute("insert into accounts(platform,handle) values('LeetCode','test')")
        account = rows(db, "select * from accounts")[0]
    asyncio.run(platforms.sync(account))
    with database() as db:
        a = rows(db, "select * from accounts")[0]
        assert (
            a["checkpoint"] == 0 and a["next_run"] > time.time() and a["failures"] == 1
        )
        assert len(rows(db, "select * from submissions")) == 1


def test_distribution_and_expiration():
    with database(True) as db:
        for level in ["Easy", "Medium", "Hard"]:
            problem(db, level, difficulty=level, status="Unattempted")
        r = training.Rules(count=2, distribution={"Easy": 1, "Hard": 1}, seed=23)
        assert training.choose(db, r) == training.choose(db, r)
        cid = training.create_contest(db, r)
        pid = training.report(db, cid)["problems"][0]["id"]
        aid = training.begin(db, pid, cid=cid)
        db.execute("update contests set deadline=? where id=?", (time.time(), cid))
        training.expire(db)
        assert (
            db.execute("select result from attempts where id=?", (aid,)).fetchone()[0]
            == "Unknown"
        )
        assert training.report(db, cid)["state"] == "Finished"


def test_transactional_bad_sheet_and_fts():
    with pytest.raises(ValueError), database(True) as db:
        sheets.import_rows(
            db,
            "Failed",
            [{"n": "Keep rollback"}, {"n": "bad", "url": "file:///etc/passwd"}],
            {"title": "n", "url": "url"},
        )
    with database(True) as db:
        assert not rows(db, "select * from collections")
        pid = problem(db, "String matching", topics="Algorithms")
        assert (
            db.execute(
                "select rowid from problem_search where problem_search match 'algor* AND string'"
            ).fetchone()[0]
            == pid
        )


def test_history_import_keeps_unknown_duration():
    with database(True) as db:
        aid = db.execute(
            "insert into accounts(platform,handle) values('LeetCode','test')"
        ).lastrowid
        imported = HistoricalSubmission(
            sid="281",
            title="Paths",
            url="https://leetcode.com/problems/paths/",
            stamp=100000,
            verdict="AC",
        )
        import_history(db, aid, [imported, imported])
        metrics = analytics.summary(db)
        assert (
            metrics["solves"] == 1
            and metrics["timed"] == 0
            and metrics["median"] is None
        )
        with pytest.raises(ValueError):
            import_history(
                db,
                aid,
                [
                    imported.model_copy(
                        update={"url": "https://atcoder.jp/contests/abc/tasks/abc_a"}
                    )
                ],
            )


def test_filename_convention_and_ambiguous_urls(sandbox):
    with database(True) as db:
        pid = problem(db, "Sparse table")
        db.execute("update workspaces set filename_pattern='solution_{title}'")
        w = rows(db, "select * from workspaces")[0]
    (sandbox / "solution_sparse_table.cpp").write_text("int main(){}")
    (sandbox / "ambiguous.cpp").write_text(
        "// https://leetcode.com/problems/dp/ https://leetcode.com/problems/tree/"
    )
    scan(w)
    with database() as db:
        assert (
            db.execute(
                "select problem_id from files where path like 'solution%'"
            ).fetchone()[0]
            == pid
        )
        assert (
            db.execute(
                "select problem_id from files where path='ambiguous.cpp'"
            ).fetchone()[0]
            is None
        )


def test_invalid_backup_preserves_database(tmp_path):
    alien = tmp_path / "alien.db"
    with sqlite3.connect(alien) as other:
        other.execute("create table different(value text)")
    with database(True) as db:
        problem(db)
    with pytest.raises(ValueError):
        restore(alien)
    with database() as db:
        assert db.execute("select count(*) from problems").fetchone()[0] == 1


def test_rejudge_audit_and_late_problem_mapping(sandbox):
    url = "https://leetcode.com/problems/binary-tree/"
    (sandbox / "t.cpp").write_text("// " + url)
    with database() as db:
        w = rows(db, "select * from workspaces")[0]
    scan(w)
    with database(True) as db:
        aid = db.execute(
            "insert into accounts(platform,handle) values('LeetCode','user')"
        ).lastrowid
        account = {"id": aid, "platform": "LeetCode"}
        record = dict(sid=45, title="Binary Tree", url=url, stamp=10, verdict="AC")
        platforms.ingest(db, account, record)
        assert db.execute("select problem_id from files").fetchone()[0] is not None
        platforms.ingest(db, account, {**record, "verdict": "WA"})
        assert db.execute("select status from problems").fetchone()[0] == "Attempted"
        assert (
            db.execute("select previous_verdict from submission_changes").fetchone()[0]
            == "AC"
        )


def test_sheet_enriches_existing_problem_without_fabricating_attempts():
    url = "https://leetcode.com/problems/word-search/"
    with database(True) as db:
        pid = problem(db, "Word search", url=url, topics="DFS", notes="My notes")
        record = {
            "Link": url,
            "Level": "Medium",
            "Progress": "solved",
            "Pattern": "Grid",
            "Notes": "Sheet notes",
        }
        mapping = {
            "url": "Link",
            "difficulty": "Level",
            "status": "Progress",
            "topics": "Pattern",
            "notes": "Notes",
        }
        sheets.import_rows(db, "Review", [record], mapping)
        p = dict(db.execute("select * from problems where id=?", (pid,)).fetchone())
        assert (p["status"], p["topics"], p["notes"], p["difficulty"]) == (
            "Solved",
            "DFS, Grid",
            "My notes",
            "Medium",
        )
        assert analytics.summary(db)["attempts"] == 0
