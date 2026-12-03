"use client";

import { usePathname, useRouter } from "next/navigation";
import { COUNTRIES, PROVINCE_COUNTRY, PROVINCES, type Country, type Province } from "@/lib/schema.ts";
import { COUNTRY_LABELS, PROVINCE_LABELS } from "@/lib/labels.ts";
import styles from "./ScopeBar.module.css";

/** Country picker plus the provinces of that country. */
export function ProvinceSelect({ country, value }: { country: Country; value: Province | null }) {
  const router = useRouter();
  const pathname = usePathname();
  const go = (query: string) => router.push(`${pathname}?${query}`, { scroll: false });
  return (
    <>
      <label className={styles.field}>
        <span className={styles.fieldLabel}>Country</span>
        <select className={styles.select} value={country} onChange={(e) => go(`country=${e.target.value}`)}>
          {COUNTRIES.map((c) => (
            <option key={c} value={c}>
              {COUNTRY_LABELS[c]}
            </option>
          ))}
        </select>
      </label>
      <label className={styles.field}>
        <span className={styles.fieldLabel}>Province</span>
        <select
          className={styles.select}
          value={value ?? ""}
          onChange={(e) => go(e.target.value ? `province=${e.target.value}` : `country=${country}`)}
        >
          <option value="">All provinces</option>
          {PROVINCES.filter((p) => PROVINCE_COUNTRY[p] === country).map((p) => (
            <option key={p} value={p}>
              {PROVINCE_LABELS[p]}
            </option>
          ))}
        </select>
      </label>
    </>
  );
}
