import { KeyFindings } from "@/components/analyst/KeyFindings";
import { PatternCards } from "@/components/analyst/PatternCards";
import { PatternFilters } from "@/components/analyst/PatternFilters";
import { TrainingChart } from "@/components/analyst/TrainingChart";
import patternStyles from "@/components/analyst/Patterns.module.css";
import { Count } from "@/components/shared/Count";
import { Header } from "@/components/shared/Header";
import { KpiRow } from "@/components/shared/KpiRow";
import { ScopeBar } from "@/components/shared/ScopeBar";
import { trainingEffect } from "@/lib/aggregate.ts";
import { demoNow } from "@/lib/demoClock.ts";
import { COUNTRY_LABELS, PROVINCE_LABELS } from "@/lib/labels.ts";
import { safeCount } from "@/lib/schema.ts";
import { parseScope } from "@/lib/scope.ts";
// Analyst route: Tier 2, public data and Zuzi's aggregated patterns only. Never import lib/server/tier1.ts here
// (scripts/check-boundaries.ts fails the check if anyone does).
import { syncLive } from "@/lib/server/live.ts";
import { loadPatternMeta, loadPatterns, patternQuery, type PatternFilters as Filters } from "@/lib/server/patterns.ts";
import { loadAnalytics, loadFacilities, loadInterventions } from "@/lib/server/tier2.ts";
import styles from "../page.module.css";

const BASE = "/analyst";

interface Props {
  searchParams: Promise<{
    facility?: string;
    province?: string;
    country?: string;
    city?: string;
    service?: string;
    barrier?: string;
    days?: string;
  }>;
}

export default async function AnalystPage({ searchParams }: Props) {
  await syncLive();
  const sp = await searchParams;
  const facilities = loadFacilities();
  const { province, country } = parseScope({ province: sp.province, country: sp.country }, facilities);
  const areaName = province ? PROVINCE_LABELS[province] : COUNTRY_LABELS[country];

  const filters: Filters = {
    country,
    province,
    city: sp.city ?? "",
    service: sp.service ?? "",
    barrier: sp.barrier ?? "",
    days: [7, 30, 90].includes(Number(sp.days)) ? Number(sp.days) : 0,
  };
  const [p, meta, scopeOnly] = await Promise.all([
    loadPatterns(filters),
    loadPatternMeta(),
    filters.city || filters.service || filters.barrier ? loadPatterns({ ...filters, city: "", service: "", barrier: "" }) : null,
  ]);
  // Cities offered in the filter: those with reports in this country or province.
  const cities = [...new Set([...((scopeOnly ?? p)?.heatmap.map((r) => r.area) ?? []), ...(filters.city ? [filters.city] : [])])];

  // Links keep the current scope and filters, changing only what is named.
  const hrefWith = (changes: Record<string, string>) => {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries({ ...sp, ...changes })) if (v && k !== "facility") q.set(k, String(v));
    return `${BASE}?${q}`;
  };

  // Training chart (GRIT interventions), unchanged.
  const records = loadAnalytics();
  const trainings = loadInterventions().filter((i) => i.kind === "training");
  const effect = trainingEffect(records, trainings, demoNow());
  const nameOf = new Map(facilities.map((f) => [f.id, f.name]));

  const topBarrier = p?.barriers.find((b) => b.key !== "other");
  const shown = p ? safeCount(p.n) : 0;

  return (
    <>
      <Header role="analyst" />
      <main className={styles.main}>
        <ScopeBar basePath={BASE} country={country} province={province} facility={null} />
        {meta && (
          <PatternFilters
            cities={cities}
            services={Object.entries(meta.services).filter(([k]) => k !== "unknown").map(([k, v]) => [k, v.replace(/ \(.*\)/, "")])}
            barriers={Object.entries(meta.barriers)}
            exportHref="/analyst/export"
          />
        )}
        {!p || !meta ? (
          <p className={styles.placeholder}>Patterns come from the Zuzi server, which isn&apos;t reachable right now.</p>
        ) : (
          <>
            <KpiRow
              items={[
                { label: "Reports", value: <Count value={shown} />, note: `${p.areas} cities · ${p.services.length} services · ${areaName}` },
                {
                  label: "Got no help or gave up",
                  value: p.n >= 5 ? `${p.failPct}%` : "–",
                  note: p.n >= 5 ? "of all reports in this selection" : "Shown once there are 5 or more reports",
                },
                {
                  label: "Most reported barrier",
                  value: topBarrier && topBarrier.count >= 5 ? topBarrier.label : "Not enough reports",
                  note: topBarrier && topBarrier.count >= 5 ? `${topBarrier.pct}% of reports` : "Shown once a barrier has 5 or more reports",
                },
                { label: "Hotspots flagged", value: String(p.hotspots.length), note: "service + city clearly worse than elsewhere" },
              ]}
            />
            {p.n === 0 ? (
              <p className={styles.placeholder}>No reports match these filters.</p>
            ) : (
              <div className={patternStyles.grid}>
                <KeyFindings query={patternQuery(filters)} />
                <PatternCards p={p} meta={meta} cellHref={(city, service) => hrefWith({ city, service })} />
              </div>
            )}
          </>
        )}
        <div className={styles.cardsGrid}>
          <TrainingChart
            effect={effect}
            facilityNames={effect ? effect.facilityIds.map((id) => nameOf.get(id) ?? id) : []}
            fallbackNote={null}
          />
        </div>
      </main>
    </>
  );
}
