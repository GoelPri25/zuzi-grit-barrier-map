"""Fixed categories every report is mapped to. Grouping and patterns depend on these.
South Africa version. Keys are stored in the database; labels are only for display.
Ideally refine BARRIERS with GRIT on the day.
"""

SERVICES = {
    "police": "Police station (SAPS)",
    "tcc": "Thuthuzela Care Centre",
    "clinic": "Clinic / hospital",
    "court": "Court / protection order",
    "ngo": "NGO / nonprofit",
    "shelter": "Shelter / safe house",
    "social_dev": "Social worker (DSD)",
    "home_affairs": "Home Affairs",
    "helpline": "GBV helpline / Command Centre",
    "legal": "Lawyer / Legal Aid",
    "community": "Community / faith / traditional leader",
    "workplace": "Workplace / employer (HR, manager)",
    "school": "School / university",
    "other": "Other",
    "unknown": "Not said",
}

BARRIERS = {
    "come_back_later": "Told to come back later",
    "not_believed": "Not believed / blamed",
    "case_not_opened": "Case not opened / docket refused",
    "complaint_ignored": "Complaint ignored / not acted on",
    "turned_away": "Turned away / not eligible",
    "foreign_national": "Refused as a foreign national",
    "asked_id": "Asked for ID / documents",
    "no_exam": "No forensic exam or medication (PEP/ARVs)",
    "long_wait": "Long wait / no reply",
    "referred_on": "Sent from place to place",
    "disrespect": "Rude, humiliated or re-traumatised",
    "discrimination": "Discriminated (sexuality, sex work, HIV)",
    "language": "Language / no interpreter",
    "privacy": "Information shared without consent",
    "no_private_room": "No private place to talk",
    "bribe": "Asked for money / a bribe",
    "cost": "Cost or transport",
    "other": "Other",
}

STAFF = {
    "police_officer": "Police officer",
    "front_desk": "Reception / front desk",
    "nurse_doctor": "Nurse / doctor",
    "social_worker": "Social worker",
    "court_staff": "Court clerk / prosecutor",
    "call_handler": "Phone call handler",
    "official": "Home Affairs official",
    "other": "Other",
    "unknown": "Not said",
}

WHEN = {
    "this_week": "This week",
    "this_month": "This month",
    "this_year": "This year",
    "longer": "Longer ago",
    "unknown": "Not said",
}

OUTCOME = {
    "got_help": "Got help",
    "partly": "Partly helped",
    "went_elsewhere": "Went somewhere else",
    "still_trying": "Still trying",
    "no_help": "No help",
    "gave_up": "Gave up",
    "unknown": "Not said",
}

HARM = {
    "physical": "Physical harm",
    "sexual": "Sexual harm",
    "threats_control": "Threats / control",
    "financial": "Money taken or withheld",
    "online": "Tech-facilitated / online",
    "other": "Other",
    "prefer_not": "Prefer not to say",
    "unknown": "Not said",
}

# "What would you like to happen next?" (stored in the 'needs' column)
NEEDS = {
    "just_record": "Just record it",
    "complain": "Complain to the service",
    "legal_action": "Take it further (legal)",
    "help_now": "Get help now",
    "safety": "A safe place",
    "health": "Health care / medication",
    "counselling": "Someone to talk to",
    "contact_me": "GRIT may contact them",
}

# Who is reporting (the challenge's user is often a community member, not the survivor)
REPORTER = {
    "self": "Happened to them",
    "helper": "Someone helping a survivor",
    "witness": "Saw it at a service",
    "unknown": "Not said",
}

AREAS = ["Johannesburg", "Cape Town", "Durban", "Pretoria", "Gqeberha", "Bloemfontein"]
# Townships / suburbs → city, so reports group properly
AREA_HINTS = ("Soweto, Alexandra, Diepsloot, Hillbrow -> Johannesburg; Khayelitsha, Gugulethu, Mitchells Plain, "
              "Nyanga -> Cape Town; Umlazi, KwaMashu, Inanda -> Durban; Mamelodi, Soshanguve, Atteridgeville -> "
              "Pretoria; Motherwell, New Brighton, Port Elizabeth -> Gqeberha; Mangaung, Botshabelo -> Bloemfontein")

# Must be known before we read back and save. Everything else is optional.
REQUIRED = ["reporter", "service", "barriers", "area", "outcome", "when"]  # also the order we ask in
FAIL_OUTCOMES = {"no_help", "gave_up"}


def empty_fields() -> dict:
    return {
        "reporter": "unknown", "service": "unknown", "area": "", "place": "", "when": "unknown",
        "staff_role": "unknown", "staff_name": "", "harm_type": "unknown", "barriers": [],
        "other_barrier": "", "other_theme": "", "outcome": "unknown",
        "needs": [], "summary": "",
    }


def missing(fields: dict, skipped=()) -> list[str]:
    """Required fields still unknown. 'skipped' = fields the person couldn't/wouldn't answer."""
    out = []
    for k in REQUIRED:
        if k in skipped:
            continue
        v = fields.get(k)
        if v in (None, "", "unknown", []):
            out.append(k)
    return out
