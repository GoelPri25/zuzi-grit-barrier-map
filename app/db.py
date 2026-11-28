"""SQLite storage.
reports:        structured, anonymous. No phone number, name or transcript. Kept for analysis.
conversations:  the chat, with phone numbers/emails/postcodes removed and the sender masked
                (e.g. •••• 12). Shown live on the GRIT website. Deleted after TRANSCRIPT_DAYS.
Both tables keep the sender's number only ENCRYPTED (sender_enc) plus a keyed hash (sender_hash);
see app/crypto.py. The key is in .env, never in this database."""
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
CREATE TABLE IF NOT EXISTS attachments (
    id TEXT PRIMARY KEY,
    created_at TEXT,
    conversation_id TEXT,
    report_ref TEXT DEFAULT '',
    filename TEXT,            -- original name (redacted of numbers)
    mime TEXT,
    size INTEGER              -- the file itself is ENCRYPTED on disk in uploads/<id>.bin
);
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    started_at TEXT, updated_at TEXT,
    channel TEXT, lang TEXT,
    status TEXT,              -- active | confirming | saved | stopped | unsafe | expired
    mode TEXT,                -- story | questions | unknown
    sender_mask TEXT,
    messages TEXT,            -- JSON [{role, text, at}]  (redacted)
    fields TEXT,              -- JSON, what the AI has understood so far
    report_ref TEXT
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


EXTRA_COLUMNS = {"reports": ["sender_enc", "sender_hash", "reporter", "staff_name_enc", "attachments", "received_at", "live"], "conversations": ["sender_enc", "sender_hash"]}


def init():
    with conn() as c:
        c.executescript(SCHEMA)
        for table, cols in EXTRA_COLUMNS.items():  # simple migration for older databases
            have = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
            for col in cols:
                if col not in have:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {col} TEXT DEFAULT ''")


def insert(r: dict):
    with conn() as c:
        c.execute(
            """INSERT INTO reports (ref, created_at, channel, lang, service, area, place, when_, staff_role,
               harm_type, barriers, other_barrier, theme, outcome, needs, summary, sender_enc, sender_hash, reporter, staff_name_enc, attachments, received_at, live)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (r["ref"], r["created_at"], r["channel"], r.get("lang", "en"), r["service"], r["area"],
             r.get("place", ""), r["when"], r.get("staff_role", "unknown"), r.get("harm_type", "unknown"),
             json.dumps(r["barriers"]), r.get("other_barrier", ""), r.get("theme", ""), r["outcome"],
             json.dumps(r.get("needs", [])), r.get("summary", ""), r.get("sender_enc", ""),
             r.get("sender_hash", ""), r.get("reporter", "unknown"), r.get("staff_name_enc", ""), str(r.get("attachments", 0)),
             r.get("received_at", ""), "1" if r.get("live") else "0"),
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
        d.pop("sender_enc", None)  # never leaves the database layer
        d["staff_name_given"] = bool(d.pop("staff_name_enc", ""))  # the name itself stays locked
        d["attachments"] = int(d.get("attachments") or 0)
        out.append(d)
    return out


def distinct(col: str) -> list[str]:
    assert col in ("place", "theme")
    with conn() as c:
        return [r[0] for r in c.execute(f"SELECT DISTINCT {col} FROM reports WHERE {col} != ''")]


def clear():
    with conn() as c:
        c.execute("DELETE FROM reports")
        c.execute("DELETE FROM conversations")


# ---------------------------------------------------------------- conversations (live view)

def save_conversation(cv: dict):
    with conn() as c:
        c.execute(
            """INSERT INTO conversations (id, started_at, updated_at, channel, lang, status, mode, sender_mask,
               messages, fields, report_ref, sender_enc, sender_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET updated_at=excluded.updated_at, channel=excluded.channel,
               lang=excluded.lang, status=excluded.status, mode=excluded.mode, messages=excluded.messages,
               fields=excluded.fields, report_ref=excluded.report_ref""",
            (cv["id"], cv["started_at"], cv["updated_at"], cv["channel"], cv["lang"], cv["status"], cv["mode"],
             cv["sender_mask"], json.dumps(cv["messages"], ensure_ascii=False),
             json.dumps(cv["fields"], ensure_ascii=False), cv.get("report_ref", ""), cv.get("sender_enc", ""),
             cv.get("sender_hash", "")),
        )


def _conv(row) -> dict:
    d = dict(row)
    d["messages"] = json.loads(d["messages"] or "[]")
    d["fields"] = json.loads(d["fields"] or "{}")
    d.pop("sender_enc", None)  # never leaves the database layer
    return d


def list_conversations(limit=60) -> list[dict]:
    with conn() as c:
        rows = c.execute("SELECT * FROM conversations ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
    return [_conv(r) for r in rows]


def get_conversation(cid: str) -> dict | None:
    with conn() as c:
        row = c.execute("SELECT * FROM conversations WHERE id = ?", (cid,)).fetchone()
    return _conv(row) if row else None


def purge_conversations(days: int):
    from datetime import datetime, timedelta
    cutoff = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
    with conn() as c:
        c.execute("DELETE FROM conversations WHERE updated_at < ?", (cutoff,))


def reports_from_sender(sender_hash: str) -> int:
    if not sender_hash:
        return 0
    with conn() as c:
        return c.execute("SELECT COUNT(*) FROM reports WHERE sender_hash = ?", (sender_hash,)).fetchone()[0]


def add_attachment(a: dict):
    with conn() as c:
        c.execute("INSERT INTO attachments (id, created_at, conversation_id, filename, mime, size) VALUES (?,?,?,?,?,?)",
                  (a["id"], a["created_at"], "", a["filename"], a["mime"], a["size"]))


def link_attachment(att_id: str, conversation_id: str, report_ref: str = ""):
    with conn() as c:
        c.execute("UPDATE attachments SET conversation_id=?, report_ref=COALESCE(NULLIF(?, ''), report_ref) WHERE id=?",
                  (conversation_id, report_ref, att_id))


def attachments_for(conversation_id: str) -> list[dict]:
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT * FROM attachments WHERE conversation_id=? ORDER BY created_at",
                                           (conversation_id,))]


def get_attachment(att_id: str) -> dict | None:
    with conn() as c:
        r = c.execute("SELECT * FROM attachments WHERE id=?", (att_id,)).fetchone()
        return dict(r) if r else None


def live_reports() -> list[dict]:
    """Reports that came from real Zuzi chats (not the demo seed), with the conversation's channel signals."""
    with conn() as c:
        rows = c.execute("SELECT * FROM reports WHERE live = '1' ORDER BY id").fetchall()
        out = []
        for row in rows:
            d = dict(row)
            d["when"] = d.pop("when_")
            d["barriers"] = json.loads(d["barriers"] or "[]")
            d["needs"] = json.loads(d["needs"] or "[]")
            conv = c.execute("SELECT messages FROM conversations WHERE report_ref = ?", (d["ref"],)).fetchone()
            d["used_voice"] = bool(conv and "🎤" in (conv[0] or ""))
            out.append(d)
        return out
