"""SQLite storage. A report holds NO phone number, name, or conversation transcript."""
import json
import sqlite3
from contextlib import contextmanager

from .config import DB_PATH

SCHEMA = """
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ref TEXT UNIQUE,
    created_at TEXT,          -- date only (no time of day)
    channel TEXT,             -- sms | voice
    lang TEXT,
    service TEXT, area TEXT, place TEXT, when_ TEXT, staff_role TEXT, harm_type TEXT,
    barriers TEXT,            -- JSON list
    other_barrier TEXT, theme TEXT, outcome TEXT,
    needs TEXT,               -- JSON list
    summary TEXT              -- one redacted English sentence
);
"""


@contextmanager
def conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    try:
        yield c
        c.commit()
    finally:
        c.close()


def init():
    with conn() as c:
        c.executescript(SCHEMA)


def insert(r: dict):
    with conn() as c:
        c.execute(
            """INSERT INTO reports (ref, created_at, channel, lang, service, area, place, when_, staff_role,
               harm_type, barriers, other_barrier, theme, outcome, needs, summary)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (r["ref"], r["created_at"], r["channel"], r.get("lang", "en"), r["service"], r["area"],
             r.get("place", ""), r["when"], r.get("staff_role", "unknown"), r.get("harm_type", "unknown"),
             json.dumps(r["barriers"]), r.get("other_barrier", ""), r.get("theme", ""), r["outcome"],
             json.dumps(r.get("needs", [])), r.get("summary", "")),
        )


def all_reports() -> list[dict]:
    with conn() as c:
        rows = c.execute("SELECT * FROM reports ORDER BY created_at DESC, id DESC").fetchall()
    out = []
    for row in rows:
        d = dict(row)
        d["when"] = d.pop("when_")
        d["barriers"] = json.loads(d["barriers"] or "[]")
        d["needs"] = json.loads(d["needs"] or "[]")
        out.append(d)
    return out


def distinct(col: str) -> list[str]:
    assert col in ("place", "theme")
    with conn() as c:
        return [r[0] for r in c.execute(f"SELECT DISTINCT {col} FROM reports WHERE {col} != ''")]


def clear():
    with conn() as c:
        c.execute("DELETE FROM reports")
