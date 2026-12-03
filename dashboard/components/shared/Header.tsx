import Link from "next/link";
import { SHOW_SAMPLE } from "@/lib/demoClock.ts";
import styles from "./Header.module.css";

export type Role = "caseworker" | "analyst";

const SUBTITLE: Record<Role, string> = {
  caseworker: "Where survivors were turned away or re-traumatized",
  analyst: "Trends for training, policy and litigation",
};

export function Header({ role }: { role: Role }) {
  return (
    <header className={styles.header}>
      <div className={styles.brand}>
        <span className={styles.logo} aria-hidden="true">G</span>
        <div>
          <h1 className={styles.title}>Accountability map</h1>
          <p className={styles.subtitle}>{SUBTITLE[role]}</p>
        </div>
      </div>
      <div className={styles.meta}>
        {SHOW_SAMPLE && <span className={styles.badge}>Sample data</span>}
        <nav aria-label="Choose a view" className={styles.roles}>
          <Link
            href="/caseworker"
            className={styles.role}
            aria-current={role === "caseworker" ? "page" : undefined}
          >
            Caseworker view
          </Link>
          <Link
            href="/analyst"
            className={styles.role}
            aria-current={role === "analyst" ? "page" : undefined}
          >
            Analyst view
          </Link>
        </nav>
      </div>
    </header>
  );
}
