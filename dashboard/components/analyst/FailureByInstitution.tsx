import type { InstitutionTable } from "@/lib/aggregate.ts";
import type { Tier2Only } from "@/lib/tier2Only.ts";
import { FACILITY_TYPE_LABELS, FAILURE_LABELS } from "@/lib/labels.ts";
import { Count } from "../shared/Count";
import styles from "./AnalystCards.module.css";

const capital = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export function FailureByInstitution({ table, areaName }: { table: Tier2Only<InstitutionTable>; areaName: string }) {
  return (
    <section className={styles.card} aria-labelledby="by-institution-heading">
      <h2 id="by-institution-heading" className={styles.heading}>
        Failure type by institution
      </h2>
      <p className={styles.sub}>Reports in the last 90 days · {areaName}</p>
      {table.rows.length === 0 ? (
        <p className={styles.sub}>No reports in this period.</p>
      ) : (
        <div className={styles.tableWrap}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th scope="col">What went wrong</th>
                {table.columns.map((c) => (
                  <th key={c} scope="col" className={styles.num}>
                    {capital(FACILITY_TYPE_LABELS[c].many)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {table.rows.map((row) => (
                <tr key={row.failure}>
                  <th scope="row">{FAILURE_LABELS[row.failure]}</th>
                  {table.columns.map((c) => {
                    const v = row.cells[c] ?? 0;
                    return (
                      <td key={c} className={styles.num}>
                        {v === 0 ? <span className={styles.zero}>0</span> : <Count value={v} />}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className={styles.note}>One report can describe more than one failure. Counts under 5 show as &lt;5.</p>
    </section>
  );
}
