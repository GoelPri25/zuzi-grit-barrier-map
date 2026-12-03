"use client";

import styles from "./evidence.module.css";

export function PrintButton() {
  return (
    <button type="button" className={styles.print} onClick={() => window.print()}>
      Print or save as PDF
    </button>
  );
}
