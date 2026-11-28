"""Phone numbers are never stored in plain text.

- sender_enc  : Fernet (AES-128-CBC + HMAC-SHA256) encryption. Only someone holding ENCRYPTION_KEY can
                read it back, e.g. if GRIT must follow up with a survivor's explicit consent.
- sender_hash : keyed HMAC-SHA256 of the number. Lets us link repeat messages from the same phone
                without decrypting anything.
- mask        : '•••• 12', the only thing shown on the website.

The key lives in .env (auto-created on first run), NOT in the database. Keep the two apart:
someone with only the database file cannot read any phone number.
"""
import hashlib
import hmac
import os

from cryptography.fernet import Fernet, InvalidToken

from .config import ROOT

_ENV = ROOT / ".env"


def _load_or_create_key() -> bytes:
    key = os.getenv("ENCRYPTION_KEY", "")
    if not key:
        key = Fernet.generate_key().decode()
        with open(_ENV, "a") as fh:
            fh.write(f"\n# Encrypts phone numbers in the database. Back it up; losing it = numbers unreadable.\n"
                     f"ENCRYPTION_KEY={key}\n")
        os.chmod(_ENV, 0o600)
        os.environ["ENCRYPTION_KEY"] = key
    return key.encode()


_KEY = _load_or_create_key()
_F = Fernet(_KEY)
_HMAC_KEY = hashlib.sha256(b"sender-hash:" + _KEY).digest()


def normalise(number: str) -> str:
    """+31 6 1234 5678, 0031612345678 and 0612345678 all become 31612345678."""
    d = "".join(ch for ch in number if ch.isdigit())
    if d.startswith("0031"):
        d = d[2:]
    elif d.startswith("06") and len(d) == 10:
        d = "31" + d[1:]
    return d or number


def encrypt(number: str) -> str:
    return _F.encrypt(normalise(number).encode()).decode()


def decrypt(token: str) -> str | None:
    try:
        return _F.decrypt(token.encode()).decode()
    except (InvalidToken, ValueError):
        return None


def sender_hash(number: str) -> str:
    return hmac.new(_HMAC_KEY, normalise(number).encode(), hashlib.sha256).hexdigest()[:32]


def mask(number: str) -> str:
    d = normalise(number)
    return f"•••• {d[-2:]}" if d.isdigit() and len(d) >= 6 else number
