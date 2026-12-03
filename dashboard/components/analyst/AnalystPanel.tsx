import type { MapFacility, ScopeStats, WhoReported as WhoReportedData } from "@/lib/aggregate.ts";
import { topFailures } from "@/lib/aggregate.ts";
import type { Tier2Only } from "@/lib/tier2Only.ts";
import { FACILITY_TYPE_LABELS, PROVINCE_LABELS } from "@/lib/labels.ts";
import { Count } from "../shared/Count";
import { FacilityList } from "../shared/FacilityList";
import { FailureBars } from "../shared/FailureBars";
import { LEVEL_TEXT } from "../shared/levels";
import { WhoReported } from "./WhoReported";
import styles from "./AnalystPanel.module.css";

const TREND_TEXT = { up: "up from", down: "down from", same: "about the same as" } as const;

/**
 * Analyst panel props. Aggregates built from AnalyticsRecord only, and the
 * whole object is Tier2Only, so nothing carrying a Tier 1 field type-checks.
 */
export type AnalystPanelProps = Tier2Only<{
  title: string;
  kicker: string;
  stats: ScopeStats;
  who: WhoReportedData;
  /** The selected facility, or null for an area view. */
  selected: Tier2Only<MapFacility> | null;
  /** Facilities in the area, for the list. Null when a facility is selected. */
  areaFacilities: Tier2Only<MapFacility>[] | null;
  showProvince: boolean;
  basePath: string;
}>;

export function AnalystPanel(props: AnalystPanelProps) {
  const { title, kicker, stats, who, selected, areaFacilities, showProvince, basePath } = props;
  const type = selected ? FACILITY_TYPE_LABELS[selected.site.type] : null;

  return (
    <aside className={styles.panel} aria-labelledby="panel-title">
      <p className={styles.kicker}>{kicker}</p>
      <h2 id="panel-title" className={styles.title}>
        {selected ? `${selected.site.name} · ${PROVINCE_LABELS[selected.site.province]}` : title}
      </h2>
      <p className={styles.sub}>
        <Count value={stats.reports} /> reports in the last 90 days
        {stats.trend && (
          <>
            , {TREND_TEXT[stats.trend]} <Count value={stats.previousReports} /> the 90 days before
          </>
        )}
      </p>
      {selected && type && (
        <p className={styles.level}>
          <span className={styles.levelDot} data-level={selected.level} aria-hidden="true" />
          Failure level: <strong>{LEVEL_TEXT[selected.level]}</strong>
          {selected.stats.failureIndex !== null && (
            <> ({selected.stats.failureIndex.toFixed(1)} times a typical {type.one.toLowerCase()})</>
          )}
        </p>
      )}

      <section className={styles.section}>
        <h3 className={styles.sectionTitle}>What went wrong</h3>
        <FailureBars items={topFailures(stats.byFailureType, 5)} />
      </section>

      <section className={styles.section}>
        <h3 className={styles.sectionTitle}>Who reported</h3>
        <WhoReported data={who} />
      </section>

      {areaFacilities && (
        <section className={styles.section}>
          <h3 className={styles.sectionTitle}>Facilities here, highest failure level first</h3>
          <FacilityList facilities={areaFacilities} basePath={basePath} showProvince={showProvince} />
        </section>
      )}

      <p className={styles.privacy}>
        No individual reports, quotes or contact details in this view. Caseworkers handle those.
      </p>
      <a href="/analyst/export" className={styles.secondary} download>
        Download aggregate CSV
      </a>
    </aside>
  );
}
