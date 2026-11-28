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
from datetime import date, datetime, timezone

from . import ai, crypto, db, texts
from . import taxonomy as tx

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
    name = s["fields"].get("staff_name", "")
    if name:  # lock the name out of the stored transcript and fields
        for m in s["conv"]["messages"]:
            m["text"] = _lock_name(m["text"], name)
    s["conv"].update({
        "updated_at": _now(), "channel": s["channel"], "lang": s["lang"], "status": s["status"],
        "mode": s["mode"], "fields": {**s["fields"], "staff_name": "🔒 given" if name else ""},
    })
    db.save_conversation(s["conv"])
    VERSION["n"] += 1


def _lock_name(text: str, name: str) -> str:
    import re as _re
    titles = {"officer", "sergeant", "constable", "captain", "nurse", "sister", "doctor", "dr", "mr", "mrs", "ms",
              "miss", "the", "police", "clerk", "warrant", "badge", "number"}
    parts = [p for p in _re.split(r"[\s.,]+", name) if len(p) >= 3 and p.lower() not in titles]
    for p in [name] + parts:
        text = _re.sub(_re.escape(p), "[name 🔒]", text, flags=_re.I)
    return text


def _log(s: dict, role: str, text: str):
    s["history"].append({"role": role, "text": text})            # raw, memory only (for the AI)
    s["conv"]["messages"].append({"role": role, "text": ai.scrub(text), "at": _now()})  # redacted, stored


# ---------------------------------------------------------------- main entry

def handle(sender: str, channel: str, text: str, sender_mask: str = "", lang: str | None = None) -> dict:
    """sender = the phone number (or simulator id). lang = language the person picked (optional).
    Returns {"reply", "done", "options", "debug"}."""
    text = (text or "").strip()
    key = crypto.sender_hash(sender)
    with _lock:
        _gc()
        s = _sessions.get(key)

        if not s:
            s = _new_session(key, channel, sender, sender_mask)
            if lang and lang in texts.WELCOME_T:
                s["lang"], s["lang_known"] = lang, True
            if text:
                _log(s, "user", text)
            welcome = texts.WELCOME_SMS if channel == "sms" else texts.WELCOME_T.get(s["lang"], texts.WELCOME)
            _log(s, "line", welcome)
            s["last"], s["options_en"] = welcome, OPTIONS["welcome"]
            s["options"] = texts.WELCOME_OPTIONS_T.get(s["lang"], OPTIONS["welcome"])
            _persist(s)
            return {"reply": welcome, "done": False, "options": s["options"], "debug": _dbg(s, {}, "welcome")}

    s["updated"], s["channel"] = time.time(), channel
    if lang and not text and lang != s["lang"]:
        return _switch_language(s, lang, channel)
    if not text:
        return {"reply": s["last"], "done": False, "options": s.get("options", []), "debug": _dbg(s, {}, "repeat")}

    if text.lower().removeprefix("🎤").strip(" .!") in texts.STOP_WORDS:
        _log(s, "user", text)
        reply = texts.EXIT
        _log(s, "line", reply)
        _persist(s, "stopped")
        _sessions.pop(key, None)
        return {"reply": reply, "done": True, "options": [], "wipe": True, "debug": _dbg(s, {}, "stopped")}

    # "2" = the second answer button (works like USSD / basic phones)
    opts = s.get("options") or []
    if text.isdigit() and 1 <= int(text) <= len(opts):
        text = opts[int(text) - 1]
    _log(s, "user", text)

    out = _turn(s, channel, text)
    if out["done"]:
        _sessions.pop(key, None)
    return out


def _switch_language(s: dict, lang: str, channel: str) -> dict:
    """The person picked another language mid-chat: say the last message again in that language."""
    s["lang"], s["lang_known"] = lang, True
    if s["last"] in texts.WELCOME_T.values() or not s["history"] or s["stage"] == "safety":
        reply = texts.WELCOME_T.get(lang)
        options = texts.WELCOME_OPTIONS_T.get(lang)
        if reply:
            s["last"], s["options"] = reply, options
            _persist(s)
            return {"reply": reply, "done": False, "options": options, "debug": _dbg(s, {}, "language")}
    try:
        reply, options = ai.phrase("Say this message again, in LANG, same meaning: " + s["last"], lang, channel,
                                   s["history"][-2:], s.get("options_en") or [])
    except Exception:
        reply, options = s["last"], s.get("options", [])
    s["last"], s["options"] = reply, options
    _persist(s)
    return {"reply": reply, "done": False, "options": options, "debug": _dbg(s, {}, "language")}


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
    if r.get("in_danger_now") and not s.get("warned"):
        # Emergency first. If they can't talk, stop here; otherwise they may carry on afterwards.
        s["warned"] = True
        reply = texts.EMERGENCY
        _log(s, "line", reply)
        end = stage == "safety" or r["safe_to_talk"] == "no"
        if end:
            _persist(s, "unsafe")
            return {"reply": reply, "done": True, "options": [], "emergency": True, "debug": _dbg(s, r, "emergency")}
        s["last"], s["options"] = reply, []
        _persist(s)
        return {"reply": reply, "done": False, "options": [], "emergency": True, "debug": _dbg(s, r, "emergency")}

    if stage == "safety" and r["safe_to_talk"] == "no":
        reply = texts.pick(texts.UNSAFE, s["lang"])
        _log(s, "line", reply)
        _persist(s, "unsafe")
        return {"reply": reply, "done": True, "options": [], "debug": _dbg(s, r, "unsafe")}

    if stage == "confirm" and r["confirmed"] == "yes" and not miss:
        ref = _save_report(s)
        reply = _closing(s, ref, channel)
        _log(s, "line", reply)
        s["conv"]["report_ref"] = ref
        _persist(s, "saved")
        return {"reply": reply, "done": True, "options": [], "debug": _dbg(s, r, "saved")}

    extra = s.setdefault("asked_extra", [])
    short = len(text.replace(";", " ").split()) <= 3   # e.g. just tapped "Other", nothing described yet
    if r.get("has_name_not_given") and not f.get("staff_name") and "ask_name" not in extra:
        action = "ask_name"
        extra.append(action)
    elif stage == "confirm" and r["confirmed"] != "yes" and f == before:
        action = "change"         # they want a change (or said something else): never repeat the same summary
    elif stage == "safety" and miss and miss[0] == "reporter":
        action = "first"          # welcome + first question (who is this about?)
    elif r.get("wants_questions") and not s.get("questions_ack") and miss:
        action, s["questions_ack"] = "questions_ok", True
    elif f["service"] == "other" and not f["place"] and short and "service_other" not in extra:
        action = "service_other"  # they tapped "Other": ask them to name the place
        extra.append(action)
    elif "other" in f["barriers"] and not f["other_barrier"] and short and "barrier_other" not in extra:
        action = "barrier_other"  # they tapped "Other": ask what happened THERE (never the abuse)
        extra.append(action)
    elif miss:
        action = miss[0]
    elif not s["asked_needs"] and not f["needs"]:
        action, s["asked_needs"] = "needs", True
    else:
        action = "readback"
    s["stage"] = "confirm" if action == "readback" else "collect"
    s["asked"] = miss[0] if action in ("questions_ok", "first") and miss else action

    reply, options = _say(action, s, r, channel, miss)
    _log(s, "line", reply)
    s["last"], s["options"] = reply, options
    s["options_en"] = OPTIONS.get(miss[0] if action in ("questions_ok",) and miss else action, [])
    _persist(s, "confirming" if action == "readback" else "active")
    return {"reply": reply, "done": False, "options": options, "debug": _dbg(s, r, action)}


# ---------------------------------------------------------------- what to say

INSTRUCTIONS = {
    "first": ("Thank them. Say warmly that they do NOT need to tell us what was done to anyone; we only want to hear "
              "about when someone looked for help (police, clinic, court...) and it went wrong. Then ask who this is "
              "about: something that happened to them, someone they are helping, or something they saw at a service."),
    "questions_ok": "Say: of course, a few short questions. Then ask the first one: {first}",
    "reporter": "Ask who this is about: something that happened to them, someone they are helping, or something they saw at a service.",
    "service": "Ask where they (or the person) went for help. If they already hinted at it, refer to that.",
    "service_other": "Ask them to tell you the name or type of the place where they went for help.",
    "barriers": "Ask what went wrong there: what the staff did or did not do.",
    "barrier_other": ("Ask them to tell you in their own words exactly what happened AT THAT PLACE: what the staff "
                      "said or did, or did not do. Make clear we only mean what happened there, not the abuse."),
    "area": "Ask which town or area that place was in, linking to what they told you.",
    "outcome": "Ask whether, in the end, they got the help they needed.",
    "when": "Ask roughly when this was.",
    "needs": "Ask what they would like to happen next. Say it is fine to skip.",
    "change": "Respond briefly to what they just said, then ask what we should change or add.",
    "ask_name": ("Thank them and ask them to write the name (or badge number) of the staff member. Say it will be "
                 "kept locked: only GRIT's team can see it, never on any public page."),
    "readback": ("Briefly read back this summary in their language: {summary} Then say this is not a police report and "
                 "nothing here names them, and ask if it is right and if we may save it."),
}
OPTIONS = {  # answer buttons, translated to the person's language by the AI (tap, or type the number)
    "welcome": ["Yes, I'm safe", "Not right now", "I'm in danger"],
    "reporter": ["It happened to me", "I'm helping someone", "I saw it at a service"],
    "service": ["Police station", "Clinic or hospital", "Thuthuzela Care Centre", "Court (protection order)",
                "Shelter or social worker", "Home Affairs", "Workplace / HR", "School / university", "Other"],
    "barriers": ["Sent away", "Told to come back later", "Not believed or blamed", "Refused to open a case",
                 "Refused as a foreigner", "Complaint ignored", "No one spoke my language",
                 "No private place to talk", "Treated rudely", "Other"],
    "area": tx.AREAS + ["Somewhere else"],
    "outcome": ["I got help", "Partly", "I went somewhere else", "I gave up for now", "Still trying", "No help"],
    "when": ["This week", "This month", "This year", "Longer ago"],
    "needs": ["Just record it", "Make a complaint", "Take it further (legal)", "Get help now", "Skip"],
    "readback": ["Yes, save it", "Change something", "Add the staff member's name"],
}
OPTIONS["first"] = OPTIONS["reporter"]
FALLBACK = {  # English wording if no AI is reachable
    "first": ("Thank you. You don't need to tell us what was done to anyone. Is this about: something that happened "
              "to you, someone you're helping, or something you saw at a service?"),
    "reporter": "Is this about: something that happened to you, someone you're helping, or something you saw at a service?",
    "service_other": "Where did you go? Tell me the name of the place.",
    "barrier_other": "Tell me in your own words what happened there: what did the staff do or not do?",
    "intro": ("You don't need to tell us what was done to you. Tell us where you went for help and what went wrong, "
              "by text or voice note. Or say 'ask me' and we'll ask a few short questions."),
    "needs": "What would you like to happen next? (Just record it, complain, legal action, help now.) You can skip this.",
    "change": "What should we change or add?",
    "ask_name": "Please write the name or badge number of the staff member. It is kept locked, only GRIT's team can see it.",
    "readback": "So: {summary} This is not a police report and nothing here names you. Is it right, and may I save it?",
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
    if f.get("staff_name"):
        out += " You gave the staff member's name (kept locked)."
    if f.get("needs"):
        out += " Next: " + ", ".join(tx.NEEDS[n].lower() for n in f["needs"]) + "."
    return out


def _say(action: str, s: dict, r: dict, channel: str, miss: list) -> tuple[str, list]:
    summary = _readback_text(s["fields"])
    first = INSTRUCTIONS.get(miss[0], "") if miss else ""
    instr = INSTRUCTIONS[action].format(summary=summary, first=first)
    opt_key = miss[0] if action == "questions_ok" and miss else action
    options = [] if channel == "sms" else OPTIONS.get(opt_key, [])
    if options:
        instr += " Answer buttons will be shown under your message."
    if r.get("describing_abuse"):
        instr = ("First, thank them for trusting us and gently say they don't need to share that part here; we only "
                 "want to know about the place where they asked for help. Do NOT ask anything about the abuse. "
                 "Then: " + instr)
    if "error" not in r:
        try:
            return ai.phrase(instr, s["lang"], channel, s["history"], options)
        except Exception:
            pass
    if action == "questions_ok":
        action = miss[0] if miss else "readback"
    text = FALLBACK.get(action) or ai.QUESTIONS.get(action, "Could you tell me a bit more?")
    return text.format(summary=summary), options


NEXT_FACTS = {  # fixed, checked wording; the AI only translates/joins it. Verify numbers with GRIT before launch.
    "always": ("Your report is saved without your name. GRIT puts it together with other reports to find the places "
               "where help keeps failing, and uses that to push for training, better rules and legal action. "
               "Nobody will contact you because of this report."),
    "complain": "To complain, the GBV Command Centre (0800 428 428, free, 24/7) can tell you where and how.",
    "legal_action": "For free legal advice: Legal Aid South Africa, 0800 110 110.",
    "help_now": "For help now: GBV Command Centre 0800 428 428 (free, 24/7). In danger: police 10111.",
    "counselling": "To talk to someone: GBV Command Centre 0800 428 428 (free, 24/7).",
    "no_exam": ("If this was a sexual assault in the last 72 hours, go to the nearest Thuthuzela Care Centre or "
                "hospital: medicine to prevent HIV (PEP) works best when taken early."),
}


def _closing(s: dict, ref: str, channel: str) -> str:
    f = s["fields"]
    facts = [NEXT_FACTS["always"]]
    for n in f.get("needs", []):
        if n in NEXT_FACTS:
            facts.append(NEXT_FACTS[n])
    if "no_exam" in f["barriers"]:
        facts.append(NEXT_FACTS["no_exam"])
    if s.get("files"):
        facts.append(f"Your {len(s['files'])} file(s) are stored locked with the report.")
    facts = list(dict.fromkeys(facts))[:3]
    head = texts.pick(texts.ACK, s["lang"], ref=ref)
    instr = ("Say briefly what happens next, using ONLY these facts (keep every phone number exactly): "
             + " ".join(facts) + " Do not start with thanks or the reference number; it is already shown.")
    if channel != "sms":
        try:
            body, _ = ai.phrase(instr, s["lang"], channel, s["history"])
            return f"{head}\n\n{body}"
        except Exception:
            pass
    return f"{head}\n\n" + " ".join(facts)


def attach(sender: str, channel: str, att_id: str, filename: str, sender_mask: str = "") -> dict:
    """A document/photo was uploaded during a chat. Link it to the conversation (and later the report)."""
    key = crypto.sender_hash(sender)
    with _lock:
        s = _sessions.get(key)
    if not s:
        return {"ok": False, "reply": "Please start a chat first, then add your file."}
    s.setdefault("files", []).append(att_id)
    s["updated"] = time.time()
    db.link_attachment(att_id, s["conv"]["id"])
    _log(s, "user", f"📎 {filename}")
    reply = ("Thank you, your file is stored locked. Only GRIT's team can open it. "
             "You can carry on where we were.")
    _log(s, "line", reply)
    _persist(s)
    return {"ok": True, "reply": reply, "options": s.get("options", [])}


def _save_report(s: dict) -> str:
    f = s["fields"]
    ref = _ref()
    db.insert({
        **f, "ref": ref, "created_at": date.today().isoformat(), "channel": s["channel"], "lang": s["lang"],
        "sender_enc": s["conv"]["sender_enc"], "sender_hash": s["conv"]["sender_hash"],
        "staff_name_enc": crypto.encrypt_text(f.get("staff_name", "")),
        "attachments": len(s.get("files", [])),
        "received_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "live": True,
        "place": ai.canonical(f["place"], db.distinct("place")),
        "theme": ai.canonical(f["other_theme"], db.distinct("theme"), cutoff=0.75) if f["other_barrier"] else "",
    })
    for att in s.get("files", []):
        db.link_attachment(att, s["conv"]["id"], ref)
    return ref


def _dbg(s, r, action=None):
    return {"stage": s.get("stage"), "action": action, "mode": s.get("mode"), "provider": r.get("provider"),
            "fields": {**s["fields"], "staff_name": "🔒 given" if s["fields"].get("staff_name") else ""}, "lang": s.get("lang"), "conversation_id": s["conv"]["id"],
            "error": r.get("error")}
