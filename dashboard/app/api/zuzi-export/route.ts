import { SHOW_SAMPLE } from "@/lib/demoClock.ts";
import { zuziUrl } from "@/lib/server/live.ts";

/** Caseworker CSV of individual Zuzi reports (Tier 1). Same scope as the caseworker page. */
export async function GET(req: Request) {
  const given = new URL(req.url).searchParams;
  const q = new URLSearchParams();
  for (const k of ["country", "province"]) {
    const v = given.get(k);
    if (v) q.set(k, v);
  }
  if (!SHOW_SAMPLE) q.set("live", "1");
  try {
    const res = await fetch(`${zuziUrl}/api/export.csv?${q}`, { cache: "no-store", signal: AbortSignal.timeout(5000) });
    if (!res.ok) throw new Error(String(res.status));
    return new Response(await res.text(), {
      headers: {
        "Content-Type": "text/csv; charset=utf-8",
        "Content-Disposition": `attachment; filename="grit-reports-${new Date().toISOString().slice(0, 10)}.csv"`,
      },
    });
  } catch {
    return new Response("Zuzi is not reachable", { status: 502 });
  }
}
