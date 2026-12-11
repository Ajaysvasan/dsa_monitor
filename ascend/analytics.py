from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import median, mean
from zoneinfo import ZoneInfo
from .db import rows, prefs
from .training import RESULTS
from .evidence import detail


def summary(db, start=0, end=None, difficulty="", source=""):
    zone = ZoneInfo(prefs(db).get("timezone", "Asia/Kolkata"))
    now = datetime.now(zone)
    end = now.timestamp() + 1 if end is None else end
    attempts = rows(
        db,
        "SELECT a.*,p.difficulty,p.topics FROM attempts a JOIN problems p ON p.id=a.problem_id WHERE a.end>=? AND a.end<? AND (?='' OR p.difficulty=?) AND (?='' OR a.source=?)",
        (start, end, difficulty, difficulty, source, source),
    )
    subs = (
        rows(
            db,
            "SELECT s.*,p.difficulty FROM submissions s JOIN problems p ON p.id=s.problem_id WHERE stamp>=? AND stamp<? AND (?='' OR p.difficulty=?) ORDER BY stamp,id",
            (start, end, difficulty, difficulty),
        )
        if not source
        else []
    )

    def day(ts):
        return datetime.fromtimestamp(ts, zone).date().isoformat()

    days = Counter(day(a["end"]) for a in attempts)
    days.update(day(s["stamp"]) for s in subs)
    known = [a for a in attempts if a["result"] in RESULTS[:6]]
    solved = [a for a in known if a["result"] in RESULTS[:3]]
    revisions = [a for a in known if a["source"] == "revision"]
    unseen = [a for a in known if a["prior_status"] == "Unattempted"]

    def rate(group, test):
        n = len(group)
        return {
            "value": round(100 * sum(test(a) for a in group) / n, 1) if n else None,
            "n": n,
        }

    times = [(a["end"] - a["start"]) / 60 for a in solved]
    by_diff = defaultdict(list)
    by_topic = defaultdict(list)
    trend = defaultdict(list)
    for a in solved:
        elapsed = (a["end"] - a["start"]) / 60
        by_diff[a["difficulty"] or "Unknown"].append(elapsed)
        trend[day(a["end"])].append(elapsed)
    for a in known:
        for topic in a["topics"].split(","):
            if topic.strip():
                by_topic[topic.strip()].append(a)
    active = now.date()
    if day(now.timestamp()) not in days:
        active -= timedelta(days=1)
    streak = 0
    while active.isoformat() in days:
        streak += 1
        active -= timedelta(days=1)
    independent = lambda a: a["result"] == "Independent"
    accepted = [s for s in subs if s["verdict"] == "AC"]
    judged = [s for s in subs if s["verdict"] not in ("TESTING", "WJ", "WR")]
    # Require evidence that history reaches the first submission for this metric.
    complete = {
        a["id"]
        for a in rows(
            db,
            "SELECT id FROM accounts WHERE platform IN ('AtCoder','Codeforces') AND last_success IS NOT NULL",
        )
    }
    firsts = {
        r["id"]
        for r in rows(
            db,
            """SELECT id FROM (SELECT id,row_number() OVER(PARTITION BY account_id,problem_id ORDER BY stamp,id) seq FROM submissions) WHERE seq=1""",
        )
    }
    first = [s for s in judged if s["id"] in firsts and s["account_id"] in complete]
    contests = rows(db, "SELECT * FROM contests WHERE end>=? AND end<?", (start, end))
    ratings = rows(
        db,
        "SELECT r.*,a.platform,a.handle FROM ratings r JOIN accounts a ON a.id=r.account_id WHERE stamp>=? AND stamp<? ORDER BY stamp",
        (start, end),
    )
    elapsed = 0
    last_end = 0
    for a in sorted(attempts, key=lambda a: a["start"]):
        elapsed += max(0, a["end"] - max(a["start"], start, last_end))
        last_end = max(last_end, a["end"])
    return dict(
        **detail(db, attempts, subs, contests, zone, start, end),
        ratings=ratings,
        contest_completion=rate(contests, lambda c: c["state"] == "Finished"),
        first_ac=rate(first, lambda s: s["verdict"] == "AC"),
        failed=len(judged) - len(accepted),
        attempts=len(attempts),
        solves=len(
            {s["problem_id"] for s in accepted} | {a["problem_id"] for a in solved}
        ),
        accepted=len(accepted),
        verdicts=dict(Counter(s["verdict"] for s in subs)),
        platforms=dict(Counter(s["platform"] for s in subs)),
        streak=streak,
        days=days,
        active_days=len(days),
        independent=rate(known, independent),
        retention=rate(revisions, independent),
        revision_success=rate(revisions, lambda a: a in solved),
        unseen=rate(unseen, lambda a: a in solved),
        hints=rate(known, lambda a: a["result"] == "With hints"),
        editorial=rate(known, lambda a: a["result"] == "With editorial"),
        median=median(times) if times else None,
        average=mean(times) if times else None,
        timed=len(times),
        practice_minutes=elapsed / 60,
        by_difficulty={
            d: {"median": median(v), "n": len(v)} for d, v in by_diff.items()
        },
        topics={t: rate(v, independent) for t, v in by_topic.items()},
        trend={d: median(v) for d, v in trend.items()}
    )
