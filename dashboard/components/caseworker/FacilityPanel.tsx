import Link from "next/link";
import type { MapFacility, Pattern, ScopeStats } from "@/lib/aggregate.ts";
import { topFailures } from "@/lib/aggregate.ts";
import type { Intervention } from "@/lib/schema.ts";
import type { ConsentedQuote } from "@/lib/server/tier1.ts";
import type { Tier2Only } from "@/lib/tier2Only.ts";
import { FACILITY_TYPE_LABELS, FAILURE_LABELS, LANGUAGE_LABELS, PROVINCE_LABELS } from "@/lib/labels.ts";
import { Count } from "../shared/Count";
import { FailureBars } from "../shared/FailureBars";
import { FacilityList } from "../shared/FacilityList";
import { LEVEL_TEXT } from "../shared/levels";
import styles from "./FacilityPanel.module.css";

const TREND_TEXT = { up: "up from", down: "down from", same: "about the same as" } as const;

const INTERVENTION_TEXT: Record<Intervention["kind"], string> = {
  training: "GRIT training",
  complaint_filed: "Complaint filed",
  litigation: "Litigation",
  policy_change: "Policy change",
  meeting: "Meeting",
};

function formatDate(iso: string): string {
  return new Date(`${iso}T12:00:00+02:00`).toLocaleDateString("en-ZA", { day: "numeric", month: "long", year: "numeric" });
}

function TrendLine({ stats }: { stats: ScopeStats }) {
  return (
    <p className={styles.sub}>
      <Count value={stats.reports} /> reports in the last 90 days
      {stats.trend && (
        <>
          , {TREND_TEXT[stats.trend]} <Count value={stats.previousReports} /> the 90 days before
        </>
      )}
    </p>
  );
}

export type PanelProps =
  | {
      kind: "facility";
      facility: Tier2Only<MapFacility>;
      stats: ScopeStats;
      pattern: Pattern | null;
      quote: ConsentedQuote | null | "withheld";
      interventions: Intervention[];
    }
  | {
      kind: "area";
      title: string;
      stats: ScopeStats;
      facilities: Tier2Only<MapFacility>[];
      showProvince: boolean;
      basePath: string;
    };

export function FacilityPanel(props: PanelProps) {
  if (props.kind === "area") {
    return (
      <aside className={styles.panel} aria-labelledby="panel-title">
        <p className={styles.kicker}>{props.showProvince ? "Nationwide" : "Province"}</p>
        <h2 id="panel-title" className={styles.title}>
          {props.title}
        </h2>
        <TrendLine stats={props.stats} />

        <section className={styles.section}>
          <h3 className={styles.sectionTitle}>What went wrong</h3>
          <FailureBars items={topFailures(props.stats.byFailureType, 5)} />
        </section>

        <section className={styles.section}>
          <h3 className={styles.sectionTitle}>Facilities here, highest failure level first</h3>
          <FacilityList facilities={props.facilities} basePath={props.basePath} showProvince={props.showProvince} />
        </section>
      </aside>
    );
  }

  const { facility: f, stats, pattern, quote, interventions } = props;
  const type = FACILITY_TYPE_LABELS[f.site.type];
  const lastIntervention = interventions.at(-1);

  return (
    <aside className={styles.panel} aria-labelledby="panel-title">
      <p className={styles.kicker}>Selected facility · {type.one}</p>
      <h2 id="panel-title" className={styles.title}>
        {f.site.name} · {PROVINCE_LABELS[f.site.province]}
      </h2>
      <TrendLine stats={stats} />
      <p className={styles.level}>
        <span className={styles.levelDot} data-level={f.level} aria-hidden="true" />
        Failure level: <strong>{LEVEL_TEXT[f.level]}</strong>
        {f.stats.failureIndex !== null && <> ({f.stats.failureIndex.toFixed(1)} times a typical {type.one.toLowerCase()})</>}
      </p>

      {pattern && (
        <section className={styles.pattern}>
          <h3 className={styles.sectionTitle}>Pattern spotted</h3>
          <p className={styles.patternText}>
            &ldquo;{FAILURE_LABELS[pattern.failure]}&rdquo; came up in <Count value={pattern.count} /> of the last{" "}
            <Count value={pattern.total} /> reports here ({pattern.weeks} weeks).
            {pattern.mostlyLanguage && <> Most of these were made in {LANGUAGE_LABELS[pattern.mostlyLanguage]}.</>}
            {pattern.mostlyForeign && <> Most came from foreign nationals.</>}
          </p>
          <p className={styles.caveat}>
            Found by a simple rule for this demo. In the real tool the AI flags patterns and a caseworker checks them.
          </p>
        </section>
      )}

      <section className={styles.section}>
        <h3 className={styles.sectionTitle}>What went wrong</h3>
        <FailureBars items={topFailures(stats.byFailureType, 5)} />
      </section>

      <section className={styles.section}>
        <h3 className={styles.sectionTitle}>In their words (redacted)</h3>
        {quote === "withheld" ? (
          <p className={styles.muted}>
            Hidden. This facility has fewer than 5 reports, so a quote could identify the person who shared it.
          </p>
        ) : quote ? (
          <figure className={styles.quote}>
            <blockquote>&ldquo;{quote.text}&rdquo;</blockquote>
            <figcaption>
              {quote.language === "en" ? "Written in English" : `Translated from ${LANGUAGE_LABELS[quote.language]}`} · week{" "}
              {quote.isoWeek.split("-W")[1]}
            </figcaption>
          </figure>
        ) : (
          <p className={styles.muted}>No one has agreed to share a quote for this facility yet.</p>
        )}
      </section>

      <dl className={styles.facts}>
        <div>
          <dt>Agreed to litigation use</dt>
          <dd>
            <Count value={stats.litigationConsented} />
          </dd>
        </div>
        <div>
          <dt>Last GRIT action here</dt>
          <dd>
            {lastIntervention
              ? `${INTERVENTION_TEXT[lastIntervention.kind]}, ${formatDate(lastIntervention.date)}`
              : "None yet"}
          </dd>
        </div>
      </dl>

      <Link href={`/caseworker/evidence/${f.site.id}`} className={styles.primary}>
        Open evidence pack
      </Link>
    </aside>
  );
}
