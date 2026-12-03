"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import styles from "./LiveConversations.module.css";

/** Live Zuzi chats for caseworkers: list on the left, the selected conversation on the right. */

interface About {
  where: string;
  problems: string[];
  outcome: string;
  reporter: string;
}
interface Item {
  id: string;
  status: string;
  channel: string;
  lang: string;
  updatedAt: string;
  mask: string;
  reportRef: string;
  count: number;
  about: About;
}
interface Detail extends Item {
  messages: { role: string; text: string; at: string }[];
  attachments?: { id: string; filename: string }[];
  about: About;
}

const STATUS: Record<string, { label: string; icon: string; tone: string }> = {
  active: { label: "In progress", icon: "●", tone: "progress" },
  confirming: { label: "Checking summary", icon: "◐", tone: "progress" },
  saved: { label: "Report saved", icon: "✓", tone: "done" },
  stopped: { label: "Stopped", icon: "■", tone: "muted" },
  unsafe: { label: "Not safe / danger", icon: "!", tone: "alert" },
  expired: { label: "Timed out", icon: "○", tone: "muted" },
};
const LANG: Record<string, string> = {
  en: "English", zu: "isiZulu", xh: "isiXhosa", af: "Afrikaans", st: "Sesotho", tn: "Setswana",
  nso: "Sepedi", ts: "Xitsonga", ve: "Tshivenda", ss: "siSwati", nr: "isiNdebele", sn: "Shona", pt: "Portuguese", fr: "French",
};

function ago(iso: string): string {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}

export function LiveConversations() {
  const [items, setItems] = useState<Item[]>([]);
  const [connected, setConnected] = useState(true);
  const [selected, setSelected] = useState<string | null>(null);
  const [detail, setDetail] = useState<Detail | null>(null);
  const chatRef = useRef<HTMLDivElement>(null);
  const shown = useRef(0);

  // Jump to the newest message whenever the open conversation gets a new one.
  useEffect(() => {
    const n = detail?.messages.length ?? 0;
    if (chatRef.current && n !== shown.current) chatRef.current.scrollTop = chatRef.current.scrollHeight;
    shown.current = n;
  }, [detail]);

  const load = useCallback(async () => {
    try {
      const r = (await (await fetch("/api/zuzi-live", { cache: "no-store" })).json()) as { connected: boolean; conversations: Item[] };
      setConnected(r.connected);
      setItems(r.conversations);
      // Open the newest conversation by default, as the earlier dashboard did.
      setSelected((cur) => cur ?? r.conversations[0]?.id ?? null);
    } catch {
      setConnected(false);
    }
  }, []);

  useEffect(() => {
    void load();
    const id = setInterval(load, 2000);
    return () => clearInterval(id);
  }, [load]);

  useEffect(() => {
    if (!selected) return;
    let alive = true;
    const get = async () => {
      const r = (await (await fetch(`/api/zuzi-live?id=${encodeURIComponent(selected)}`, { cache: "no-store" })).json()) as {
        conversation?: Detail;
      };
      if (alive && r.conversation) setDetail(r.conversation);
    };
    void get();
    const id = setInterval(get, 2000);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [selected]);

  const active = items.filter((i) => i.status === "active" || i.status === "confirming").length;

  return (
    <section className={styles.card} aria-labelledby="live-convos">
      <div className={styles.head}>
        <h2 id="live-convos" className={styles.heading}>
          Live conversations from Zuzi
        </h2>
        <span className={styles.meta}>
          {connected ? `${active} in progress · ${items.length} recent` : "Zuzi not connected"}
        </span>
      </div>
      <p className={styles.intro}>
        Updates every 2 seconds. Messages are redacted by Zuzi and the phone is masked. Staff names stay locked.
      </p>
      <div className={styles.grid}>
        <ul className={styles.list}>
          {items.length === 0 && <li className={styles.empty}>No conversations yet. Open Zuzi and start a chat.</li>}
          {items.map((c) => {
            const st = STATUS[c.status] ?? { label: c.status, icon: "•", tone: "muted" };
            return (
              <li key={c.id}>
                <button
                  className={`${styles.item} ${selected === c.id ? styles.itemOn : ""}`}
                  onClick={() => setSelected(c.id)}
                  aria-pressed={selected === c.id}
                >
                  <span className={styles.row1}>
                    <b>{c.mask}</b>
                    <span className={`${styles.chip} ${styles[st.tone]}`}>
                      <span aria-hidden="true">{st.icon}</span> {st.label}
                    </span>
                  </span>
                  <span className={styles.row2}>
                    {c.about.where || "Place not given yet"}
                    {c.about.problems[0] ? ` · ${c.about.problems[0]}` : ""}
                  </span>
                  <span className={styles.row3}>
                    {LANG[c.lang] ?? c.lang} · {c.channel === "app" ? "Zuzi app" : c.channel} · {ago(c.updatedAt)}
                    {c.reportRef ? ` · Ref ${c.reportRef}` : ""}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
        <div className={styles.detail}>
          {!detail || detail.id !== selected ? (
            <p className={styles.empty}>Select a conversation to read it.</p>
          ) : (
            <>
              <dl className={styles.facts}>
                <dt>Who</dt>
                <dd>{detail.about.reporter || "Not said"}</dd>
                <dt>Where</dt>
                <dd>{detail.about.where || "Not said"}</dd>
                <dt>What went wrong</dt>
                <dd>{detail.about.problems.join(", ") || "Not said"}</dd>
                <dt>Outcome</dt>
                <dd>{detail.about.outcome || "Not said"}</dd>
                <dt>Files</dt>
                <dd>{detail.attachments?.length ? `${detail.attachments.length} (encrypted, open on the Zuzi laptop)` : "None"}</dd>
              </dl>
              <p className={styles.count}>
                {detail.messages.length} messages · newest at the bottom · updates live
              </p>
              <div className={styles.chat} ref={chatRef}>
                {detail.messages.map((m, i) => (
                  <p key={i} className={m.role === "user" ? styles.me : styles.them}>
                    <span className={styles.who}>{m.role === "user" ? "Person" : "Zuzi"}</span>
                    {m.text}
                  </p>
                ))}
              </div>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
