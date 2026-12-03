# Integrating with the Zuzi backend

For anyone building their own dashboard or front end on top of Zuzi. Everything is plain JSON over HTTP.
CORS is open for GET, so a dashboard on another address (e.g. `localhost:3000`, Vercel) can call it directly.

**Base URL**
- On the laptop running the server: `http://localhost:8077`
- From anywhere else: the public tunnel address, e.g. `https://<something>.trycloudflare.com`.
  It changes whenever the tunnel restarts, so keep it in one config variable.

## Read endpoints (for dashboards)

| Endpoint | Returns |
|---|---|
| `GET /api/reports` | All anonymous reports: `{count, reports: [...]}` |
| `GET /api/stats` | Everything the Patterns tab uses: heatmap, hotspots, clusters, themes, trend, distributions |
| `GET /api/live` | Conversations (newest first), redacted, sender masked |
| `GET /api/live/{id}` | One conversation: messages, what the AI understood, attachments list |
| `GET /api/meta` | Labels for every category key (services, barriers, outcomes, reporter, needs, …) |
| `GET /api/version` | `{"v": 42, "active": 2}`. Goes up on every change, so poll it every 2 s and refetch when it changes |
| `GET /api/insights` | 4–6 AI-written findings from the aggregated numbers only |
| `GET /api/export.csv` | All reports as CSV |

`/api/reports` and `/api/stats` take the same optional filters:
`?area=Cape Town&service=police&barrier=come_back_later&days=30&lang=zu`
plus `live=1` (real chats only, no demo seed), `country=za|nl` and `province=gauteng` (etc.).
`GET /api/grit/reports` returns live reports in the dashboard's schema (`dashboard/lib/schema.ts`); laptop only.

### A report

```json
{
  "id": 321, "ref": "HZ2H", "created_at": "2026-11-28",
  "channel": "app",                 // app | sms | whatsapp
  "lang": "en",                     // ISO code: en, zu, xh, af, st, ...
  "reporter": "self",               // self | helper | witness | unknown
  "service": "home_affairs",        // keys in /api/meta -> services
  "area": "Johannesburg", "place": "Home Affairs Marabastad",
  "when": "this_week",              // this_week | this_month | this_year | longer | unknown
  "staff_role": "front_desk",
  "staff_name_given": true,         // the name itself is encrypted, never sent by the API
  "harm_type": "unknown",
  "barriers": ["foreign_national"], // keys in /api/meta -> barriers
  "other_barrier": "", "theme": "",
  "outcome": "no_help",             // got_help | partly | went_elsewhere | still_trying | no_help | gave_up | unknown
  "needs": ["complain"],            // what they want next, keys in /api/meta -> needs
  "attachments": 1,                 // number of files (encrypted)
  "summary": "One neutral English sentence, no names or abuse details."
}
```

### A conversation (`/api/live/{id}`)

```json
{
  "id": "a1b2c3d4", "status": "saved",      // active | confirming | saved | stopped | unsafe
  "channel": "app", "lang": "zu", "mode": "story",
  "sender_mask": "Zuzi •• 7f", "report_ref": "HZ2H",
  "messages": [{"role": "user|line", "text": "...", "at": "2026-11-28T13:51:02"}],
  "fields": { ...same keys as a report... },
  "attachments": [{"id": "9f…", "filename": "docket.jpg", "mime": "image/jpeg", "size": 81234}],
  "reports_from_this_phone": 1
}
```

## Write endpoints (the chat itself)

| Endpoint | Body | Returns |
|---|---|---|
| `POST /api/chat` | JSON `{"device_id": "random-per-phone", "text": "..."}` (empty text = start / greet) | `{reply, options, done, lang, emergency, wipe}` |
| `POST /api/voice` | form-data `device_id`, `audio` (webm/ogg/mp4/wav) | same, plus `heard` (the transcript) |
| `POST /api/upload` | form-data `device_id`, `file` (jpg/png/webp/heic/pdf, max 10 MB) | `{ok, reply, options}` |

`options` = answer buttons to show. `emergency: true` = show call buttons. `wipe: true` = clear the screen.

## Database

SQLite file `reports.db` (tables below). Easiest is to use the API rather than the file.

| Table | What |
|---|---|
| `reports` | One row per saved report (columns as above). `sender_enc` = phone/device ID, encrypted. `staff_name_enc` = staff name, encrypted. |
| `conversations` | Live chats, redacted, deleted after 30 days. |
| `attachments` | File metadata. The files are encrypted in `uploads/<id>.bin`. |

Encryption key: `ENCRYPTION_KEY` in `.env` (never in the database). Back it up.
GRIT team only, on the laptop: `.venv/bin/python show_names.py` lists staff names; files open from the dashboard
on the laptop (`/api/attachments/{id}` refuses requests that come through the public link).

## Privacy rules for any dashboard

- Show groups only when they have **5 or more reports** (`/api/stats` already hides smaller ones).
- Never show `summary` or message text next to a small group's place and date together.
- Never try to show phone numbers, staff names or files publicly. The API doesn't send them.
