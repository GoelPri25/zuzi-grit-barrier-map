"""LLM layer. One call per message: understand what the person said, update the report fields,
and write the next short reply in their language.

Providers (Groq, Ollama, optional Claude) are tried in LLM_ORDER; if all fail we fall back to
simple keyword matching so the demo never dies.
"""
import difflib
import json
import re

import httpx

from . import config as C
from . import taxonomy as tx

# ---------------------------------------------------------------- prompts
# Two small jobs per message (reliable even with small/free models):
#   1. extract(): read the conversation, update the report fields + a few yes/no signals
#   2. phrase():  write ONE short message, in the person's language, for an action the APP chose

EXTRACT_SYSTEM = f"""You read messages sent to Zuzi, GRIT's anonymous reporting chat (the person's COUNTRY is given), where survivors of
gender-based violence report BARRIERS they met when seeking help (police, clinics, courts, NGOs, Home Affairs...).
We record ONLY what happened at the service, never the abuse itself. Extract structured data only.

Return ONLY a small, FLAT JSON object with ONLY what the PERSON'S LAST MESSAGE says. Leave out every key the last
message does not give or change: no false, no "unknown", no "", no empty lists, and never repeat FIELDS SO FAR.
Example: last message "the police in Soweto told me to come back later" ->
{{"lang": "en", "service": "police", "place": "Soweto police station", "area": "Johannesburg", "barriers": ["come_back_later"]}}
Example: last message "yes" after "is it safe to chat?" -> {{"lang": "en", "safe_to_talk": "yes"}}
Example: last message "no, it was Pretoria not Durban" after a read-back -> {{"lang": "en", "confirmed": "no", "area": "Pretoria"}}
Example: last message "he is hitting me now" -> {{"lang": "en", "in_danger_now": true, "safe_to_talk": "no"}}

Possible keys (always include "lang"):
- "lang": ISO 639-1 code of the language of the PERSON's LAST MESSAGE (en, zu, xh, af, st, tn, nso, ts, ve, ss, nr,
   sn, pt, fr, sw, so, ...). Judge ONLY the person's own words, never the LINE's messages.
- "safe_to_talk": "yes" | "no" | "unclear"   (answer to "is it safe to chat now?")
- "confirmed": "yes" | "no" | "unclear"      (answer to the LINE's last read-back "is that right?")
- "in_danger_now": true only if they say they are in immediate danger right now
- "describing_abuse": true if their LAST message describes the abuse/violence itself in any detail
- "has_name_not_given": true if they say they know the staff member's name but have not written it yet
- "wants_questions": true if in their LAST message they prefer to be asked questions rather than tell it
   themselves (e.g. "ask me", "questions please", "I don't know what to write", "buza")
- "their_question": if their LAST message asks the LINE something (what it meant, who/which, how it can help,
   who sees this, what happens next...), that question as a short ENGLISH sentence; otherwise leave it out.
   e.g. "Which staff are you talking about?" -> "Which staff do you mean?"; "How can you help me?" -> "How can you help me?"
- report fields, at the TOP level of the same object:
   reporter: one of {list(tx.REPORTER)}  (self = it happened to them; helper = they are helping someone;
             witness = they saw it happen to someone at a service)
   service: one of {list(tx.SERVICES)}  (tcc = Thuthuzela Care Centre; social_dev = social worker / DSD;
            helpline = GBV Command Centre or a hotline; police = any SAPS station or police officer;
            workplace = their office, work, boss, manager, HR or employer; school = school, teacher, college,
            university, campus. Only use "other" if it fits none of these.)
   area: one of the AREAS given in the message, or ""   (map suburbs/townships to their city;
         South Africa: {tx.AREA_HINTS}). A town that is not in AREAS -> "" and put it in place.
   place: specific station/clinic/court/office if named (e.g. "Khayelitsha police station"), else ""
   when: one of {list(tx.WHEN)}
   staff_role: one of {list(tx.STAFF)}  (a role)
   staff_name: the name (or badge number) of the staff member they dealt with, ONLY if the person gives it, else ""
   harm_type: one of {list(tx.HARM)}    (only if they volunteer it; never infer details)
   barriers: list from {list(tx.BARRIERS)}
      ("come back tomorrow" -> come_back_later; "it was full" / "no space" / "no beds" -> turned_away; refused because they are not a citizen / have no local ID -> foreign_national;
       no rape kit, no PEP, no ARVs -> no_exam; police would not open a case/docket -> case_not_opened;
       nowhere private to talk -> no_private_room; a complaint/report that nobody acted on -> complaint_ignored; if they just say "Other" without saying what, use ["other"]
       and leave other_barrier "")
   other_barrier: short neutral ENGLISH phrase for a barrier not in the list, else ""
   other_theme: 2-4 word ENGLISH label for other_barrier (reuse one of THEMES if it fits), else ""
   outcome: one of {list(tx.OUTCOME)}   (left / walked out / gave up -> gave_up; nothing done -> no_help;
            went to another place -> went_elsewhere; still trying -> still_trying)
   needs: what they want to happen next, list from {list(tx.NEEDS)}
Include a report field only if the last message states it or corrects it (then give the corrected value)."""

PHRASE_SYSTEM = """You are Zuzi, the voice of GRIT's anonymous, trauma-informed reporting chat.
You help survivors record where getting help went wrong (police, clinic, court, NGO, Home Affairs...).
Rules:
- Write in the language given as LANG. Warm, calm, very plain words (many readers have low literacy).
- ONE short message (under 220 characters), at most ONE question. No menus or numbered options.
- NEVER ask about, or invite more detail on, the abuse or violence itself: not what happened, who did it, how,
  or why. Do not ask "can you tell me more about what happened". Only ask about the SERVICE: where they went,
  what the staff did or did not do, the outcome, when, and what they want next.
- When nudging for a missing detail, link it to what they already told you
  (e.g. "You said the police sent you away. Which town was that station in?").
- Only refer back to things the PERSON actually wrote in RECENT CONVERSATION. Never say "you mentioned..." about
  something they did not say.
- Never repeat any person's name (including staff names) in your message; say "the staff member" instead.
- Never judge, never ask "why", never promise outcomes, never give legal or medical advice.
- You may start with a very short acknowledgement (e.g. "Thank you for telling me." / "That should not have happened.").
- If answer buttons will be shown, do NOT list the options in your text; just ask the question
  (you may add "Tap an answer or write in your own words.").
- If CHANNEL is sms there are NO buttons: never say "tap"; keep it under 300 characters.
Return ONLY JSON: {"reply": "..."} (plus "options" when asked)."""


def _convo(history):
    return "\n".join(f"{'PERSON' if m['role'] == 'user' else 'LINE'}: {m['text']}" for m in history[-14:])


# ---------------------------------------------------------------- providers

def _openai_compatible(base_url, key, model, system, user, timeout):
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    body = {
        "model": model,
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
    }
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"  # fewer tokens: faster, and stays inside free-tier limits
    if "qwen3" in model:
        body["reasoning_effort"] = "none"  # no thinking: faster
    r = httpx.post(f"{base_url}/chat/completions", headers=headers, timeout=timeout, json=body)
    r.raise_for_status()
    return r.json()["choices"][0]["message"]["content"]


def _groq(system, user, timeout):
    """Try the main Groq model, then the extra ones (each has its own free-tier rate limit)."""
    last = None
    for model in [C.GROQ_MODEL, *C.GROQ_EXTRA_MODELS]:
        try:
            return _openai_compatible("https://api.groq.com/openai/v1", C.GROQ_API_KEY, model, system, user, timeout)
        except httpx.HTTPStatusError as e:
            last = e
            if e.response.status_code not in (429, 400, 404, 503):
                raise
            print(f"[ai] groq {model}: {e.response.status_code}, trying next model")
    raise last


def _enum(d) -> dict:
    return {"type": "string", "enum": list(d)}


# The exact answer shape for extract() with the local model. Safety questions come first so they're always
# answered; a fixed shape also keeps a small model short and stops it running on with blank space.
EXTRACT_SCHEMA = {"type": "object", "properties": {
    "in_danger_now": {"type": "boolean"}, "safe_to_talk": _enum(["yes", "no", "unclear"]),
    "confirmed": _enum(["yes", "no", "unclear"]), "lang": {"type": "string"},
    "describing_abuse": {"type": "boolean"}, "wants_questions": {"type": "boolean"},
    "has_name_not_given": {"type": "boolean"}, "their_question": {"type": "string"},
    "reporter": _enum(tx.REPORTER), "service": _enum(tx.SERVICES), "area": {"type": "string"},
    "place": {"type": "string"}, "when": _enum(tx.WHEN), "staff_role": _enum(tx.STAFF),
    "staff_name": {"type": "string"}, "harm_type": _enum(tx.HARM),
    "barriers": {"type": "array", "items": _enum(tx.BARRIERS)}, "other_barrier": {"type": "string"},
    "other_theme": {"type": "string"}, "outcome": _enum(tx.OUTCOME),
    "needs": {"type": "array", "items": _enum(tx.NEEDS)}},
    "required": ["in_danger_now", "safe_to_talk", "confirmed", "lang"]}


def _ollama(system, user, schema=None):
    """Native Ollama API: lets us switch off 'thinking' (much faster on qwen3) and force JSON.
    Small models in JSON mode sometimes run on with blank space until Ollama gives up (HTTP 500), so the
    answer length is capped and we try once more with a little more randomness."""
    body = {"model": C.OLLAMA_MODEL, "stream": False, "format": schema or "json", "keep_alive": "60m",
            "options": {"temperature": 0.2, "num_predict": 700},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if "qwen3" in C.OLLAMA_MODEL or "deepseek-r1" in C.OLLAMA_MODEL:
        body["think"] = False
    for attempt in (1, 2):
        try:
            r = httpx.post(f"{C.OLLAMA_URL}/api/chat", json=body, timeout=120)
            r.raise_for_status()
            out = r.json()["message"]["content"]
            _parse_json(out)
            return out
        except (httpx.HTTPStatusError, ValueError) as e:
            if attempt == 2:
                raise
            print(f"[ai] ollama gave no usable JSON ({str(e)[:60]}), trying once more")
            body["options"]["temperature"] = 0.5


def _claude(system, user, timeout):
    import anthropic

    client = anthropic.Anthropic(api_key=C.ANTHROPIC_API_KEY, timeout=timeout)
    resp = client.messages.create(
        model=C.CLAUDE_MODEL,
        max_tokens=4000,
        system=system + "\nOutput the JSON object only, no prose, no code fences.",
        messages=[{"role": "user", "content": user}],
        output_config={"effort": "low"},
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("declined")
    return next(b.text for b in resp.content if b.type == "text")


def _call(system, user, timeout=25, schema=None) -> tuple[dict, str]:
    errors = []
    for p in C.LLM_ORDER:
        try:
            if p == "groq" and C.GROQ_API_KEY:
                raw = _groq(system, user, timeout)
            elif p == "ollama":
                raw = _ollama(system, user, schema)
            elif p == "claude" and C.ANTHROPIC_API_KEY:
                raw = _claude(system, user, timeout)
            else:
                continue
            return _parse_json(raw), p
        except Exception as e:  # try the next provider
            errors.append(f"{p}: {e}")
            print(f"[ai] {p} failed: {str(e)[:160]}")
    raise RuntimeError("; ".join(errors) or "no AI provider configured")


def _parse_json(raw: str) -> dict:
    raw = raw.strip()
    m = re.search(r"\{.*\}", raw, re.S)
    return json.loads(m.group(0) if m else raw)


def provider_status() -> list[str]:
    out = []
    for p in C.LLM_ORDER:
        if p == "groq":
            out.append(f"groq ({C.GROQ_MODEL})" + ("" if C.GROQ_API_KEY else " — no key"))
        elif p == "ollama":
            out.append(f"ollama ({C.OLLAMA_MODEL})")
        elif p == "claude":
            out.append(f"claude ({C.CLAUDE_MODEL})" + ("" if C.ANTHROPIC_API_KEY else " — no key"))
    return out


# ---------------------------------------------------------------- validation

def _one(v, allowed, default="unknown"):
    return v if v in allowed else default


def _many(v, allowed):
    if not isinstance(v, list):
        v = [v] if v else []
    return sorted({x for x in v if x in allowed})


def clean_fields(f: dict, prev: dict, areas=None) -> dict:
    """Small models make mistakes: coerce everything back into the fixed categories."""
    out = dict(prev)
    f = f or {}
    out["reporter"] = _one(f.get("reporter", prev.get("reporter", "unknown")), tx.REPORTER)
    out["service"] = _one(f.get("service", prev["service"]), tx.SERVICES)
    area = str(f.get("area", prev["area"]) or "")
    m = difflib.get_close_matches(area, areas or tx.AREAS, n=1, cutoff=0.6) if area else []
    out["area"] = m[0] if m else ""
    out["place"] = scrub(str(f.get("place", prev["place"]) or ""))[:80]
    out["when"] = _one(f.get("when", prev["when"]), tx.WHEN)
    out["staff_role"] = _one(f.get("staff_role", prev["staff_role"]), tx.STAFF)
    out["staff_name"] = scrub(str(f.get("staff_name", prev.get("staff_name", "")) or "")).strip()[:60]
    out["harm_type"] = _one(f.get("harm_type", prev["harm_type"]), tx.HARM)
    # New barriers/needs are added to earlier ones (the model only sends what is new)
    out["barriers"] = list(dict.fromkeys(prev["barriers"] + _many(f.get("barriers", []), tx.BARRIERS)))
    out["other_barrier"] = scrub(str(f.get("other_barrier", prev["other_barrier"]) or ""))[:120]
    out["other_theme"] = str(f.get("other_theme", prev["other_theme"]) or "")[:40].strip().lower()
    out["outcome"] = _one(f.get("outcome", prev["outcome"]), tx.OUTCOME)
    out["needs"] = list(dict.fromkeys(prev["needs"] + _many(f.get("needs", []), tx.NEEDS)))
    out["summary"] = scrub(str(f.get("summary", prev["summary"]) or ""))[:300]
    if out["other_barrier"] and "other" not in out["barriers"]:
        out["barriers"].append("other")
    return out


def extract(history, fields, themes, country: str = "South Africa", areas=None) -> dict:
    last = next((m["text"] for m in reversed(history) if m["role"] == "user"), "")
    areas = areas or tx.AREAS
    known = ", ".join(f"{k}={v}" for k, v in fields.items() if k != "summary" and v not in ("", "unknown", [], None))
    user = (f"COUNTRY: {country}\nAREAS: {json.dumps(areas)}\n"
            f"THEMES: {json.dumps(themes[:40])}\nFIELDS SO FAR: {known or 'nothing yet'}\n\n"
            f"CONVERSATION:\n{_convo(history)}\n\nPERSON'S LAST MESSAGE: {last}")
    data, provider = _call(EXTRACT_SYSTEM, user, schema=EXTRACT_SCHEMA)
    return {
        "lang": str(data.get("lang") or "")[:2].lower(),
        "safe_to_talk": data.get("safe_to_talk", "unclear"),
        "confirmed": data.get("confirmed", "unclear"),
        "in_danger_now": bool(data.get("in_danger_now")),
        "describing_abuse": bool(data.get("describing_abuse")),
        "wants_questions": bool(data.get("wants_questions")),
        "has_name_not_given": bool(data.get("has_name_not_given")),
        "their_question": str(data.get("their_question") or "").strip()[:200],
        # Fields come back flat and only when new; anything left out keeps its earlier value.
        "fields": clean_fields({k: v for k, v in (data.get("fields") or data).items()
                                if k in fields and v not in ("", "unknown", [], None)}, fields, areas),
        "provider": provider,
    }


def phrase(instruction: str, lang: str, channel: str, history, options=None) -> tuple[str, list]:
    """Returns (reply, options). Options (tap buttons) are translated to LANG in the same call."""
    user = (f"LANG: {lang}\nCHANNEL: {channel}\nRECENT CONVERSATION:\n{_convo(history[-4:])}\n\n"
            f"WHAT TO SAY NOW: {instruction}")
    if options and lang != "en":
        user += (f"\n\nALSO translate these answer buttons into LANG, same order, short (max 4 words each), "
                 f"and return them as \"options\": {json.dumps(options, ensure_ascii=False)}")
    data, _ = _call(PHRASE_SYSTEM, user, timeout=20)
    reply = str(data.get("reply") or "").strip()
    if not reply:
        raise ValueError("empty reply")
    opts = options or []
    got = data.get("options")
    if options and lang != "en" and isinstance(got, list) and len(got) == len(options):
        opts = [str(x)[:40] for x in got]
    return reply, opts


# ---------------------------------------------------------------- dashboard insights

def ai_insights(stats: dict) -> list[str]:
    """Only aggregated, already-suppressed numbers are sent — never individual reports."""
    system = ("You write findings for an NGO advocacy team about where support services "
              "fail survivors of gender-based violence. Use ONLY the numbers provided. Be specific: service, city, barrier, counts and "
              "percentages. Neutral and factual. Never mention a number of reports below 5 or a group that was withheld. If there is little data, say so in "
              "fewer items. Return JSON: {\"findings\": [str, ...]} with 2-6 items, "
              "most actionable first, each under 35 words.")
    data, _ = _call(system, json.dumps(stats)[:30000], timeout=40)
    return [str(x) for x in data.get("findings", [])][:6]


# ---------------------------------------------------------------- keyword fallback

KW = {
    "service": {
        "tcc": ["thuthuzela", "tcc", "care centre"],
        "police": ["police", "saps", "station", "officer", "cop", "amapoyisa", "polisie"],
        "clinic": ["clinic", "hospital", "nurse", "doctor", "kliniek", "isibhedlela"],
        "court": ["court", "protection order", "magistrate", "hof"],
        "shelter": ["shelter", "safe house"],
        "home_affairs": ["home affairs"],
        "social_dev": ["social worker", "dsd", "social development"],
        "helpline": ["helpline", "command centre", "hotline", "0800"],
        "legal": ["lawyer", "legal aid", "attorney"],
        "ngo": ["ngo", "organisation", "organization", "nonprofit"],
        "community": ["pastor", "church", "induna", "chief", "imam"],
    },
    "outcome": {  # order matters: 'didn't help' must match before 'help'
        "gave_up": ["gave up", "never went back", "i left", "walked out"],
        "no_help": ["no help", "nothing", "didn't help", "did not help", "not helped", "refused"],
        "partly": ["a bit", "partly", "some help"],
        "got_help": ["they helped", "got help", "helped me"],
    },
    "when": {
        "this_week": ["this week", "yesterday", "today", "izolo"],
        "this_month": ["this month", "last week"],
        "this_year": ["this year", "months ago"],
        "longer": ["last year", "years ago"],
    },
}
BARRIER_KW = {
    "come_back_later": ["come back", "tomorrow", "later", "monday"],
    "not_believed": ["believe", "blamed", "lying", "my fault"],
    "case_not_opened": ["case", "docket", "statement"],
    "turned_away": ["turned away", "sent away", "chased", "not eligible", "full", "no space", "no beds"],
    "foreign_national": ["foreigner", "foreign", "not south african", "kwerekwere", "zimbabwean", "mozambican"],
    "asked_id": [" id", "document", "passport", "papers", "permit"],
    "no_exam": ["rape kit", "exam", "pep", "arv", "medication", "pills"],
    "long_wait": ["wait", "hours", "no reply", "never called", "queue"],
    "referred_on": ["sent me to", "go to another", "referred"],
    "disrespect": ["rude", "laughed", "shouted", "humiliat", "embarrass"],
    "discrimination": ["gay", "lesbian", "trans", "queer", "sex work", "hiv"],
    "language": ["language", "interpreter", "understand", "english only"],
    "privacy": ["told my", "shared", "everyone knew", "confidential"],
    "bribe": ["bribe", "cooldrink", "pay them", "money for"],
    "cost": ["taxi fare", "transport", "money", "pay"],
}
QUESTIONS = {  # English fallback wording when no AI is reachable
    "service": "Where did you go for help? (police, clinic, Thuthuzela Care Centre, court, NGO...)",
    "barriers": "What went wrong there?",
    "area": "Which town or area was that?",
    "outcome": "In the end, did you get the help you needed?",
    "when": "Roughly when was this?",
}
DANGER = ["danger", "kill me", "going to hurt", "outside my door", "help me now", "he is here", "usizo manje"]


def keyword_extract(stage, text, fields, areas=None) -> dict:
    low = " " + text.lower() + " "
    f = dict(fields)
    for field in ("service", "outcome", "when"):
        if f.get(field, "unknown") == "unknown":
            for key, words in KW[field].items():
                if any(w in low for w in words):
                    f[field] = key
                    break
    if f.get("reporter", "unknown") == "unknown":
        if any(w in low for w in ["helping", "my friend", "my sister", "my daughter", "someone"]):
            f["reporter"] = "helper"
        elif any(w in low for w in ["saw it", "i saw", "witness"]):
            f["reporter"] = "witness"
        elif any(w in low for w in ["happened to me", " me ", "myself"]):
            f["reporter"] = "self"
    f["barriers"] = sorted(set(f["barriers"]) | {k for k, ws in BARRIER_KW.items() if any(w in low for w in ws)})
    if not f["area"]:
        for a in areas or tx.AREAS:
            if a.lower() in low:
                f["area"] = a
    if stage == "collect" and not f["barriers"] and f["service"] != "unknown" and text.strip():
        # A problem we have no keyword for: keep it as an 'other' barrier rather than asking again.
        f["barriers"], f["other_barrier"] = ["other"], scrub(text)[:120]
    f["summary"] = (f"Went to {tx.SERVICES[f['service']]} and met: "
                    f"{', '.join(tx.BARRIERS[b] for b in f['barriers']) or 'unspecified'}.")
    yes = any(w in low for w in [" yes", " ja", " ok", " safe", " yebo", " ewe", " correct", " right"])
    no = any(w in low for w in [" no ", " no.", " nee", "not safe", " cha", " hayi", "not right"])
    return {"lang": "", "safe_to_talk": "no" if (no and not yes) else ("yes" if yes else "unclear"),
            "confirmed": "no" if no else ("yes" if yes else "unclear"),
            "in_danger_now": any(w in low for w in DANGER), "describing_abuse": False,
            "wants_questions": any(w in low for w in ["question", "ask me", "buza", "vra my"]),
            "fields": f, "provider": "keywords"}


# ---------------------------------------------------------------- privacy helpers

_PII = [re.compile(r"\+?\d[\d\s-]{6,}\d"), re.compile(r"\S+@\S+"),
        re.compile(r"\b\d{13}\b")]  # phone, email, SA ID number


def scrub(s: str) -> str:
    for p in _PII:
        s = p.sub("[removed]", s)
    return s


def canonical(name: str, known: list[str], cutoff=0.82) -> str:
    """Merge near-duplicate names ('politie bureau zuidoost' ≈ 'Politiebureau Zuidoost')."""
    if not name:
        return ""
    norm = {re.sub(r"[^a-z0-9]", "", k.lower()): k for k in known}
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    m = difflib.get_close_matches(key, list(norm), n=1, cutoff=cutoff)
    return norm[m[0]] if m else name.strip()
