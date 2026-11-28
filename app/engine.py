"""The text agent. One conversation per phone number.

Flow (no menus — the person just writes, in any language):
  safety   "Is it safe to text now?"
  collect  they either TELL IT IN THEIR OWN WORDS (story mode) or ask to be ASKED QUESTIONS
           (questions mode). Either way the AI pulls out the facts and the app asks only for what's missing.
  confirm  short read-back -> they say yes -> anonymous report saved -> neutral "Thank you. Ref K7Q2".

Each message: AI extracts facts -> the APP decides the next step -> AI phrases it in their language.
Every change is written to the `conversations` table so the GRIT website updates live.
"""
import secrets
import threading
import time
from datetime import date, datetime

from . import ai, crypto, db, texts
from . import taxonomy as tx
from .config import EMERGENCY_TEXT

TTL = 30 * 60                     # an idle conversation expires after 30 minutes
_sessions: dict[str, dict] = {}
_lock = threading.Lock()
VERSION = {"n": 0}                # bumps on every change; the website polls it




def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _ref() -> str:
    return "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(4))


def _gc():
    now = time.time()
    for k, s in list(_sessions.items()):
        if now - s["updated"] > TTL:
            _persist(s, "expired")
            _sessions.pop(k, None)


# ---------------------------------------------------------------- live record for the website

def _persist(s: dict, status: str | None = None):
    if status:
        s["status"] = status
    s["conv"].update({
        "updated_at": _now(), "channel": s["channel"], "lang": s["lang"], "status": s["status"],
        "mode": s["mode"], "fields": s["fields"],
    })
    db.save_conversation(s["conv"])
    VERSION["n"] += 1


def _log(s: dict, role: str, text: str):
    s["history"].append({"role": role, "text": text})            # raw, memory only (for the AI)
    s["conv"]["messages"].append({"role": role, "text": ai.scrub(text), "at": _now()})  # redacted, stored


# ---------------------------------------------------------------- main entry

def handle(sender: str, channel: str, text: str, sender_mask: str = "") -> dict:
    """sender = the phone number (or simulator id). Returns {"reply", "done", "debug"}."""
    text = (text or "").strip()
    key = crypto.sender_hash(sender)
    with _lock:
        _gc()
        s = _sessions.get(key)

        if not s:
            s = _new_session(key, channel, sender, sender_mask)
            if text:
                _log(s, "user", text)
            welcome = texts.WELCOME_SMS if channel == "sms" else texts.WELCOME
            _log(s, "line", welcome)
            s["last"] = welcome
            _persist(s)
            return {"reply": welcome, "done": False, "debug": _dbg(s, {}, "welcome")}

    s["updated"], s["channel"] = time.time(), channel
    if not text:
        return {"reply": s["last"], "done": False, "debug": _dbg(s, {}, "repeat")}
    _log(s, "user", text)

    if text.lower().removeprefix("🎤").strip(" .!") in texts.STOP_WORDS:
        reply = texts.pick(texts.EXIT, s["lang"])
        _log(s, "line", reply)
        _persist(s, "stopped")
        _sessions.pop(key, None)
        return {"reply": reply, "done": True, "debug": _dbg(s, {}, "stopped")}

    out = _turn(s, channel, text)
    if out["done"]:
        _sessions.pop(key, None)
    return out


def _new_session(key, channel, sender, sender_mask):
    s = {"stage": "safety", "lang": "en", "mode": "unknown", "status": "active", "channel": channel,
         "fields": tx.empty_fields(), "history": [], "updated": time.time(), "last": "",
         "skipped": [], "asked": None, "asked_needs": False,
         "conv": {"id": secrets.token_hex(4), "started_at": _now(),
                  "sender_mask": sender_mask or crypto.mask(sender),
                  "sender_enc": crypto.encrypt(sender), "sender_hash": key,   # number stored encrypted only
                  "messages": [], "report_ref": ""}}
    _sessions[key] = s
    return s


def _turn(s: dict, channel: str, text: str) -> dict:
    stage = s["stage"]
    before = dict(s["fields"])
    try:
        r = ai.extract(s["history"], s["fields"], db.distinct("theme"))
    except Exception as e:  # no AI reachable: keyword backup keeps the line working
        r = ai.keyword_extract(stage, text, s["fields"])
        r["error"] = str(e)[:200]
    # Language: follow the person, but don't flip on a one-word "ok"/"ja" once we know it.
    if r["lang"] and (not s.get("lang_known") or len(text.split()) >= 4 or not text.isascii()):
        s["lang"], s["lang_known"] = r["lang"], True
    s["fields"] = f = r["fields"]

    # Story or questions? Decided by what they write, not by a menu.
    if r.get("wants_questions"):
        s["mode"] = "questions"
    elif s["mode"] == "unknown" and f != before and stage != "safety":
        s["mode"] = "story"

    # A question we asked is still unanswered? Don't ask it again.
    if stage == "collect" and s["asked"] in tx.REQUIRED and s["asked"] in tx.missing(f, s["skipped"]):
        s["skipped"].append(s["asked"])
    miss = tx.missing(f, s["skipped"])

    # ---- the APP decides what happens next
    if stage == "safety" and r["safe_to_talk"] == "no":
        reply = texts.pick(texts.UNSAFE, s["lang"])
        _log(s, "line", reply)
        _persist(s, "unsafe")
        return {"reply": reply, "done": True, "debug": _dbg(s, r, "unsafe")}

    if stage == "confirm" and r["confirmed"] == "yes" and not miss:
        ref = _save_report(s)
        reply = texts.pick(texts.ACK, s["lang"], ref=ref)
        _log(s, "line", reply)
        s["conv"]["report_ref"] = ref
        _persist(s, "saved")
        return {"reply": reply, "done": True, "debug": _dbg(s, r, "saved")}

    if stage == "confirm" and r["confirmed"] == "no" and f == before:
        action = "change"
    elif stage == "safety" and f["service"] == "unknown":
        action = "intro"
    elif r.get("wants_questions") and not s.get("questions_ack") and miss:
        action, s["questions_ack"] = "questions_ok", True
    elif miss:
        action = miss[0]
    elif not s["asked_needs"] and not f["needs"]:
        action, s["asked_needs"] = "needs", True
    else:
        action = "readback"
    s["stage"] = "confirm" if action == "readback" else "collect"
    s["asked"] = miss[0] if action == "questions_ok" and miss else action

    reply = _say(action, s, r, channel, miss)
    if r.get("in_danger_now"):
        reply = f"{EMERGENCY_TEXT} {reply}"
    _log(s, "line", reply)
    s["last"] = reply
    _persist(s, "confirming" if action == "readback" else "active")
    return {"reply": reply, "done": False, "debug": _dbg(s, r, action)}


# ---------------------------------------------------------------- what to say

INSTRUCTIONS = {
    "intro": ("Thank them. Say clearly they do NOT need to tell us what was done to them. Say we want to hear about "
              "when they looked for help (police, clinic, court, an organisation...) and it went wrong, for example "
              "being told to come back later, refused because of papers, or not taken seriously. Invite them to tell "
              "it in their own words, by text or voice note, or to say 'ask me' and we will ask a few short questions."),
    "questions_ok": "Say: of course, a few short questions. Then ask the first one: {first}",
    "service": ("Gently ask where they went for help (for example a police station, clinic, Thuthuzela Care Centre, "
                "court or an organisation). If they already hinted at it, refer to that."),
    "barriers": "Ask what went wrong or got in the way when they asked for help there (what the staff did or didn't do).",
    "area": "Ask which town or area that place was in, linking to what they told you.",
    "outcome": "Ask whether, in the end, they got the help they needed.",
    "when": "Ask roughly when this was (this week, this month, longer ago is fine).",
    "needs": ("Ask what they would like to happen next, for example: just record it, complain, take it further "
              "legally, or get help now. Say it is fine to skip."),
    "change": "Ask what we should change or correct.",
    "readback": "Briefly read back this summary in their language, then ask if it is right: {summary}",
}
FALLBACK = {  # English wording if no AI is reachable
    "intro": ("You don't need to tell us what was done to you. Tell us where you went for help and what went wrong, "
              "by text or voice note. Or say 'ask me' and we'll ask a few short questions."),
    "needs": "What would you like to happen next? (Just record it, complain, legal action, help now.) You can skip this.",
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
    probs = [tx.BARRIERS[b].lower() for b in f["barriers"] if b != "other"] + \
            ([f["other_barrier"]] if f["other_barrier"] else [])
    out = " ".join(parts) + "."
    if probs:
        out += " Problem: " + ", ".join(probs) + "."
    if f["outcome"] != "unknown":
        out += " Outcome: " + tx.OUTCOME[f["outcome"]].lower() + "."
    if f.get("needs"):
        out += " Next: " + ", ".join(tx.NEEDS[n].lower() for n in f["needs"]) + "."
    return out


def _say(action: str, s: dict, r: dict, channel: str, miss: list) -> str:
    summary = _readback_text(s["fields"])
    first = INSTRUCTIONS.get(miss[0], "") if miss else ""
    instr = INSTRUCTIONS[action].format(summary=summary, first=first)
    if r.get("describing_abuse"):
        instr = ("First, thank them for trusting us and gently say they don't need to share that part here; we only "
                 "want to know about the place where they asked for help. Do NOT ask anything about the abuse. "
                 "Then: " + instr)
    if "error" not in r:
        try:
            return ai.phrase(instr, s["lang"], channel, s["history"])
        except Exception:
            pass
    if action == "questions_ok":
        action = miss[0] if miss else "readback"
    text = FALLBACK.get(action) or ai.QUESTIONS.get(action, "Could you tell me a bit more?")
    return text.format(summary=summary)


def _save_report(s: dict) -> str:
    f = s["fields"]
    ref = _ref()
    db.insert({
        **f, "ref": ref, "created_at": date.today().isoformat(), "channel": s["channel"], "lang": s["lang"],
        "sender_enc": s["conv"]["sender_enc"], "sender_hash": s["conv"]["sender_hash"],
        "place": ai.canonical(f["place"], db.distinct("place")),
        "theme": ai.canonical(f["other_theme"], db.distinct("theme"), cutoff=0.75) if f["other_barrier"] else "",
    })
    return ref


def _dbg(s, r, action=None):
    return {"stage": s.get("stage"), "action": action, "mode": s.get("mode"), "provider": r.get("provider"),
            "fields": s["fields"], "lang": s.get("lang"), "conversation_id": s["conv"]["id"],
            "error": r.get("error")}
