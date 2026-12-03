"use client";

import { useState } from "react";
import styles from "./Patterns.module.css";

/** AI-written findings from the aggregated numbers only. Generated on request, not on load. */
export function KeyFindings({ query }: { query: string }) {
  const [state, setState] = useState<{ status: "idle" | "loading" | "done" | "error"; findings: string[]; source?: string }>({
    status: "idle",
    findings: [],
  });

  const generate = async () => {
    setState({ status: "loading", findings: [] });
    try {
      const res = await fetch(`/api/zuzi-insights?${query}`);
      if (!res.ok) throw new Error(String(res.status));
      const body = (await res.json()) as { findings: string[]; source: string };
      setState({ status: "done", findings: body.findings, source: body.source });
    } catch {
      setState({ status: "error", findings: [] });
    }
  };

  return (
    <section className={`${styles.card} ${styles.c12}`} aria-labelledby="findings-heading">
      <div className={styles.head}>
        <div>
          <h2 id="findings-heading" className={styles.heading}>
            Key findings
          </h2>
          <p className={styles.desc}>
            Plain-language summary for advocacy. Written by AI from the aggregated numbers only, never from individual
            messages.
          </p>
        </div>
        <button type="button" className={`${styles.button} ${styles.primary}`} onClick={generate} disabled={state.status === "loading"}>
          ✦ {state.status === "done" ? "Write again" : "Generate findings"}
        </button>
      </div>
      <div aria-live="polite">
        {state.status === "idle" && <p className={styles.empty}>Press “Generate findings” for 4–6 points an advocate can quote.</p>}
        {state.status === "loading" && <p className={styles.empty}>Writing findings…</p>}
        {state.status === "error" && <p className={styles.empty}>Could not generate findings. Is Zuzi running?</p>}
        {state.status === "done" && (
          <>
            <ol className={styles.findings}>
              {state.findings.map((f, i) => (
                <li key={i}>{f}</li>
              ))}
            </ol>
            {state.source === "rules" && <p className={styles.desc}>AI unavailable, so these are rule-based findings.</p>}
          </>
        )}
      </div>
    </section>
  );
}
