import { SHOW_SAMPLE } from "@/lib/demoClock.ts";
import { zuziUrl } from "@/lib/server/live.ts";

/**
 * Key findings for the analyst view. Zuzi writes them with AI from the aggregated, already-suppressed
 * numbers only (never individual messages). Same filters as the analyst page.
 */
const ALLOWED = ["country", "province", "area", "service", "barrier", "days"];

export async function GET(req: Request) {
  const given = new URL(req.url).searchParams;
  const q = new URLSearchParams();
  for (const k of ALLOWED) {
    const v = given.get(k);
    if (v) q.set(k, v);
  }
  if (!SHOW_SAMPLE) q.set("live", "1");
  try {
    const res = await fetch(`${zuziUrl}/api/insights?${q}`, { cache: "no-store", signal: AbortSignal.timeout(45000) });
    if (!res.ok) throw new Error(String(res.status));
    const body = (await res.json()) as { findings: string[]; source: string };
    return Response.json({ findings: body.findings.map(String).slice(0, 6), source: body.source });
  } catch {
    return Response.json({ error: "Zuzi is not reachable" }, { status: 502 });
  }
}
