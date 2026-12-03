/**
 * Compile-time proof that analyst code cannot receive Tier 1 data.
 *
 * This file is never run. `npm run typecheck` compiles it, and every
 * `@ts-expect-error` line MUST produce a type error. If someone weakens
 * Tier2Only so a RawReport gets through, that line stops erroring and the
 * type check fails with "Unused '@ts-expect-error' directive".
 */
import type { AnalyticsRecord, Facility, RawReport } from "../schema.ts";
import type { Tier2Only } from "../tier2Only.ts";
import { buildMapFacilities, currentPeriod, failureByInstitution, whoReported } from "../aggregate.ts";
import type { AnalystPanelProps } from "../../components/analyst/AnalystPanel.tsx";
import type { QueueItem } from "../server/tier1.ts";

declare const raw: RawReport;
declare const record: AnalyticsRecord;
declare const facilities: Facility[];
declare const queueItem: QueueItem;
declare const validPanel: AnalystPanelProps;
const now = new Date();
const all = () => true;

// Positive controls: real Tier 2 data is accepted.
buildMapFacilities([record], facilities, currentPeriod(now));
whoReported([record], now, all);
const ok: Tier2Only<AnalyticsRecord> = record;

// 1. A RawReport is not an analytics record.
// @ts-expect-error RawReport is rejected
const asRecord: Tier2Only<AnalyticsRecord> = raw;

// 2. Analyst aggregates refuse raw reports as input.
// @ts-expect-error RawReport[] is rejected
whoReported([raw], now, all);
// @ts-expect-error RawReport[] is rejected
failureByInstitution([raw], now, all);
// @ts-expect-error RawReport[] is rejected
buildMapFacilities([raw], facilities, currentPeriod(now));

// 3. A Tier 2 record with Tier 1 fields bolted on is rejected.
// @ts-expect-error free text is a Tier 1 field
const sneaky: Tier2Only<AnalyticsRecord> = { ...record, originalText: "words" };
// @ts-expect-error contact details are a Tier 1 field
const sneakyContact: Tier2Only<AnalyticsRecord> = { ...record, contact: { method: "sms", handle: "+27 00 000 0000" } };

// 4. Analyst panel props cannot carry Tier 1 fields or Tier 1 outputs.
// @ts-expect-error a RawReport spread into the panel props is rejected
const leakyPanel: AnalystPanelProps = { ...validPanel, ...raw };
// @ts-expect-error the Act now queue item (Tier 1 output) is rejected
const queuePanel: AnalystPanelProps = { ...validPanel, ...queueItem };

export { ok, asRecord, sneaky, sneakyContact, leakyPanel, queuePanel };
