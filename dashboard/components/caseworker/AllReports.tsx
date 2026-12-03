import { LANGUAGE_LABELS } from "@/lib/labels.ts";
import type { Language } from "@/lib/schema.ts";
import type { ReportLabels, ZuziReport } from "@/lib/server/zuziReports.ts";
import styles from "./AllReports.module.css";

const FAIL = new Set(["no_help", "gave_up"]);

interface Props {
  data: { reports: ZuziReport[]; labels: ReportLabels } | null;
  areaName: string;
  csvHref: string;
}

/** Every saved report in the area, newest first. Caseworker only (Tier 1: includes the AI summary). */
export function AllReports({ data, areaName, csvHref }: Props) {
  const svc = (k: string) => (data?.labels.services[k] ?? k ?? "").replace(/ \(.*\)/, "") || "–";
  return (
    <section className={styles.card} aria-labelledby="reports-heading">
      <div className={styles.head}>
        <div>
          <h2 id="reports-heading" className={styles.heading}>
            All reports · {areaName}
          </h2>
          <p className={styles.desc}>
            Anonymous, structured reports. No names, phone numbers or abuse details. {data ? `${data.reports.length} reports.` : ""}
          </p>
        </div>
        <a className={styles.button} href={csvHref} download>
          Download CSV
        </a>
      </div>
      {!data ? (
        <p className={styles.empty}>Zuzi isn&apos;t reachable right now.</p>
      ) : data.reports.length === 0 ? (
        <p className={styles.empty}>No reports in this area yet.</p>
      ) : (
        <div className={styles.scroll}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th scope="col">Date</th>
                <th scope="col">Ref</th>
                <th scope="col">Service</th>
                <th scope="col">City</th>
                <th scope="col">Barriers</th>
                <th scope="col">Outcome</th>
                <th scope="col">Summary</th>
                <th scope="col">Language</th>
              </tr>
            </thead>
            <tbody>
              {data.reports.slice(0, 400).map((r) => (
                <tr key={r.ref}>
                  <td className={styles.nowrap}>{r.created_at}</td>
                  <td>{r.ref.slice(0, 4)}</td>
                  <td>{r.place || svc(r.service)}</td>
                  <td>{r.area || "–"}</td>
                  <td>
                    {r.barriers.map((b) => (
                      <span key={b} className={styles.tag}>
                        {data.labels.barriers[b] ?? b}
                      </span>
                    ))}
                  </td>
                  <td className={styles.nowrap}>
                    <span
                      className={styles.dot}
                      data-tone={FAIL.has(r.outcome) ? "bad" : r.outcome === "got_help" ? "good" : "neutral"}
                      aria-hidden="true"
                    />
                    {data.labels.outcomes[r.outcome] ?? r.outcome}
                  </td>
                  <td>{r.summary}</td>
                  <td>{LANGUAGE_LABELS[r.lang as Language] ?? r.lang}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
