"""Turns Zuzi reports into the GRIT dashboard's shared schema (lib/schema.ts in grit-dashboard-hackathon).

Only reports from real Zuzi chats are exported (not our demo seed). Facility matching happens on the
dashboard side, because that's where the facility list lives: we send the facility type, province and city.
This is Tier 1 (RawReport): served only to the laptop itself, never through the public link.
"""
from . import taxonomy as tx

FACILITY_TYPE = {
    "police": "police_station", "clinic": "clinic", "tcc": "thuthuzela_care_centre", "court": "court",
    "ngo": "ngo", "shelter": "ngo", "legal": "ngo", "helpline": "ngo", "community": "ngo",
    "social_dev": "social_development_office",
}
PROVINCE = {
    "Johannesburg": "gauteng", "Pretoria": "gauteng", "Cape Town": "western_cape", "Durban": "kwazulu_natal",
    "Gqeberha": "eastern_cape", "Bloemfontein": "free_state",
    "Amsterdam": "noord_holland", "Rotterdam": "zuid_holland", "The Hague": "zuid_holland", "Utrecht": "utrecht",
    "Eindhoven": "noord_brabant",
}
NL_PROVINCES = {"noord_holland", "zuid_holland", "utrecht", "noord_brabant"}


def country_of(city: str) -> str:
    """'za' or 'nl' for a known city, '' if we don't know where it is."""
    p = PROVINCE.get(city)
    return "" if not p else ("nl" if p in NL_PROVINCES else "za")


CITY_LATLNG = {
    "Johannesburg": (-26.20, 28.04), "Pretoria": (-25.75, 28.19), "Cape Town": (-33.92, 18.42),
    "Durban": (-29.86, 31.02), "Gqeberha": (-33.96, 25.60), "Bloemfontein": (-29.12, 26.21),
    "Amsterdam": (52.37, 4.90), "Rotterdam": (51.92, 4.48), "The Hague": (52.08, 4.30), "Utrecht": (52.09, 5.12),
    "Eindhoven": (51.44, 5.48),
}
FAILURE = {
    "come_back_later": "told_to_return_later", "long_wait": "told_to_return_later",
    "case_not_opened": "refused_to_open_docket", "complaint_ignored": "refused_to_open_docket",
    "no_exam": "no_forensic_kit_or_examiner",
    "foreign_national": "refused_due_to_documents_or_nationality",
    "asked_id": "refused_due_to_documents_or_nationality",
    "not_believed": "victim_blaming_or_disbelief", "disrespect": "victim_blaming_or_disbelief",
    "discrimination": "victim_blaming_or_disbelief",
    "language": "no_interpreter_or_accessibility",
    "privacy": "privacy_breach", "no_private_room": "privacy_breach",
    "bribe": "asked_for_payment", "cost": "asked_for_payment",
}
NEXT = {
    "just_record": "just_record_it", "complain": "make_a_complaint", "legal_action": "legal_help",
    "help_now": "talk_to_someone", "safety": "talk_to_someone", "counselling": "talk_to_someone",
    "contact_me": "talk_to_someone", "health": "pep_or_medical_care",
}
LANGS = {"en", "zu", "xh", "af", "st", "tn", "nso", "ts", "ss", "ve", "nr", "nl"}
TIME_SINCE = {"this_week": "3_to_7_days", "this_month": "over_a_week", "this_year": "over_a_week",
              "longer": "over_a_week"}


def to_raw(r: dict) -> dict:
    failures = list(dict.fromkeys(FAILURE.get(b, "other") for b in r["barriers"])) or ["other"]
    if "no_exam" in r["barriers"]:
        failures.append("refused_pep_or_arv")
    nxt = list(dict.fromkeys(NEXT[n] for n in r["needs"] if n in NEXT)) or ["just_record_it"]
    service_label = tx.SERVICES.get(r["service"], r["service"]).split(" (")[0]
    city = r["area"] or ""
    lat, lng = CITY_LATLNG.get(city, (None, None))
    return {
        "id": "Z-" + r["ref"],
        "receivedAt": r.get("received_at") or (r["created_at"] + "T12:00:00Z"),
        "channel": "voice_note" if r.get("used_voice") else (r["channel"] if r["channel"] in ("whatsapp", "ussd") else "zuzi"),
        "language": r["lang"] if r["lang"] in LANGS else "other",
        "accessNeeds": ["audio_only"] if r.get("used_voice") else ["none"],
        "facility": {"facilityId": None, "matchedBy": "unmatched",
                     "freeText": ", ".join(x for x in [r.get("place") or service_label, city] if x)},
        "facilityType": FACILITY_TYPE.get(r["service"], "other"),
        "incidentTimeSince": TIME_SINCE.get(r["when"], "unknown"),
        "failureTypes": failures,
        "nextSteps": nxt,
        "translatedText": r.get("summary") or "",
        "redactedSummary": r.get("summary") or "",
        **({"nationalityGroup": "foreign_national"} if "foreign_national" in r["barriers"] else {}),
        "consent": {"aggregateStats": True, "contactMe": False,
                    "litigationUse": "legal_action" in r["needs"], "anonymisedQuote": False},
        "ai": {"classifierVersion": "zuzi-groq", "failureConfidence": 0.8,
               "needsHumanReview": "other" in r["barriers"] or r["service"] in ("other", "unknown")},
        "caseStatus": "new",
        # Extra hints for the dashboard's facility matcher (not part of RawReport itself)
        "zuzi": {"service": r["service"], "serviceLabel": service_label, "city": city,
                 "province": PROVINCE.get(city), "lat": lat, "lng": lng, "place": r.get("place") or "",
                 "reporter": r.get("reporter", "unknown"), "attachments": int(r.get("attachments") or 0)},
    }
