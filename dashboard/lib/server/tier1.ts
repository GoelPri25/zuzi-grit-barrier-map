import { readFileSync } from "node:fs";
import { join } from "node:path";
import {
  hoursLeftEstimate,
  isoWeek,
  isUrgent,
  type Channel,
  type Facility,
  type FailureType,
  type Language,
  type NextStep,
  type Province,
  type RawReport,
} from "../schema.ts";
import { SHOW_SAMPLE } from "../demoClock.ts";
import { liveRawReports } from "./live.ts";

/**
 * Tier 1 (sensitive) loaders. Caseworker routes only.
 *
 * - Reads with node:fs, so it cannot end up in a browser bundle.
 * - Analyst routes never import this file.
 * - Each function returns only the fields its screen needs. Phone numbers
 *   and original messages never leave this module.
 */

let cache: RawReport[] | null = null;

function loadRawReports(): RawReport[] {
  if (!SHOW_SAMPLE) return liveRawReports(); // live Zuzi reports only
  cache ??= JSON.parse(readFileSync(join(process.cwd(), "data", "tier1-raw-reports.json"), "utf8")) as RawReport[];
  return [...cache, ...liveRawReports()]; // seed + live Zuzi reports
}

export interface QueueItem {
  id: string;
  hoursLeft: number;
  failure: FailureType;
  wants: NextStep[];
  channel: Channel;
  language: Language;
  facilityId: string;
  facilityName: string;
  province: Province;
  assignedTo: string | null;
  safeToCallTimes: string | null;
}

/** Urgent cases still inside the 72 hour window, soonest first. */
export function actNowQueue(now: Date, facilities: Facility[], province: Province | null): QueueItem[] {
  const byId = new Map(facilities.map((f) => [f.id, f]));
  const items: QueueItem[] = [];
  for (const r of loadRawReports()) {
    if (!isUrgent(r)) continue;
    const hoursLeft = hoursLeftEstimate(r, now);
    // isUrgent() ignores report age, so drop cases whose window has closed.
    if (hoursLeft === null || hoursLeft <= 0) continue;
    const facility = r.facility.facilityId ? byId.get(r.facility.facilityId) : undefined;
    if (!facility) continue;
    if (province && facility.province !== province) continue;
    items.push({
      id: r.id,
      hoursLeft: Math.floor(hoursLeft),
      failure: r.failureTypes[0] ?? "other",
      wants: r.nextSteps,
      channel: r.channel,
      language: r.language,
      facilityId: facility.id,
      facilityName: facility.name,
      province: facility.province,
      assignedTo: r.assignedTo ?? null,
      safeToCallTimes: r.contact?.safeToCallTimes ?? null,
    });
  }
  return items.sort((a, b) => a.hoursLeft - b.hoursLeft);
}

export interface ConsentedQuote {
  text: string;
  language: Language;
  isoWeek: string;
}

function quotesFor(facilityId: string, needLitigationConsent: boolean): ConsentedQuote[] {
  return loadRawReports()
    .filter(
      (r) =>
        r.facility.facilityId === facilityId &&
        r.consent.anonymisedQuote &&
        (!needLitigationConsent || r.consent.litigationUse) &&
        r.redactedSummary,
    )
    .sort((a, b) => b.receivedAt.localeCompare(a.receivedAt))
    .map((r) => ({
      text: r.redactedSummary ?? "",
      language: r.language,
      // Week only. The exact time stays in Tier 1.
      isoWeek: isoWeek(new Date(r.receivedAt)),
    }));
}

/**
 * Most recent redacted quote the survivor agreed to share.
 * Callers must not show it when the facility has fewer than 5 reports in the
 * period: at a quiet facility even a consented quote could identify someone.
 */
export function latestQuote(facilityId: string): ConsentedQuote | null {
  return quotesFor(facilityId, false)[0] ?? null;
}

/** Quotes cleared for an evidence pack: consent to quoting and to litigation use. */
export function evidenceQuotes(facilityId: string, limit = 6): ConsentedQuote[] {
  const seen = new Set<string>();
  return quotesFor(facilityId, true)
    .filter((q) => (seen.has(q.text) ? false : (seen.add(q.text), true)))
    .slice(0, limit);
}
