import type { WhoKey, WhoReported as WhoReportedData } from "@/lib/aggregate.ts";
import type { Tier2Only } from "@/lib/tier2Only.ts";
import { Count } from "../shared/Count";
import styles from "./AnalystPanel.module.css";

const LABELS: Record<WhoKey, string> = {
  non_english: "Reported in a language other than English",
  foreign: "Foreign nationals",
  access: "Used an access option (audio, sign language, low literacy)",
  ussd: "Used USSD, which needs no data or smartphone",
  voice_note: "Sent a voice note",
  whatsapp: "Used WhatsApp",
};

export function WhoReported({ data }: { data: Tier2Only<WhoReportedData> }) {
  return (
    <div className={styles.who}>
      <ul className={styles.whoList}>
        {data.rows.map((row) => (
          <li key={row.key} className={styles.whoRow}>
            <span>{LABELS[row.key]}</span>
            <span className={styles.whoValue}>
              {row.share !== null ? (
                <>
                  {row.share}% <span className={styles.whoCount}>(<Count value={row.count} />)</span>
                </>
              ) : row.almostAll ? (
                "Almost all"
              ) : (
                <>
                  <Count value={row.count} /> <span className={styles.whoCount}>reports</span>
                </>
              )}
            </span>
          </li>
        ))}
      </ul>
      <p className={styles.note}>
        Share of <Count value={data.total} /> reports in the last 90 days. Shares are hidden when they would reveal a
        group of fewer than 5 people.
      </p>
    </div>
  );
}
