import { zuziUrl } from "@/lib/server/live.ts";

/** Same-origin proxy so the browser can poll Zuzi's change counter (no CORS, works through any tunnel). */
export async function GET() {
  try {
    const res = await fetch(`${zuziUrl}/api/version`, { cache: "no-store", signal: AbortSignal.timeout(1500) });
    const body = (await res.json()) as { v: number };
    return Response.json({ n: body.v, connected: true });
  } catch {
    return Response.json({ n: null, connected: false });
  }
}
