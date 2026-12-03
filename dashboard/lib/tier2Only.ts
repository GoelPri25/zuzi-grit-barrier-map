import type { AnalyticsRecord, RawReport } from "./schema.ts";

/**
 * Fields that exist on RawReport but not on AnalyticsRecord: free text,
 * contact details, exact timestamps, case handling and so on.
 */
export type Tier1OnlyKey = Exclude<keyof RawReport, keyof AnalyticsRecord>;

/**
 * Marks a type as safe for the analyst view and the map. Any value that
 * carries a Tier 1 field (for example a RawReport, or an object spread from
 * one) fails to type-check, because those keys are typed as `never`.
 *
 * Analyst components and the map accept only Tier2Only<...> props.
 */
export type Tier2Only<T> = T & { [K in Tier1OnlyKey]?: never };
