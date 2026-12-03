import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Minimal .env loader (no extra dependency).
_env = ROOT / ".env"
if _env.exists():
    for line in _env.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

# ---- AI providers, tried in this order. Remove one to skip it. ----
LLM_ORDER = [p.strip() for p in os.getenv("LLM_ORDER", "groq,ollama").split(",") if p.strip()]
# OFFLINE=1: no internet needed. Only the local Ollama model is used, and voice notes are switched off
# (they are transcribed online by Groq).
OFFLINE = os.getenv("OFFLINE", "") == "1"
if OFFLINE:
    LLM_ORDER = ["ollama"]

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
# Groq's free tier allows ~8,000 tokens/minute PER MODEL. When one is busy we move to the next.
GROQ_EXTRA_MODELS = [m.strip() for m in os.getenv("GROQ_EXTRA_MODELS", "qwen/qwen3.8-27b,openai/gpt-oss-20b").split(",") if m.strip()]

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "qwen2.5:7b")

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")  # optional, if organisers give credits
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-5-5")

# ---- Storage & privacy ----
DB_PATH = os.getenv("DB_PATH", str(ROOT / "reports.db"))
# Hide any dashboard group smaller than this, so no individual can be recognised.
MIN_CELL = int(os.getenv("MIN_CELL", "5"))
EMERGENCY_TEXT = os.getenv(
    "EMERGENCY_TEXT",
    "In danger now? Police 10111, from a cell phone 112. GBV Command Centre (free, 24/7): 0800 428 428.",
)

# Where Zuzi's /dashboard sends people: the GRIT dashboard (grit-dashboard-hackathon). The public one is used for
# visitors coming through the tunnel; it changes whenever the dashboard's tunnel restarts.
GRIT_DASHBOARD_URL = os.getenv("GRIT_DASHBOARD_URL", "http://localhost:3000")
GRIT_DASHBOARD_PUBLIC_URL = os.getenv("GRIT_DASHBOARD_PUBLIC_URL", "")

# Redacted conversations are shown live to GRIT staff and deleted after this many days.
TRANSCRIPT_DAYS = int(os.getenv("TRANSCRIPT_DAYS", "30"))

# ---- SMS Gateway for Android (sms-gate.app) ----
# mode: cloud  -> https://api.sms-gate.app/3rdparty/v1/messages
#       local  -> http://<phone-ip>:8080/message
SMSGATE_MODE = os.getenv("SMSGATE_MODE", "cloud")
SMSGATE_URL = os.getenv("SMSGATE_URL", "")  # override full send URL if you like
SMSGATE_USER = os.getenv("SMSGATE_USER", "")
SMSGATE_PASS = os.getenv("SMSGATE_PASS", "")
SMSGATE_SIGNING_KEY = os.getenv("SMSGATE_SIGNING_KEY", "")  # Settings → Webhooks → Signing Key
# Comma-separated numbers allowed to use the line (protects your personal texts). Empty = everyone.
# Secret key for anyone reaching the app through the public tunnel: https://…/zuzi?key=ACCESS_KEY
# Requests from this laptop itself (no tunnel) don't need it.
ACCESS_KEY = os.getenv("ACCESS_KEY", "")

# WhatsApp Cloud API (Meta). Free test number: developers.facebook.com → your app → WhatsApp → API Setup
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN", "")
WHATSAPP_PHONE_ID = os.getenv("WHATSAPP_PHONE_ID", "")
WHATSAPP_NUMBER = os.getenv("WHATSAPP_NUMBER", "")  # the number people message, digits only (for the click-to-chat button)
WHATSAPP_VERIFY_TOKEN = os.getenv("WHATSAPP_VERIFY_TOKEN", "grit-verify-2026")
WHATSAPP_APP_SECRET = os.getenv("WHATSAPP_APP_SECRET", "")  # optional: checks Meta's signature
GRAPH = "https://graph.facebook.com/v21.0"

SMS_ALLOWLIST = [n.strip() for n in os.getenv("SMS_ALLOWLIST", "").split(",") if n.strip()]
