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

from . import ai, countries, crypto, db, texts
from . import config as C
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

def handle(sender: str, channel: str, text: str, sender_mask: str = "", lang: str | None = None,
           country: str | None = None) -> dict:
    """sender = the phone number (or simulator id). lang = language the person picked (optional).
    country = country code the person picked in the web chat (optional; otherwise from the phone number).
    Returns {"reply", "done", "options", "debug"}."""
    text = (text or "").strip()
    key = crypto.sender_hash(sender)
    with _lock:
        _gc()
        s = _sessions.get(key)

        if not s:
            s = _new_session(key, channel, sender, sender_mask)
            s["country"] = countries.valid(country) or countries.from_number(sender) or countries.DEFAULT
            picked = _lang_word(text)   # an SMS that is just "NL" / "isiZulu" starts in that language
            if picked or (lang and lang in texts.WELCOME_T):
                s["lang"], s["lang_known"] = picked or lang, True
            if text:
                _log(s, "user", text)
            if channel == "sms":
                welcome, s["options"] = _sms_welcome(s), []
            else:
                welcome = texts.WELCOME_T.get(s["lang"], texts.WELCOME)
                s["options"] = texts.WELCOME_OPTIONS_T.get(s["lang"], OPTIONS["welcome"])
            _log(s, "line", welcome)
            s["last"], s["options_en"], s["options_key"] = welcome, OPTIONS["welcome"], "welcome"
            _persist(s)
            return {"reply": welcome, "done": False, "options": s["options"], "debug": _dbg(s, {}, "welcome")}

    s["updated"], s["channel"] = time.time(), channel
    if countries.valid(country):
        s["country"] = countries.valid(country)   # they changed it in the web chat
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

    # A text that is only a language ("NL", "Nederlands", "zulu") switches language, e.g. from the SMS menu.
    picked = _lang_word(text)
    if picked:
        _log(s, "user", text)
        return _switch_language(s, picked, channel)

    # "2" = the second answer button (works like USSD / basic phones)
    opts = s.get("options") or []
    if text.isdigit() and 1 <= int(text) <= len(opts):
        text = opts[int(text) - 1]
    _log(s, "user", text)

    out = _turn(s, channel, text)
    if out["done"]:
        _sessions.pop(key, None)
    return out


def _lang_word(text: str) -> str | None:
    return texts.LANG_WORDS.get((text or "").strip().strip(" .!?").lower())


def _sms_welcome(s: dict) -> str:
    """SMS has no buttons or language picker, so the welcome ends with a short language menu.
    Languages without a pre-written welcome are translated by the AI (falls back to English)."""
    lang = s["lang"]
    body = texts.WELCOME_SMS_T.get(lang)
    if not body:
        try:
            body, _ = ai.phrase("Say this message again, in LANG, same meaning, plain text, no emoji: "
                                + texts.WELCOME_SMS, lang, "sms", [])
        except Exception:
            body = texts.WELCOME_SMS
    if s.get("lang_known"):
        return body   # they already chose
    return body + "\n" + texts.lang_menu(countries.get(s.get("country"))["langs"])


def _switch_language(s: dict, lang: str, channel: str) -> dict:
    """The person picked another language mid-chat: say the last message again in that language."""
    s["lang"], s["lang_known"] = lang, True
    if channel == "sms" and (s["stage"] == "safety" or not s["history"]):
        reply = _sms_welcome(s)
        s["last"], s["options"] = reply, []
        _log(s, "line", reply)
        _persist(s)
        return {"reply": reply, "done": False, "options": [], "debug": _dbg(s, {}, "language")}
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
    here = countries.get(s.get("country"))
    try:
        # Tapped answer buttons need no AI (saves ~10-15 s offline); anything typed goes to the AI.
        r = _from_buttons(s, text) or ai.extract(s["history"], s["fields"], db.distinct("theme"), here["name"],
                                                 here["areas"])
    except Exception as e:  # no AI reachable: keyword backup keeps the line working
        r = ai.keyword_extract(stage, text, s["fields"], here["areas"])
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
    # (A question back to us, like "which staff do you mean?", is not a skip: we answer it and ask again.)
    if (stage == "collect" and not r.get("their_question") and s["asked"] in tx.REQUIRED
            and s["asked"] in tx.missing(f, s["skipped"])):
        s["skipped"].append(s["asked"])
    miss = tx.missing(f, s["skipped"])

    # ---- the APP decides what happens next
    if r.get("in_danger_now") and not s.get("warned"):
        # Emergency first. If they can't talk, stop here; otherwise they may carry on afterwards.
        s["warned"] = True
        reply = countries.get(s.get("country"))["emergency"]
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

    if stage == "confirm" and not miss and _clear_yes(s, text, r, f, before):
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
    s["options_key"] = miss[0] if action == "questions_ok" and miss else ("reporter" if action == "first" else action)
    s["options_en"] = _options(s["options_key"], s)
    if s["options_key"] == "area":
        s["options_en"] = here["areas"] + ["Somewhere else"]
    _persist(s, "confirming" if action == "readback" else "active")
    return {"reply": reply, "done": False, "options": options, "debug": _dbg(s, r, action)}


# What each answer button means. Keys are the English labels in OPTIONS.
BUTTON_VALUES = {
    "reporter": {"It happened to me": "self", "I'm helping someone": "helper", "I saw it at a service": "witness"},
    "service": {"Police station": "police", "Clinic or hospital": "clinic", "Thuthuzela Care Centre": "tcc",
                "Court (protection order)": "court", "Shelter or social worker": "shelter",
                "Home Affairs": "home_affairs", "Workplace / HR": "workplace", "School / university": "school",
                "Other": "other"},
    "barriers": {"Sent away": "turned_away", "Told to come back later": "come_back_later",
                 "Not believed or blamed": "not_believed", "Refused to open a case": "case_not_opened",
                 "Refused as a foreigner": "foreign_national", "Complaint ignored": "complaint_ignored",
                 "No one spoke my language": "language", "No private place to talk": "no_private_room",
                 "Treated rudely": "disrespect", "Other": "other"},
    "outcome": {"I got help": "got_help", "Partly": "partly", "I went somewhere else": "went_elsewhere",
                "I gave up for now": "gave_up", "Still trying": "still_trying", "No help": "no_help"},
    "when": {"This week": "this_week", "This month": "this_month", "This year": "this_year", "Longer ago": "longer"},
    "needs": {"Just record it": "just_record", "Make a complaint": "complain",
              "Take it further (legal)": "legal_action", "Get help now": "help_now", "Skip": None},
}
MULTI = {"barriers", "needs"}


def _from_buttons(s: dict, text: str) -> dict | None:
    """If the message is exactly one (or, where allowed, several) of the answer buttons on screen, fill the
    field directly instead of asking the AI. Returns None for anything typed, so the AI reads it."""
    key, shown, en = s.get("options_key"), s.get("options") or [], s.get("options_en") or []
    if not key or not shown or len(shown) != len(en):
        return None
    lookup = {label.strip().lower(): en[i] for i, label in enumerate(shown)}
    lookup.update({label.strip().lower(): label for label in en})
    picked = [lookup.get(p.strip().lower()) for p in text.split(";") if p.strip()]
    if not picked or None in picked or (len(picked) > 1 and key not in MULTI):
        return None
    f = dict(s["fields"])
    r = {"lang": "", "safe_to_talk": "unclear", "confirmed": "unclear", "in_danger_now": False,
         "describing_abuse": False, "wants_questions": False, "has_name_not_given": False, "provider": "buttons"}
    one = picked[0]
    if key == "welcome":
        r["safe_to_talk"] = {"Yes, I'm safe": "yes", "Not right now": "no", "I'm in danger": "yes"}[one]
        r["in_danger_now"] = one == "I'm in danger"
    elif key == "readback":
        r["confirmed"] = "yes" if one == "Yes, save it" else "no"
        r["has_name_not_given"] = one == "Add the staff member's name"
    elif key == "area":
        if one == "Somewhere else":
            return None                       # they need to say where: let the AI read what they write next
        f["area"] = one
    elif key in BUTTON_VALUES:
        values = [BUTTON_VALUES[key][p] for p in picked]
        if key in MULTI:
            f[key] = [v for v in dict.fromkeys(values) if v]
        else:
            f[key] = values[0]
    else:
        return None
    r["fields"] = f
    return r


def _clear_yes(s: dict, text: str, r: dict, f: dict, before: dict) -> bool:
    """Save only on a clear yes to the read-back: the "Yes, save it" button (tapped or typed as 1), or a short
    yes that changes nothing. A small offline model can mistake "I gave up" for a yes; that must not save."""
    opts = s.get("options") or []
    said = text.strip().lower()
    if opts and said == opts[0].strip().lower():
        return True
    # Any other button label (e.g. "Make a complaint" sent late) is never a yes, whatever the AI thinks.
    other_buttons = {o.strip().lower() for o in opts[1:]} | {
        o.lower() for k, v in OPTIONS.items() if k != "readback" for o in v}
    return r["confirmed"] == "yes" and f == before and len(text.split()) <= 3 and said not in other_buttons


# ---------------------------------------------------------------- what to say

INSTRUCTIONS = {
    "first": ("Thank them. Say warmly that they do NOT need to tell us what was done to anyone; we only want to hear "
              "about when someone looked for help (police, clinic, court...) and it went wrong. Then ask who this is "
              "about: something that happened to them, someone they are helping, or something they saw at a service."),
    "questions_ok": "Say: of course, a few short questions. Then ask the first one: {first}",
    "reporter": "Ask who this is about: something that happened to them, someone they are helping, or something they saw at a service.",
    "service": "Ask where they (or the person) went for help. If they already hinted at it, refer to that.",
    "service_other": "Ask them to tell you the name or type of the place where they went for help.",
    "barriers": ("Ask what went wrong at that place: what the people working there (e.g. police officers, nurses, "
                 "clerks) did or did not do."),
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

# Country versions of South Africa-only buttons (same meaning, local name).
LOCAL_OPTIONS = {"NL": {"Thuthuzela Care Centre": "Sexual violence centre (CSG)", "Home Affairs": "Immigration (IND)"}}
BUTTON_VALUES["service"].update({"Sexual violence centre (CSG)": "tcc", "Immigration (IND)": "home_affairs"})


def _options(key: str, s: dict) -> list:
    local = LOCAL_OPTIONS.get(s.get("country") or "", {})
    return [local.get(o, o) for o in OPTIONS.get(key, [])]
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


ZUZI_FACTS = ("Zuzi is GRIT's private chat. It writes down, without the person's name, where a police station, clinic, "
              "court or other service let a survivor down. GRIT puts many reports together to push for training, "
              "better rules and legal action against places that keep failing. Zuzi is not a police report and does "
              "not give legal or medical advice. They can stop any time by typing 0.")


def _say(action: str, s: dict, r: dict, channel: str, miss: list) -> tuple[str, list]:
    summary = _readback_text(s["fields"])
    first = INSTRUCTIONS.get(miss[0], "") if miss else ""
    instr = INSTRUCTIONS[action].format(summary=summary, first=first)
    opt_key = miss[0] if action == "questions_ok" and miss else action
    options = [] if channel == "sms" else _options(opt_key, s)
    if opt_key == "area" and options:   # towns of the person's country
        options = countries.get(s.get("country"))["areas"] + ["Somewhere else"]
    if options:
        instr += " Answer buttons will be shown under your message."
    if r.get("their_question"):   # they asked us something: answer it first, never ignore it
        instr = ("The person asked: \"" + r["their_question"] + "\". FIRST answer exactly that, in 1-2 short, honest "
                 "sentences. If it is about something in your own last message (what you meant, which staff, which "
                 "place), explain that in simpler words and do NOT describe Zuzi; e.g. \"staff\" = the people working "
                 "at the place where they went for help, like police officers, nurses or clerks. If it is about Zuzi "
                 "or GRIT, use only these facts: " + ZUZI_FACTS + " " + countries.get(s.get("country"))["help_line"]
                 + ". Then: " + instr)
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


# Fixed, checked wording; the AI only translates/joins it. The help numbers depend on the country
# (app/countries.py). Verify numbers with GRIT before launch.
ALWAYS_FACT = ("Your report is saved without your name. GRIT puts it together with other reports to find the places "
               "where help keeps failing, and uses that to push for training, better rules and legal action. "
               "Nobody will contact you because of this report.")


def _closing(s: dict, ref: str, channel: str) -> str:
    f = s["fields"]
    local = countries.get(s.get("country"))["facts"]
    facts = [ALWAYS_FACT]
    for n in f.get("needs", []):
        if n in local:
            facts.append(local[n])
    if "no_exam" in f["barriers"]:
        facts.append(local["no_exam"])
    if s.get("files"):
        facts.append(f"Your {len(s['files'])} file(s) are stored locked with the report.")
    facts = list(dict.fromkeys(facts))[:3]
    head = texts.pick(texts.ACK, s["lang"], ref=ref)
    instr = ("Say briefly what happens next, using ONLY these facts (keep every phone number exactly): "
             + " ".join(facts) + " Do not start with thanks or the reference number; it is already shown.")
    # Offline, the small local model can garble this; English readers get the checked wording as is.
    if channel != "sms" and not (C.OFFLINE and s["lang"] == "en"):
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


def _summary(f: dict) -> str:
    """One neutral English sentence for the GRIT dashboard, built from the fields (no names, no abuse details)."""
    return _readback_text({**f, "staff_name": "", "needs": []})


def _save_report(s: dict) -> str:
    f = s["fields"]
    if not f.get("summary"):
        f["summary"] = _summary(f)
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
            "country": s.get("country", countries.DEFAULT),
            "error": r.get("error")}
