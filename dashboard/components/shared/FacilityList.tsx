import Link from "next/link";
import type { MapFacility } from "@/lib/aggregate.ts";
import type { Tier2Only } from "@/lib/tier2Only.ts";
import { PROVINCE_LABELS } from "@/lib/labels.ts";
import { Count } from "./Count";
import { LEVEL_TEXT } from "./levels";
import styles from "./FacilityList.module.css";

/** Facilities in the current area, highest failure index first. Also a keyboard-friendly way in. */
export function FacilityList({
  facilities,
  basePath,
  showProvince,
}: {
  facilities: Tier2Only<MapFacility>[];
  basePath: string;
  showProvince: boolean;
}) {
  const sorted = facilities
    .filter((f) => f.stats.reports !== 0)
    .sort((a, b) => (b.stats.failureIndex ?? -1) - (a.stats.failureIndex ?? -1))
    .slice(0, 8);
  if (sorted.length === 0) return <p className={styles.empty}>No facilities with reports here in this period.</p>;
  return (
    <ul className={styles.list}>
      {sorted.map((f) => (
        <li key={f.site.id}>
          <Link href={`${basePath}?facility=${f.site.id}`} scroll={false} className={styles.link}>
            <span className={styles.dot} data-level={f.level} aria-hidden="true" />
            <span className={styles.name}>
              {f.site.name}
              {showProvince && <span className={styles.meta}> · {PROVINCE_LABELS[f.site.province]}</span>}
            </span>
            <span className={styles.meta}>
              {LEVEL_TEXT[f.level]} · <Count value={f.stats.reports} /> reports
            </span>
          </Link>
        </li>
      ))}
    </ul>
  );
}
