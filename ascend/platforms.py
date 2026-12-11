"""Public account adapters. Each yields complete pages of normalized submissions."""

import asyncio
import re
import time
from urllib.parse import urlsplit
import httpx
from .db import database, event
from .repository import Problem, save_problem

DOMAINS = {
    "Codeforces": ("codeforces.com", "profile"),
    "LeetCode": ("leetcode.com", "u"),
    "AtCoder": ("atcoder.jp", "users"),
}
LIMITATIONS = {
    "Codeforces": "Accessible public submission history",
    "LeetCode": "Partial · latest 20 public accepted submissions only",
    "AtCoder": "Public AtCoder Problems mirror · indexing can lag",
}


def handle(platform, value):
    if platform not in DOMAINS:
        raise ValueError("Unknown platform")
    if "://" in value:
        domain, prefix = DOMAINS[platform]
        u = urlsplit(value)
        parts = u.path.strip("/").split("/")
        if u.hostname != domain or len(parts) != 2 or parts[0] != prefix:
            raise ValueError("Profile URL does not match the platform")
        value = parts[1]
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", value):
        raise ValueError("Invalid account name")
    return value


async def request(client, url, **kwargs):
    r = await client.request("POST" if "json" in kwargs else "GET", url, **kwargs)
    r.raise_for_status()
    return r.json()


async def codeforces(client, user, since):
    offset = 1
    while True:
        data = await request(
            client,
            "https://codeforces.com/api/user.status",
            params={"handle": user, "from": offset, "count": 500},
        )
        if data["status"] != "OK":
            raise ValueError(
                str(data.get("comment", "Platform rejected request"))[:160]
            )
        batch = data["result"]
        page = []
        for s in batch:
            p = s["problem"]
            contest = p.get("contestId")
            if contest is None:
                raise ValueError("Problem without a public contest identifier")
            if s["creationTimeSeconds"] >= since:
                page.append(
                    dict(
                        sid=s["id"],
                        stamp=s["creationTimeSeconds"],
                        title=p["name"],
                        url=f"https://codeforces.com/contest/{contest}/problem/{p['index']}",
                        verdict=s.get("verdict", "TESTING"),
                        language=s.get("programmingLanguage"),
                        runtime=s.get("timeConsumedMillis"),
                        memory=s.get("memoryConsumedBytes"),
                        contest=str(contest),
                        topics=", ".join(p.get("tags", [])),
                        rating=p.get("rating"),
                    )
                )
        yield page
        if len(batch) < 500 or batch[-1]["creationTimeSeconds"] < since:
            return
        offset += len(batch)
        await asyncio.sleep(2.2)


async def atcoder(client, user, since):
    cursor = since
    while True:
        batch = await request(
            client,
            "https://kenkoooo.com/atcoder/atcoder-api/v3/user/submissions",
            params={"user": user, "from_second": cursor},
        )
        yield [
            dict(
                sid=s["id"],
                stamp=s["epoch_second"],
                title=s["problem_id"],
                url=f"https://atcoder.jp/contests/{s['contest_id']}/tasks/{s['problem_id']}",
                verdict=s["result"],
                language=s["language"],
                runtime=s.get("execution_time"),
                contest=s["contest_id"],
            )
            for s in batch
        ]
        if len(batch) < 500:
            return
        latest = max(s["epoch_second"] for s in batch)
        if latest <= cursor:
            raise ValueError("Timestamp page boundary ambiguous. History is partial.")
        cursor = latest
        await asyncio.sleep(1.1)


async def leetcode(client, user, since):
    query = "query($u:String!){matchedUser(username:$u){username} recentAcSubmissionList(username:$u,limit:20){id title titleSlug timestamp}}"
    data = await request(
        client,
        "https://leetcode.com/graphql/",
        json={"query": query, "variables": {"u": user}},
    )
    if data.get("errors") or not (data.get("data") or {}).get("matchedUser"):
        raise ValueError("Public profile unavailable")
    yield [
        dict(
            sid=s["id"],
            title=s["title"],
            stamp=int(s["timestamp"]),
            url=f"https://leetcode.com/problems/{s['titleSlug']}/",
            verdict="AC",
        )
        for s in data["data"]["recentAcSubmissionList"]
        if int(s["timestamp"]) >= since
    ]


ADAPTERS = {"Codeforces": codeforces, "AtCoder": atcoder, "LeetCode": leetcode}


def ingest(db, account, s):
    pid = save_problem(
        db, Problem(title=s["title"], url=s["url"], topics=s.get("topics", ""))
    )
    if s.get("rating") is not None:
        db.execute("UPDATE problems SET rating=? WHERE id=?", (s["rating"], pid))
    verdict = "AC" if s["verdict"] == "OK" else s["verdict"]
    prev = db.execute(
        "SELECT verdict FROM submissions WHERE platform=? AND external_id=?",
        (account["platform"], str(s["sid"])),
    ).fetchone()
    db.execute(
        """INSERT INTO submissions(platform,external_id,problem_id,account_id,stamp,verdict,language,runtime_ms,memory_bytes,platform_contest)
              VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(platform,external_id) DO UPDATE SET verdict=excluded.verdict,runtime_ms=excluded.runtime_ms,memory_bytes=excluded.memory_bytes""",
        (
            account["platform"],
            str(s["sid"]),
            pid,
            account["id"],
            s["stamp"],
            verdict,
            s.get("language"),
            s.get("runtime"),
            s.get("memory"),
            s.get("contest"),
        ),
    )
    db.execute(
        """INSERT OR IGNORE INTO attempt_submissions
        SELECT a.id,s.id FROM attempts a JOIN submissions s ON a.problem_id=s.problem_id
        WHERE s.platform=? AND s.external_id=? AND s.stamp>=a.start AND s.stamp<coalesce(a.end,?)
        AND (a.contest_id IS NULL OR s.stamp<(SELECT coalesce(end,deadline) FROM contests WHERE id=a.contest_id))""",
        (account["platform"], str(s["sid"]), time.time() + 1),
    )
    if not prev or prev[0] != verdict:
        event(
            db, account["platform"], f"{verdict} · {s['title']}", pid, stamp=s["stamp"]
        )
    if prev and prev[0] != verdict:
        db.execute(
            """INSERT INTO submission_changes(submission_id,observed,previous_verdict,new_verdict)
            SELECT id,?,?,? FROM submissions WHERE platform=? AND external_id=?""",
            (time.time(), prev[0], verdict, account["platform"], str(s["sid"])),
        )
        if prev[0] == "AC":
            db.execute(
                """UPDATE problems SET status=CASE WHEN declared_status='Unknown' THEN 'Attempted' ELSE declared_status END
                WHERE id=? AND status='Solved' AND NOT EXISTS(SELECT 1 FROM submissions WHERE problem_id=? AND verdict='AC')
                AND NOT EXISTS(SELECT 1 FROM attempts WHERE problem_id=? AND result IN ('Independent','With hints','With editorial'))""",
                (pid, pid, pid),
            )
    if verdict == "AC":
        db.execute("UPDATE problems SET status='Solved' WHERE id=?", (pid,))
    else:
        db.execute(
            "UPDATE problems SET status='Attempted' WHERE id=? AND status IN ('Unknown','Unattempted','Discovered')",
            (pid,),
        )


async def sync(account):
    high = account["checkpoint"]
    retry = 0
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            async for page in ADAPTERS[account["platform"]](
                client, account["handle"], max(0, high - 86400)
            ):
                with database(True) as db:
                    for s in page:
                        ingest(db, account, s)
                        high = max(high, s["stamp"])
            rating_note = ""
            if account["platform"] in ("Codeforces", "AtCoder"):
                try:
                    await asyncio.sleep(2.2)
                    if account["platform"] == "Codeforces":
                        data = await request(
                            client,
                            "https://codeforces.com/api/user.rating",
                            params={"handle": account["handle"]},
                        )
                        points = [
                            (
                                str(r["contestId"]),
                                r["ratingUpdateTimeSeconds"],
                                r["newRating"],
                            )
                            for r in data["result"]
                        ]
                    else:
                        from datetime import datetime

                        data = await request(
                            client,
                            f"https://atcoder.jp/users/{account['handle']}/history/json",
                        )
                        points = [
                            (
                                r["ContestScreenName"],
                                int(datetime.fromisoformat(r["EndTime"]).timestamp()),
                                r["NewRating"],
                            )
                            for r in data
                            if r["IsRated"]
                        ]
                    with database(True) as db:
                        db.executemany(
                            "INSERT OR REPLACE INTO ratings VALUES(?,?,?,?)",
                            [(account["id"], *p) for p in points],
                        )
                except (ValueError, KeyError, httpx.HTTPError):
                    rating_note = " · rating history unavailable"
        with database(True) as db:
            now = time.time()
            db.execute(
                "UPDATE accounts SET checkpoint=?,last_success=?,next_run=?,failures=0,message=? WHERE id=?",
                (
                    high,
                    now,
                    now + account["interval"],
                    LIMITATIONS[account["platform"]] + rating_note,
                    account["id"],
                ),
            )
            event(db, "sync", f"{account['platform']} synchronized")
    except Exception as exc:
        if isinstance(exc, httpx.HTTPStatusError):
            value = exc.response.headers.get("Retry-After", "")
            retry = int(value) if value.isdigit() else 0
        delay = max(retry, min(3600, 30 * 2 ** min(7, account["failures"])))
        with database(True) as db:
            db.execute(
                "UPDATE accounts SET failures=failures+1,next_run=?,message=? WHERE id=?",
                (
                    time.time() + delay,
                    f"{type(exc).__name__}: {str(exc)[:180]}",
                    account["id"],
                ),
            )
