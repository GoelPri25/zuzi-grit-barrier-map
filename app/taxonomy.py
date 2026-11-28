"""Fixed categories every report is mapped to. Grouping and patterns depend on these.
Netherlands version. Keys are stored in the database; labels are only for display.
Ideally replace BARRIERS with GRIT's own list on the day.
"""

SERVICES = {
    "politie": "Politie (police)",
    "huisarts": "Huisarts / hospital",
    "veilig_thuis": "Veilig Thuis",
    "csg": "Centrum Seksueel Geweld",
    "slachtofferhulp": "Slachtofferhulp",
    "opvang": "Shelter (vrouwenopvang)",
    "gemeente": "Gemeente (municipality)",
    "juridisch": "Lawyer / Juridisch Loket",
    "coa": "COA / asylum centre",
    "ind": "IND (immigration)",
    "community": "Community / faith leader",
    "other": "Other",
    "unknown": "Not said",
}

BARRIERS = {
    "not_believed": "Not believed / blamed",
    "turned_away": "Turned away / not eligible",
    "asked_id": "Asked for ID / BSN / documents",
    "language": "Language / no interpreter",
    "long_wait": "Long wait / no reply",
    "referred_on": "Passed between services",
    "disrespect": "Rude or dismissive staff",
    "privacy": "Information shared without consent",
    "status_fear": "Fear about residence status",
    "cost": "Cost or travel",
    "childcare": "No childcare",
    "other": "Other",
}

STAFF = {
    "police_officer": "Police officer",
    "front_desk": "Reception / front desk",
    "doctor_nurse": "Doctor / nurse",
    "caseworker": "Caseworker / social worker",
    "lawyer": "Lawyer",
    "call_handler": "Phone call handler",
    "interpreter": "Interpreter",
    "coa_staff": "COA staff",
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
    "no_help": "No help",
    "gave_up": "Gave up",
    "unknown": "Not said",
}

HARM = {
    "physical": "Physical harm",
    "sexual": "Sexual harm",
    "threats_control": "Threats / control",
    "financial": "Money taken or withheld",
    "exploitation": "Exploitation / forced work",
    "other": "Other",
    "prefer_not": "Prefer not to say",
    "unknown": "Not said",
}

NEEDS = {
    "safety": "Safety",
    "health": "Health care",
    "legal": "Legal help",
    "housing": "Housing",
    "money": "Money / food",
    "status_advice": "Residence-status advice",
    "counselling": "Someone to talk to",
    "none": "Nothing now",
}

AREAS = ["Amsterdam", "Rotterdam", "Den Haag", "Utrecht", "Eindhoven", "Groningen"]

# Must be known before we read back and save. Everything else is optional.
REQUIRED = ["service", "barriers", "area", "outcome", "when"]  # also the order we ask in
FAIL_OUTCOMES = {"no_help", "gave_up"}


def empty_fields() -> dict:
    return {
        "service": "unknown", "area": "", "place": "", "when": "unknown",
        "staff_role": "unknown", "harm_type": "unknown", "barriers": [],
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
