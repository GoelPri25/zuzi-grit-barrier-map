import { SHOW_SAMPLE } from "../demoClock.ts";
import type { Country, Province } from "../schema.ts";
import { zuziUrl } from "./live.ts";

/**
 * Pattern analysis for the analyst view, computed by the Zuzi server (app/stats.py) from its reports.
 * Aggregates only: free-text examples and the "recent" list are dropped here, so they never reach
 * analyst components. Groups under 5 are hidden by Zuzi (heatmap, hotspots, clusters) or by the
 * components (bars and counts go through safeCount).
 */

export interface PatternFilters {
  country: Country;
  province: Province | null;
  city: string;
  service: string;
  barrier: string;
  days: number; // 0 = all time
}

export interface Dist {
  key: string;
  label: string;
  count: number;
  pct: number;
}
export interface HeatCell {
  service: string;
  n: number;
  suppressed?: boolean;
  fail_pct?: number;
  top_barrier?: string | null;
}
export interface Hotspot {
  kind: "outcome" | "barrier";
  service: string;
  area: string;
  n: number;
  count: number;
  pct: number;
  baseline_pct: number;
  z: number;
  label: string;
}
export interface Cluster {
  where: string;
  service: string;
  area: string;
  barrier: string;
  count: number;
  fail_pct: number;
}
export interface Week {
  week: string;
  n: number;
  fail_pct: number;
}

export interface Patterns {
  n: number;
  minCell: number;
  failPct: number;
  areas: number;
  services: string[];
  barriers: Dist[];
  outcomes: Dist[];
  needs: Dist[];
  reporters: Dist[];
  langs: Dist[];
  staffFail: { key: string; label: string; count: number }[];
  heatmap: { area: string; cells: HeatCell[] }[];
  hotspots: Hotspot[];
  clusters: Cluster[];
  themes: { theme: string; count: number }[];
  trend: Week[];
}

export interface PatternMeta {
  services: Record<string, string>;
  barriers: Record<string, string>;
  areas: string[];
}

export function patternQuery(f: PatternFilters): string {
  const q = new URLSearchParams();
  if (!SHOW_SAMPLE) q.set("live", "1");
  if (f.province) q.set("province", f.province);
  else q.set("country", f.country);
  if (f.city) q.set("area", f.city);
  if (f.service) q.set("service", f.service);
  if (f.barrier) q.set("barrier", f.barrier);
  if (f.days) q.set("days", String(f.days));
  return q.toString();
}

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${zuziUrl}${path}`, { cache: "no-store", signal: AbortSignal.timeout(3000) });
  if (!res.ok) throw new Error(String(res.status));
  return (await res.json()) as T;
}

type RawStats = Record<string, unknown> & { n: number };

/** null when the Zuzi server can't be reached. */
export async function loadPatterns(f: PatternFilters): Promise<Patterns | null> {
  try {
    const s = await getJson<RawStats>(`/api/stats?${patternQuery(f)}`);
    const minCell = Number(s.min_cell ?? 5);
    if (!s.n) {
      return {
        n: 0, minCell, failPct: 0, areas: 0, services: [], barriers: [], outcomes: [], needs: [], reporters: [],
        langs: [], staffFail: [], heatmap: [], hotspots: [], clusters: [], themes: [], trend: [],
      };
    }
    const clusters = (s.clusters as (Cluster & { examples?: unknown })[]).map(
      ({ where, service, area, barrier, count, fail_pct }) => ({ where, service, area, barrier, count, fail_pct }),
    );
    const themes = (s.themes as { theme: string; count: number }[]).map(({ theme, count }) => ({ theme, count }));
    return {
      n: s.n,
      minCell,
      failPct: Number(s.fail_pct),
      areas: Number(s.areas),
      services: (s.services as string[]).filter((x) => x !== "unknown"),
      barriers: s.barriers as Dist[],
      outcomes: s.outcomes as Dist[],
      needs: s.needs as Dist[],
      reporters: s.reporters as Dist[],
      langs: s.langs as Dist[],
      staffFail: s.staff_fail as Patterns["staffFail"],
      heatmap: s.heatmap as Patterns["heatmap"],
      hotspots: s.hotspots as Hotspot[],
      clusters,
      themes,
      trend: s.trend as Week[],
    };
  } catch {
    return null;
  }
}

let meta: PatternMeta | null = null;
export async function loadPatternMeta(): Promise<PatternMeta | null> {
  try {
    meta ??= await getJson<PatternMeta>("/api/meta");
    return meta;
  } catch {
    return null;
  }
}
