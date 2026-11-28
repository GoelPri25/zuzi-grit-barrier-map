# GRIT: barrier reporting by text (hackathon prototype)

Survivors text an ordinary phone number, in any language, and either **tell it in their own words** or
**ask to be asked a few short questions**. There are no menus. An AI agent records only **the barriers they
met when seeking help** (never the abuse itself). Everything appears live on the **GRIT website**: the
conversations and the patterns across services and cities.

```
Survivor's phone ──SMS──► Android phone (SMS Gateway app) ──► GRIT app ──► AI (Groq / Ollama)
                 ◄──SMS──                                   ◄──          │
                                                                         ▼
                                              GRIT website: Live conversations + Patterns
```

## Run it

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env            # add GROQ_API_KEY (free at console.groq.com)
.venv/bin/python seed.py        # 320 FAKE demo reports so the Patterns tab has data
.venv/bin/uvicorn app.main:app --port 8077
```

- GRIT website: http://localhost:8077/dashboard
- Phone simulator: http://localhost:8077/phone

Groq's free tier allows about 8,000 tokens per minute per model, so when one model is busy the app moves on to
`GROQ_EXTRA_MODELS`, then Ollama. No AI key at all? It still runs, using keyword matching (English questions only).
For a fully offline, GDPR-friendly AI: `ollama pull qwen2.5:7b` and set `LLM_ORDER=ollama`.

## Test end to end

With the server running: `.venv/bin/python tests/e2e.py`. It runs Dutch, English (questions), Arabic and Ukrainian
conversations, an "unsafe" one, a STOP one, and a fake SMS-gateway conversation. It checks that reports are saved,
that conversations appear on the website, and that no phone number is stored in plain text.

## Connect a real phone number (free, Android)

1. Install **SMS Gateway for Android** (sms-gate.app) on an Android phone with a SIM. Ideally use a spare SIM.
2. In the app, switch on **Cloud server**. Put the username and password it shows into `.env`
   (`SMSGATE_USER`, `SMSGATE_PASS`).
3. Give the laptop a public address: `cloudflared tunnel --url http://localhost:8077`
4. Register the webhook, using the address cloudflared printed:
   ```bash
   curl -u USER:PASS -H "Content-Type: application/json" \
     -d '{"url":"https://<your-tunnel>.trycloudflare.com/sms/smsgate","event":"sms:received"}' \
     https://api.sms-gate.app/3rdparty/v1/webhooks
   ```
5. Set `SMS_ALLOWLIST` in `.env` to the demo phones, so your personal texts don't get AI replies.
6. Text the Android phone's number from another phone.

The cloudflared address changes on every restart, so repeat step 4 each time.

## How it works

| Step | Who |
|---|---|
| Understand the message (service, city, barrier, outcome…) | AI **extract** call |
| Decide what to ask next, read back, or save | the **app** (`app/engine.py`) |
| Write the next short message in the person's language | AI **phrase** call |
| Patterns: heatmap, hotspots (z-score), similar complaints, new themes | `app/stats.py` |

## Privacy built in

- Phone numbers are stored **only encrypted** (Fernet) plus a keyed hash to link repeat reports. The key is in `.env`,
  not in the database. Back up `.env`; without the key the numbers can't be read.
- Reports contain **no name or transcript**.
- Live conversations are stored **redacted**: phone numbers, emails and postcodes are removed and the sender is masked
  (`•••• 12`). They are **deleted after 30 days** (`TRANSCRIPT_DAYS`).
- Dashboard groups with fewer than 5 reports are hidden (`MIN_CELL`).
- The AI findings are written from aggregated numbers only.
- The final SMS is neutral ("Thank you. Ref K7Q2") in case someone else reads the phone.
- Anyone can send **STOP** at any time.
- In danger: the reply adds 112 and Veilig Thuis 0800-2000.

## Files

`app/engine.py` conversation agent · `app/ai.py` AI calls + keyword backup · `app/stats.py` pattern analysis ·
`app/taxonomy.py` categories (edit these with GRIT) · `app/texts.py` fixed messages · `static/` website + simulator ·
`seed.py` fake demo data
