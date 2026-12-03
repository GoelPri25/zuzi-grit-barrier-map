import { zuziUrl } from "@/lib/server/live.ts";

/**
 * Same-origin proxy to the Zuzi chat server's live conversations (caseworker use).
 * Messages are already redacted by Zuzi (phone numbers, emails, ID numbers and staff names removed)
 * and the sender is masked. ?id=<conversation id> returns one conversation with its messages.
 */

interface Meta {
  services: Record<string, string>;
  barriers: Record<string, string>;
  outcomes: Record<string, string>;
  reporter?: Record<string, string>;
}
let meta: Meta | null = null;

async function getJson<T>(path: string): Promise<T> {
  const res = await fetch(`${zuziUrl}${path}`, { cache: "no-store", signal: AbortSignal.timeout(2500) });
  if (!res.ok) throw new Error(String(res.status));
  return (await res.json()) as T;
}

interface Fields {
  service: string;
  area: string;
  place: string;
  barriers: string[];
  outcome: string;
  reporter?: string;
}

function describe(f: Fields | undefined, m: Meta) {
  if (!f) return { where: "", problems: [] as string[], outcome: "", reporter: "" };
  const service = f.service && f.service !== "unknown" ? (m.services[f.service] ?? f.service) : "";
  return {
    where: [f.place || service, f.area].filter(Boolean).join(", "),
    problems: (f.barriers ?? []).map((b) => m.barriers[b] ?? b),
    outcome: f.outcome && f.outcome !== "unknown" ? (m.outcomes[f.outcome] ?? f.outcome) : "",
    reporter: f.reporter && f.reporter !== "unknown" ? (m.reporter?.[f.reporter] ?? f.reporter) : "",
  };
}

export async function GET(req: Request) {
  try {
    meta ??= await getJson<Meta>("/api/meta");
    const id = new URL(req.url).searchParams.get("id");
    if (id) {
      const c = await getJson<Record<string, unknown> & { fields?: Fields }>(`/api/live/${encodeURIComponent(id)}`);
      return Response.json({ connected: true, conversation: { ...c, about: describe(c.fields, meta) } });
    }
    const body = await getJson<{ conversations: (Record<string, unknown> & { fields?: Fields })[] }>("/api/live");
    const conversations = body.conversations.slice(0, 40).map((c) => ({
      id: c.id,
      status: c.status,
      channel: c.channel,
      lang: c.lang,
      mode: c.mode,
      startedAt: c.started_at,
      updatedAt: c.updated_at,
      mask: c.sender_mask,
      reportRef: c.report_ref,
      count: c.count,
      about: describe(c.fields, meta as Meta),
    }));
    return Response.json({ connected: true, conversations });
  } catch {
    return Response.json({ connected: false, conversations: [] });
  }
}
