import csv
import io
import json
import zipfile
from openpyxl import load_workbook, Workbook
from .repository import Problem, save_problem, STATES
from .db import rows, event

FIELDS = [
    "title",
    "url",
    "difficulty",
    "topics",
    "subtopic",
    "priority",
    "status",
    "notes",
    "statement",
]


def parse(name, content):
    if len(content) > 8_000_000:
        raise ValueError("Maximum sheet size is 8 MB")
    if name.lower().endswith(".xlsx"):
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            if sum(i.file_size for i in z.infolist()) > 64_000_000:
                raise ValueError("Workbook is too large")
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        data = wb.active.values
        headers = [str(h or "").strip() for h in next(data, ())]
        records = [dict(zip(headers, row)) for row in data if any(row)]
        wb.close()
    elif name.lower().endswith(".csv"):
        records = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    elif name.lower().endswith(".json"):
        records = json.loads(content)
    else:
        raise ValueError("Choose CSV, XLSX or JSON")
    if (
        not isinstance(records, list)
        or not records
        or len(records) > 50000
        or not all(isinstance(r, dict) for r in records)
    ):
        raise ValueError("Expected 1–50000 rows with column headers")
    return records


def import_rows(db, name, records, mapping):
    if not mapping.get("title") and not mapping.get("url"):
        raise ValueError("Map a title or URL column")
    cid = db.execute("INSERT INTO collections(name) VALUES(?)", (name,)).lastrowid
    for i, row in enumerate(records, 2):
        values = {
            k: str(row[v]).strip()
            for k, v in mapping.items()
            if k in FIELDS and row.get(v) not in (None, "")
        }
        values.setdefault("title", values.get("url", ""))
        if "subtopic" in values:
            values["topics"] = ", ".join(
                filter(None, [values.get("topics"), values.pop("subtopic")])
            )
        if "status" in values:
            values["status"] = next(
                (s for s in STATES if s.casefold() == values["status"].casefold()),
                values["status"],
            )
        try:
            mapped = Problem(**values)
            pid = save_problem(db, mapped)
            current = dict(
                db.execute("SELECT * FROM problems WHERE id=?", (pid,)).fetchone()
            )
            changes = {}
            for field in ("difficulty", "statement", "notes"):
                if values.get(field) and not current[field]:
                    changes[field] = values[field]
            if "topics" in values:
                merged = ", ".join(
                    dict.fromkeys(
                        t.strip()
                        for t in (current["topics"] + "," + mapped.topics).split(",")
                        if t.strip()
                    )
                )
                if merged != current["topics"]:
                    changes["topics"] = merged
            if "priority" in values and mapped.priority > current["priority"]:
                changes["priority"] = mapped.priority
            if (
                "status" in values
                and mapped.status != current["status"]
                and (current["status"] == "Unknown" or mapped.status == "Solved")
            ):
                changes.update(status=mapped.status, declared_status=mapped.status)
            if changes:
                columns = ",".join(f"{field}=?" for field in changes)
                db.execute(
                    f"UPDATE problems SET {columns} WHERE id=?",
                    (*changes.values(), pid),
                )
                previous = {k: current[k] for k in changes}
                event(
                    db,
                    "import",
                    f"Enriched from {name}; previous values " + json.dumps(previous),
                    pid,
                )
        except ValueError as exc:
            raise ValueError(f"Row {i}: {exc}") from exc
        db.execute("INSERT OR IGNORE INTO members VALUES(?,?)", (cid, pid))
    return cid


def export_sheet(db, cid, fmt):
    data = rows(
        db,
        "SELECT p.title,p.url,p.difficulty,p.topics,p.priority,p.status,p.notes,p.statement FROM problems p JOIN members ON problem_id=id WHERE collection_id=?",
        (cid,),
    )
    headers = [f for f in FIELDS if f != "subtopic"]
    grid = [headers] + [[r.get(h) for h in headers] for r in data]
    if fmt == "xlsx":
        wb = Workbook()
        for row in grid:
            wb.active.append(row)
            for cell in wb.active[wb.active.max_row]:
                if cell.data_type == "f":
                    cell.data_type = "s"
        out = io.BytesIO()
        wb.save(out)
        return out.getvalue()
    out = io.StringIO()
    csv.writer(out).writerows(
        [
            [
                (
                    "'" + v
                    if isinstance(v, str)
                    and v.startswith(("=", "+", "-", "@", "\t", "\r"))
                    else v
                )
                for v in row
            ]
            for row in grid
        ]
    )
    return out.getvalue()
