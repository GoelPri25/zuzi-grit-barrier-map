import { readFileSync } from "node:fs";
import { join } from "node:path";
import { SHOW_SAMPLE } from "../demoClock.ts";
import { toAnalytics, type AnalyticsRecord, type Facility, type Province, type RawReport } from "../schema.ts";

/**
 * Live reports from the Zuzi chat backend, merged with the synthetic seed data.
 *
 * - The Zuzi server (Python, FastAPI) runs on the same laptop. ZUZI_API_URL defaults to http://localhost:8077.
 * - /api/grit/reports is Tier 1 and only answers requests from the laptop itself, never through a tunnel.
 * - Pages call `await syncLive()` once per request; the loaders in tier1.ts / tier2.ts stay synchronous.
 * - If Zuzi is not running, everything falls back to the seed data. Nothing breaks.
 *
 * Facility matching: Zuzi sends facility type + province + city. We pick the seed facility of that type in that
 * province closest to the city. If there is none, we add a live facility at the city centre (never the survivor's
 * location).
 */

const ZUZI = process.env.ZUZI_API_URL ?? "http://localhost:8077";

interface ZuziHints {
  service: string;
  serviceLabel: string;
  city: string;
  province: Province | null;
  lat: number | null;
  lng: number | null;
  place: string;
}
type ZuziRaw = RawReport & { zuzi: ZuziHints };

let state: { raw: RawReport[]; analytics: AnalyticsRecord[]; facilities: Facility[]; connected: boolean } = {
  raw: [],
  analytics: [],
  facilities: [],
  connected: false,
};

let seedFacilities: Facility[] | null = null;
function seed(): Facility[] {
  seedFacilities ??= JSON.parse(readFileSync(join(process.cwd(), "data", "facilities.json"), "utf8")) as Facility[];
  return seedFacilities;
}

const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, "");

function matchFacility(r: ZuziRaw, extra: Map<string, Facility>): Facility | null {
  const z = r.zuzi;
  if (!z.province || z.lat === null || z.lng === null) return null; // no town given: stays unmatched (Tier 1 only)
  const lat = z.lat;
  const lng = z.lng;
  const candidates = (SHOW_SAMPLE ? seed() : []).filter((f) => f.type === r.facilityType && f.province === z.province);
  if (candidates.length > 0) {
    const dist = (f: Facility) => (f.lat - lat) ** 2 + (f.lng - lng) ** 2;
    return [...candidates].sort((a, b) => dist(a) - dist(b))[0] ?? null;
  }
  const id = `zuzi-${slug(z.service)}-${slug(z.city)}`;
  let f = extra.get(id);
  if (!f) {
    f = { id, name: `${z.serviceLabel}, ${z.city}`, type: r.facilityType, province: z.province, lat, lng };
    extra.set(id, f);
  }
  return f;
}

/** Fetch live reports from Zuzi. Call once at the top of a page or route. */
export async function syncLive(): Promise<void> {
  try {
    const res = await fetch(`${ZUZI}/api/grit/reports`, { cache: "no-store", signal: AbortSignal.timeout(2000) });
    if (!res.ok) throw new Error(String(res.status));
    const body = (await res.json()) as { reports: ZuziRaw[] };
    const extra = new Map<string, Facility>();
    const raw: RawReport[] = [];
    const analytics: AnalyticsRecord[] = [];
    for (const z of body.reports) {
      const facility = matchFacility(z, extra);
      const { zuzi: _hints, ...report } = z;
      const r: RawReport = facility
        ? { ...report, facility: { ...report.facility, facilityId: facility.id, matchedBy: "ai_matched", matchConfidence: 0.6 } }
        : report;
      raw.push(r);
      const a = facility ? toAnalytics(r, facility) : null;
      if (a) analytics.push(a);
    }
    state = { raw, analytics, facilities: [...extra.values()], connected: true };
  } catch {
    state = { ...state, connected: false }; // keep the last good data; seed data still shows
  }
}

export const liveRawReports = (): RawReport[] => state.raw;
export const liveAnalytics = (): AnalyticsRecord[] => state.analytics;
export const liveFacilities = (): Facility[] => state.facilities;
export const zuziConnected = (): boolean => state.connected;
export const zuziUrl = ZUZI;
