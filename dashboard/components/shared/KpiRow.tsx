import type { ReactNode } from "react";
import styles from "./KpiRow.module.css";

export interface Kpi {
  label: string;
  value: ReactNode;
  note: ReactNode;
}

export function KpiRow({ items }: { items: Kpi[] }) {
  return (
    <section aria-label="Key numbers" className={styles.row}>
      {items.map((k) => (
        <div key={k.label} className={styles.card}>
          <h2 className={styles.label}>{k.label}</h2>
          <p className={styles.value}>{k.value}</p>
          <p className={styles.note}>{k.note}</p>
        </div>
      ))}
    </section>
  );
}
