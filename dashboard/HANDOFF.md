# GRIT Accountability Map: Session Handoff

Saturday, November 28, 2026

## Project snapshot

AI for Good Hackathon build for GRIT, a South African nonprofit fighting gender-based violence. It records when state or civil society services fail survivors (police, clinics, courts, NGOs) and maps hotspots to drive training, policy change and strategic litigation. My teammates own the reporting flow (WhatsApp, USSD, Zuzi). I own the dashboard. Phase: moving from mockup to a working demo.
Mockup (private canvas): https://claude.ai/artifact/D2VDx7MM8UQQPSWFEN7tYy

## Stack and conventions

- Frontend: Next.js + TypeScript + CSS Modules (versions not set yet: pin exact versions at scaffold, don't guess)
- Map: MapLibre GL or Mapbox GL JS (not decided, see open questions)
- `schema.ts`: shared data contract, no dependencies, strict mode. Team approved it.
- Look: Inter. Ink #1B1B1A, ground #F4F3EF, panels #FFFFFF, borders #E2E0D9, muted text #5C5B57, primary teal #0F5257. Failure-rate ramp #FDD5B8 / #F08A4B / #9A3412.
- Rules: no new dependencies without asking. No em dashes in copy. Touch targets 44px or more. All data is synthetic and labelled "Sample data".

## What was accomplished

- Brainstorm: map facilities (public places), never survivor locations. Normalize hotspots by failure rate, not raw counts.
- Mockup with two screens:
  - **Caseworker view:** "Act now" queue (72h forensic/PEP window), facility map, drill-down with AI pattern, redacted quote, consent count, evidence pack export.
  - **Analyst view:** aggregates only, "who reported" stats, failure type by institution table, "Did training work?" before/after chart.
- Map interactions in the mockup: hover tooltip, click to select (zooms in, updates the panel and the province headline numbers), area buttons (South Africa › Province › Facility), working province filter, zoom buttons.
- `schema.ts`: two tiers (`RawReport` sensitive, caseworker only; `AnalyticsRecord` with ISO weeks and no free text or contact details), failure and next-step lists, `USSD_LABELS`, `isUrgent()`, `hoursLeftEstimate()`, `safeCount()` (counts under 5 show "<5"), `facilityStats()`.

## Decisions made

- The unit on the map is the facility. Survivor GPS is never stored or shown.
- Counts under 5 are shown as "<5" everywhere.
- Caseworker and analyst are separate roles. Analysts never see individual reports.
- The urgent queue is kept separate from the analytics.
- Facilities use codes (Station 014) in the demo, never real names with fake numbers.

## Next steps

1. Scaffold the Next.js app and pin versions. Add `schema.ts` to `/lib`.
2. Seed script: about 400 synthetic reports across about 14 facilities. Build in the Station 014 story (rises, then drops after August training).
3. Build the map with the chosen library. Facilities as circles (size = reports, color = failure index). Hover, click, zoom.
4. Side panel + KPI row driven by `facilityStats()` and selection state.
5. Role toggle: caseworker vs analyst.
6. Demo script: national, then Gauteng, then Station 014, then evidence pack, then analyst view.

## Open questions

- MapLibre (open source, can self-host tiles) or Mapbox (API key, third-party tile requests)? Check with the team.
- Will the teammates' flow expose an API, or do we share a JSON/DB for the demo?
