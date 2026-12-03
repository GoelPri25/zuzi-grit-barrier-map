"use client";

import { useState } from "react";
import styles from "./ActNowQueue.module.css";

/** Demo only: assignment is kept in this browser tab and not saved anywhere. */
export function AssignButton({ reportId }: { reportId: string }) {
  const [assigned, setAssigned] = useState(false);
  if (assigned) {
    return (
      <p className={styles.assigned} role="status">
        <span aria-hidden="true">&#10003;</span> Assigned to you <span className={styles.demoNote}>(demo, not saved)</span>
      </p>
    );
  }
  return (
    <button type="button" className={styles.assign} onClick={() => setAssigned(true)}>
      Assign to me<span className="visually-hidden">: case {reportId}</span>
    </button>
  );
}
