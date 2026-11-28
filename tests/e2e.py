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

SCENARIOS = {
    "dutch_story": ["hallo", "ja",
                    "Ik ging vorige week naar de politie in Amsterdam Zuidoost. Ze geloofden me niet en er was geen tolk, dus ik ben weggegaan.",
                    "een veilige plek", "ja klopt", "ja"],
    "english_questions": ["hi", "yes it's safe", "I don't know what to write, can you ask me questions?",
                          "the police", "they didn't believe me", "Utrecht", "no, I got no help",
                          "last month", "nothing", "yes that's right", "yes"],
    "arabic_story": ["مرحبا", "نعم",
                     "ذهبت إلى الطبيب في روتردام الشهر الماضي وطلبوا مني رقم BSN ولم يساعدوني",
                     "لا شيء", "نعم صحيح", "نعم"],
    "ukrainian_story": ["привіт", "так",
                        "Я звернулася до COA в Гронінгені цього року, але вони розповіли все моєму чоловікові. Допомоги не було.",
                        "житло", "так, правильно", "так"],
    "unsafe": ["hello", "no, not now"],
    "stop_midway": ["hoi", "ja", "STOP"],
}


def run_sim(name, msgs):
    sid = uuid.uuid4().hex[:8]
    log, t_total = [], 0.0
    for m in msgs:
        t = time.time()
        d = c.post("/api/sim", json={"session_id": sid, "text": m}).json()
        dt = time.time() - t
        t_total += dt
        dbg = d.get("debug") or {}
        log.append({"user": m, "reply": d["reply"], "secs": round(dt, 1), "action": dbg.get("action"),
                    "provider": dbg.get("provider"), "lang": dbg.get("lang"), "mode": dbg.get("mode"),
                    "error": dbg.get("error")})
        if d["done"]:
            return {"name": name, "done": True, "final": d["reply"], "turns": log,
                    "fields": dbg.get("fields"), "secs": round(t_total, 1)}
    return {"name": name, "done": False, "final": log[-1]["reply"], "turns": log,
            "fields": (log and dbg.get("fields")), "secs": round(t_total, 1)}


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
            if mine and mine[0]["count"] >= 2 * (i + 1) + 1 or (mine and mine[0]["status"] in ("saved", "stopped")):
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
