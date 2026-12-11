"""Group dated evidence, keeping lifetime milestones separate from repeat solves."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import median
from .db import rows


def detail(db, attempts, subs, contests, zone, start, end):
    by_day = defaultdict(list)
    for a in attempts:
        if a["result"] not in ("Abandoned", "Unknown"):
            key = datetime.fromtimestamp(a["end"], zone).date().isoformat()
            by_day[key].append(a)

    def daily_rates(revision):
        data = {}
        for day, group in by_day.items():
            eligible = [a for a in group if not revision or a["source"] == "revision"]
            if eligible:
                data[day] = {
                    "value": round(
                        100
                        * sum(a["result"] == "Independent" for a in eligible)
                        / len(eligible),
                        1,
                    ),
                    "n": len(eligible),
                }
        return data

    results = []
    for c in contests:
        solved = db.execute(
            """SELECT count(*) FROM slots s JOIN problems p ON p.id=s.problem_id WHERE contest_id=? AND
        (EXISTS(SELECT 1 FROM submissions WHERE problem_id=p.id AND stamp>=? AND stamp<? AND verdict='AC') OR
        (p.platform='Custom' AND EXISTS(SELECT 1 FROM attempts WHERE problem_id=p.id AND contest_id=s.contest_id AND result IN ('Independent','With hints','With editorial'))))""",
            (c["id"], c["start"], c["end"]),
        ).fetchone()[0]
        count = db.execute(
            "SELECT count(*) FROM slots WHERE contest_id=?", (c["id"],)
        ).fetchone()[0]
        results.append(
            dict(
                id=c["id"],
                name=c["name"],
                mode=c["mode"],
                solved=solved,
                count=count,
                stamp=c["end"],
            )
        )
    successes = [
        a
        for a in attempts
        if a["result"] in ("Independent", "With hints", "With editorial")
    ]
    ids = {a["problem_id"] for a in successes} | {
        s["problem_id"] for s in subs if s["verdict"] == "AC"
    }
    difficulties = Counter()
    platforms = Counter()
    dates = {k: Counter() for k in ("day", "week", "month", "year")}
    for p in rows(
        db,
        """SELECT p.id,p.platform,p.difficulty,m.first FROM problems p JOIN
       (SELECT problem_id,min(stamp) first FROM (SELECT problem_id,stamp FROM submissions WHERE verdict='AC'
       UNION ALL SELECT problem_id,end FROM attempts WHERE result IN ('Independent','With hints','With editorial')) GROUP BY problem_id) m ON p.id=m.problem_id""",
    ):
        if p["id"] in ids:
            difficulties[p["difficulty"] or "Unrated"] += 1
            platforms[p["platform"]] += 1
            if start <= p["first"] < end:
                date = datetime.fromtimestamp(p["first"], zone)
                for k, f in [
                    ("day", "%Y-%m-%d"),
                    ("week", "%G-W%V"),
                    ("month", "%Y-%m"),
                    ("year", "%Y"),
                ]:
                    dates[k][date.strftime(f)] += 1
    wrong = sum(s["verdict"] not in ("AC", "WJ", "WR", "TESTING") for s in subs)
    ac = sum(s["verdict"] == "AC" for s in subs)
    return dict(
        contest_history=results,
        first_solved=dates,
        difficulties=difficulties,
        solved_platforms=platforms,
        independent_trend=daily_rates(False),
        retention_trend=daily_rates(True),
        wrongs_per_ac=round(wrong / ac, 2) if ac else None,
    )
