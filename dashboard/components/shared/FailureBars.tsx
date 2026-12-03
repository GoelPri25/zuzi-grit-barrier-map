import type { FailureCount } from "@/lib/aggregate.ts";
import { FAILURE_LABELS } from "@/lib/labels.ts";
import { Count } from "./Count";
import styles from "./FailureBars.module.css";

/**
 * Horizontal bars for failure types. Bars for "<5" are drawn at one fixed,
 * hatched width so their length never gives the real number away.
 */
export function FailureBars({ items }: { items: FailureCount[] }) {
  const max = Math.max(1, ...items.map((i) => (typeof i.count === "number" ? i.count : 0)));
  if (items.length === 0) return <p className={styles.empty}>No reports in this period.</p>;
  return (
    <ul className={styles.list}>
      {items.map((i) => {
        const small = i.count === "<5";
        const width = small ? 6 : Math.max(6, ((i.count as number) / max) * 100);
        return (
          <li key={i.type} className={styles.item}>
            <span className={styles.row}>
              <span>{FAILURE_LABELS[i.type]}</span>
              <span className={styles.count}>
                <Count value={i.count} />
              </span>
            </span>
            <span className={styles.track} aria-hidden="true">
              <span className={small ? styles.barSmall : styles.bar} style={{ width: `${width}%` }} />
            </span>
          </li>
        );
      })}
    </ul>
  );
}
