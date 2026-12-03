import Link from "next/link";
import { notFound } from "next/navigation";
import { buildMapFacilities, currentPeriod, scopeStats, topFailures } from "@/lib/aggregate.ts";
import { demoNow, SHOW_SAMPLE } from "@/lib/demoClock.ts";
import { FACILITY_TYPE_LABELS, FAILURE_LABELS, LANGUAGE_LABELS, PROVINCE_LABELS } from "@/lib/labels.ts";
import { evidenceQuotes } from "@/lib/server/tier1.ts";
import { syncLive } from "@/lib/server/live.ts";
import { loadAnalytics, loadFacilities, loadInterventions } from "@/lib/server/tier2.ts";
import { Count } from "@/components/shared/Count";
import { LEVEL_TEXT } from "@/components/shared/levels";
import { PrintButton } from "./PrintButton";
import styles from "./evidence.module.css";

const KIND_TEXT = {
  training: "GRIT training",
  complaint_filed: "Complaint filed",
  litigation: "Litigation",
  policy_change: "Policy change",
  meeting: "Meeting",
} as const;

interface Props {
  params: Promise<{ facilityId: string }>;
}

/**
 * Evidence pack for one facility. Aggregates come from Tier 2. Quotes come
 * from Tier 1 but only where the survivor agreed to both quoting and
 * litigation use. No report IDs, contact details, exact dates or original text.
 */
export default async function EvidencePack({ params }: Props) {
  const { facilityId } = await params;
  await syncLive();
  const facilities = loadFacilities();
  const site = facilities.find((f) => f.id === facilityId);
  if (!site) notFound();

  const records = loadAnalytics();
  const period = currentPeriod(demoNow());
  const mapFacility = buildMapFacilities(records, facilities, period).find((f) => f.site.id === facilityId);
  const stats = scopeStats(records, demoNow(), (r) => r.facilityId === facilityId);
  // Withheld at quiet facilities, where even a consented quote could identify someone.
  const quotes = stats.reports === "<5" ? null : evidenceQuotes(facilityId);
  const actions = loadInterventions()
    .filter((i) => i.facilityId === facilityId && i.date <= demoNow().toISOString().slice(0, 10))
    .sort((a, b) => a.date.localeCompare(b.date));
  const type = FACILITY_TYPE_LABELS[site.type];

  return (
    <main className={styles.page}>
      <div className={styles.toolbar}>
        <Link href={`/caseworker?facility=${facilityId}`} className={styles.back}>
          Back to the map
        </Link>
        <PrintButton />
      </div>

      <header className={styles.header}>
        {SHOW_SAMPLE && <p className={styles.badge}>Sample data. Not real reports.</p>}
        <h1 className={styles.title}>Evidence pack: {site.name}</h1>
        <p className={styles.sub}>
          {type.one} · {PROVINCE_LABELS[site.province]} · weeks {period.startWeek} to {period.endWeek}
        </p>
      </header>

      <section className={styles.section}>
        <h2>Summary</h2>
        <dl className={styles.facts}>
          <div>
            <dt>Reports in the last 90 days</dt>
            <dd><Count value={stats.reports} /></dd>
          </div>
          <div>
            <dt>The 90 days before</dt>
            <dd><Count value={stats.previousReports} /></dd>
          </div>
          <div>
            <dt>Failure level</dt>
            <dd>
              {mapFacility ? LEVEL_TEXT[mapFacility.level] : "Not rated"}
              {mapFacility?.stats.failureIndex != null &&
                ` (${mapFacility.stats.failureIndex.toFixed(1)} times a typical ${type.one.toLowerCase()})`}
            </dd>
          </div>
          <div>
            <dt>Agreed to litigation use</dt>
            <dd><Count value={stats.litigationConsented} /></dd>
          </div>
        </dl>
      </section>

      <section className={styles.section}>
        <h2>What went wrong</h2>
        <table className={styles.table}>
          <thead>
            <tr>
              <th scope="col">Failure</th>
              <th scope="col">Reports</th>
            </tr>
          </thead>
          <tbody>
            {topFailures(stats.byFailureType, 11).map((f) => (
              <tr key={f.type}>
                <td>{FAILURE_LABELS[f.type]}</td>
                <td><Count value={f.count} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className={styles.note}>One report can describe more than one failure. Counts under 5 show as &lt;5.</p>
      </section>

      <section className={styles.section}>
        <h2>In their words</h2>
        {quotes === null ? (
          <p>Hidden. This facility has fewer than 5 reports, so a quote could identify the person who shared it.</p>
        ) : quotes.length === 0 ? (
          <p>No survivor has agreed to both quoting and litigation use for this facility yet.</p>
        ) : (
          <ul className={styles.quotes}>
            {quotes.map((q, i) => (
              <li key={i}>
                <blockquote>&ldquo;{q.text}&rdquo;</blockquote>
                <p className={styles.note}>
                  {q.language === "en" ? "Written in English" : `Translated from ${LANGUAGE_LABELS[q.language]}`} · week{" "}
                  {q.isoWeek.split("-W")[1]}
                </p>
              </li>
            ))}
          </ul>
        )}
        <p className={styles.note}>
          Only quotes from survivors who agreed to both a redacted quote and litigation use. In the real tool, AI removes
          personal details and a caseworker checks every quote before it goes in a pack.
        </p>
      </section>

      <section className={styles.section}>
        <h2>What GRIT has done here</h2>
        {actions.length === 0 ? (
          <p>No recorded GRIT actions at this facility yet.</p>
        ) : (
          <ul className={styles.actions}>
            {actions.map((a) => (
              <li key={a.id}>
                <strong>{KIND_TEXT[a.kind]}</strong>, {a.date}
                {a.note && <>: {a.note}</>}
              </li>
            ))}
          </ul>
        )}
      </section>
    </main>
  );
}
