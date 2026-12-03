"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import styles from "./Patterns.module.css";

interface Props {
  cities: string[];
  services: [string, string][];
  barriers: [string, string][];
  exportHref: string;
}

export const PERIODS: [string, string][] = [
  ["0", "All time"],
  ["7", "Last 7 days"],
  ["30", "Last 30 days"],
  ["90", "Last 90 days"],
];

/** City, service, barrier and period filters. Country and province come from the scope bar above. */
export function PatternFilters({ cities, services, barriers, exportHref }: Props) {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();

  const set = (key: string, value: string) => {
    const q = new URLSearchParams(params.toString());
    if (value && value !== "0") q.set(key, value);
    else q.delete(key);
    router.push(`${pathname}?${q}`, { scroll: false });
  };
  const reset = () => {
    const q = new URLSearchParams();
    for (const k of ["country", "province"]) {
      const v = params.get(k);
      if (v) q.set(k, v);
    }
    router.push(`${pathname}?${q}`, { scroll: false });
  };

  const select = (key: string, label: string, all: string, options: [string, string][]) => (
    <label className={styles.field}>
      <span className={styles.fieldLabel}>{label}</span>
      <select className={styles.select} value={params.get(key) ?? (key === "days" ? "0" : "")} onChange={(e) => set(key, e.target.value)}>
        {all && <option value="">{all}</option>}
        {options.map(([v, l]) => (
          <option key={v} value={v}>
            {l}
          </option>
        ))}
      </select>
    </label>
  );

  return (
    <div className={styles.filters}>
      {select("city", "City", "All cities", cities.map((c) => [c, c]))}
      {select("service", "Service", "All services", services)}
      {select("barrier", "What went wrong", "All barriers", barriers)}
      {select("days", "Period", "", PERIODS)}
      <button type="button" className={styles.button} onClick={reset}>
        Reset
      </button>
      <a href={exportHref} className={styles.button} download>
        Download aggregate CSV
      </a>
      <span className={styles.privacy}>🔒 Groups under 5 reports are hidden</span>
    </div>
  );
}
