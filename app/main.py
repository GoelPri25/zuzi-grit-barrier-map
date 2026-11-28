"""Web server.

Survivor side
  POST /api/sim              browser phone simulator (text + voice)
  POST /sms/smsgate          webhook from 'SMS Gateway for Android' (your Android phone = the SMS number)
  POST /voice/twilio(/turn)  optional: Twilio trial number for live phone calls
Analyst side
  GET  /dashboard            the pattern dashboard
  GET  /api/stats | /api/insights | /api/export.csv
"""
import csv
import hashlib
import hmac
import io
import time
from xml.sax.saxutils import escape

import httpx
from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response

from . import ai, db, engine, stats
from . import config as C
from . import taxonomy as tx

app = FastAPI(title="Safe barrier reporting — GRIT prototype")
STATIC = C.ROOT / "static"
db.init()


# ------------------------------------------------------------------ pages

@app.get("/")
def root():
    return RedirectResponse("/dashboard")


@app.get("/dashboard")
def dashboard():
    return FileResponse(STATIC / "dashboard.html")


@app.get("/phone")
def phone():
    return FileResponse(STATIC / "phone.html")


@app.get("/api/meta")
def meta():
    return {"services": tx.SERVICES, "barriers": tx.BARRIERS, "outcomes": tx.OUTCOME, "areas": tx.AREAS,
            "staff": tx.STAFF, "needs": tx.NEEDS, "providers": ai.provider_status(), "min_cell": C.MIN_CELL}


# ------------------------------------------------------------------ simulator

@app.post("/api/sim")
async def sim(req: Request):
    body = await req.json()
    channel = "voice" if body.get("channel") == "voice" else "sms"
    key = engine.session_key("sim-" + str(body.get("session_id", "")))
    return engine.handle(key, channel, body.get("text", ""))


# ------------------------------------------------------------------ SMS via Android phone

_seen: dict[str, float] = {}


def _verify_smsgate(raw: bytes, req: Request) -> bool:
    if not C.SMSGATE_SIGNING_KEY:
        return True
    sig, ts = req.headers.get("x-signature", ""), req.headers.get("x-timestamp", "")
    if not ts.isdigit() or abs(time.time() - int(ts)) > 300:
        return False
    expected = hmac.new(C.SMSGATE_SIGNING_KEY.encode(), raw + ts.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sig)


def _send_sms(to: str, text: str):
    url = C.SMSGATE_URL or ("https://api.sms-gate.app/3rdparty/v1/messages" if C.SMSGATE_MODE == "cloud"
                            else "http://127.0.0.1:8080/message")
    try:
        r = httpx.post(url, auth=(C.SMSGATE_USER, C.SMSGATE_PASS), timeout=20,
                       json={"textMessage": {"text": text}, "phoneNumbers": [to]})
        print(f"[sms] sent ({r.status_code})")
    except Exception as e:
        print(f"[sms] send failed: {e}")


def _process_sms(sender: str, text: str):
    out = engine.handle(engine.session_key(sender), "sms", text)
    _send_sms(sender, out["reply"])


@app.post("/sms/smsgate")
async def smsgate_webhook(req: Request, bg: BackgroundTasks):
    raw = await req.body()
    if not _verify_smsgate(raw, req):
        return JSONResponse({"error": "bad signature"}, status_code=401)
    data = await req.json()
    if data.get("event") != "sms:received":
        return {"ok": True}
    eid = data.get("id", "")
    if eid in _seen:  # the app retries; don't answer twice
        return {"ok": True}
    _seen[eid] = time.time()
    p = data.get("payload", {})
    sender, text = str(p.get("sender") or p.get("phoneNumber") or ""), str(p.get("message") or "")
    if C.SMS_ALLOWLIST and not any(sender.endswith(n[-9:]) for n in C.SMS_ALLOWLIST):
        return {"ok": True, "ignored": True}  # e.g. your personal texts
    # Reply in the background: the gateway wants a 2xx fast, the AI may take a few seconds.
    bg.add_task(_process_sms, sender, text)
    return {"ok": True}


# ------------------------------------------------------------------ phone calls via Twilio
# Twilio does the listening (speech-to-text) and speaking (text-to-speech); our app only sees text.
# Speech recognition needs to know the language, so calls start with ONE keypad choice.

CALL_LANGS = {  # digit: (lang, speech-recognition code, Twilio voice, prompt in that language)
    "1": ("nl", "nl-NL", "Polly.Lotte", "Voor Nederlands, druk 1."),
    "2": ("en", "en-GB", "Polly.Amy", "For English, press 2."),
    "3": ("ar", "ar-EG", "Polly.Zeina", "للعربية، اضغط 3."),
    "4": ("uk", "uk-UA", "Google.uk-UA-Standard-A", "Українською — натисніть 4."),
    "5": ("tr", "tr-TR", "Polly.Filiz", "Türkçe için 5'e basın."),
}
BY_LANG = {v[0]: v for v in CALL_LANGS.values()}


def _xml(body: str) -> Response:
    return Response(f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>', media_type="application/xml")


def _say(text: str, lang: str) -> str:
    _, code, voice, _ = BY_LANG.get(lang, BY_LANG["nl"])
    return f'<Say voice="{voice}" language="{code}">{escape(text)}</Say>'


def _listen(text: str, lang: str) -> Response:
    _, code, _, _ = BY_LANG.get(lang, BY_LANG["nl"])
    return _xml(f'<Gather input="speech" language="{code}" speechTimeout="auto" action="/voice/twilio/turn" '
                f'method="POST">{_say(text, lang)}</Gather><Redirect method="POST">/voice/twilio/turn</Redirect>')


@app.post("/voice/twilio")
async def voice_start(req: Request):
    menu = "".join(f'<Say voice="{v}" language="{c}">{escape(p)}</Say>' for _, c, v, p in CALL_LANGS.values())
    return _xml(f'<Gather input="dtmf" numDigits="1" timeout="8" action="/voice/twilio/lang" method="POST">'
                f'{menu}</Gather><Redirect method="POST">/voice/twilio</Redirect>')


@app.post("/voice/twilio/lang")
async def voice_lang(req: Request):
    form = await req.form()
    lang = CALL_LANGS.get(str(form.get("Digits", "")), CALL_LANGS["1"])[0]
    key = engine.session_key(str(form.get("From", "")))
    existing = engine._sessions.get(key)
    if existing:  # they were texting before: carry on the same conversation by voice
        existing["lang"], existing["channel"] = lang, "voice"
        return _listen(existing["last"], lang)
    out = engine.handle(key, "voice", "", lang=lang)
    return _listen(out["reply"], lang)


@app.post("/voice/twilio/turn")
async def voice_turn(req: Request):
    form = await req.form()
    key = engine.session_key(str(form.get("From", "")))
    lang = engine._sessions.get(key, {}).get("lang", "nl")
    out = engine.handle(key, "voice", str(form.get("SpeechResult", "")))
    lang = engine._sessions.get(key, {}).get("lang", lang)
    if out["done"]:
        return _xml(_say(out["reply"], lang) + "<Hangup/>")
    return _listen(out["reply"], lang)


# ------------------------------------------------------------------ analyst API

def _filtered(req: Request):
    q = req.query_params
    return stats.apply_filters(db.all_reports(), q.get("area", ""), q.get("service", ""),
                               int(q.get("days", "0") or 0), q.get("barrier", ""), q.get("lang", ""))


@app.get("/api/stats")
def api_stats(req: Request):
    return stats.compute(_filtered(req))


@app.get("/api/insights")
def api_insights(req: Request):
    st = stats.compute(_filtered(req))
    try:
        return {"findings": ai.ai_insights(stats.for_ai(st)), "source": "ai"}
    except Exception as e:
        return {"findings": stats.fallback_insights(st), "source": "rules", "error": str(e)[:200]}


@app.get("/api/export.csv")
def export(req: Request):
    rows = _filtered(req)
    buf = io.StringIO()
    cols = ["ref", "created_at", "channel", "lang", "service", "area", "place", "when", "staff_role",
            "harm_type", "barriers", "other_barrier", "theme", "outcome", "needs", "summary"]
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({**r, "barriers": ";".join(r["barriers"]), "needs": ";".join(r["needs"])})
    return PlainTextResponse(buf.getvalue(), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=reports.csv"})
