"""Web server.

Survivor side (text only for now)
  POST /sms/smsgate        webhook from 'SMS Gateway for Android' (your Android phone = the SMS number)
  POST /api/sim            browser phone simulator
GRIT website
  GET  /dashboard          live conversations + patterns
  GET  /api/live           conversations (redacted, sender masked), /api/live/{id}
  GET  /api/stats | /api/insights | /api/export.csv
  GET  /api/version        bumps on every change, so the website refreshes itself
"""
import csv
import hashlib
import hmac
import io
import time

import httpx
from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse

from . import ai, db, engine, stats
from . import config as C
from . import taxonomy as tx

app = FastAPI(title="GRIT barrier reporting — prototype")
STATIC = C.ROOT / "static"
db.init()
db.purge_conversations(C.TRANSCRIPT_DAYS)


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
            "staff": tx.STAFF, "needs": tx.NEEDS, "when": tx.WHEN, "providers": ai.provider_status(),
            "min_cell": C.MIN_CELL, "transcript_days": C.TRANSCRIPT_DAYS}


# ------------------------------------------------------------------ simulator

@app.post("/api/sim")
async def sim(req: Request):
    body = await req.json()
    sid = str(body.get("session_id", ""))
    return engine.handle("sim-" + sid, "sms", body.get("text", ""), sender_mask="Simulator " + sid[-3:])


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
    return c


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
