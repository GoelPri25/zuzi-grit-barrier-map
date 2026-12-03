import { LANGUAGE_LABELS } from "@/lib/labels.ts";
import { safeCount, type Language } from "@/lib/schema.ts";
import type { Dist, PatternMeta, Patterns, Week } from "@/lib/server/patterns.ts";
import { Count } from "../shared/Count";
import styles from "./Patterns.module.css";

/**
 * The pattern cards from the earlier Zuzi dashboard: heatmap, barriers, hotspots, similar complaints,
 * new issues, weekly trends, outcome, who reported, needs, staff roles and languages.
 * Aggregates only. Any count under 5 shows as "<5" and its share is not drawn.
 */

interface Props {
  p: Patterns;
  meta: PatternMeta;
  cellHref: (city: string, service: string) => string;
}

const HEAT = [1, 2, 3, 4, 5, 6, 7].map((i) => `var(--color-heat-${i})`);
const heat = (pct: number) => {
  const i = Math.min(6, Math.floor((pct / 100) * 7));
  return { background: HEAT[i], color: i >= 3 ? "#ffffff" : "#1b1b1a" };
};
const svcLabel = (meta: PatternMeta, k: string) => (meta.services[k] ?? k).replace(/ \(.*\)/, "");
const barLabel = (meta: PatternMeta, k: string | null | undefined) => (k ? (meta.barriers[k] ?? k) : "");

function Bars({ items, total, empty }: { items: { label: string; count: number }[]; total: number; empty?: string }) {
  if (items.length === 0) return <p className={styles.empty}>{empty ?? "Not enough data."}</p>;
  return (
    <div>
      {items.map((x) => {
        const c = safeCount(x.count);
        const pct = total ? Math.round((100 * x.count) / total) : 0;
        return (
          <div key={x.label} className={styles.hbar} title={c === "<5" ? `${x.label}: fewer than 5 reports` : `${x.label}: ${x.count} reports (${pct}%)`}>
            <span>{x.label}</span>
            <span className={styles.track}>
              {c === "<5" ? <span className={styles.fillHidden} /> : <span className={styles.fill} style={{ width: `${pct}%` }} />}
            </span>
            <span className={styles.num}>{c === "<5" ? <Count value={c} /> : `${pct}%`}</span>
          </div>
        );
      })}
    </div>
  );
}

const dist = (d: Dist[]) => d.map((x) => ({ label: x.label, count: x.count }));

function WeeklyBars({ weeks }: { weeks: Week[] }) {
  const W = 560, H = 180, P = { l: 30, r: 6, t: 10, b: 22 };
  const iw = W - P.l - P.r, ih = H - P.t - P.b;
  const max = Math.max(4, ...weeks.map((w) => w.n));
  const nice = Math.ceil(max / 4) * 4;
  const bw = iw / weeks.length, gap = 6;
  const y = (v: number) => P.t + ih - (v / nice) * ih;
  return (
    <svg className={styles.chart} viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Reports per week, last 12 weeks">
      <defs>
        <pattern id="hatch" width="5" height="5" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <rect width="5" height="5" fill="var(--color-panel)" />
          <rect width="2" height="5" fill="var(--color-muted)" />
        </pattern>
      </defs>
      {[0, 1, 2, 3, 4].map((i) => {
        const v = (nice * i) / 4;
        return (
          <g key={i}>
            <line className={styles.gridLine} x1={P.l} x2={W - P.r} y1={y(v)} y2={y(v)} />
            <text x={P.l - 6} y={y(v) + 4} textAnchor="end">{v}</text>
          </g>
        );
      })}
      {weeks.map((w, i) => {
        const x = P.l + i * bw + gap / 2, wd = bw - gap;
        const small = w.n > 0 && w.n < 5;
        const h = small ? Math.max(ih * 0.12, 8) : ih - (y(w.n) - P.t);
        const label = small ? "fewer than 5 reports" : `${w.n} reports`;
        return (
          <g key={w.week}>
            {w.n > 0 && <rect className={small ? styles.barHidden : styles.bar} x={x} y={P.t + ih - h} width={wd} height={h} rx={3} />}
            <rect className={styles.hit} x={P.l + i * bw} y={P.t} width={bw} height={ih}>
              <title>{`Week of ${w.week}: ${label}`}</title>
            </rect>
            {i % 2 === 0 && <text x={x + wd / 2} y={H - 6} textAnchor="middle">{w.week.slice(5)}</text>}
          </g>
        );
      })}
      <line className={styles.baseLine} x1={P.l} x2={W - P.r} y1={P.t + ih} y2={P.t + ih} />
    </svg>
  );
}

function WeeklyFailLine({ weeks }: { weeks: Week[] }) {
  const W = 560, H = 180, P = { l: 38, r: 10, t: 10, b: 22 };
  const iw = W - P.l - P.r, ih = H - P.t - P.b;
  const step = iw / Math.max(1, weeks.length - 1);
  const y = (v: number) => P.t + ih - (v / 100) * ih;
  const x = (i: number) => P.l + i * step;
  const pts = weeks.map((w, i) => (w.n >= 5 ? { x: x(i), y: y(w.fail_pct), w } : null)).filter((p) => p !== null);
  return (
    <svg className={styles.chart} viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Share of reports with no help or gave up, per week">
      {[0, 25, 50, 75, 100].map((v) => (
        <g key={v}>
          <line className={styles.gridLine} x1={P.l} x2={W - P.r} y1={y(v)} y2={y(v)} />
          <text x={P.l - 6} y={y(v) + 4} textAnchor="end">{v}%</text>
        </g>
      ))}
      {pts.length > 1 && <polyline className={styles.line} points={pts.map((p) => `${p.x},${p.y}`).join(" ")} />}
      {pts.map((p) => (
        <circle key={p.w.week} className={styles.dot} cx={p.x} cy={p.y} r={4} />
      ))}
      {weeks.map((w, i) => (
        <g key={w.week}>
          <rect className={styles.hit} x={x(i) - step / 2} y={P.t} width={step} height={ih}>
            <title>{`Week of ${w.week}: ${w.n === 0 ? "no reports" : w.n < 5 ? "fewer than 5 reports, hidden" : `${w.fail_pct}% of ${w.n} reports`}`}</title>
          </rect>
          {i % 2 === 0 && <text x={x(i)} y={H - 6} textAnchor="middle">{w.week.slice(5)}</text>}
        </g>
      ))}
      <line className={styles.baseLine} x1={P.l} x2={W - P.r} y1={P.t + ih} y2={P.t + ih} />
    </svg>
  );
}

export function PatternCards({ p, meta, cellHref }: Props) {
  const services = p.services;
  return (
    <>
      {/* Heatmap */}
      <section className={`${styles.card} ${styles.c8}`} aria-labelledby="heat-heading">
        <h2 id="heat-heading" className={styles.heading}>Where help fails: city × service</h2>
        <p className={styles.desc}>
          Share of reports where the person got no help or gave up. Darker = worse. Select a cell to drill in. Hatched =
          fewer than {p.minCell} reports, hidden to protect identities.
        </p>
        {p.heatmap.length === 0 ? (
          <p className={styles.empty}>No reports with a city yet.</p>
        ) : (
          <div className={styles.heatScroll}>
            <table className={styles.heat}>
              <thead>
                <tr>
                  <th />
                  {services.map((s) => (
                    <th key={s} scope="col">{svcLabel(meta, s)}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {p.heatmap.map((row) => (
                  <tr key={row.area}>
                    <th scope="row">{row.area}</th>
                    {services.map((s) => {
                      const c = row.cells.find((x) => x.service === s);
                      if (!c || !c.n) return <td key={s} />;
                      if (c.suppressed)
                        return (
                          <td key={s} className={styles.hidden} title={`${svcLabel(meta, s)} · ${row.area}: fewer than ${p.minCell} reports`}>
                            &lt;{p.minCell}
                          </td>
                        );
                      const pct = c.fail_pct ?? 0;
                      return (
                        <td key={s} style={heat(pct)}>
                          <a
                            className={styles.cellLink}
                            href={cellHref(row.area, s)}
                            title={`${svcLabel(meta, s)} · ${row.area} · ${c.n} reports · top barrier: ${barLabel(meta, c.top_barrier)}`}
                          >
                            {pct}%<small>n={c.n}</small>
                          </a>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className={styles.legend}>
          <span>0%</span>
          <span className={styles.ramp}>
            {HEAT.map((c) => (
              <span key={c} style={{ background: c }} />
            ))}
          </span>
          <span>100% no help / gave up</span>
          <span className={styles.swatch} /> <span>hidden (&lt;{p.minCell})</span>
        </div>
      </section>

      {/* Barriers */}
      <section className={`${styles.card} ${styles.c4}`} aria-labelledby="barriers-heading">
        <h2 id="barriers-heading" className={styles.heading}>Barriers reported</h2>
        <p className={styles.desc}>% of reports mentioning each barrier. One report can name several.</p>
        <Bars items={dist(p.barriers)} total={p.n} />
      </section>

      {/* Hotspots */}
      <section className={`${styles.card} ${styles.c6}`} aria-labelledby="hot-heading">
        <h2 id="hot-heading" className={styles.heading}>Hotspots</h2>
        <p className={styles.desc}>
          Places that are clearly worse than everywhere else (statistical test: z ≥ 2, at least {p.minCell} reports). These
          are where advocacy will have most effect.
        </p>
        {p.hotspots.length === 0 ? (
          <p className={styles.empty}>No hotspots in this selection yet.</p>
        ) : (
          p.hotspots.slice(0, 7).map((h) => (
            <div key={`${h.kind}-${h.service}-${h.area}-${h.label}`} className={styles.hot}>
              <div className={styles.hotTitle}>
                <b>{svcLabel(meta, h.service)} · {h.area}</b>
                <span className={`${styles.sev} ${h.z >= 8 ? styles.sevSevere : ""}`}>{h.z >= 8 ? "▲▲ Severe" : "▲ Elevated"}</span>
              </div>
              <div className={styles.what}>{h.label}</div>
              <div className={styles.cmp}>
                <span>Here</span>
                <span><span className={styles.cmpBar} style={{ width: `${h.pct}%` }} /></span>
                <span>{h.pct}%</span>
              </div>
              <div className={styles.cmp}>
                <span>Everywhere</span>
                <span><span className={`${styles.cmpBar} ${styles.cmpBase}`} style={{ width: `${h.baseline_pct}%` }} /></span>
                <span>{h.baseline_pct}%</span>
              </div>
              <p className={styles.desc}>{h.count} of {h.n} reports · z = {h.z}</p>
            </div>
          ))
        )}
      </section>

      {/* Similar complaints + new issues */}
      <section className={`${styles.card} ${styles.c6}`} aria-labelledby="similar-heading">
        <h2 id="similar-heading" className={styles.heading}>Similar complaints</h2>
        <p className={styles.desc}>Reports about the same place and the same problem, grouped automatically. A pattern, not a one-off.</p>
        {p.clusters.length === 0 ? (
          <p className={styles.empty}>No groups of {p.minCell} or more yet.</p>
        ) : (
          p.clusters.slice(0, 7).map((c) => (
            <div key={`${c.where}-${c.barrier}`} className={styles.cl}>
              <div className={styles.clN}>{c.count}×</div>
              <div>
                <b>{barLabel(meta, c.barrier)}</b> at {c.where}
                <div><span className={styles.tag}>{c.fail_pct}% no help / gave up</span></div>
              </div>
            </div>
          ))
        )}
        <h3 className={styles.subheading}>New issues not on our list</h3>
        <p className={styles.desc}>“Other” answers that the AI grouped into themes. Consider adding them as a category.</p>
        {p.themes.length === 0 ? (
          <p className={styles.empty}>None yet.</p>
        ) : (
          p.themes.map((t) => (
            <div key={t.theme} className={styles.cl}>
              <div className={styles.clN}><Count value={safeCount(t.count)} />×</div>
              <div><span className={`${styles.tag} ${styles.newTag}`}>new</span> <b>{t.theme}</b></div>
            </div>
          ))
        )}
      </section>

      {/* Trends */}
      <section className={`${styles.card} ${styles.c6}`} aria-labelledby="weekly-heading">
        <h2 id="weekly-heading" className={styles.heading}>Reports per week</h2>
        <p className={styles.desc}>Last 12 weeks. Hover a bar for the number. Hatched = fewer than 5.</p>
        <WeeklyBars weeks={p.trend} />
      </section>
      <section className={`${styles.card} ${styles.c6}`} aria-labelledby="failweek-heading">
        <h2 id="failweek-heading" className={styles.heading}>Got no help or gave up, per week</h2>
        <p className={styles.desc}>Share of that week&apos;s reports. Weeks with fewer than 5 reports are skipped.</p>
        <WeeklyFailLine weeks={p.trend} />
      </section>

      {/* Outcome / who / needs / staff + languages */}
      <section className={`${styles.card} ${styles.c4}`} aria-labelledby="outcome-heading">
        <h2 id="outcome-heading" className={styles.heading}>Outcome</h2>
        <p className={styles.desc}>What happened in the end.</p>
        <Bars items={dist(p.outcomes)} total={p.n} />
      </section>
      <section className={`${styles.card} ${styles.c4}`} aria-labelledby="who-heading">
        <h2 id="who-heading" className={styles.heading}>Who reported</h2>
        <p className={styles.desc}>Survivors themselves, people helping them, or witnesses at a service.</p>
        <Bars items={dist(p.reporters)} total={p.n} />
      </section>
      <section className={`${styles.card} ${styles.c4}`} aria-labelledby="needs-heading">
        <h2 id="needs-heading" className={styles.heading}>What they want to happen next</h2>
        <p className={styles.desc}>Optional question at the end of each conversation.</p>
        <Bars items={dist(p.needs.slice(0, 7))} total={p.n} />
      </section>
      <section className={`${styles.card} ${styles.c4}`} aria-labelledby="staff-heading">
        <h2 id="staff-heading" className={styles.heading}>Who they spoke to, when it failed</h2>
        <p className={styles.desc}>Roles only, never names. Shown once a role has 5 or more failed cases.</p>
        <Bars items={p.staffFail} total={p.staffFail.reduce((a, b) => a + b.count, 0)} />
        <h3 className={styles.subheading}>Languages</h3>
        <p className={styles.desc}>People wrote in their own language.</p>
        <div>
          {p.langs.map((l) => (
            <span key={l.key} className={styles.tag}>
              {LANGUAGE_LABELS[l.key as Language] ?? l.key} · <Count value={safeCount(l.count)} />
            </span>
          ))}
        </div>
      </section>
    </>
  );
}
