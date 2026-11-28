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

EXTRACT_SYSTEM = f"""You read messages sent to an anonymous text/phone line in the Netherlands where survivors of
abuse or exploitation report BARRIERS they met when seeking help from services. Extract structured data only.

Return ONLY a JSON object with these keys:
- "lang": ISO 639-1 code of the language of the PERSON's LAST MESSAGE (nl, en, ar, uk, tr, fa, ti, so, ...).
   Judge ONLY the person's own words, never the LINE's messages (the first LINE message is bilingual Dutch/English).
- "safe_to_talk": "yes" | "no" | "unclear"   (answer to "is it safe to text/talk now?")
- "confirmed": "yes" | "no" | "unclear"      (answer to the LINE's last read-back "is that right?")
- "in_danger_now": true only if they say they are in immediate danger right now
- "describing_abuse": true if their LAST message describes the abuse itself in detail
- "wants_questions": true if in their LAST message they prefer to be asked questions rather than tell it
   themselves (e.g. "ask me", "questions please", "I don't know what to write", "vragen")
- "fields": object with
   service: one of {list(tx.SERVICES)}  (huisarts = GP or hospital; csg = Centrum Seksueel Geweld; coa = asylum centre)
   area: one of {tx.AREAS} or ""        (map districts to their city, e.g. Zuidoost -> Amsterdam)
   place: specific station/office/centre if named (e.g. "Politiebureau Zuidoost"), else ""
   when: one of {list(tx.WHEN)}
   staff_role: one of {list(tx.STAFF)}  (a role, NEVER a name)
   harm_type: one of {list(tx.HARM)}    (only if they volunteer it)
   barriers: list from {list(tx.BARRIERS)}
   other_barrier: short neutral ENGLISH phrase for a barrier not in the list, else ""
   other_theme: 2-4 word ENGLISH label for other_barrier (reuse one of THEMES if it fits), else ""
   outcome: one of {list(tx.OUTCOME)}   (left / walked out / gave up -> gave_up; nothing done -> no_help)
   needs: list from {list(tx.NEEDS)}
   summary: ONE neutral sentence IN ENGLISH about the help-seeking experience. No names, numbers,
            addresses or abuse details.
Keep earlier values (FIELDS SO FAR) unless the person corrects them. Use "unknown"/"" when not said."""

PHRASE_SYSTEM = """You write the next message of an anonymous, trauma-informed reporting line for survivors.
Rules: write in the language given as LANG. Warm, calm, plain words. ONE short message, at most ONE question.
No judgement, no promises, no menus or numbered options. Never ask what happened to them or about the abuse.
For CHANNEL sms: under 220 characters. For voice: natural spoken sentences, no symbols.
You may start with a very short acknowledgement of what they just said (e.g. "Thank you for telling me.").
Return ONLY JSON: {"reply": "..."}"""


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


def _ollama(system, user):
    """Native Ollama API: lets us switch off 'thinking' (much faster on qwen3) and force JSON."""
    body = {"model": C.OLLAMA_MODEL, "stream": False, "format": "json", "options": {"temperature": 0.2},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    if "qwen3" in C.OLLAMA_MODEL or "deepseek-r1" in C.OLLAMA_MODEL:
        body["think"] = False
    r = httpx.post(f"{C.OLLAMA_URL}/api/chat", json=body, timeout=120)
    r.raise_for_status()
    return r.json()["message"]["content"]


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


def _call(system, user, timeout=25) -> tuple[dict, str]:
    errors = []
    for p in C.LLM_ORDER:
        try:
            if p == "groq" and C.GROQ_API_KEY:
                raw = _groq(system, user, timeout)
            elif p == "ollama":
                raw = _ollama(system, user)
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


def clean_fields(f: dict, prev: dict) -> dict:
    """Small models make mistakes: coerce everything back into the fixed categories."""
    out = dict(prev)
    f = f or {}
    out["service"] = _one(f.get("service", prev["service"]), tx.SERVICES)
    area = str(f.get("area", prev["area"]) or "")
    m = difflib.get_close_matches(area, tx.AREAS, n=1, cutoff=0.6) if area else []
    out["area"] = m[0] if m else ""
    out["place"] = scrub(str(f.get("place", prev["place"]) or ""))[:80]
    out["when"] = _one(f.get("when", prev["when"]), tx.WHEN)
    out["staff_role"] = _one(f.get("staff_role", prev["staff_role"]), tx.STAFF)
    out["harm_type"] = _one(f.get("harm_type", prev["harm_type"]), tx.HARM)
    out["barriers"] = _many(f.get("barriers", prev["barriers"]), tx.BARRIERS)
    out["other_barrier"] = scrub(str(f.get("other_barrier", prev["other_barrier"]) or ""))[:120]
    out["other_theme"] = str(f.get("other_theme", prev["other_theme"]) or "")[:40].strip().lower()
    out["outcome"] = _one(f.get("outcome", prev["outcome"]), tx.OUTCOME)
    out["needs"] = _many(f.get("needs", prev["needs"]), tx.NEEDS)
    out["summary"] = scrub(str(f.get("summary", prev["summary"]) or ""))[:300]
    if out["other_barrier"] and "other" not in out["barriers"]:
        out["barriers"].append("other")
    return out


def extract(history, fields, themes) -> dict:
    last = next((m["text"] for m in reversed(history) if m["role"] == "user"), "")
    user = (f"THEMES: {json.dumps(themes[:40])}\nFIELDS SO FAR: {json.dumps(fields, ensure_ascii=False)}\n\n"
            f"CONVERSATION:\n{_convo(history)}\n\nPERSON'S LAST MESSAGE: {last}")
    data, provider = _call(EXTRACT_SYSTEM, user)
    return {
        "lang": str(data.get("lang") or "")[:2].lower(),
        "safe_to_talk": data.get("safe_to_talk", "unclear"),
        "confirmed": data.get("confirmed", "unclear"),
        "in_danger_now": bool(data.get("in_danger_now")),
        "describing_abuse": bool(data.get("describing_abuse")),
        "wants_questions": bool(data.get("wants_questions")),
        "fields": clean_fields(data.get("fields") or {}, fields),
        "provider": provider,
    }


def phrase(instruction: str, lang: str, channel: str, history) -> str:
    user = (f"LANG: {lang}\nCHANNEL: {channel}\nRECENT CONVERSATION:\n{_convo(history[-4:])}\n\n"
            f"WHAT TO SAY NOW: {instruction}")
    data, _ = _call(PHRASE_SYSTEM, user, timeout=20)
    reply = str(data.get("reply") or "").strip()
    if not reply:
        raise ValueError("empty reply")
    return reply


# ---------------------------------------------------------------- dashboard insights

def ai_insights(stats: dict) -> list[str]:
    """Only aggregated, already-suppressed numbers are sent — never individual reports."""
    system = ("You write findings for an NGO advocacy team about where support services in the Netherlands "
              "fail survivors. Use ONLY the numbers provided. Be specific: service, city, barrier, counts and "
              "percentages. Neutral and factual. Return JSON: {\"findings\": [str, ...]} with 4-6 items, "
              "most actionable first, each under 35 words.")
    data, _ = _call(system, json.dumps(stats)[:30000], timeout=40)
    return [str(x) for x in data.get("findings", [])][:6]


# ---------------------------------------------------------------- keyword fallback

KW = {
    "service": {
        "politie": ["politie", "police", "agent", "bureau", "officer"],
        "huisarts": ["huisarts", "dokter", "doctor", " gp", "hospital", "ziekenhuis", "clinic"],
        "veilig_thuis": ["veilig thuis"],
        "csg": ["centrum seksueel", "csg"],
        "slachtofferhulp": ["slachtofferhulp", "victim support"],
        "opvang": ["opvang", "shelter", "refuge"],
        "gemeente": ["gemeente", "municipality", "council"],
        "juridisch": ["advocaat", "lawyer", "juridisch"],
        "coa": ["coa", "azc", "asylum centre", "asylum center", "camp"],
        "ind": ["ind ", "immigration"],
    },
    "outcome": {  # order matters: 'niet geholpen' must match before 'geholpen'
        "gave_up": ["gave up", "never went back", "opgegeven", "weggegaan", "i left"],
        "no_help": ["no help", "nothing", "niet geholpen", "geen hulp", "didn't help", "did not help", "niks"],
        "partly": ["a bit", "partly", "beetje", "een deel"],
        "got_help": ["they helped", "got help", "geholpen"],
    },
    "when": {
        "this_week": ["this week", "yesterday", "today", "gisteren", "vandaag", "deze week"],
        "this_month": ["this month", "last week", "vorige week", "deze maand"],
        "this_year": ["this year", "months ago", "maanden"],
        "longer": ["last year", "years ago", "vorig jaar", "jaren"],
    },
}
BARRIER_KW = {
    "not_believed": ["believe", "geloofd", "blamed", "lying", "liegen"],
    "turned_away": ["turned away", "sent away", "weggestuurd", "not eligible", "refused"],
    "asked_id": [" id", "bsn", "document", "passport", "paspoort", "papers"],
    "language": ["language", "interpreter", "tolk", "taal", "understand", "dutch"],
    "long_wait": ["wait", "wachten", "no reply", "never called", "hours"],
    "referred_on": ["sent me to", "doorverwezen", "another office"],
    "disrespect": ["rude", "laughed", "shouted", "onbeleefd"],
    "privacy": ["told my", "shared", "confidential"],
    "status_fear": ["deport", "status", "verblijf", "papers"],
    "cost": ["money", "pay", "geld", "betalen", "fare"],
    "childcare": ["children", "kids", "kinderen", "baby"],
}
QUESTIONS = {  # English fallback wording when no AI is reachable
    "service": "Where did you go for help? (e.g. politie, huisarts, Veilig Thuis, COA)",
    "barriers": "What went wrong there?",
    "area": f"Which city was that? ({', '.join(tx.AREAS)})",
    "outcome": "In the end, did you get help?",
    "when": "Roughly when was this?",
}
DANGER = ["danger", "gevaar", "kill me", "going to hurt", "outside my door", "help me now", "nu hulp"]


def keyword_extract(stage, text, fields) -> dict:
    low = " " + text.lower() + " "
    f = dict(fields)
    for field in ("service", "outcome", "when"):
        if f.get(field, "unknown") == "unknown":
            for key, words in KW[field].items():
                if any(w in low for w in words):
                    f[field] = key
                    break
    f["barriers"] = sorted(set(f["barriers"]) | {k for k, ws in BARRIER_KW.items() if any(w in low for w in ws)})
    if not f["area"]:
        for a in tx.AREAS:
            if a.lower() in low:
                f["area"] = a
    if stage == "collect" and not f["barriers"] and f["service"] != "unknown" and text.strip():
        # A problem we have no keyword for: keep it as an 'other' barrier rather than asking again.
        f["barriers"], f["other_barrier"] = ["other"], scrub(text)[:120]
    f["summary"] = (f"Went to {tx.SERVICES[f['service']]} and met: "
                    f"{', '.join(tx.BARRIERS[b] for b in f['barriers']) or 'unspecified'}.")
    yes = any(w in low for w in [" yes", " ja", " ok", " safe", "veilig", " klopt", " correct"])
    no = any(w in low for w in [" no ", " no.", " nee", "not safe", "niet veilig", "klopt niet"])
    return {"lang": "", "safe_to_talk": "no" if (no and not yes) else ("yes" if yes else "unclear"),
            "confirmed": "no" if no else ("yes" if yes else "unclear"),
            "in_danger_now": any(w in low for w in DANGER), "describing_abuse": False,
            "wants_questions": any(w in low for w in ["question", "vraag", "vragen", "ask me", "stel"]),
            "fields": f, "provider": "keywords"}


# ---------------------------------------------------------------- privacy helpers

_PII = [re.compile(r"\+?\d[\d\s-]{6,}\d"), re.compile(r"\S+@\S+"),
        re.compile(r"\b\d{4}\s?[A-Z]{2}\b")]  # phone, email, Dutch postcode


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
