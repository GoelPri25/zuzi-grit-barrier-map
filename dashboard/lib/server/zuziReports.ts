import { SHOW_SAMPLE } from "../demoClock.ts";
import type { Country, Province } from "../schema.ts";
import { zuziUrl } from "./live.ts";

/**
 * TIER 1, caseworker only. Individual Zuzi reports (anonymous: no names, phone numbers or files, but they
 * include the AI summary). Never import this from analyst or shared code.
 */

export interface ZuziReport {
  ref: string;
  created_at: string;
  channel: string;
  lang: string;
  service: string;
  area: string;
  place: string;
  barriers: string[];
  outcome: string;
  needs: string[];
  summary: string;
}

export interface ReportLabels {
  services: Record<string, string>;
  barriers: Record<string, string>;
  outcomes: Record<string, string>;
}

export function reportQuery(country: Country, province: Province | null): string {
  const q = new URLSearchParams();
  if (!SHOW_SAMPLE) q.set("live", "1");
  if (province) q.set("province", province);
  else q.set("country", country);
  return q.toString();
}

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${zuziUrl}${path}`, { cache: "no-store", signal: AbortSignal.timeout(3000) });
  if (!res.ok) throw new Error(String(res.status));
  return (await res.json()) as T;
}

/** null when Zuzi can't be reached. */
export async function loadZuziReports(
  country: Country,
  province: Province | null,
): Promise<{ reports: ZuziReport[]; labels: ReportLabels } | null> {
  try {
    const [body, labels] = await Promise.all([
      getJson<{ reports: ZuziReport[] }>(`/api/reports?${reportQuery(country, province)}`),
      getJson<ReportLabels>("/api/meta"),
    ]);
    const reports = body.reports.map((r) => ({
      ref: r.ref,
      created_at: r.created_at,
      channel: r.channel,
      lang: r.lang,
      service: r.service,
      area: r.area,
      place: r.place,
      barriers: r.barriers,
      outcome: r.outcome,
      needs: r.needs,
      summary: r.summary,
    }));
    return { reports, labels };
  } catch {
    return null;
  }
}
