import { ActNowQueue } from "@/components/caseworker/ActNowQueue";
import { FacilityPanel, type PanelProps } from "@/components/caseworker/FacilityPanel";
import { AllReports } from "@/components/caseworker/AllReports";
import { LiveConversations } from "@/components/caseworker/LiveConversations";
import { buildKpis } from "@/components/shared/buildKpis";
import { FacilityMap } from "@/components/shared/FacilityMap";
import { Header } from "@/components/shared/Header";
import { KpiRow } from "@/components/shared/KpiRow";
import { MapLegend } from "@/components/shared/MapLegend";
import { ScopeBar } from "@/components/shared/ScopeBar";
import { buildMapFacilities, currentPeriod, scopeStats, spotPattern } from "@/lib/aggregate.ts";
import { demoNow } from "@/lib/demoClock.ts";
import { COUNTRY_LABELS, PROVINCE_LABELS } from "@/lib/labels.ts";
import { inScope, parseScope } from "@/lib/scope.ts";
import { actNowQueue, latestQuote } from "@/lib/server/tier1.ts";
import { syncLive } from "@/lib/server/live.ts";
import { loadZuziReports, reportQuery } from "@/lib/server/zuziReports.ts";
import { loadAnalytics, loadFacilities, loadInterventions } from "@/lib/server/tier2.ts";
import styles from "../page.module.css";

const BASE = "/caseworker";

interface Props {
  searchParams: Promise<{ facility?: string; province?: string; country?: string }>;
}

export default async function CaseworkerPage({ searchParams }: Props) {
  await syncLive();
  const facilities = loadFacilities();
  const { facility, province, country } = parseScope(await searchParams, facilities);
  const records = loadAnalytics();
  const period = currentPeriod(demoNow());

  // Map, KPIs and panel aggregates read Tier 2 only, even here.
  const mapFacilities = buildMapFacilities(records, facilities, period);
  const inArea = mapFacilities.filter((f) => inScope(country, province)(f.site));
  const areaName = province ? PROVINCE_LABELS[province] : COUNTRY_LABELS[country];
  const areaStats = scopeStats(records, demoNow(), inScope(country, province));

  let panel: PanelProps;
  const selected = facility ? mapFacilities.find((f) => f.site.id === facility.id) : undefined;
  if (facility && selected) {
    const stats = scopeStats(records, demoNow(), (r) => r.facilityId === facility.id);
    panel = {
      kind: "facility",
      facility: selected,
      stats,
      pattern: spotPattern(records, facility.id, demoNow()),
      // Tier 1, caseworker only: one redacted quote the survivor agreed to share,
      // withheld when the facility has fewer than 5 reports.
      quote: stats.reports === "<5" ? "withheld" : latestQuote(facility.id),
      interventions: loadInterventions()
        .filter((i) => i.facilityId === facility.id && i.date <= demoNow().toISOString().slice(0, 10))
        .sort((a, b) => a.date.localeCompare(b.date)),
    };
  } else {
    panel = { kind: "area", title: areaName, stats: areaStats, facilities: inArea, showProvince: !province, basePath: BASE };
  }

  return (
    <>
      <Header role="caseworker" />
      <main className={styles.main}>
        <ScopeBar basePath={BASE} country={country} province={province} facility={facility} periodLabel={period.label} />
        <KpiRow items={buildKpis(areaStats, inArea, areaName)} />
        <div className={styles.caseworkerGrid}>
          <ActNowQueue
            items={actNowQueue(demoNow(), facilities.filter(inScope(country, null)), province)}
            scopeLabel={province ? PROVINCE_LABELS[province] : COUNTRY_LABELS[country]}
            basePath={BASE}
          />
          <div className={styles.mapColumn}>
            <FacilityMap facilities={mapFacilities} selectedId={facility?.id ?? null} province={province} country={country} />
            <MapLegend />
          </div>
          <FacilityPanel {...panel} />
        </div>
        <LiveConversations />
        <AllReports
          data={await loadZuziReports(country, province)}
          areaName={areaName}
          csvHref={`/api/zuzi-export?${reportQuery(country, province)}`}
        />
      </main>
    </>
  );
}
