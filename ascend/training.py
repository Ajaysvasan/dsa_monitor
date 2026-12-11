import json
import random
import time
from typing import Literal
from pydantic import BaseModel, Field
from .db import event, rows, prefs

RESULTS = [
    "Independent",
    "With hints",
    "With editorial",
    "Partial",
    "Failed",
    "Abandoned",
    "Unknown",
]
MODES = [
    "Classic contest",
    "Blind revision",
    "Weakness training",
    "Unseen challenge",
    "Placement simulation",
    "Endurance training",
    "Custom contest",
]


class Rules(BaseModel):
    name: str = Field(default="Training session", min_length=1, max_length=160)
    mode: str = "Classic contest"
    minutes: int = Field(default=90, ge=1, le=10080)
    count: int = Field(default=4, ge=1, le=200)
    collections: list[int] = []
    platforms: list[str] = []
    distribution: dict[str, int] = {}
    status: str = ""
    difficulty: str = ""
    min_days: int = Field(default=0, ge=0)
    min_priority: int = Field(default=1, ge=1, le=5)
    seed: int | None = None
    show_topics: bool = False
    show_difficulty: bool = True
    show_history: bool = False
    hints: bool = True
    points: int = Field(default=100, ge=1)
    problem_ids: list[int] = []


class Finish(BaseModel):
    result: Literal[
        "Independent",
        "With hints",
        "With editorial",
        "Partial",
        "Failed",
        "Abandoned",
        "Unknown",
    ]
    notes: str = ""
    approach: str = ""
    language: str = ""
    time_complexity: str = ""
    space_complexity: str = ""
    confidence: int | None = Field(default=None, ge=1, le=5)


def pool(db, r):
    data = rows(
        db,
        """SELECT p.*,s.problem_id IS NOT NULL stashed,
      (SELECT MAX(end) FROM attempts WHERE problem_id=p.id AND source='revision') revised,
      (SELECT COUNT(*) FROM attempts WHERE problem_id=p.id AND result IN ('Failed','Partial','With hints','With editorial')) struggles,
      (SELECT COUNT(*) FROM submissions WHERE problem_id=p.id AND verdict NOT IN ('AC','TESTING','WJ')) wrongs,
      (SELECT MAX(t) FROM (SELECT end t FROM attempts WHERE problem_id=p.id AND result IN ('Independent','With hints','With editorial') UNION ALL SELECT stamp FROM submissions WHERE problem_id=p.id AND verdict='AC')) last_solve,
      (SELECT AVG(end-start) FROM attempts WHERE problem_id=p.id AND result IN ('Independent','With hints','With editorial')) avg_seconds,
      (SELECT AVG(result='Independent') FROM attempts WHERE problem_id=p.id AND source='revision' AND result NOT IN ('Unknown','Abandoned')) recall,
      (SELECT COUNT(*) FROM attempts a JOIN problems q ON q.id=a.problem_id WHERE q.topics=p.topics AND a.end>strftime('%s','now')-30*86400) coverage,
      (SELECT COUNT(*) FROM attempts WHERE problem_id=p.id) attempts
      FROM problems p LEFT JOIN stash s ON s.problem_id=p.id ORDER BY p.id""",
    )
    members = {
        a["problem_id"]
        for a in rows(db, "SELECT * FROM members")
        if a["collection_id"] in r.collections
    }
    selected = []
    for p in data:
        if (
            r.collections
            and p["id"] not in members
            or r.problem_ids
            and p["id"] not in r.problem_ids
        ):
            continue
        if (
            r.platforms
            and p["platform"] not in r.platforms
            or r.difficulty
            and r.difficulty != p["difficulty"]
        ):
            continue
        if p["priority"] < r.min_priority or r.status and r.status != p["status"]:
            continue
        if r.mode in (
            "Blind revision",
            "Blind mixed-topic revision",
            "Spaced repetition",
        ) and not (p["last_solve"] or p["status"] in ("Solved", "Needs revision")):
            continue
        if r.mode == "Unseen challenge" and (
            p["status"] != "Unattempted"
            or p["attempts"]
            or p["wrongs"]
            or p["last_solve"]
        ):
            continue
        if (
            r.mode == "DSA Stash revision"
            and not p["stashed"]
            or r.mode == "Failed problem revision"
            and not (p["struggles"] or p["wrongs"])
        ):
            continue
        if (
            r.min_days
            and (p["last_solve"] or p["status"] == "Solved")
            and (
                not p["last_solve"]
                or time.time() - p["last_solve"] < r.min_days * 86400
            )
        ):
            continue
        selected.append(p)
    return selected


def choose(db, r):
    if (
        r.mode in ("Collection-based revision", "Placement simulation")
        and not r.collections
    ):
        raise ValueError("Select at least one collection")
    if r.mode == "Difficulty-based revision" and not r.difficulty:
        raise ValueError("Select a revision difficulty")
    rng = random.Random(r.seed)
    data = pool(db, r)
    weights = prefs(db).get("weights", {})

    def weight(p):
        if r.mode not in (
            "Weakness training",
            "Spaced repetition",
            "Blind mixed-topic revision",
            "DSA Stash revision",
        ):
            return 1
        last_practice = max(p["revised"] or 0, p["last_solve"] or 0)
        age = min(180, (time.time() - last_practice) / 86400)
        overdue = min(30, max(0, (time.time() - p["due"]) / 86400)) if p["due"] else 0
        duration = min(3, (p["avg_seconds"] or 0) / 3600) * weights.get("time", 1)
        recall = (1 - p["recall"] if p["recall"] is not None else 0.5) * weights.get(
            "recall", 1
        )
        coverage = weights.get("coverage", 1) / (1 + p["coverage"])
        difficulty = {"Hard": 2, "Medium": 1}.get(p["difficulty"], 0) * weights.get(
            "difficulty", 1
        )
        return max(
            0.1,
            1
            + duration
            + recall
            + coverage
            + difficulty
            + p["priority"]
            + (max(0, age) / 14 + overdue / 7) * weights.get("age", 1)
            + (p["struggles"] + p["wrongs"]) * weights.get("failure", 1)
            + (5 - (p["confidence"] or 3)) * weights.get("confidence", 1),
        )

    data.sort(key=lambda p: rng.random() ** (1 / weight(p)), reverse=True)
    if r.distribution:
        if sum(r.distribution.values()) != r.count or min(r.distribution.values()) < 0:
            raise ValueError("Difficulty counts must add up to problem count")
        data = [
            p
            for difficulty, count in r.distribution.items()
            for p in [v for v in data if v["difficulty"] == difficulty][:count]
        ]
        rng.shuffle(data)
    if len(data) < r.count:
        raise ValueError(f"Only {len(data)} eligible problems match these rules")
    return data[: r.count]


def expire(db):
    db.execute(
        "UPDATE contests SET state='Finished',end=deadline WHERE state='Active' AND deadline<=?",
        (time.time(),),
    )
    db.execute(
        """UPDATE attempts SET end=(SELECT end FROM contests WHERE id=attempts.contest_id),result='Unknown'
                  WHERE end IS NULL AND contest_id IN (SELECT id FROM contests WHERE state!='Active')"""
    )


def create_contest(db, r):
    expire(db)
    if r.mode not in MODES or r.mode == "Placement simulation" and not r.collections:
        raise ValueError("Select a contest mode and appropriate source collection")
    if db.execute("SELECT 1 FROM contests WHERE state='Active'").fetchone():
        raise ValueError("Finish the active contest first")
    problems = choose(db, r)
    now = time.time()
    cid = db.execute(
        "INSERT INTO contests(name,mode,start,deadline,state,rules) VALUES(?,?,?,?,'Active',?)",
        (r.name, r.mode, now, now + r.minutes * 60, r.model_dump_json()),
    ).lastrowid
    db.executemany(
        "INSERT INTO slots VALUES(?,?,?)",
        [(cid, p["id"], i) for i, p in enumerate(problems)],
    )
    event(db, "gym", f"Started · {r.name}", contest=cid)
    return cid


def report(db, cid):
    row = db.execute("SELECT * FROM contests WHERE id=?", (cid,)).fetchone()
    if row is None:
        raise ValueError("Contest does not exist")
    c = dict(row)
    rules = json.loads(c["rules"])
    slots = rows(
        db,
        "SELECT p.*,s.position FROM slots s JOIN problems p ON s.problem_id=p.id WHERE contest_id=? ORDER BY position",
        (cid,),
    )
    end = c["end"] or min(time.time(), c["deadline"])
    problems = []
    for p in slots:
        sub = rows(
            db,
            "SELECT * FROM submissions WHERE problem_id=? AND stamp>=? AND stamp<? ORDER BY stamp,id",
            (p["id"], c["start"], end),
        )
        att = rows(
            db,
            "SELECT * FROM attempts WHERE problem_id=? AND contest_id=?",
            (p["id"], cid),
        )
        solved = any(s["verdict"] == "AC" for s in sub) or (
            p["platform"] == "Custom" and any(a["result"] in RESULTS[:3] for a in att)
        )
        item = {k: p[k] for k in ("id", "title", "url", "statement")}
        item.update(
            solved=solved,
            submissions=len(sub),
            attempts=len(att),
            wrong=sum(s["verdict"] not in ("AC", "WJ", "WR", "TESTING") for s in sub),
            seconds=sum((a["end"] or end) - a["start"] for a in att) if att else None,
            open_attempt=next((a["id"] for a in att if not a["end"]), None),
        )
        item.update(
            outcomes=[a["result"] for a in att if a["result"]],
            first_ac=(
                sub[0]["verdict"] == "AC"
                if sub and sub[0]["verdict"] not in ("WJ", "WR", "TESTING")
                else None
            ),
        )
        blind = c["mode"] == "Blind revision"
        for key, visible in [
            ("difficulty", rules["show_difficulty"]),
            ("topics", rules["show_topics"]),
        ]:
            if c["state"] != "Active" or visible and not blind:
                item[key] = p[key]
        if c["state"] != "Active" or rules["show_history"] and not blind:
            item["history"] = rows(
                db,
                "SELECT start,end,result FROM attempts WHERE problem_id=? AND start<?",
                (p["id"], c["start"]),
            )
        problems.append(item)
    c.update(
        problems=problems,
        score=sum(p["solved"] for p in problems) * rules["points"],
        hints=rules["hints"],
    )
    outcomes = [
        outcome for p in problems for outcome in p["outcomes"] if outcome in RESULTS[:6]
    ]
    first = [p["first_ac"] for p in problems if p["first_ac"] is not None]
    c["summary"] = dict(
        duration=max(0, end - c["start"]),
        attempted=sum(bool(p["attempts"] or p["submissions"]) for p in problems),
        wrong=sum(p["wrong"] for p in problems),
        independent=sum(o == "Independent" for o in outcomes),
        classified=len(outcomes),
        hints=sum(o == "With hints" for o in outcomes),
        first_ac=sum(first),
        judged=len(first),
        recommended=[
            p["title"]
            for p in problems
            if not p["solved"]
            or p["wrong"]
            or "With hints" in p["outcomes"]
            or "With editorial" in p["outcomes"]
        ],
    )
    if c["state"] != "Active":
        for dimension in ["difficulty", "topics"]:
            breakdown = {}
            for problem in problems:
                for label in (problem.get(dimension) or "Unrated").split(","):
                    group = breakdown.setdefault(
                        label.strip(), {"solved": 0, "count": 0}
                    )
                    group["count"] += 1
                    group["solved"] += int(problem["solved"])
            c["summary"][dimension] = breakdown
        previous = db.execute(
            """SELECT * FROM contests WHERE mode=? AND start<? AND state='Finished'
          AND json_extract(rules,'$.count')=? AND json_extract(rules,'$.minutes')=?
          AND json_extract(rules,'$.distribution')=json_extract(?,'$.distribution')
          AND json_extract(rules,'$.collections')=json_extract(?,'$.collections')
          AND json_extract(rules,'$.platforms')=json_extract(?,'$.platforms') ORDER BY start DESC LIMIT 1""",
            (
                c["mode"],
                c["start"],
                rules["count"],
                rules["minutes"],
                c["rules"],
                c["rules"],
                c["rules"],
            ),
        ).fetchone()
        if previous:
            c["summary"]["comparison"] = {
                "name": previous["name"],
                "solved": db.execute(
                    """SELECT count(*) FROM slots s JOIN problems p ON p.id=s.problem_id
               WHERE s.contest_id=? AND (EXISTS(SELECT 1 FROM submissions WHERE problem_id=p.id AND verdict='AC' AND stamp>=? AND stamp<?)
               OR (p.platform='Custom' AND EXISTS(SELECT 1 FROM attempts WHERE problem_id=p.id AND contest_id=s.contest_id AND result IN ('Independent','With hints','With editorial'))))""",
                    (previous["id"], previous["start"], previous["end"]),
                ).fetchone()[0],
            }
    return c


def begin(db, pid, source="manual", cid=None):
    p = db.execute("SELECT * FROM problems WHERE id=?", (pid,)).fetchone()
    if not p:
        raise ValueError("Unknown problem")
    if cid:
        expire(db)
        if not db.execute(
            "SELECT 1 FROM contests JOIN slots ON slots.contest_id=contests.id WHERE contests.id=? AND state='Active' AND problem_id=?",
            (cid, pid),
        ).fetchone():
            raise ValueError("Contest is closed or problem is ineligible")
        source = "gym"
    aid = db.execute(
        "INSERT INTO attempts(problem_id,start,source,contest_id,prior_status) VALUES(?,?,?,?,?)",
        (pid, time.time(), source, cid, p["status"]),
    ).lastrowid
    db.execute(
        "UPDATE problems SET status='Attempted' WHERE id=? AND status IN ('Unattempted','Discovered','Unknown')",
        (pid,),
    )
    event(db, source, f"Started · {p['title']}", pid, cid)
    return aid


def finish(db, aid, f):
    a = db.execute(
        "SELECT * FROM attempts WHERE id=? AND end IS NULL", (aid,)
    ).fetchone()
    if not a:
        raise ValueError("Attempt is already closed or missing")
    now = time.time()
    if a["contest_id"]:
        c = db.execute(
            "SELECT * FROM contests WHERE id=?", (a["contest_id"],)
        ).fetchone()
        if c["state"] != "Active" or now >= c["deadline"]:
            raise ValueError("Contest has ended")
        if not json.loads(c["rules"])["hints"] and f.result in RESULTS[1:3]:
            raise ValueError("Hints are disabled for this contest")
    db.execute(
        """UPDATE attempts SET end=?,result=?,notes=?,approach=?,language=?,time_complexity=?,space_complexity=?,confidence=? WHERE id=?""",
        (
            now,
            f.result,
            f.notes,
            f.approach,
            f.language,
            f.time_complexity,
            f.space_complexity,
            f.confidence,
            aid,
        ),
    )
    p = a["problem_id"]
    db.execute(
        """UPDATE problems SET status=CASE WHEN ? THEN 'Solved' WHEN status IN ('Unknown','Unattempted','Discovered') THEN 'Attempted' ELSE status END,confidence=coalesce(?,confidence) WHERE id=?""",
        (f.result in RESULTS[:3], f.confidence, p),
    )
    if a["source"] == "revision" or f.result in RESULTS[:3]:
        days = {"Independent": 14, "With hints": 5, "With editorial": 2}.get(
            f.result, 1
        )
        db.execute("UPDATE problems SET due=? WHERE id=?", (now + days * 86400, p))
    event(
        db,
        a["source"],
        f"{f.result} · "
        + db.execute("SELECT title FROM problems WHERE id=?", (p,)).fetchone()[0],
        p,
        a["contest_id"],
    )
