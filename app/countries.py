"""Help numbers and USSD menu wording per country.

The country comes from the phone number's country code (SMS, WhatsApp, USSD) or, in the web chat, from the
person's choice (the page guesses it from the browser's time zone and lets them change it).
We never ask for or store a location: only the country code is kept for the session.

Numbers: CHECK WITH GRIT AND A LOCAL PARTNER BEFORE REAL USE.
"""
import os

DEFAULT = os.getenv("DEFAULT_COUNTRY", "ZA").upper()

COUNTRIES = {
    "ZA": {
        "name": "South Africa",
        "dial": "27",
        "emergency": (
            "I'm worried about you. Please get help now 💛\n"
            "Police: 10111 (from a cell phone: 112)\n"
            "GBV Command Centre (free, 24/7): 0800 428 428\n"
            "No airtime? Please-call-me: *120*7867#\n"
            "Can't talk? SMS help to 31531"
        ),
        # Buttons in the web chat: (link, label, small print)
        "sos": [["tel:10111", "📞 Call police: 10111", ""],
                ["tel:0800428428", "📞 GBV Command Centre: 0800 428 428", "Free, 24/7"],
                ["tel:*120*7867%23", "📲 No airtime? Please-call-me", "*120*7867#"],
                ["sms:31531?body=help", "✉️ Can't talk? SMS help to 31531", ""]],
        "ussd_emergency": "Get help now:\nPolice 10111 (cell: 112)\nGBV Command Centre 0800 428 428 (free, 24/7)",
        "facts": {
            "complain": "To complain, the GBV Command Centre (0800 428 428, free, 24/7) can tell you where and how.",
            "legal_action": "For free legal advice: Legal Aid South Africa, 0800 110 110.",
            "help_now": "For help now: GBV Command Centre 0800 428 428 (free, 24/7). In danger: police 10111.",
            "counselling": "To talk to someone: GBV Command Centre 0800 428 428 (free, 24/7).",
            "no_exam": ("If this was a sexual assault in the last 72 hours, go to the nearest Thuthuzela Care Centre "
                        "or hospital: medicine to prevent HIV (PEP) works best when taken early."),
        },
        "help_line": "Help: 0800 428 428 (free, 24/7)",
        "areas": ["Johannesburg", "Cape Town", "Durban", "Pretoria", "Gqeberha", "Bloemfontein"],
        "langs": ["en", "zu", "xh", "af", "st", "tn", "nso", "ts"],   # SMS language menu, in this order
        # USSD service menu: (label, Zuzi service key)
        "services": [("Police", "police"), ("Clinic/hospital", "clinic"), ("Thuthuzela Care Centre", "tcc"),
                     ("Court", "court"), ("Shelter/social worker", "social_dev"), ("Other", "other")],
    },
    "NL": {
        "name": "Netherlands",
        "dial": "31",
        "emergency": (
            "I'm worried about you. Please get help now 💛\n"
            "Emergency: 112\n"
            "Veilig Thuis (domestic violence, free, 24/7): 0800 2000\n"
            "Sexual violence, Centrum Seksueel Geweld (free, 24/7): 0800 0188\n"
            "Police (no emergency): 0900 8844"
        ),
        "sos": [["tel:112", "📞 Emergency: 112", ""],
                ["tel:08002000", "📞 Veilig Thuis: 0800 2000", "Free, 24/7"],
                ["tel:08000188", "📞 Centrum Seksueel Geweld: 0800 0188", "Free, 24/7"],
                ["tel:09008844", "📞 Police (no emergency): 0900 8844", ""]],
        "ussd_emergency": "Get help now:\nEmergency 112\nVeilig Thuis 0800 2000 (free, 24/7)\nSexual violence 0800 0188",
        "facts": {
            "complain": "To complain, Veilig Thuis (0800 2000, free, 24/7) can tell you where and how.",
            "legal_action": "For free legal advice: Het Juridisch Loket, 0900 8020.",
            "help_now": "For help now: Veilig Thuis 0800 2000 (free, 24/7). In danger: 112.",
            "counselling": "To talk to someone: Veilig Thuis 0800 2000 (free, 24/7).",
            "no_exam": ("If this was a sexual assault in the last 7 days, call Centrum Seksueel Geweld (0800 0188, "
                        "free, 24/7): medical care and medicine to prevent HIV work best when started early."),
        },
        "help_line": "Help: Veilig Thuis 0800 2000 (free, 24/7)",
        "areas": ["Amsterdam", "Rotterdam", "The Hague", "Utrecht", "Eindhoven"],
        "langs": ["nl", "en", "ar", "tr", "pl", "fr"],
        "services": [("Police", "police"), ("GP/hospital", "clinic"), ("Sexual violence centre (CSG)", "tcc"),
                     ("Court/lawyer", "court"), ("Veilig Thuis/social work", "helpline"), ("Other", "other")],
    },
}

# Web chat: browser time zone -> country (a guess the person can change)
TIMEZONES = {"Africa/Johannesburg": "ZA", "Europe/Amsterdam": "NL"}


def get(code: str | None) -> dict:
    return COUNTRIES.get((code or "").upper()) or COUNTRIES[DEFAULT]


def valid(code: str | None) -> str | None:
    code = (code or "").upper()
    return code if code in COUNTRIES else None


def from_number(number: str) -> str | None:
    """+31 6..., 0031 6..., 31 6... -> NL. Only numbers written with a country code are recognised."""
    n = (number or "").strip()
    digits = "".join(ch for ch in n if ch.isdigit())
    if n.startswith("+"):
        pass
    elif digits.startswith("00"):
        digits = digits[2:]
    elif len(digits) <= 10:          # local format (0821234567): no country code, can't tell
        return None
    for code, c in COUNTRIES.items():
        if digits.startswith(c["dial"]):
            return code
    return None


def choices() -> list[dict]:
    return [{"code": k, "name": v["name"]} for k, v in COUNTRIES.items()]
