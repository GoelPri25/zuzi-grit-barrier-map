import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { AnalyticsRecord, Facility, Intervention } from "../schema.ts";
import type { Tier2Only } from "../tier2Only.ts";
import { SHOW_SAMPLE } from "../demoClock.ts";
import { liveAnalytics, liveFacilities } from "./live.ts";

/**
 * Server-only loaders for Tier 2 and public reference data.
 * Reading with node:fs means this module cannot be bundled for the browser:
 * importing it from a client component breaks the build.
 */

const dataDir = join(process.cwd(), "data");

function readJson<T>(file: string): T {
  return JSON.parse(readFileSync(join(dataDir, file), "utf8")) as T;
}

export function loadAnalytics(): Tier2Only<AnalyticsRecord>[] {
  // Seed data plus live Zuzi reports (call `await syncLive()` first in the page).
  if (!SHOW_SAMPLE) return liveAnalytics();
  return [...readJson<AnalyticsRecord[]>("tier2-analytics.json"), ...liveAnalytics()];
}

export function loadFacilities(): Facility[] {
  if (!SHOW_SAMPLE) return liveFacilities(); // only places named in live reports
  return [...readJson<Facility[]>("facilities.json"), ...liveFacilities()];
}

export function loadInterventions(): Intervention[] {
  return SHOW_SAMPLE ? readJson<Intervention[]>("interventions.json") : [];
}
