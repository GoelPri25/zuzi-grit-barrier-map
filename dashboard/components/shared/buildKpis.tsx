import type { MapFacility, ScopeStats } from "@/lib/aggregate.ts";
import { topFailures } from "@/lib/aggregate.ts";
import type { Tier2Only } from "@/lib/tier2Only.ts";
import { FACILITY_TYPE_LABELS, FAILURE_LABELS } from "@/lib/labels.ts";
import { Count } from "./Count";
import type { Kpi } from "./KpiRow";
import { LEVEL_TEXT } from "./levels";

/** KPI row for an area. Tier 2 only, every count through <Count>, no counts of facilities. */
export function buildKpis(stats: ScopeStats, facilities: Tier2Only<MapFacility>[], areaName: string): Kpi[] {
  const top = topFailures(stats.byFailureType, 1)[0];
  const worst = facilities
    .filter((f) => f.stats.failureIndex !== null)
    .sort((a, b) => (b.stats.failureIndex ?? 0) - (a.stats.failureIndex ?? 0))[0];

  return [
    {
      label: "Reports received",
      value: <Count value={stats.reports} />,
      note: `Last 90 days · ${areaName}`,
    },
    {
      label: "Highest failure level",
      value: worst ? worst.site.name : "None rated yet",
      note: worst ? (
        <>
          {LEVEL_TEXT[worst.level]}, {worst.stats.failureIndex?.toFixed(1)} times a typical{" "}
          {FACILITY_TYPE_LABELS[worst.site.type].one.toLowerCase()}
        </>
      ) : (
        "Needs 5 or more reports to rate a facility"
      ),
    },
    {
      label: "Most common failure",
      value: top && top.count !== "<5" ? FAILURE_LABELS[top.type] : "Not enough reports",
      note:
        top && top.count !== "<5" ? (
          <>
            In <Count value={top.count} /> reports in {areaName}
          </>
        ) : (
          "Shown once a failure has 5 or more reports"
        ),
    },
    {
      label: "Agreed to litigation use",
      value: <Count value={stats.litigationConsented} />,
      note: "Reports that could support a legal case",
    },
  ];
}
