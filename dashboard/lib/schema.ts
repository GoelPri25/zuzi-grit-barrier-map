/**
 * GRIT accountability reporting: shared data schema
 * ---------------------------------------------------
 * One contract for the reporting flow (WhatsApp, USSD, Zuzi) and the dashboard.
 * No external dependencies. Plain TypeScript so it works in Next.js, Node or Deno.
 *
 * The big idea: data lives in TWO tiers.
 *
 *   1. RawReport        Sensitive. Encrypted at rest. Caseworkers only.
 *                       Holds free text, contact details, exact timestamps.
 *   2. AnalyticsRecord  Derived from RawReport. No free text, no contact info,
 *                       dates rounded to ISO week. This is all the analyst
 *                       dashboard and the map ever read.
 *
 * We map FACILITIES (public places), never the survivor's location.
 */

// ---------------------------------------------------------------------------
// Enums / taxonomies
// ---------------------------------------------------------------------------

export const CHANNELS = [
  "whatsapp",
  "ussd",
  "voice_note",
  "zuzi",
  "assisted",
] as const;
export type Channel = (typeof CHANNELS)[number];
// "assisted" = a GRIT worker or partner filled it in with the survivor.

export const FACILITY_TYPES = [
  "police_station",
  "clinic",
  "hospital",
  "thuthuzela_care_centre",
  "court",
  "ngo",
  "social_development_office",
  "other",
] as const;
export type FacilityType = (typeof FACILITY_TYPES)[number];

/** What went wrong. A report can have more than one. Keep this list short so USSD menus stay usable. */
export const FAILURE_TYPES = [
  "told_to_return_later", // "come back tomorrow"
  "refused_to_open_docket",
  "no_forensic_kit_or_examiner",
  "refused_pep_or_arv",
  "refused_maternal_care",
  "refused_due_to_documents_or_nationality",
  "victim_blaming_or_disbelief",
  "no_interpreter_or_accessibility",
  "privacy_breach", // e.g. case discussed in front of others
  "asked_for_payment",
  "other",
] as const;
export type FailureType = (typeof FAILURE_TYPES)[number];

/** What the survivor wants to happen next. Drives the "Act now" queue. */
export const NEXT_STEPS = [
  "forensic_exam",
  "pep_or_medical_care",
  "open_a_case",
  "talk_to_someone",
  "legal_help",
  "make_a_complaint",
  "just_record_it",
] as const;
export type NextStep = (typeof NEXT_STEPS)[number];

/** Languages the flow supports. ISO 639-1 where it exists. */
export const LANGUAGES = [
  "en",
  "zu",
  "xh",
  "af",
  "st",
  "tn",
  "nso",
  "ts",
  "ss",
  "ve",
  "nr",
  "sasl",
  "nl",
  "other",
] as const;
export type Language = (typeof LANGUAGES)[number];
// "sasl" = South African Sign Language (video or assisted report).

export const ACCESS_NEEDS = [
  "audio_only",
  "sign_language",
  "low_literacy_mode",
  "screen_reader",
  "none",
] as const;
export type AccessNeed = (typeof ACCESS_NEEDS)[number];

/** Optional, self-reported, only ever used in aggregate. Never required to submit. */
export const NATIONALITY_GROUPS = [
  "sa_citizen",
  "foreign_national",
  "prefer_not_to_say",
] as const;
export type NationalityGroup = (typeof NATIONALITY_GROUPS)[number];

/** How long ago the incident happened, as the survivor reports it. Buckets, not exact times. */
export const TIME_SINCE_INCIDENT = [
  "under_24h",
  "24_to_72h",
  "3_to_7_days",
  "over_a_week",
  "unknown",
] as const;
export type TimeSinceIncident = (typeof TIME_SINCE_INCIDENT)[number];

export const CASE_STATUSES = [
  "new",
  "assigned",
  "contacted",
  "resolved",
  "closed_no_contact",
] as const;
export type CaseStatus = (typeof CASE_STATUSES)[number];

// ---------------------------------------------------------------------------
// Facilities (public reference data)
// ---------------------------------------------------------------------------

export interface Facility {
  id: string; // stable internal id, e.g. "saps-0142"
  name: string; // public name of the station / clinic / court
  type: FacilityType;
  province: Province;
  district?: string;
  sapsPrecinctCode?: string; // lets us join with official SAPS crime stats
  lat: number; // facility location (public), never the survivor's
  lng: number;
  aliases?: string[]; // local names people actually use, helps AI matching
}

export const PROVINCES = [
  "eastern_cape",
  "free_state",
  "gauteng",
  "kwazulu_natal",
  "limpopo",
  "mpumalanga",
  "north_west",
  "northern_cape",
  "western_cape",
  // Netherlands (Zuzi also runs there)
  "noord_holland",
  "zuid_holland",
  "utrecht",
  "noord_brabant",
] as const;
export type Province = (typeof PROVINCES)[number];

export const COUNTRIES = ["za", "nl"] as const;
export type Country = (typeof COUNTRIES)[number];

export const PROVINCE_COUNTRY: Record<Province, Country> = {
  eastern_cape: "za",
  free_state: "za",
  gauteng: "za",
  kwazulu_natal: "za",
  limpopo: "za",
  mpumalanga: "za",
  north_west: "za",
  northern_cape: "za",
  western_cape: "za",
  noord_holland: "nl",
  zuid_holland: "nl",
  utrecht: "nl",
  noord_brabant: "nl",
};

/** Something GRIT did at a facility, so the dashboard can show before/after. */
export interface Intervention {
  id: string;
  facilityId: string;
  kind:
    | "training"
    | "complaint_filed"
    | "litigation"
    | "policy_change"
    | "meeting";
  date: string; // ISO date
  note?: string;
}

// ---------------------------------------------------------------------------
// Tier 1: RawReport (sensitive, caseworker only)
// ---------------------------------------------------------------------------

export interface Consent {
  aggregateStats: true; // required: the minimum to submit at all
  contactMe: boolean;
  litigationUse: boolean; // may be used as evidence in strategic litigation
  anonymisedQuote: boolean; // a redacted excerpt may appear in evidence packs
}

export interface FacilityRef {
  facilityId: string | null; // null if we couldn't match yet
  freeText?: string; // what the person typed/said, if they didn't pick from the list
  matchConfidence?: number; // 0..1 from the AI matcher
  matchedBy: "user_selected" | "ai_matched" | "human_reviewed" | "unmatched";
}

export interface RawReport {
  id: string; // e.g. "R-2291"
  receivedAt: string; // ISO timestamp, exact. Tier 1 only.
  channel: Channel;
  language: Language;
  accessNeeds: AccessNeed[];

  facility: FacilityRef;
  facilityType: FacilityType; // kept even if facilityId is unmatched
  incidentTimeSince: TimeSinceIncident;

  failureTypes: FailureType[]; // at least one
  nextSteps: NextStep[];

  /** Original words. Encrypt at rest. Never leaves Tier 1. */
  originalText?: string;
  originalAudioRef?: string; // pointer to encrypted blob, not the audio itself
  translatedText?: string; // AI translation to English for caseworkers

  /** AI-written, PII stripped. Only shown if consent.anonymisedQuote. */
  redactedSummary?: string;

  nationalityGroup?: NationalityGroup;
  consent: Consent;

  /** Only present if consent.contactMe. Encrypt at rest. */
  contact?: {
    method: "whatsapp" | "sms" | "call";
    handle: string; // phone number. Never copied to Tier 2.
    safeToCallTimes?: string; // "after 6pm", in their words
  };

  ai: {
    classifierVersion: string;
    failureConfidence: number; // 0..1
    needsHumanReview: boolean; // true if confidence low or text mentions immediate danger
  };

  caseStatus: CaseStatus;
  assignedTo?: string; // caseworker id
}

// ---------------------------------------------------------------------------
// Urgency: the "Act now" queue
// ---------------------------------------------------------------------------

const TIME_CRITICAL_STEPS: NextStep[] = [
  "forensic_exam",
  "pep_or_medical_care",
];

/** Forensic evidence and PEP both have a ~72 hour window. */
export function isUrgent(r: RawReport): boolean {
  const timeCritical = r.nextSteps.some((s) => TIME_CRITICAL_STEPS.includes(s));
  const insideWindow =
    r.incidentTimeSince === "under_24h" || r.incidentTimeSince === "24_to_72h";
  return (
    timeCritical &&
    insideWindow &&
    r.consent.contactMe &&
    r.caseStatus !== "resolved"
  );
}

/**
 * Rough hours left in the 72h window. Assumes the incident was at the late end of
 * "under_24h" (24h) or the middle of "24_to_72h" (48h), so we err on the side of urgency.
 * Good enough to sort a queue. A caseworker confirms the real timing on contact.
 */
export function hoursLeftEstimate(
  r: RawReport,
  now = new Date(),
): number | null {
  if (!isUrgent(r)) return null;
  const hoursSinceReport =
    (now.getTime() - new Date(r.receivedAt).getTime()) / 36e5;
  const assumedHoursAtReport = r.incidentTimeSince === "under_24h" ? 24 : 48;
  return Math.max(0, 72 - assumedHoursAtReport - hoursSinceReport);
}

// ---------------------------------------------------------------------------
// Tier 2: AnalyticsRecord (what the map and analyst view read)
// ---------------------------------------------------------------------------

export interface AnalyticsRecord {
  reportId: string; // opaque, for de-duplication only
  isoWeek: string; // "2026-W47". No exact dates.
  channel: Channel;
  language: Language;
  usedAccessOption: boolean;
  facilityId: string; // only matched reports make it to Tier 2
  facilityType: FacilityType;
  province: Province;
  failureTypes: FailureType[];
  nextSteps: NextStep[];
  nationalityGroup?: NationalityGroup;
  litigationConsent: boolean;
}

export function toAnalytics(
  r: RawReport,
  facility: Facility,
): AnalyticsRecord | null {
  if (!r.facility.facilityId) return null;
  return {
    reportId: r.id,
    isoWeek: isoWeek(new Date(r.receivedAt)),
    channel: r.channel,
    language: r.language,
    usedAccessOption: r.accessNeeds.some((a) => a !== "none"),
    facilityId: facility.id,
    facilityType: facility.type,
    province: facility.province,
    failureTypes: r.failureTypes,
    nextSteps: r.nextSteps,
    nationalityGroup: r.nationalityGroup,
    litigationConsent: r.consent.litigationUse,
  };
}

// ---------------------------------------------------------------------------
// Aggregates + small-number suppression
// ---------------------------------------------------------------------------

/** Below this, show "<5" instead of the real count so one person can't be singled out. */
export const SUPPRESSION_THRESHOLD = 5;

export type SafeCount = number | "<5";

export function safeCount(n: number): SafeCount {
  return n > 0 && n < SUPPRESSION_THRESHOLD ? "<5" : n;
}

export interface FacilityStats {
  facilityId: string;
  periodStartWeek: string;
  periodEndWeek: string;
  reports: SafeCount;
  byFailureType: Partial<Record<FailureType, SafeCount>>;
  litigationConsented: SafeCount;
  /** reports at this facility / median reports per facility of the same type */
  failureIndex: number | null; // null if reports < threshold
}

export function facilityStats(
  records: AnalyticsRecord[],
  facilityId: string,
  periodStartWeek: string,
  periodEndWeek: string,
  medianForType: number,
): FacilityStats {
  const rs = records.filter(
    (r) =>
      r.facilityId === facilityId &&
      r.isoWeek >= periodStartWeek &&
      r.isoWeek <= periodEndWeek,
  );
  const byType: Partial<Record<FailureType, number>> = {};
  for (const r of rs)
    for (const f of r.failureTypes) byType[f] = (byType[f] ?? 0) + 1;

  const safeByType: Partial<Record<FailureType, SafeCount>> = {};
  for (const [k, v] of Object.entries(byType))
    safeByType[k as FailureType] = safeCount(v ?? 0);

  return {
    facilityId,
    periodStartWeek,
    periodEndWeek,
    reports: safeCount(rs.length),
    byFailureType: safeByType,
    litigationConsented: safeCount(
      rs.filter((r) => r.litigationConsent).length,
    ),
    failureIndex:
      rs.length >= SUPPRESSION_THRESHOLD && medianForType > 0
        ? rs.length / medianForType
        : null,
  };
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

/** ISO 8601 week string, e.g. "2026-W47". Sorts correctly as a string. */
export function isoWeek(d: Date): string {
  const t = new Date(
    Date.UTC(d.getUTCFullYear(), d.getUTCMonth(), d.getUTCDate()),
  );
  const day = t.getUTCDay() || 7;
  t.setUTCDate(t.getUTCDate() + 4 - day);
  const yearStart = new Date(Date.UTC(t.getUTCFullYear(), 0, 1));
  const week = Math.ceil(((t.getTime() - yearStart.getTime()) / 864e5 + 1) / 7);
  return `${t.getUTCFullYear()}-W${String(week).padStart(2, "0")}`;
}

/** USSD menus get numbered short labels. Keep each under ~20 chars for small screens. */
export const USSD_LABELS: Record<FailureType, string> = {
  told_to_return_later: "Told come back later",
  refused_to_open_docket: "Case not opened",
  no_forensic_kit_or_examiner: "No exam or kit",
  refused_pep_or_arv: "Refused ARVs/PEP",
  refused_maternal_care: "Refused pregnancy care",
  refused_due_to_documents_or_nationality: "Refused, no papers",
  victim_blaming_or_disbelief: "Blamed or not believed",
  no_interpreter_or_accessibility: "No interpreter/access",
  privacy_breach: "Privacy not kept",
  asked_for_payment: "Asked to pay",
  other: "Something else",
};
