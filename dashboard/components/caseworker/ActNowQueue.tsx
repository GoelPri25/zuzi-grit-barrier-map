import Link from "next/link";
import type { QueueItem } from "@/lib/server/tier1.ts";
import { CHANNEL_LABELS, FAILURE_LABELS, LANGUAGE_LABELS, NEXT_STEP_LABELS, PROVINCE_LABELS } from "@/lib/labels.ts";
import { AssignButton } from "./AssignButton";
import styles from "./ActNowQueue.module.css";

interface Props {
  items: QueueItem[];
  scopeLabel: string;
  basePath: string;
}

export function ActNowQueue({ items, scopeLabel, basePath }: Props) {
  return (
    <section className={styles.queue} aria-labelledby="act-now-heading">
      <div className={styles.head}>
        <h2 id="act-now-heading" className={styles.heading}>
          Act now
        </h2>
        <span className={styles.scope}>{scopeLabel}</span>
      </div>
      <p className={styles.intro}>
        Survivors who asked for follow-up and may still need a forensic exam or PEP. Both work best within 72 hours.
      </p>

      {items.length === 0 ? (
        <p className={styles.empty}>No urgent cases in this area right now.</p>
      ) : (
        <ol className={styles.list}>
          {items.map((q) => (
            <li key={q.id} className={styles.card}>
              <div className={styles.cardTop}>
                <span className={styles.time} data-soon={q.hoursLeft < 24 || undefined}>
                  {/* Clock icon plus text: urgency never relies on colour alone */}
                  <svg aria-hidden="true" width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2">
                    <circle cx="8" cy="8" r="6.5" />
                    <path d="M8 4.5V8l2.5 1.5" />
                  </svg>
                  About {q.hoursLeft}h left
                </span>
                <span className={styles.id}>{q.id}</span>
              </div>
              <h3 className={styles.what}>{FAILURE_LABELS[q.failure]}</h3>
              <p className={styles.where}>
                <Link href={`${basePath}?facility=${q.facilityId}`} scroll={false}>
                  {q.facilityName}
                </Link>{" "}
                · {PROVINCE_LABELS[q.province]}
              </p>
              <p className={styles.meta}>
                Wants: {q.wants.map((w) => NEXT_STEP_LABELS[w]).join(", ")} · via {CHANNEL_LABELS[q.channel]} ·{" "}
                {LANGUAGE_LABELS[q.language]}
              </p>
              {q.safeToCallTimes && <p className={styles.meta}>Safe to contact: {q.safeToCallTimes}</p>}
              {q.assignedTo ? (
                <p className={styles.assigned}>
                  <span aria-hidden="true">&#10003;</span> Assigned to caseworker {q.assignedTo.replace("cw-", "")}
                </p>
              ) : (
                <AssignButton reportId={q.id} />
              )}
            </li>
          ))}
        </ol>
      )}
      <p className={styles.footnote}>Hours left is an estimate. Confirm the timing when you make contact.</p>
    </section>
  );
}
