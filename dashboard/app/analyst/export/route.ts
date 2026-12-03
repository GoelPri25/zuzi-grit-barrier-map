import { FAILURE_TYPES } from "@/lib/schema.ts";
import { buildMapFacilities, currentPeriod } from "@/lib/aggregate.ts";
import { demoNow, SHOW_SAMPLE } from "@/lib/demoClock.ts";
import { syncLive } from "@/lib/server/live.ts";
import { loadAnalytics, loadFacilities } from "@/lib/server/tier2.ts";

/**
 * Aggregate CSV for analysts: one row per facility, built from FacilityStats.
 * Every count is already a SafeCount, so small numbers export as "<5".
 */
export async function GET() {
  await syncLive();
  const period = currentPeriod(demoNow());
  const rows = buildMapFacilities(loadAnalytics(), loadFacilities(), period);
  const header = [
    "data",
    "facility_code",
    "facility_type",
    "province",
    "start_week",
    "end_week",
    "reports",
    "failure_index",
    "litigation_consented",
    ...FAILURE_TYPES,
  ];
  const lines = rows.map((f) =>
    [
      SHOW_SAMPLE ? "synthetic sample" : "live",
      f.site.name,
      f.site.type,
      f.site.province,
      f.stats.periodStartWeek,
      f.stats.periodEndWeek,
      f.stats.reports,
      f.stats.failureIndex === null ? "" : f.stats.failureIndex.toFixed(2),
      f.stats.litigationConsented,
      ...FAILURE_TYPES.map((t) => f.stats.byFailureType[t] ?? 0),
    ]
      .map((v) => `"${String(v).replaceAll('"', '""')}"`)
      .join(","),
  );
  return new Response([header.join(","), ...lines].join("\n") + "\n", {
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="grit-aggregates-${period.endWeek}.csv"`,
    },
  });
}
