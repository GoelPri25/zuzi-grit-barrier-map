"""Web server.

Survivor side (text only for now)
  POST /sms/smsgate        webhook from 'SMS Gateway for Android' (your Android phone = the SMS number)
  POST /api/sim            browser phone simulator
  POST /ussd               USSD menu (Africa's Talking format); /ussd-sim is a test phone for it
GRIT website
  GET  / and /dashboard    redirect to the GRIT dashboard (GRIT_DASHBOARD_URL); Zuzi's own page is /old-dashboard
  GET  /api/live           conversations (redacted, sender masked), /api/live/{id}
  GET  /api/stats | /api/insights | /api/export.csv
  GET  /api/version        bumps on every change, so the website refreshes itself
"""
import csv
import hashlib
import hmac
import io
import secrets
import time

import httpx
from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response

from . import ai, countries, crypto, db, engine, grit_export, stats, ussd
from . import config as C
from . import taxonomy as tx

app = FastAPI(title="GRIT barrier reporting — prototype")
# Lets a separately built dashboard (another origin) read the JSON API.
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])
UPLOADS = C.ROOT / "uploads"
UPLOADS.mkdir(exist_ok=True)
ALLOWED = {"image/jpeg", "image/png", "image/webp", "image/heic", "application/pdf"}
STATIC = C.ROOT / "static"
db.init()
db.purge_conversations(C.TRANSCRIPT_DAYS)


def _warm_up():
    """Offline: load the local model now and keep it loaded, so the first message isn't slow."""
    try:
        httpx.post(f"{C.OLLAMA_URL}/api/generate", json={"model": C.OLLAMA_MODEL, "keep_alive": "60m"}, timeout=120)
        print(f"[ai] {C.OLLAMA_MODEL} loaded")
    except Exception as e:
        print(f"[ai] could not load {C.OLLAMA_MODEL}: {e}")


if "ollama" in C.LLM_ORDER:
    import threading  # noqa: E402
    threading.Thread(target=_warm_up, daemon=True).start()

OPEN_PATHS = ("/sms/smsgate", "/whatsapp/webhook")  # these check their own signatures


def _on_this_laptop(req: Request) -> bool:
    """True only for requests typed on this laptop: not through the tunnel (Cloudflare adds cf-connecting-ip)
    and not from another device on the same Wi-Fi."""
    host = req.client.host if req.client else ""
    return "cf-connecting-ip" not in req.headers and host in ("127.0.0.1", "::1", "localhost", "testclient")


@app.middleware("http")
async def require_key(req: Request, call_next):
    """Through the public tunnel or from another device on the Wi-Fi, only people with the secret link get in."""
    if _on_this_laptop(req) or not C.ACCESS_KEY or req.url.path.startswith(OPEN_PATHS):
        return await call_next(req)
    given = req.query_params.get("key") or req.cookies.get("zkey") or req.headers.get("x-zuzi-key", "")
    if not hmac.compare_digest(given.encode(), C.ACCESS_KEY.encode()):
        return PlainTextResponse("Not available.", status_code=404)
    resp = await call_next(req)
    if req.query_params.get("key"):
        resp.set_cookie("zkey", C.ACCESS_KEY, max_age=60 * 60 * 24 * 30, httponly=True, secure=True, samesite="lax")
    return resp


# ------------------------------------------------------------------ pages

def _grit_dashboard(req: Request) -> str:
    """The GRIT dashboard (map, queue, live conversations). Through the tunnel, use its public link if set."""
    if "cf-connecting-ip" in req.headers and C.GRIT_DASHBOARD_PUBLIC_URL:
        return C.GRIT_DASHBOARD_PUBLIC_URL
    return C.GRIT_DASHBOARD_URL


@app.get("/")
def root(req: Request):
    return RedirectResponse(_grit_dashboard(req))


@app.get("/dashboard")
def dashboard(req: Request):
    return RedirectResponse(_grit_dashboard(req))


@app.get("/old-dashboard")
def old_dashboard():
    """Zuzi's own simple website (patterns, CSV export). Kept for the team; the GRIT dashboard replaces it."""
    return FileResponse(STATIC / "dashboard.html")


@app.get("/phone")
def phone():
    return FileResponse(STATIC / "phone.html")


@app.get("/api/meta")
def meta():
    return {"services": tx.SERVICES, "barriers": tx.BARRIERS, "outcomes": tx.OUTCOME, "areas": tx.AREAS,
            "staff": tx.STAFF, "needs": tx.NEEDS, "reporter": tx.REPORTER, "when": tx.WHEN, "providers": ai.provider_status(),
            "min_cell": C.MIN_CELL, "transcript_days": C.TRANSCRIPT_DAYS}


# ------------------------------------------------------------------ simulator

@app.post("/api/sim")
async def sim(req: Request):
    body = await req.json()
    sid = str(body.get("session_id", ""))
    return engine.handle("sim-" + sid, "sms", body.get("text", ""), sender_mask="Simulator " + sid[-3:],
                         country=body.get("country"))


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
        print(f"[sms] reply sent ({r.status_code})")
    except Exception as e:
        print(f"[sms] send failed: {e}")


def _process_sms(sender: str, text: str):
    out = engine.handle(sender, "sms", text)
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
    if eid and eid in _seen:  # the app retries on slow answers; don't reply twice
        return {"ok": True}
    _seen[eid] = time.time()
    p = data.get("payload", {})
    sender, text = str(p.get("sender") or p.get("phoneNumber") or ""), str(p.get("message") or "")
    if C.SMS_ALLOWLIST and not any(sender[-9:] == n[-9:] for n in C.SMS_ALLOWLIST):
        return {"ok": True, "ignored": True}  # e.g. your personal texts
    # Answer the gateway at once; the AI reply goes out as a new SMS a few seconds later.
    bg.add_task(_process_sms, sender, text)
    return {"ok": True}


# ------------------------------------------------------------------ WhatsApp (Meta Cloud API)

@app.get("/whatsapp/webhook")
def whatsapp_verify(req: Request):
    """Meta calls this once when you save the webhook in the app settings."""
    q = req.query_params
    if q.get("hub.mode") == "subscribe" and q.get("hub.verify_token") == C.WHATSAPP_VERIFY_TOKEN:
        return PlainTextResponse(q.get("hub.challenge", ""))
    return PlainTextResponse("wrong verify token", status_code=403)


def _wa_send(to: str, text: str):
    try:
        r = httpx.post(f"{C.GRAPH}/{C.WHATSAPP_PHONE_ID}/messages", timeout=20,
                       headers={"Authorization": f"Bearer {C.WHATSAPP_TOKEN}"},
                       json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": text}})
        print(f"[wa] reply sent ({r.status_code})" + ("" if r.is_success else f": {r.text[:200]}"))
    except Exception as e:
        print(f"[wa] send failed: {e}")


def _wa_voice_to_text(media_id: str) -> str:
    """Voice note → text with Groq's free Whisper. The audio is not stored."""
    h = {"Authorization": f"Bearer {C.WHATSAPP_TOKEN}"}
    meta = httpx.get(f"{C.GRAPH}/{media_id}", headers=h, timeout=20).json()
    audio = httpx.get(meta["url"], headers=h, timeout=60).content
    r = httpx.post("https://api.groq.com/openai/v1/audio/transcriptions", timeout=60,
                   headers={"Authorization": f"Bearer {C.GROQ_API_KEY}"},
                   data={"model": "whisper-large-v3"},
                   files={"file": ("voice.ogg", audio, meta.get("mime_type", "audio/ogg"))})
    r.raise_for_status()
    return r.json().get("text", "").strip()


def _process_wa(sender: str, kind: str, payload: str):
    try:
        text = payload
        if kind == "audio":
            text = _wa_voice_to_text(payload)
            print(f"[wa] voice note transcribed ({len(text)} chars)")
        if not text:
            _wa_send(sender, "Sorry, we could only read text or voice messages. / Ons kan net teks of stemboodskappe lees.")
            return
        out = engine.handle(sender, "whatsapp", text)
        _wa_send(sender, out["reply"])
    except Exception as e:
        print(f"[wa] failed: {e}")
        _wa_send(sender, "Sorry, something went wrong. Please try again.")


@app.post("/whatsapp/webhook")
async def whatsapp_webhook(req: Request, bg: BackgroundTasks):
    raw = await req.body()
    if C.WHATSAPP_APP_SECRET:
        sig = req.headers.get("x-hub-signature-256", "").removeprefix("sha256=")
        good = hmac.new(C.WHATSAPP_APP_SECRET.encode(), raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good):
            return JSONResponse({"error": "bad signature"}, status_code=401)
    data = await req.json()
    for entry in data.get("entry", []):
        for ch in entry.get("changes", []):
            for m in ch.get("value", {}).get("messages", []) or []:  # status updates have no "messages"
                mid = m.get("id", "")
                if mid in _seen:
                    continue
                _seen[mid] = time.time()
                sender, kind = m.get("from", ""), m.get("type")
                if kind == "text":
                    bg.add_task(_process_wa, sender, "text", m["text"].get("body", ""))
                elif kind == "audio":
                    bg.add_task(_process_wa, sender, "audio", m["audio"]["id"])
                elif kind == "interactive":
                    i = m["interactive"]
                    title = (i.get("button_reply") or i.get("list_reply") or {}).get("title", "")
                    bg.add_task(_process_wa, sender, "text", title)
                else:
                    bg.add_task(_process_wa, sender, "other", "")
    return {"ok": True}  # Meta needs a fast 200, the reply is sent in the background


@app.get("/help")
def help_page():
    return FileResponse(STATIC / "help.html")


# ------------------------------------------------------------------ Zuzi: our own chat app (text + voice notes)

@app.get("/zuzi")
def zuzi_page():
    return FileResponse(STATIC / "zuzi.html", headers={"Cache-Control": "no-store"})


@app.get("/zuzi.webmanifest")
def zuzi_manifest():
    """Lets people 'Add to Home screen'. The start link carries the key so the icon keeps working."""
    start = "/zuzi" + (f"?key={C.ACCESS_KEY}" if C.ACCESS_KEY else "")
    return JSONResponse({"name": "Zuzi", "short_name": "Zuzi", "start_url": start, "display": "standalone",
                         "background_color": "#efe9e1", "theme_color": "#5b3fc4",
                         "icons": [{"src": "/zuzi-icon.svg", "sizes": "any", "type": "image/svg+xml"}]},
                        media_type="application/manifest+json")


@app.get("/zuzi-icon.svg")
def zuzi_icon():
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" rx="112" '
           'fill="#5b3fc4"/><text x="256" y="350" font-family="Arial, sans-serif" font-size="300" font-weight="700" '
           'fill="#fff" text-anchor="middle">Z</text></svg>')
    return Response(svg, media_type="image/svg+xml")


def _app_sender(device_id: str) -> tuple[str, str]:
    d = "".join(ch for ch in str(device_id) if ch.isalnum())[:32] or "anon"
    return "app-" + d, "Zuzi •• " + d[-2:]


def _transcribe(audio: bytes, filename: str, mime: str) -> str:
    """Voice note → text with Groq's free Whisper. The audio is never stored."""
    r = httpx.post("https://api.groq.com/openai/v1/audio/transcriptions", timeout=60,
                   headers={"Authorization": f"Bearer {C.GROQ_API_KEY}"},
                   data={"model": "whisper-large-v3"},
                   files={"file": (filename, audio, mime or "audio/webm")})
    r.raise_for_status()
    return r.json().get("text", "").strip()


@app.post("/api/chat")
async def chat(req: Request):
    d = await req.json()
    sender, mask = _app_sender(d.get("device_id", ""))
    lang = str(d.get("lang") or "")[:3] or None
    out = engine.handle(sender, "app", str(d.get("text", ""))[:2000], sender_mask=mask, lang=lang,
                        country=d.get("country"))
    return _app_out(out)


def _app_out(out: dict, **extra) -> dict:
    code = out["debug"].get("country") or countries.DEFAULT
    return {"reply": out["reply"], "done": out["done"], "lang": out["debug"].get("lang", "en"),
            "options": out.get("options", []), "emergency": out.get("emergency", False),
            "wipe": out.get("wipe", False), "country": code, "sos": countries.get(code)["sos"], **extra}


@app.post("/api/upload")
async def upload(req: Request):
    """A photo or PDF (e.g. police docket, medical form). Encrypted on disk; only GRIT's team can open it."""
    form = await req.form()
    f = form.get("file")
    sender, mask = _app_sender(form.get("device_id", ""))
    data = await f.read()
    mime = (f.content_type or "").lower()
    if mime not in ALLOWED:
        return {"ok": False, "reply": "Sorry, please send a photo or a PDF."}
    if len(data) > 10_000_000:
        return {"ok": False, "reply": "Sorry, that file is too big (max 10 MB)."}
    att_id = secrets.token_hex(8)
    (UPLOADS / f"{att_id}.bin").write_bytes(crypto.encrypt_bytes(data))
    name = ai.scrub((f.filename or "file")[:80])
    db.add_attachment({"id": att_id, "created_at": time.strftime("%Y-%m-%d %H:%M"), "filename": name,
                       "mime": mime, "size": len(data)})
    out = engine.attach(sender, "app", att_id, name, sender_mask=mask)
    if not out["ok"]:
        (UPLOADS / f"{att_id}.bin").unlink(missing_ok=True)
    return out


@app.get("/api/attachments/{att_id}")
def get_attachment(att_id: str, req: Request):
    """GRIT team only: opens on this laptop, never through the public link."""
    if not _on_this_laptop(req):
        return PlainTextResponse("Only available on the GRIT laptop.", status_code=403)
    a = db.get_attachment(att_id)
    path = UPLOADS / f"{att_id}.bin"
    if not a or not path.exists():
        return PlainTextResponse("Not found", status_code=404)
    return Response(crypto.decrypt_bytes(path.read_bytes()), media_type=a["mime"],
                    headers={"Content-Disposition": f'inline; filename="{a["filename"]}"'})


@app.get("/api/grit/reports")
def grit_reports(req: Request):
    """Live Zuzi reports in the GRIT dashboard schema (Tier 1 RawReport). This laptop only."""
    if not _on_this_laptop(req):
        return PlainTextResponse("Only available on the GRIT laptop.", status_code=403)
    return {"version": engine.VERSION["n"], "reports": [grit_export.to_raw(r) for r in db.live_reports()]}


@app.get("/api/reports")
def api_reports(req: Request):
    """All anonymous reports as JSON (same filters as /api/stats). No phone numbers, names or files."""
    rows = _filtered(req)
    for r in rows:
        r.pop("sender_hash", None)
    return {"count": len(rows), "reports": rows}


@app.post("/api/voice")
async def voice(req: Request):
    form = await req.form()
    f = form.get("audio")
    sender, mask = _app_sender(form.get("device_id", ""))
    country = form.get("country")
    audio = await f.read()
    if len(audio) > 20_000_000:
        return JSONResponse({"error": "too long"}, status_code=413)
    try:
        heard = _transcribe(audio, f.filename or "voice.webm", f.content_type)
    except Exception as e:
        print(f"[voice] transcription failed: {e}")
        return {"heard": "", "reply": "Sorry, I couldn't hear that. Please try again or type.", "done": False, "lang": "en"}
    if not heard:
        return {"heard": "", "reply": "Sorry, I couldn't hear that. Please try again or type.", "done": False, "lang": "en"}
    out = engine.handle(sender, "app", "🎤 " + heard, sender_mask=mask, country=country)
    return _app_out(out, heard=heard)


@app.get("/api/public")
def public_info():
    return {"whatsapp": C.WHATSAPP_NUMBER, "voice": bool(C.GROQ_API_KEY) and not C.OFFLINE,
            "countries": countries.choices(), "default_country": countries.DEFAULT,
            "timezones": countries.TIMEZONES,
            "sos": {k: v["sos"] for k, v in countries.COUNTRIES.items()}}


# ------------------------------------------------------------------ USSD

@app.post("/ussd")
async def ussd_callback(req: Request):
    """Africa's Talking calls this on every keypress. Through the tunnel, give them the callback URL
    https://<tunnel>/ussd?key=ACCESS_KEY. Answer within a few seconds, so no AI here."""
    form = await req.form()
    reply = ussd.handle(str(form.get("sessionId", "")), str(form.get("phoneNumber", "")), str(form.get("text", "")))
    return PlainTextResponse(reply)


@app.get("/ussd-sim")
def ussd_sim():
    return FileResponse(STATIC / "ussd.html", headers={"Cache-Control": "no-store"})


# ------------------------------------------------------------------ GRIT website API

@app.get("/api/version")
def version():
    return {"v": engine.VERSION["n"], "active": len(engine._sessions)}


@app.get("/api/live")
def live():
    convs = db.list_conversations()
    for c in convs:  # list view: last message only
        c.pop("sender_hash", None)
        c["preview"] = c["messages"][-1]["text"][:90] if c["messages"] else ""
        c["count"] = len(c["messages"])
        del c["messages"]
    return {"conversations": convs, "v": engine.VERSION["n"]}


@app.get("/api/live/{cid}")
def live_one(cid: str):
    c = db.get_conversation(cid)
    if not c:
        return JSONResponse({"error": "not found"}, status_code=404)
    c["reports_from_this_phone"] = db.reports_from_sender(c.pop("sender_hash", ""))
    c["attachments"] = [{k: a[k] for k in ("id", "filename", "mime", "size", "created_at")}
                        for a in db.attachments_for(cid)]
    return c


def _filtered(req: Request):
    q = req.query_params
    return stats.apply_filters(db.all_reports(), q.get("area", ""), q.get("service", ""),
                               int(q.get("days", "0") or 0), q.get("barrier", ""), q.get("lang", ""),
                               live=q.get("live") == "1", country=q.get("country", ""), province=q.get("province", ""))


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
    cols = ["ref", "created_at", "channel", "lang", "reporter", "service", "area", "place", "when", "staff_role",
            "harm_type", "barriers", "other_barrier", "theme", "outcome", "needs", "summary"]
    w = csv.DictWriter(buf, fieldnames=cols, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({**r, "barriers": ";".join(r["barriers"]), "needs": ";".join(r["needs"])})
    return PlainTextResponse(buf.getvalue(), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=reports.csv"})
