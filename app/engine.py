"""The conversation. Same logic for SMS, phone calls and the browser simulator.

Stages:  safety -> collect -> confirm -> (saved)
Privacy: conversations live only in memory, keyed by a hash of the phone number, and are wiped
the moment a report is saved, the person sends STOP, or 30 minutes pass.
"""
import hashlib
import secrets
import threading
import time
from datetime import date

from . import ai, db, texts
from . import taxonomy as tx
from .config import EMERGENCY_TEXT

TTL = 30 * 60
_sessions: dict[str, dict] = {}
_lock = threading.Lock()
_SALT = secrets.token_hex(16)  # new each run: hashes can't be linked across restarts


def session_key(sender: str) -> str:
    """Keyed by phone number only, so a conversation can move between SMS and a call."""
    digits = "".join(ch for ch in sender if ch.isdigit())[-9:] or sender  # +316… and 06… match
    return hashlib.sha256(f"{_SALT}:{digits}".encode()).hexdigest()[:24]


def _gc():
    now = time.time()
    for k in [k for k, s in _sessions.items() if now - s["updated"] > TTL]:
        _sessions.pop(k, None)


def _ref() -> str:
    return "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(4))


def handle(key: str, channel: str, text: str, lang: str | None = None) -> dict:
    """Returns {"reply": str, "done": bool, "debug": {...}}"""
    text = (text or "").strip()
    with _lock:
        _gc()
        s = _sessions.get(key)

    if s and text.lower() in texts.STOP_WORDS:
        _sessions.pop(key, None)
        return {"reply": texts.pick(texts.EXIT, s["lang"]), "done": True, "debug": {}}

    if s:
        s["channel"] = channel  # may switch sms <-> voice mid-conversation
    if not s:
        s = {"stage": "safety", "lang": lang or "en", "fields": tx.empty_fields(), "history": [],
             "updated": time.time(), "channel": channel, "last": texts.WELCOME, "silence": 0,
             "skipped": [], "asked": None}
        _sessions[key] = s
        if text:
            s["history"].append({"role": "user", "text": text})
        first = texts.pick(texts.SAFETY_VOICE, lang) if lang else texts.WELCOME
        s["history"].append({"role": "line", "text": first})
        s["last"] = first
        return {"reply": first, "done": False, "debug": {"stage": "safety"}}

    s["updated"] = time.time()
    if not text:  # silence on a call: repeat the last question, give up after 3
        s["silence"] += 1
        if s["silence"] >= 3:
            _sessions.pop(key, None)
            return {"reply": texts.pick(texts.EXIT, s["lang"]), "done": True, "debug": {}}
        return {"reply": s["last"], "done": False, "debug": {"stage": s["stage"]}}
    s["silence"] = 0
    s["history"].append({"role": "user", "text": text})

    stage = s["stage"]
    before = dict(s["fields"])
    try:
        r = ai.extract(s["history"], s["fields"], db.distinct("theme"))
    except Exception as e:
        r = ai.keyword_extract(stage, text, s["fields"])
        r["error"] = str(e)[:200]
    s["lang"] = r["lang"] or s["lang"]
    s["fields"] = r["fields"]
    f = s["fields"]

    # A question we asked is still unanswered? Don't ask it again: mark it skipped.
    if stage == "collect" and s.get("asked") in tx.REQUIRED and s["asked"] in tx.missing(f, s["skipped"]):
        s["skipped"].append(s["asked"])
    miss = tx.missing(f, s["skipped"])

    # ---- the APP decides what happens next (not the AI)
    action, done = None, False
    if stage == "safety" and r["safe_to_talk"] == "no":
        _sessions.pop(key, None)
        return {"reply": texts.pick(texts.UNSAFE, s["lang"]), "done": True, "debug": _dbg(s, r)}
    if stage == "confirm" and r["confirmed"] == "yes" and not miss:
        ref = save(s)
        _sessions.pop(key, None)
        return {"reply": texts.pick(texts.ACK, s["lang"], ref=ref), "done": True, "debug": _dbg(s, r, "saved")}
    if stage == "confirm" and r["confirmed"] == "no" and f == before:
        action, s["stage"] = "change", "collect"
    elif stage == "safety" and f["service"] == "unknown":
        action, s["stage"] = "intro", "collect"
    elif miss:
        action, s["stage"] = miss[0], "collect"
    elif not s.get("asked_needs") and not f["needs"]:
        action, s["stage"], s["asked_needs"] = "needs", "collect", True
    else:
        action, s["stage"] = "readback", "confirm"
    s["asked"] = action

    reply = _say(action, s, r, channel)
    if r["in_danger_now"]:
        reply = f"{EMERGENCY_TEXT} {reply}"
    s["history"].append({"role": "line", "text": reply})
    s["last"] = reply
    return {"reply": reply, "done": done, "debug": _dbg(s, r, action)}


INSTRUCTIONS = {
    "intro": "Thank them. Say they do NOT need to tell us what happened to them. Ask where they went for help, and how it went.",
    "service": "Ask which service or place they went to for help (for example the police, a doctor, Veilig Thuis, the asylum centre).",
    "barriers": "Ask what went wrong or got in the way when they asked for help there.",
    "area": "Ask which city or town that was in.",
    "outcome": "Ask whether, in the end, they got the help they needed.",
    "when": "Ask roughly when this was.",
    "needs": "Gently ask what kind of help they need most now, and say it is fine to skip this question.",
    "change": "Ask what we should change or correct.",
    "readback": "Briefly read back this summary in their language, then ask if it is right: {summary}",
}
FALLBACK = {
    "intro": "You don't need to tell us what happened to you. Where did you go for help, and how did it go?",
    "needs": "What kind of help do you need most now? (You can skip this.)",
    "change": "What should we change?",
    "readback": "So: {summary} Is that right?",
}


def _readback_text(f: dict) -> str:
    parts = [tx.SERVICES.get(f["service"], f["service"]).split(" (")[0]]
    if f["place"]:
        parts.append(f"({f['place']})")
    if f["area"]:
        parts.append(f"in {f['area']}")
    if f["when"] != "unknown":
        parts.append(tx.WHEN[f["when"]].lower())
    probs = [tx.BARRIERS[b].lower() for b in f["barriers"] if b != "other"] + ([f["other_barrier"]] if f["other_barrier"] else [])
    out = " ".join(parts) + "."
    if probs:
        out += " Problem: " + ", ".join(probs) + "."
    if f["outcome"] != "unknown":
        out += " Outcome: " + tx.OUTCOME[f["outcome"]].lower() + "."
    return out


def _say(action: str, s: dict, r: dict, channel: str) -> str:
    summary = _readback_text(s["fields"])
    instr = INSTRUCTIONS[action].format(summary=summary)
    if r.get("describing_abuse"):
        instr = ("First, gently say they don't need to share what happened to them; we only want to know "
                 "about when they asked for help. Then: " + instr)
    if "error" not in r:  # AI reachable: let it phrase the message in their language
        try:
            return ai.phrase(instr, s["lang"], channel, s["history"])
        except Exception:
            pass
    text = FALLBACK.get(action) or ai.QUESTIONS.get(action, "Could you tell me a bit more?")
    return text.format(summary=summary)


def _dbg(s, r, action=None):
    return {"stage": s.get("stage"), "action": action, "provider": r.get("provider"), "fields": r["fields"],
            "lang": s.get("lang"), "skipped": s.get("skipped"), "error": r.get("error")}


def save(s: dict) -> str:
    f = s["fields"]
    ref = _ref()
    db.insert({
        **f,
        "ref": ref,
        "created_at": date.today().isoformat(),
        "channel": s["channel"],
        "lang": s["lang"],
        "place": ai.canonical(f["place"], db.distinct("place")),
        "theme": ai.canonical(f["other_theme"], db.distinct("theme"), cutoff=0.75) if f["other_barrier"] else "",
    })
    return ref
