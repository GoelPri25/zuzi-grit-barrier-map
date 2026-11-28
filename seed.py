"""Fill the database with ~320 FAKE reports that contain deliberate patterns, so the dashboard
has something to show. Run:  .venv/bin/python seed.py
All data here is invented for the demo."""
import random
import secrets
from datetime import date, timedelta

from app import crypto, db
from app import taxonomy as tx

random.seed(7)

PLACES = {
    ("politie", "Amsterdam"): ["Politiebureau Zuidoost", "Politiebureau Nieuw-West"],
    ("politie", "Rotterdam"): ["Politiebureau Zuid"],
    ("politie", "Den Haag"): ["Politiebureau Centrum Den Haag"],
    ("huisarts", "Rotterdam"): ["Huisartsenpraktijk Feijenoord"],
    ("coa", "Groningen"): ["AZC Ter Apel"],
    ("coa", "Utrecht"): ["AZC Utrecht"],
    ("veilig_thuis", "Den Haag"): ["Veilig Thuis Haaglanden"],
    ("gemeente", "Eindhoven"): ["Gemeente Eindhoven loket"],
}

# (service, area): (weight, barrier weights, fail probability, staff)
PATTERNS = {
    ("politie", "Amsterdam"): (40, {"not_believed": 6, "language": 4, "disrespect": 3, "status_fear": 2}, 0.7, "police_officer"),
    ("politie", "Rotterdam"): (25, {"not_believed": 2, "long_wait": 2, "language": 2}, 0.4, "police_officer"),
    ("politie", "Den Haag"): (18, {"long_wait": 2, "referred_on": 2}, 0.35, "front_desk"),
    ("huisarts", "Rotterdam"): (30, {"asked_id": 7, "language": 3, "turned_away": 3}, 0.6, "front_desk"),
    ("huisarts", "Amsterdam"): (15, {"language": 3, "long_wait": 2}, 0.3, "doctor_nurse"),
    ("coa", "Groningen"): (35, {"privacy": 5, "status_fear": 4, "disrespect": 2, "other": 3}, 0.65, "coa_staff"),
    ("coa", "Utrecht"): (14, {"long_wait": 2, "status_fear": 2}, 0.35, "coa_staff"),
    ("veilig_thuis", "Den Haag"): (28, {"long_wait": 6, "referred_on": 5}, 0.5, "call_handler"),
    ("veilig_thuis", "Utrecht"): (12, {"long_wait": 2, "language": 2}, 0.3, "call_handler"),
    ("gemeente", "Eindhoven"): (22, {"turned_away": 5, "asked_id": 4, "other": 3}, 0.6, "front_desk"),
    ("opvang", "Amsterdam"): (16, {"turned_away": 5, "childcare": 2}, 0.5, "caseworker"),
    ("opvang", "Utrecht"): (10, {"turned_away": 2}, 0.3, "caseworker"),
    ("csg", "Utrecht"): (10, {"long_wait": 1, "language": 1}, 0.15, "doctor_nurse"),
    ("slachtofferhulp", "Rotterdam"): (10, {"long_wait": 2, "referred_on": 1}, 0.25, "caseworker"),
    ("juridisch", "Den Haag"): (9, {"cost": 3, "long_wait": 2}, 0.35, "lawyer"),
    ("ind", "Den Haag"): (8, {"status_fear": 3, "language": 2}, 0.5, "front_desk"),
    ("community", "Eindhoven"): (8, {"not_believed": 3, "privacy": 2}, 0.5, "other"),
    ("politie", "Utrecht"): (10, {"long_wait": 1, "language": 1}, 0.25, "police_officer"),
    ("politie", "Groningen"): (8, {"language": 2, "not_believed": 1}, 0.3, "police_officer"),
    ("huisarts", "Eindhoven"): (8, {"asked_id": 1, "long_wait": 1}, 0.25, "doctor_nurse"),
}

OTHER = {
    ("coa", "Groningen"): [("Staff told partner about the report", "info shared with partner"),
                           ("Report not passed on to police", "report not passed on")],
    ("gemeente", "Eindhoven"): [("Needed a BSN before any help", "no bsn, no help"),
                                ("Not registered at an address", "no bsn, no help")],
    ("politie", "Amsterdam"): [("Told to come back with a witness", "asked for a witness")],
}

LANGS = ["nl"] * 3 + ["en"] * 3 + ["ar"] * 3 + ["uk"] * 2 + ["ti"] * 2 + ["tr", "fa", "so"]
NEEDS = list(tx.NEEDS)


def sentence(service, barriers, outcome):
    b = " and ".join(tx.BARRIERS[x].lower() for x in barriers if x != "other") or "a problem not on the list"
    o = {"got_help": "eventually got help", "partly": "got partial help", "no_help": "got no help",
         "gave_up": "gave up"}.get(outcome, "")
    return f"Went to {tx.SERVICES[service].split(' (')[0]}; reported {b}; {o}."


def main():
    db.init()
    db.clear()
    today = date.today()
    keys, weights = list(PATTERNS), [PATTERNS[k][0] for k in PATTERNS]
    phones = [f"+3161{random.randint(1000000, 9999999)}" for _ in range(280)]  # fake numbers, some reused
    for i in range(320):
        service, area = random.choices(keys, weights)[0]
        _, bw, p_fail, staff = PATTERNS[(service, area)]
        nb = 1 if random.random() < 0.6 else 2
        barriers = sorted(set(random.choices(list(bw), list(bw.values()), k=nb)))
        other_barrier = theme = ""
        if "other" in barriers:
            if (service, area) in OTHER:
                other_barrier, theme = random.choice(OTHER[(service, area)])
            else:
                barriers.remove("other")
                barriers = barriers or ["long_wait"]
        # Make Zuidoost police get noticeably worse in recent weeks (shows a trend)
        age = int(random.triangular(0, 84, 10))
        pf = p_fail + (0.15 if (service, area) == ("politie", "Amsterdam") and age < 28 else 0)
        outcome = random.choice(["no_help", "gave_up"]) if random.random() < pf else random.choice(
            ["got_help", "partly", "got_help"])
        places = PLACES.get((service, area), [""])
        db.insert({
            "ref": "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(4)) + str(i),
            "created_at": (today - timedelta(days=age)).isoformat(),
            "channel": random.choice(["sms", "sms", "sms", "voice"]),
            "lang": random.choice(LANGS),
            "service": service, "area": area, "place": random.choice(places),
            "when": random.choice(["this_week", "this_month", "this_month", "this_year"]),
            "staff_role": staff if random.random() < 0.7 else "unknown",
            "harm_type": random.choice(["unknown", "unknown", "prefer_not", "physical", "threats_control",
                                        "sexual", "exploitation", "financial"]),
            "barriers": barriers, "other_barrier": other_barrier, "theme": theme, "outcome": outcome,
            "needs": random.sample(NEEDS[:-1], k=random.choice([0, 1, 1, 2])),
            "summary": sentence(service, barriers, outcome),
            **({"sender_enc": crypto.encrypt(ph), "sender_hash": crypto.sender_hash(ph)}
               for ph in [random.choice(phones)]).__next__(),
        })
    print("Seeded", len(db.all_reports()), "fake reports")


if __name__ == "__main__":
    main()
