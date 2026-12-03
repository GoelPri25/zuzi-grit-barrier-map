# GRIT: reporting when help fails, and an accountability map

Built in a few hours at the **AI for Good Hackathon**, presented by **Equals** and **Prosus**, for **GRIT**'s challenge.

When survivors of gender-based violence ask a police station, clinic or court for help, they are often turned away or
re-traumatised ("come back tomorrow", a case not opened, refused over papers). These moments are almost never
recorded. This project gives survivors a safe way to report them, and gives GRIT a dashboard that turns the reports
into evidence for training, policy change and strategic litigation.

Two parts, one repo:

| Folder | What | Stack |
|---|---|---|
| `/` (this folder) | **The reporting chat** (web, SMS, USSD, voice notes, WhatsApp) and its API | Python, FastAPI, SQLite |
| `dashboard/` | **The GRIT accountability map**: caseworker view and analyst view | Next.js, React, TypeScript, MapLibre |

All data in this repo is fake test data. `.env` (keys) and `reports.db` (reports) are never committed.

## See it: one report, start to finish

A test chat in the Netherlands (tap an image to see it full size).

<table>
  <tr>
    <td width="20%"><a href="docs/screenshots/chat-1-language.png"><img src="docs/screenshots/chat-1-language.png" alt="Language picker with nine languages and help numbers for the Netherlands"></a></td>
    <td width="20%"><a href="docs/screenshots/chat-2-safe-start.png"><img src="docs/screenshots/chat-2-safe-start.png" alt="Zuzi asks if it is safe to chat and which service the person went to"></a></td>
    <td width="20%"><a href="docs/screenshots/chat-3-what-happened.png"><img src="docs/screenshots/chat-3-what-happened.png" alt="The person says the police did not listen; Zuzi asks which town"></a></td>
    <td width="20%"><a href="docs/screenshots/chat-4-only-whats-missing.png"><img src="docs/screenshots/chat-4-only-whats-missing.png" alt="Zuzi asks about the outcome, when it happened and what they want next"></a></td>
    <td width="20%"><a href="docs/screenshots/chat-5-read-back-saved.png"><img src="docs/screenshots/chat-5-read-back-saved.png" alt="Zuzi reads the report back and saves it with reference R777"></a></td>
  </tr>
  <tr>
    <td align="center"><b>1.</b> Pick a language, or just start typing</td>
    <td align="center"><b>2.</b> Safe to talk? Never asks about the abuse</td>
    <td align="center"><b>3.</b> Picks up what they said, offers local towns</td>
    <td align="center"><b>4.</b> Asks only what is missing</td>
    <td align="center"><b>5.</b> Reads it back, saves with a neutral ref</td>
  </tr>
</table>

Every message has a **Listen** button, and the mic sends a voice note. Nothing is saved until the person confirms,
and the last message is neutral in case someone else reads the phone.

## How it fits together

![Tech pipeline: channels, chat engine, protect and serve, GRIT dashboard](docs/tech-pipeline.png)

In text:

```
 Survivor
   │  web chat · SMS (Android gateway) · USSD · voice note · WhatsApp
   ▼
 Reporting chat (FastAPI, port 8077)
   1. Safe start: "Is it safe to talk?", STOP any time, language picked up
   2. Understand: AI extracts service, place, what went wrong, outcome, needs
   3. Ask only what's missing, in the person's language; never asks them to retell the abuse
   4. Protect: personal details redacted, phone number encrypted, report saved (SQLite)
   │
   │  /api/grit/reports (Tier 1, laptop only) · /api/stats · /api/live · /api/insights
   ▼
 GRIT dashboard (Next.js, port 3000)
   Caseworker view: Act now (72 h), map, evidence pages, live conversations, all reports
   Analyst view: heatmap, hotspots, similar complaints, trends, AI key findings (totals only)
```

## Run it

**1. The chat** (this folder)

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env            # add GROQ_API_KEY (free at console.groq.com)
.venv/bin/uvicorn app.main:app --port 8077
```

- Chat: http://localhost:8077/zuzi
- SMS simulator: http://localhost:8077/phone · USSD simulator: http://localhost:8077/ussd-sim
- The earlier one-page dashboard: http://localhost:8077/old-dashboard
- Optional fake data for demos: `.venv/bin/python seed.py` (320 fake reports). The GRIT dashboard shows only real
  chats unless you start it with `SAMPLE_DATA=1`.

**2. The dashboard** (`dashboard/`)

```bash
cd dashboard
npm install
npm run build && npx next start --port 3000     # or: npm run dev
```

- Caseworker view: http://localhost:3000/caseworker · Analyst view: http://localhost:3000/analyst
- Netherlands: add `?country=nl`
- It reads the chat at `ZUZI_API_URL` (default `http://localhost:8077`). Individual reports are only served to the
  same laptop, never through a public link.
- `SAMPLE_DATA=1` adds the synthetic seed data (`dashboard/data/`) back in.
- `npm run typecheck` also checks the Tier 1 boundary: analyst code can't import individual reports.

**3. Share it** (optional): `cloudflared tunnel --url http://localhost:8077` and the same for port 3000. The free
addresses change on every restart. Set `ACCESS_KEY` in `.env` first so the public link needs a password.

## The reporting chat

- **Safe first.** It asks whether it's safe to talk before anything else. STOP ends it at any time. If the person is
  in danger, it gives the local emergency and help numbers.
- **No retelling.** It asks only about the service that failed, never about the abuse, and picks up everything it
  can from what the person already wrote, so they don't have to repeat themselves.
- **More than 8 spoken languages.** It replies in the language the person writes in. Over SMS it offers a language
  menu (`Reply ZU isiZulu…`) because there are no buttons.
- **Audio.** Voice notes are transcribed (Whisper on Groq; the audio is never stored). Replies can be read aloud with
  the phone's own voice, and switch on automatically after a voice note.
- **Answers questions.** If the person asks "how can you help me?" or "which staff do you mean?", it answers first,
  then carries on.
- **Countries.** South Africa and the Netherlands (`app/countries.py`): help numbers, towns and local service names
  (e.g. Thuthuzela Care Centre in South Africa, Centrum Seksueel Geweld in the Netherlands).

| Step | Who |
|---|---|
| Understand the message (service, city, barrier, outcome, their question) | AI **extract** call |
| Decide what to ask next, read back, or save | the app (`app/engine.py`) |
| Write the next short message in the person's language | AI **phrase** call |
| Patterns: heatmap, hotspots (z-score), similar complaints, new themes | `app/stats.py` |

**AI, online and offline.** Online: `openai/gpt-oss-120b` on Groq (about 1–2 s a reply), with fallback models when
one is busy. Offline: set `OFFLINE=1` to use only a local model (`ollama pull qwen3:4b`). With no AI at all it still
runs on keyword matching (English only).

### SMS with a real phone

**Fully offline, over USB** (no internet anywhere): install *SMS Gateway for Android* (sms-gate.app) from Google
Play on a phone with a SIM, switch on **Local Server**, put its username and password in `.env`
(`SMSGATE_MODE=local`, `SMSGATE_USER`, `SMSGATE_PASS`), plug it in with USB debugging on, and run
`scripts/connect-phone.sh`. Then text that phone's number from any other phone.

**Cloud mode**: in the app switch on **Cloud server**, start a tunnel, and register the webhook:

```bash
curl -u USER:PASS -H "Content-Type: application/json" \
  -d '{"url":"https://<your-tunnel>.trycloudflare.com/sms/smsgate","event":"sms:received"}' \
  https://api.sms-gate.app/3rdparty/v1/webhooks
```

Set `SMS_ALLOWLIST` to the demo phones so personal texts don't get AI replies.

### USSD (basic phones, no data)

`POST /ussd` speaks the Africa's Talking format (`sessionId`, `phoneNumber`, `text` → `CON …` / `END …`). It is a
fixed numbered menu with no AI, because USSD allows only a few seconds per reply. Callback URL:
`https://<your-tunnel>/ussd?key=ACCESS_KEY`.

## The GRIT dashboard (`dashboard/`)

**Caseworker view: who needs help now**
- **Act now:** survivors who asked for follow-up and may still need a forensic exam or PEP (72-hour window).
- **Map:** each facility's failure level compared with similar facilities (reports ÷ the median for that type), so a
  busy station isn't marked bad just for being big. Circles mark the town, never a survivor's location.
- **Evidence page** per facility for complaints and litigation (quotes only with consent).
- **Live conversations** (redacted, phone masked) with what the AI understood, and **all reports** with CSV export.

**Analyst view: where help fails, and why** (totals only)
- Filters: country, province, city, service, what went wrong, period.
- City × service heatmap of how often people got no help or gave up.
- Hotspots (z-score), similar complaints, new issues not on the list.
- Reports per week and "no help" per week; outcome, who reported, what they want next, staff roles, languages.
- AI key findings written from the aggregated numbers only.
- "Did training work?": before/after GRIT training at a facility.

## Privacy built in

- No names asked. Phone numbers stored **only encrypted** (Fernet) plus a keyed hash to link repeat reports. The key
  is in `.env`, not the database.
- Live conversations stored **redacted** (phone numbers, emails, postcodes removed) and deleted after 30 days.
- **Two tiers.** Caseworkers see individual reports; analysts and the map see only aggregates. Enforced in the
  dashboard's types and checked by `npm run typecheck`.
- **Small groups hidden:** any count under 5 shows as "<5" (`MIN_CELL`). The AI findings never mention groups under 5.
- The final SMS is neutral ("Thank you. Ref K7Q2") in case someone else reads the phone.
- Online AI sends message text to Groq. For real use, check this with GRIT, or run `OFFLINE=1`.

## Test

With the chat running: `.venv/bin/python tests/e2e.py` (several languages, an unsafe chat, STOP, a fake SMS gateway
chat; checks reports are saved and no phone number is stored in plain text).

## Files

`app/engine.py` conversation flow · `app/ai.py` AI calls and keyword backup · `app/stats.py` patterns ·
`app/taxonomy.py` categories · `app/texts.py` fixed messages and languages · `app/countries.py` per-country numbers ·
`app/ussd.py` USSD menu · `app/grit_export.py` reports in the dashboard's schema · `static/` chat and simulators ·
`dashboard/lib/schema.ts` the shared data contract · `INTEGRATION.md` the API for other front ends.

## Credits

Built with GRIT at the AI for Good Hackathon by Equals and Prosus. The dashboard started in
[lwrocks/grit-dashboard-hackathon](https://github.com/lwrocks/grit-dashboard-hackathon).
