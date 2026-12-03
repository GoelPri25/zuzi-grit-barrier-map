import type { TrainingEffect } from "@/lib/aggregate.ts";
import type { Tier2Only } from "@/lib/tier2Only.ts";
import { countText } from "../shared/Count";
import styles from "./AnalystCards.module.css";

const W = 560;
const H = 240;
const PAD = { top: 28, right: 12, bottom: 44, left: 12 };
const GAP_FOR_TRAINING = 36;
/** Bars for "<5" all get this height, so bar length never reveals the real number. */
const SMALL_BAR = 14;

interface Props {
  effect: Tier2Only<TrainingEffect> | null;
  facilityNames: string[];
  /** Set when a selected facility has had no training, to explain what is shown instead. */
  fallbackNote: string | null;
}

export function TrainingChart({ effect, facilityNames, fallbackNote }: Props) {
  return (
    <section className={styles.card} aria-labelledby="training-heading">
      <h2 id="training-heading" className={styles.heading}>
        Did training work?
      </h2>
      {!effect ? (
        <p className={styles.sub}>No GRIT training has 8 full weeks of reports after it yet.</p>
      ) : (
        <Chart effect={effect} facilityNames={facilityNames} fallbackNote={fallbackNote} />
      )}
    </section>
  );
}

function Chart({ effect, facilityNames, fallbackNote }: { effect: Tier2Only<TrainingEffect>; facilityNames: string[]; fallbackNote: string | null }) {
  const n = effect.bins.length;
  const half = n / 2;
  const innerW = W - PAD.left - PAD.right - GAP_FOR_TRAINING;
  const slot = innerW / n;
  const barW = slot * 0.62;
  const max = Math.max(1, ...effect.bins.map((b) => (typeof b.count === "number" ? b.count : 0)));
  const plotH = H - PAD.top - PAD.bottom;
  const baseY = PAD.top + plotH;
  const trainingX = PAD.left + half * slot + GAP_FOR_TRAINING / 2;
  const names = facilityNames.join(" and ");

  const summary =
    effect.avgBefore !== null && effect.avgAfter !== null
      ? `Average went from ${effect.avgBefore} to ${effect.avgAfter} reports a week at ${names}.`
      : `Reports before and after training at ${names}. Too few reports to compare averages.`;

  return (
    <>
      <p className={styles.sub}>
        Reports at {names}, in 2-week blocks, for 8 weeks before and after GRIT training. Blocks keep small numbers
        hidden.
      </p>
      {fallbackNote && <p className={styles.callout}>{fallbackNote}</p>}

      <svg viewBox={`0 0 ${W} ${H}`} className={styles.chart} role="img" aria-labelledby="training-summary">
        <defs>
          <pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <rect width="6" height="6" fill="var(--color-panel)" />
            <line x1="0" y1="0" x2="0" y2="6" stroke="var(--color-muted)" strokeWidth="3" />
          </pattern>
        </defs>

        <line x1={PAD.left} x2={W - PAD.right} y1={baseY} y2={baseY} stroke="var(--color-border)" />

        {effect.bins.map((b, i) => {
          const small = b.count === "<5";
          const h = small ? SMALL_BAR : Math.max(2, ((b.count as number) / max) * plotH);
          const x = PAD.left + i * slot + (i >= half ? GAP_FOR_TRAINING : 0) + (slot - barW) / 2;
          const fill = small ? "url(#hatch)" : b.phase === "before" ? "var(--color-chart-before)" : "var(--color-primary)";
          return (
            <g key={b.label}>
              <rect x={x} y={baseY - h} width={barW} height={h} rx={3} fill={fill} />
              <text x={x + barW / 2} y={baseY - h - 6} textAnchor="middle" className={styles.barLabel}>
                {small ? "<5" : b.count}
              </text>
            </g>
          );
        })}

        <line x1={trainingX} x2={trainingX} y1={PAD.top - 12} y2={baseY} stroke="var(--color-ink)" strokeDasharray="4 3" />
        <text x={trainingX} y={PAD.top - 16} textAnchor="middle" className={styles.axisStrong}>
          Training
        </text>

        <text x={PAD.left + (half * slot) / 2} y={H - 14} textAnchor="middle" className={styles.axis}>
          8 weeks before
        </text>
        <text x={trainingX + GAP_FOR_TRAINING / 2 + (half * slot) / 2} y={H - 14} textAnchor="middle" className={styles.axis}>
          8 weeks after
        </text>
      </svg>

      <p id="training-summary" className={styles.summary}>
        {summary}
      </p>

      <table className="visually-hidden">
        <caption>Reports per 2-week block around GRIT training</caption>
        <thead>
          <tr>
            <th scope="col">Period</th>
            <th scope="col">Reports</th>
          </tr>
        </thead>
        <tbody>
          {effect.bins.map((b) => (
            <tr key={b.label}>
              <th scope="row">{b.label}</th>
              <td>{countText(b.count)}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <ul className={styles.key} aria-hidden="true">
        <li><span className={styles.swatch} data-kind="before" /> Before training</li>
        <li><span className={styles.swatch} data-kind="after" /> After training</li>
        <li><span className={styles.swatch} data-kind="small" /> Fewer than 5</li>
      </ul>
      <p className={styles.note}>
        Fewer reports can mean fewer failures, or that people stopped reporting. Read alongside what caseworkers hear.
      </p>
    </>
  );
}
