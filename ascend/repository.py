import re
from urllib.parse import urlsplit, urlunsplit
from pydantic import BaseModel, Field
from .db import event

STATES = [
    "Unknown",
    "Discovered",
    "Unattempted",
    "Attempted",
    "Implemented",
    "Tested",
    "Solved",
    "Needs revision",
]


class Problem(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    url: str = ""
    status: str = "Unknown"
    difficulty: str = ""
    topics: str = ""
    notes: str = ""
    statement: str = ""
    priority: int = Field(default=1, ge=1, le=5)


def identify(url):
    if not url:
        return "Custom", None, None
    u = urlsplit(url.strip())
    if u.scheme not in ("https", "http") or not u.hostname or u.username or u.password:
        raise ValueError("Enter a valid HTTP or HTTPS problem URL")
    host = u.hostname.lower().removeprefix("www.")
    path = u.path.rstrip("/")
    for platform, domain, pattern, template in [
        (
            "LeetCode",
            "leetcode.com",
            r"/problems/([\w-]+)(?:/.*)?",
            "https://leetcode.com/problems/{0}/",
        ),
        (
            "Codeforces",
            "codeforces.com",
            r"/problemset/problem/(\d+)/([\w]+)",
            "https://codeforces.com/contest/{0}/problem/{1}",
        ),
        (
            "Codeforces",
            "codeforces.com",
            r"/contest/(\d+)/problem/(\w+)",
            "https://codeforces.com/contest/{0}/problem/{1}",
        ),
        (
            "AtCoder",
            "atcoder.jp",
            r"/contests/([\w-]+)/tasks/(\w+)",
            "https://atcoder.jp/contests/{0}/tasks/{1}",
        ),
    ]:
        match = re.fullmatch(pattern, path)
        if host == domain and match:
            return platform, ":".join(match.groups()), template.format(*match.groups())
    return "Custom", None, urlunsplit((u.scheme, u.netloc.lower(), path, u.query, ""))


def save_problem(db, p):
    platform, key, url = identify(p.url)
    if p.status not in STATES or not p.title.strip():
        raise ValueError("Invalid problem title or completion status")
    existing = db.execute("SELECT id FROM problems WHERE url=?", (url,)).fetchone()
    if existing:
        return existing[0]
    pid = db.execute(
        """INSERT INTO problems(title,platform,external_id,url,status,difficulty,topics,notes,statement,priority)
                        VALUES(?,?,?,?,?,?,?,?,?,?)""",
        (
            p.title.strip(),
            platform,
            key,
            url,
            p.status,
            p.difficulty,
            p.topics,
            p.notes,
            p.statement,
            p.priority,
        ),
    ).lastrowid
    db.execute("UPDATE problems SET declared_status=? WHERE id=?", (p.status, pid))
    event(db, "repository", f"Added {p.title}", pid)
    return pid
