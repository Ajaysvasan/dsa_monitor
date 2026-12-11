"""Portable, user-supplied historical submissions with explicit provenance."""

from pydantic import BaseModel, Field
from .repository import identify
from .platforms import ingest
from .db import event


class HistoricalSubmission(BaseModel):
    sid: str | int
    title: str = Field(min_length=1)
    url: str
    stamp: int = Field(ge=1)
    verdict: str = Field(min_length=1)
    language: str | None = None
    runtime: int | None = Field(default=None, ge=0)
    memory: int | None = Field(default=None, ge=0)
    topics: str = ""
    rating: int | None = None
    contest: str | None = None


def import_history(db, aid, records):
    account = db.execute("SELECT * FROM accounts WHERE id=?", (aid,)).fetchone()
    if not account:
        raise ValueError("Register the source account first")
    for s in records:
        if identify(s.url)[0] != account["platform"]:
            raise ValueError("Submission URL must match the registered platform")
        ingest(db, account, s.model_dump())
    event(
        db, "import", f"Imported {len(records)} submission rows for {account['handle']}"
    )
