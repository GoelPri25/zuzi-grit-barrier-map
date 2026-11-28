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
    ("police", "Cape Town"): ["Khayelitsha police station", "Nyanga police station"],
    ("police", "Johannesburg"): ["Hillbrow police station", "Moroka police station (Soweto)"],
    ("police", "Durban"): ["Umlazi police station"],
    ("clinic", "Johannesburg"): ["Hillbrow clinic", "Diepsloot clinic"],
    ("tcc", "Durban"): ["Prince Mshiyeni TCC (Umlazi)"],
    ("tcc", "Cape Town"): ["Karl Bremer TCC"],
    ("court", "Pretoria"): ["Pretoria Magistrate's Court"],
    ("home_affairs", "Johannesburg"): ["Home Affairs Marabastad"],
}

# (service, area): (weight, barrier weights, fail probability, staff)
PATTERNS = {
    ("police", "Cape Town"): (40, {"come_back_later": 6, "case_not_opened": 4, "not_believed": 3, "disrespect": 2}, 0.7, "police_officer"),
    ("police", "Johannesburg"): (30, {"case_not_opened": 3, "not_believed": 3, "bribe": 2, "foreign_national": 2}, 0.55, "police_officer"),
    ("police", "Durban"): (20, {"come_back_later": 2, "long_wait": 2, "language": 1}, 0.4, "front_desk"),
    ("clinic", "Johannesburg"): (32, {"foreign_national": 7, "asked_id": 4, "no_exam": 2}, 0.65, "nurse_doctor"),
    ("clinic", "Cape Town"): (14, {"long_wait": 2, "disrespect": 2}, 0.3, "nurse_doctor"),
    ("tcc", "Durban"): (24, {"no_exam": 5, "long_wait": 4, "come_back_later": 2}, 0.5, "nurse_doctor"),
    ("tcc", "Cape Town"): (12, {"long_wait": 2, "referred_on": 1}, 0.25, "nurse_doctor"),
    ("court", "Pretoria"): (22, {"referred_on": 5, "long_wait": 4, "come_back_later": 2}, 0.55, "court_staff"),
    ("court", "Johannesburg"): (12, {"long_wait": 2, "language": 1}, 0.35, "court_staff"),
    ("home_affairs", "Johannesburg"): (16, {"foreign_national": 4, "asked_id": 4, "bribe": 2}, 0.6, "official"),
    ("shelter", "Cape Town"): (12, {"turned_away": 4, "discrimination": 2, "other": 2}, 0.5, "social_worker"),
    ("shelter", "Gqeberha"): (10, {"turned_away": 3}, 0.4, "social_worker"),
    ("social_dev", "Gqeberha"): (12, {"long_wait": 3, "referred_on": 2}, 0.45, "social_worker"),
    ("helpline", "Pretoria"): (10, {"long_wait": 2, "language": 2}, 0.3, "call_handler"),
    ("ngo", "Durban"): (8, {"cost": 2, "long_wait": 1}, 0.2, "social_worker"),
    ("police", "Gqeberha"): (14, {"not_believed": 3, "discrimination": 2, "disrespect": 2}, 0.55, "police_officer"),
    ("police", "Bloemfontein"): (10, {"come_back_later": 2, "case_not_opened": 2}, 0.45, "police_officer"),
    ("clinic", "Bloemfontein"): (8, {"no_exam": 2, "long_wait": 1}, 0.35, "nurse_doctor"),
    ("community", "Durban"): (8, {"not_believed": 3, "privacy": 2}, 0.5, "other"),
    ("legal", "Pretoria"): (6, {"cost": 3}, 0.4, "other"),
}

OTHER = {
    ("police", "Cape Town"): [("Told to settle it at home with the partner", "told to settle at home"),
                              ("Officer said it was a family matter", "told to settle at home")],
    ("shelter", "Cape Town"): [("Shelter full, no space for children", "no space for children")],
    ("home_affairs", "Johannesburg"): [("Threatened with deportation when asking for help", "threatened with deportation")],
}

LANGS = ["en"] * 4 + ["zu"] * 3 + ["xh"] * 3 + ["af"] * 2 + ["st"] * 2 + ["sn", "pt", "tn", "fr"]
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
    phones = [f"+2782{random.randint(1000000, 9999999)}" for _ in range(280)]  # fake numbers, some reused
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
        # Make Cape Town police get noticeably worse in recent weeks (shows a trend)
        age = int(random.triangular(0, 84, 10))
        pf = p_fail + (0.15 if (service, area) == ("police", "Cape Town") and age < 28 else 0)
        outcome = random.choice(["no_help", "gave_up", "went_elsewhere"]) if random.random() < pf else random.choice(
            ["got_help", "partly", "got_help", "still_trying"])
        places = PLACES.get((service, area), [""])
        db.insert({
            "ref": "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(4)) + str(i),
            "created_at": (today - timedelta(days=age)).isoformat(),
            "channel": random.choice(["app", "app", "app", "whatsapp"]),
            "lang": random.choice(LANGS),
            "service": service, "area": area, "place": random.choice(places),
            "when": random.choice(["this_week", "this_month", "this_month", "this_year"]),
            "staff_role": staff if random.random() < 0.7 else "unknown",
            "harm_type": random.choice(["unknown", "unknown", "prefer_not", "physical", "threats_control",
                                        "sexual", "online", "financial"]),
            "reporter": random.choices(["self", "helper", "witness"], [6, 3, 1])[0],
            "barriers": barriers, "other_barrier": other_barrier, "theme": theme, "outcome": outcome,
            "needs": random.sample(NEEDS, k=random.choice([0, 1, 1, 2])),
            "summary": sentence(service, barriers, outcome),
            **({"sender_enc": crypto.encrypt(ph), "sender_hash": crypto.sender_hash(ph)}
               for ph in [random.choice(phones)]).__next__(),
        })
    print("Seeded", len(db.all_reports()), "fake reports")


if __name__ == "__main__":
    main()
