"""USSD: a short numbered menu, in the Africa's Talking format.

The provider POSTs sessionId, serviceCode, phoneNumber and text, where text is every answer so far joined
by "*" (e.g. "1*2*3"). We reply with "CON <screen>" to keep the session open or "END <screen>" to close it.
USSD gives only a few seconds per reply, so there is no AI in this flow: fixed menus only. The report is
saved in the same database as the chats, and the session shows up live on the GRIT website.

The country (and so the help numbers, towns and services) comes from the caller's country code.
"""
import hashlib
import threading
import time
from datetime import date, datetime, timezone

from . import countries, crypto, db, engine
from . import taxonomy as tx

WHO = [("Me", "self"), ("Someone I help", "helper"), ("I saw it", "witness")]
WRONG = [("Sent away", "turned_away"), ("Told come back later", "come_back_later"),
         ("Not believed/blamed", "not_believed"), ("Refused to open case", "case_not_opened"),
         ("Rude/humiliated", "disrespect"), ("No one spoke my language", "language"), ("Other", "other")]
WHEN = [("This week", "this_week"), ("This month", "this_month"), ("This year", "this_year"),
        ("Longer ago", "longer")]
OUTCOME = [("Got help", "got_help"), ("Partly", "partly"), ("Went elsewhere", "went_elsewhere"),
           ("Gave up", "gave_up"), ("Still trying", "still_trying"), ("No help", "no_help")]

EXIT = "Thanks, your airtime query is closed."   # neutral, same as the chat
UNSAFE = "OK. Nothing was saved. Dial again any time."

_sessions: dict[str, dict] = {}                  # sessionId -> started_at, saved ref (memory only)
_lock = threading.Lock()


def _menu(title: str, items: list) -> str:
    return title + "\n" + "\n".join(f"{i}. {label}" for i, (label, _) in enumerate(items, 1))


def _steps(c: dict) -> list[tuple[str, str, list]]:
    """(field, question, [(label, value)]) in the order we ask."""
    areas = [(a, a) for a in c["areas"]] + [("Somewhere else", "Other area")]
    return [
        ("safe", "Zuzi by GRIT. Private, no names.\nSafe to continue now?",
         [("Yes", "yes"), ("Not now", "no"), ("I'm in danger", "danger")]),
        ("reporter", "Who is this about?", WHO),
        ("service", "Where did you go for help?", c["services"]),
        ("barrier", "What went wrong there?", WRONG),
        ("area", "Which town or area?", areas),
        ("when", "When was this?", WHEN),
        ("outcome", "In the end, did you get help?", OUTCOME),
        ("confirm", "", [("Yes, save it", "yes"), ("No, cancel", "no")]),
    ]


def _summary(a: dict, c: dict) -> str:
    service = dict((v, k) for k, v in c["services"]).get(a["service"], "Other")
    wrong = dict((v, k) for k, v in WRONG)[a["barrier"]]
    return f"{service}, {a['area']}: {wrong.lower()}. Save this report?"


def walk(text: str, c: dict) -> tuple[dict, list, str | None, bool]:
    """Replay every answer so far. Returns (answers, transcript, end_kind, last_was_invalid)."""
    steps = _steps(c)
    answers, transcript, i, invalid = {}, [], 0, False
    inputs = [x.strip() for x in text.split("*")] if text else []
    for raw in inputs:
        if raw in ("0", "00"):
            transcript.append(("user", raw))
            return answers, transcript, "stop", False
        field, question, opts = steps[i]
        if not (raw.isdigit() and 1 <= int(raw) <= len(opts)):
            invalid = True
            transcript.append(("user", raw))
            continue
        invalid = False
        label, value = opts[int(raw) - 1]
        answers[field] = value
        transcript.append(("user", f"{raw}. {label}"))
        if field == "safe" and value != "yes":
            return answers, transcript, "unsafe" if value == "no" else "danger", False
        if field == "confirm":
            return answers, transcript, "save" if value == "yes" else "cancel", False
        i += 1
    return answers, transcript, None, invalid


def screen(answers: dict, c: dict, invalid: bool) -> str:
    steps = _steps(c)
    field, question, opts = steps[len([k for k in answers if k != "confirm"])]
    if field == "confirm":
        question = _summary(answers, c)
    out = _menu(question, opts)
    if field != "safe":
        out += "\n0. Exit"
    return ("Please reply with a number.\n" if invalid else "") + out


def handle(session_id: str, phone: str, text: str) -> str:
    code = countries.from_number(phone) or countries.DEFAULT
    c = countries.get(code)
    answers, transcript, end, invalid = walk(text or "", c)

    with _lock:
        sess = _sessions.setdefault(session_id, {"started": engine._now(), "ref": ""})
        for k, v in list(_sessions.items()):            # forget old sessions
            if time.time() - v.setdefault("t", time.time()) > 3600:
                _sessions.pop(k, None)

        status, ref = "active", sess["ref"]
        if end == "stop":
            reply, status = "END " + EXIT, "stopped"
        elif end == "unsafe":
            reply, status = "END " + UNSAFE, "unsafe"
        elif end == "danger":
            reply, status = "END " + c["ussd_emergency"], "unsafe"
        elif end == "cancel":
            reply, status = "END Nothing was saved. Dial again any time.", "stopped"
        elif end == "save":
            if not ref:                                  # a resent request must not save twice
                ref = sess["ref"] = _save(answers, phone)
            reply, status = f"END Thank you. Ref {ref}.\n{c['help_line']}", "saved"
        else:
            reply = "CON " + screen(answers, c, invalid)

    _persist(session_id, phone, code, sess["started"], transcript, reply, status, ref, answers)
    return reply


def _fields(a: dict) -> dict:
    f = tx.empty_fields()
    f.update({"reporter": a["reporter"], "service": a["service"], "barriers": [a["barrier"]], "area": a["area"],
              "when": a["when"], "outcome": a["outcome"], "needs": ["just_record"]})
    return f


def _save(a: dict, phone: str) -> str:
    ref = engine._ref()
    db.insert({**_fields(a), "ref": ref, "created_at": date.today().isoformat(), "channel": "ussd", "lang": "en",
               "sender_enc": crypto.encrypt(phone), "sender_hash": crypto.sender_hash(phone),
               "received_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "live": True})
    return ref


def _persist(session_id, phone, code, started, transcript, reply, status, ref, answers):
    """Show the session live on the GRIT website, like a chat (menus as Zuzi's lines, numbers as the person's)."""
    c = countries.get(code)
    msgs, steps = [], _steps(c)
    step = 0
    for role, t in transcript:
        if role == "user":
            # the screen that was answered, then the answer
            q = _menu(steps[min(step, len(steps) - 1)][1] or "Save this report?", [])
            msgs.append({"role": "line", "text": q.strip(), "at": started})
            msgs.append({"role": "user", "text": t, "at": started})
            if ". " in t:
                step += 1
    msgs.append({"role": "line", "text": reply.split(" ", 1)[1], "at": engine._now()})
    f = _fields(answers) if "outcome" in answers else {**tx.empty_fields(), **{
        k: v for k, v in {"reporter": answers.get("reporter"), "service": answers.get("service"),
                          "area": answers.get("area", ""), "when": answers.get("when")}.items() if v}}
    db.save_conversation({
        "id": "u" + hashlib.sha256(session_id.encode()).hexdigest()[:7], "started_at": started,
        "updated_at": engine._now(), "channel": "ussd", "lang": "en", "status": status, "mode": "questions",
        "sender_mask": crypto.mask(phone) + f" ({c['name']})", "messages": msgs, "fields": f,
        "report_ref": ref, "sender_enc": crypto.encrypt(phone), "sender_hash": crypto.sender_hash(phone),
    })
    engine.VERSION["n"] += 1
