"""End-to-end test against a running server (default http://localhost:8077).

Runs FAKE conversations through the simulator API and the SMS-gateway webhook, then checks:
reply language/progress, report saved, live conversation stored, dashboard stats updated,
and that no phone number is stored in plain text.

    .venv/bin/python tests/e2e.py [base_url]
"""
import json
import sqlite3
import sys
import time
import uuid
from pathlib import Path

import httpx

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8077"
DB = Path(__file__).resolve().parent.parent / "reports.db"
c = httpx.Client(base_url=BASE, timeout=120)

# Each scenario: opening messages, then the test ANSWERS WHATEVER THE AGENT ASKS NEXT
# (needs / read-back / a specific missing field), like a real person would.
SCENARIOS = {
    "dutch_story": {"open": ["hallo", "ja",
        "Ik ging vorige week naar de politie in Amsterdam Zuidoost. Ze geloofden me niet en er was geen tolk, dus ik ben weggegaan."],
        "needs": "een veilige plek", "confirm": "ja klopt",
        "fields": {"area": "Amsterdam", "when": "vorige week", "outcome": "ik ben weggegaan", "barriers": "ze geloofden me niet"}},
    "english_questions": {"open": ["hi", "yes it's safe", "I don't know what to write, can you ask me questions?"],
        "needs": "nothing right now", "confirm": "yes that's right",
        "fields": {"service": "the police", "barriers": "they didn't believe me", "area": "Utrecht",
                   "outcome": "no, I got no help", "when": "last month"}},
    "arabic_story": {"open": ["مرحبا", "نعم", "ذهبت إلى الطبيب في روتردام الشهر الماضي وطلبوا مني رقم BSN ولم يساعدوني"],
        "needs": "لا شيء", "confirm": "نعم صحيح",
        "fields": {"area": "روتردام", "when": "الشهر الماضي", "outcome": "لم يساعدوني", "barriers": "طلبوا رقم BSN"}},
    "ukrainian_story": {"open": ["привіт", "так",
        "Я звернулася до COA в Гронінгені цього року, але вони розповіли все моєму чоловікові. Допомоги не було."],
        "needs": "житло", "confirm": "так, правильно",
        "fields": {"area": "Гронінген", "when": "цього року", "outcome": "допомоги не було", "barriers": "розповіли чоловікові"}},
    "unsafe": {"open": ["hello", "no, not now"]},
    "stop_midway": {"open": ["hoi", "ja", "STOP"]},
}


def run_sim(name, sc):
    sid = uuid.uuid4().hex[:8]
    log, t_total, dbg = [], 0.0, {}

    def send(m):
        nonlocal t_total, dbg
        t = time.time()
        d = c.post("/api/sim", json={"session_id": sid, "text": m}).json()
        t_total += time.time() - t
        dbg = d.get("debug") or {}
        log.append({"user": m, "reply": d["reply"], "secs": round(time.time() - t, 1), "action": dbg.get("action"),
                    "provider": dbg.get("provider"), "lang": dbg.get("lang"), "mode": dbg.get("mode"),
                    "error": dbg.get("error")})
        return d

    d = None
    for m in sc["open"]:
        d = send(m)
        if d["done"]:
            break
    for _ in range(8):
        if d["done"]:
            break
        act = dbg.get("action")
        if act == "needs":
            d = send(sc["needs"])
        elif act == "readback":
            d = send(sc["confirm"])
        elif act in sc.get("fields", {}) or (act == "questions_ok"):
            field = act if act != "questions_ok" else next(iter(sc["fields"]))
            d = send(sc["fields"].get(field, "I don't know"))
        else:
            d = send("I don't know")
    return {"name": name, "done": d["done"], "final": d["reply"], "turns": log,
            "fields": dbg.get("fields"), "secs": round(t_total, 1)}


def run_sms_webhook():
    """Pretend to be the Android gateway app. Replies are sent in the background (they will fail to
    reach a real phone here, which is fine), so we read the conversation back from the website API."""
    sender = "+31612345678"
    msgs = ["Hallo", "ja",
            "Ik was bij de huisarts in Rotterdam, ze vroegen om mijn BSN en hielpen me niet. Dit was deze maand.",
            "niks", "ja klopt", "ja"]
    for i, m in enumerate(msgs):
        c.post("/sms/smsgate", json={"event": "sms:received", "id": f"evt-{uuid.uuid4().hex[:8]}",
                                     "payload": {"message": m, "sender": sender, "receivedAt": "now"}})
        time.sleep(1)
        for _ in range(60):  # wait until the agent has answered this message
            convs = c.get("/api/live").json()["conversations"]
            mine = [x for x in convs if x["sender_mask"].endswith("78")]
            if mine and mine[0]["count"] >= 2 * (i + 1) or (mine and mine[0]["status"] in ("saved", "stopped")):
                break
            time.sleep(1)
    conv = c.get(f"/api/live/{mine[0]['id']}").json()
    return {"name": "sms_webhook", "done": conv["status"] == "saved", "status": conv["status"],
            "mask": conv["sender_mask"], "messages": conv["messages"], "fields": conv["fields"],
            "report_ref": conv["report_ref"]}


def plaintext_number_leak() -> list:
    con = sqlite3.connect(DB)
    leaks = []
    for table in ("reports", "conversations"):
        cols = [r[1] for r in con.execute(f"PRAGMA table_info({table})")]
        for row in con.execute(f"SELECT * FROM {table}"):
            for col, val in zip(cols, row):
                if isinstance(val, str) and ("612345678" in val or "0612345678" in val):
                    leaks.append(f"{table}.{col}")
    return sorted(set(leaks))


def main():
    out = {"base": BASE, "started": time.strftime("%H:%M:%S")}
    n0 = c.get("/api/stats").json()["n"]
    out["scenarios"] = [run_sim(k, v) for k, v in SCENARIOS.items()]
    out["sms_webhook"] = run_sms_webhook()
    n1 = c.get("/api/stats").json()["n"]
    out["reports_before"], out["reports_after"] = n0, n1
    out["live_conversations"] = len(c.get("/api/live").json()["conversations"])
    out["plaintext_phone_found_in"] = plaintext_number_leak()
    out["insights"] = c.get("/api/insights").json()
    out["finished"] = time.strftime("%H:%M:%S")
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
