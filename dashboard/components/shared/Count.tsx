import type { SafeCount } from "@/lib/schema.ts";

/**
 * The only way the UI prints a count. It accepts SafeCount, which comes from
 * safeCount() or FacilityStats, so small numbers always show as "<5".
 */
export function Count({ value }: { value: SafeCount }) {
  if (value === "<5") {
    return (
      <span>
        <span aria-hidden="true">&lt;5</span>
        <span className="visually-hidden">fewer than 5</span>
      </span>
    );
  }
  return <span>{value.toLocaleString("en-ZA")}</span>;
}

export function countText(value: SafeCount): string {
  return value === "<5" ? "fewer than 5" : value.toLocaleString("en-ZA");
}
