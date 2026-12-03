"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import styles from "./LiveRefresh.module.css";

/**
 * Polls Zuzi every 2 seconds.
 * - When a new report is saved, server components re-render with fresh numbers (router.refresh()).
 * - Alerts pop up for new chats, saved reports and danger. In the analyst view the alerts stay
 *   generic (no place or problem), because analysts never see individual reports.
 */

interface Item {
  id: string;
  status: string;
  lang: string;
  about: { where: string; problems: string[] };
}
interface Toast {
  id: number;
  tone: "info" | "done" | "alert";
  title: string;
  body: string;
}

export function LiveRefresh() {
  const router = useRouter();
  const pathname = usePathname();
  const isAnalyst = pathname.startsWith("/analyst");
  const last = useRef<number | null>(null);
  const seen = useRef<Map<string, string> | null>(null);
  const [connected, setConnected] = useState<boolean | null>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);

  useEffect(() => {
    let alive = true;
    let n = 0;
    const push = (t: Omit<Toast, "id">) => {
      const id = ++n + Date.now();
      setToasts((xs) => [...xs.slice(-3), { ...t, id }]);
      setTimeout(() => setToasts((xs) => xs.filter((x) => x.id !== id)), 7000);
    };
    const checkChats = async (): Promise<boolean> => {
      const r = (await (await fetch("/api/zuzi-live", { cache: "no-store" })).json()) as { conversations: Item[] };
      const prev = seen.current;
      const next = new Map(r.conversations.map((c) => [c.id, c.status]));
      let newReport = false;
      if (prev) {
        for (const c of r.conversations) {
          const before = prev.get(c.id);
          if (before === c.status) continue;
          const where = [c.about.where, c.about.problems[0]].filter(Boolean).join(" · ");
          if (!before) push({ tone: "info", title: "New Zuzi chat started", body: isAnalyst ? "A conversation is in progress." : `Language: ${c.lang}` });
          else if (c.status === "saved" && (newReport = true))
            push({ tone: "done", title: "New report saved", body: isAnalyst ? "The map and numbers have been updated." : where || "Report added" });
          else if (c.status === "unsafe")
            push({ tone: "alert", title: "A person said they are not safe", body: "They were shown the emergency numbers." });
        }
      }
      seen.current = next;
      return newReport;
    };
    const tick = async () => {
      try {
        const r = (await (await fetch("/api/zuzi-version", { cache: "no-store" })).json()) as {
          n: number | null;
          connected: boolean;
        };
        if (!alive) return;
        setConnected(r.connected);
        if (r.n !== null && r.n !== last.current) {
          last.current = r.n;
          // Only re-render the map and numbers when a report was actually saved, not on every chat message.
          if (await checkChats()) router.refresh();
        }
      } catch {
        if (alive) setConnected(false);
      }
    };
    void tick();
    const id = setInterval(tick, 2000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [router, isAnalyst]);

  return (
    <>
      <div className={styles.toasts} aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`${styles.toast} ${styles[t.tone]}`} role="status">
            <b>{t.title}</b>
            <span>{t.body}</span>
          </div>
        ))}
      </div>
      {connected !== null && (
        <div className={styles.pill} role="status">
          <span className={connected ? styles.on : styles.off} aria-hidden="true" />
          {connected ? "Live: Zuzi reports update automatically" : "Zuzi not connected: showing the last reports received"}
        </div>
      )}
    </>
  );
}
