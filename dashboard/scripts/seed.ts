/**
 * Deterministic synthetic data for the GRIT accountability map demo.
 *
 * Run: npm run seed
 *
 * Writes four files to /data:
 *   tier1-raw-reports.json   RawReport[]        sensitive tier, caseworker only
 *   tier2-analytics.json     AnalyticsRecord[]  derived with toAnalytics(), analyst and map
 *   facilities.json          Facility[]         public reference data
 *   interventions.json       Intervention[]     GRIT training, complaints, meetings
 *
 * Everything here is invented. Facility names are codes and coordinates are
 * rounded town centres, so no record points at a real station or clinic.
 * No survivor location is generated anywhere.
 */

import { mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import {
  isUrgent,
  toAnalytics,
  type AccessNeed,
  type AnalyticsRecord,
  type CaseStatus,
  type Channel,
  type Facility,
  type FacilityType,
  type FailureType,
  type Intervention,
  type Language,
  type NationalityGroup,
  type NextStep,
  type Province,
  type RawReport,
  type TimeSinceIncident,
} from "../lib/schema.ts";
import { SAMPLE_NOW as DEMO_NOW } from "../lib/demoClock.ts";

// ---------------------------------------------------------------------------
// Seeded random numbers (mulberry32). Same seed, same data, every run.
// ---------------------------------------------------------------------------

const SEED = 20261128;

function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const rand = mulberry32(SEED);
const chance = (p: number) => rand() < p;
const between = (min: number, max: number) => min + rand() * (max - min);
const intBetween = (min: number, max: number) => Math.floor(between(min, max + 1));

function pick<T>(items: readonly T[]): T {
  const item = items[Math.floor(rand() * items.length)];
  if (item === undefined) throw new Error("pick() on empty list");
  return item;
}

function weighted<T extends string>(weights: Partial<Record<T, number>>): T {
  const entries = Object.entries(weights) as [T, number][];
  const total = entries.reduce((s, [, w]) => s + w, 0);
  let r = rand() * total;
  for (const [value, w] of entries) {
    r -= w;
    if (r <= 0) return value;
  }
  const last = entries[entries.length - 1];
  if (!last) throw new Error("weighted() on empty weights");
  return last[0];
}

/** Knuth's method. Fine for the small weekly rates used here. */
function poisson(lambda: number): number {
  const limit = Math.exp(-lambda);
  let k = 0;
  let p = 1;
  do {
    k++;
    p *= rand();
  } while (p > limit);
  return k - 1;
}

// ---------------------------------------------------------------------------
// Time window: Monday 1 June 2026 up to the demo clock
// ---------------------------------------------------------------------------

const START = new Date("2026-06-01T00:00:00+02:00");
const WEEK_MS = 7 * 24 * 36e5;
const WEEKS = Math.ceil((DEMO_NOW.getTime() - START.getTime()) / WEEK_MS); // 26

/** Background reports stop 3 days before "now" so only the hand-made cases are urgent. */
const BACKGROUND_CUTOFF = DEMO_NOW.getTime() - 3 * 24 * 36e5;

const TRAINING_014_WEEK = 11; // week of Mon 17 Aug 2026
const TRAINING_305_WEEK = 15; // week of Mon 14 Sep 2026

// ---------------------------------------------------------------------------
// Facilities: the 14 from the mockup. Coordinates are rounded town centres.
// ---------------------------------------------------------------------------

type FailureWeights = Partial<Record<FailureType, number>>;

interface FacilitySeed {
  facility: Facility;
  /** Expected reports in week w (0 = first week of June). */
  weeklyRate: (w: number) => number;
  failures?: FailureWeights;
  foreignShare?: number;
  languages?: Partial<Record<Language, number>>;
  litigationShare?: number;
  nightShare?: number;
}

const POLICE_FAILURES: FailureWeights = {
  told_to_return_later: 0.28,
  refused_to_open_docket: 0.25,
  no_forensic_kit_or_examiner: 0.12,
  victim_blaming_or_disbelief: 0.18,
  privacy_breach: 0.06,
  no_interpreter_or_accessibility: 0.05,
  asked_for_payment: 0.03,
  other: 0.03,
};

const CLINIC_FAILURES: FailureWeights = {
  refused_pep_or_arv: 0.2,
  no_forensic_kit_or_examiner: 0.2,
  told_to_return_later: 0.15,
  refused_maternal_care: 0.1,
  refused_due_to_documents_or_nationality: 0.1,
  privacy_breach: 0.1,
  no_interpreter_or_accessibility: 0.1,
  victim_blaming_or_disbelief: 0.05,
};

const COURT_FAILURES: FailureWeights = {
  victim_blaming_or_disbelief: 0.4,
  told_to_return_later: 0.3,
  no_interpreter_or_accessibility: 0.2,
  privacy_breach: 0.1,
};

const DEFAULT_FAILURES: Record<FacilityType, FailureWeights> = {
  police_station: POLICE_FAILURES,
  clinic: CLINIC_FAILURES,
  hospital: CLINIC_FAILURES,
  thuthuzela_care_centre: CLINIC_FAILURES,
  court: COURT_FAILURES,
  ngo: { victim_blaming_or_disbelief: 0.4, privacy_breach: 0.3, other: 0.3 },
  social_development_office: { told_to_return_later: 0.5, other: 0.5 },
  other: { other: 1 },
};

const PROVINCE_LANGUAGES: Partial<Record<Province, Partial<Record<Language, number>>>> = {
  gauteng: { zu: 0.35, en: 0.25, st: 0.15, tn: 0.1, nso: 0.05, xh: 0.05, other: 0.05 },
  kwazulu_natal: { zu: 0.7, en: 0.2, xh: 0.05, other: 0.05 },
  western_cape: { af: 0.4, xh: 0.35, en: 0.25 },
  eastern_cape: { xh: 0.75, en: 0.2, af: 0.05 },
  free_state: { st: 0.65, af: 0.15, en: 0.1, tn: 0.1 },
  limpopo: { nso: 0.5, ve: 0.2, ts: 0.2, en: 0.1 },
  mpumalanga: { ss: 0.4, zu: 0.25, nr: 0.1, ts: 0.1, en: 0.15 },
  northern_cape: { af: 0.6, tn: 0.25, en: 0.15 },
  north_west: { tn: 0.7, af: 0.1, en: 0.2 },
};

const steady = (rate: number) => () => rate;

function fac(
  id: string,
  name: string,
  type: FacilityType,
  province: Province,
  lat: number,
  lng: number,
): Facility {
  return { id, name, type, province, lat, lng };
}

const FACILITY_SEEDS: FacilitySeed[] = [
  {
    // Story: rises through winter, trained in August, then improves.
    facility: fac("saps-014", "Station 014", "police_station", "gauteng", -26.2, 28.05),
    weeklyRate: (w) =>
      w < TRAINING_014_WEEK
        ? 2 + 0.45 * w
        : 2.2 + 2.5 * Math.exp(-(w - TRAINING_014_WEEK) / 2),
    failures: {
      told_to_return_later: 0.5,
      refused_to_open_docket: 0.14,
      no_forensic_kit_or_examiner: 0.15,
      victim_blaming_or_disbelief: 0.12,
      no_interpreter_or_accessibility: 0.05,
      other: 0.04,
    },
    foreignShare: 0.22,
    languages: { zu: 0.7, en: 0.15, st: 0.1, other: 0.05 },
    litigationShare: 0.5,
  },
  {
    facility: fac("saps-102", "Station 102", "police_station", "gauteng", -25.75, 28.19),
    weeklyRate: steady(1.2),
  },
  {
    facility: fac("saps-077", "Station 077", "police_station", "gauteng", -26.14, 28.35),
    weeklyRate: steady(0.9),
    failures: { refused_to_open_docket: 0.55, victim_blaming_or_disbelief: 0.2, told_to_return_later: 0.15, other: 0.1 },
    nightShare: 0.8,
  },
  {
    // Story: foreign nationals refused ARVs or PEP over documents.
    facility: fac("clinic-031", "Clinic 031", "clinic", "kwazulu_natal", -29.86, 31.02),
    weeklyRate: steady(1.8),
    failures: {
      refused_due_to_documents_or_nationality: 0.45,
      refused_pep_or_arv: 0.3,
      no_forensic_kit_or_examiner: 0.1,
      no_interpreter_or_accessibility: 0.1,
      privacy_breach: 0.05,
    },
    foreignShare: 0.75,
    languages: { en: 0.45, zu: 0.3, other: 0.25 },
    litigationShare: 0.45,
  },
  {
    facility: fac("saps-210", "Station 210", "police_station", "kwazulu_natal", -29.6, 30.38),
    weeklyRate: steady(0.7),
  },
  {
    // Story: improving after a September training.
    facility: fac("saps-305", "Station 305", "police_station", "western_cape", -33.93, 18.46),
    weeklyRate: (w) => (w < TRAINING_305_WEEK ? 3 : 1.2),
  },
  {
    facility: fac("clinic-340", "Clinic 340", "clinic", "western_cape", -33.96, 22.46),
    weeklyRate: steady(0.45),
  },
  {
    facility: fac("saps-412", "Station 412", "police_station", "eastern_cape", -33.96, 25.6),
    weeklyRate: steady(0.7),
  },
  {
    // Reports roughly tripled in the last quarter.
    facility: fac("saps-455", "Station 455", "police_station", "eastern_cape", -31.59, 28.78),
    weeklyRate: (w) => (w < 13 ? 0.35 : 1.0),
  },
  {
    facility: fac("court-050", "Court 050", "court", "free_state", -29.12, 26.21),
    weeklyRate: steady(0.4),
  },
  {
    facility: fac("saps-520", "Station 520", "police_station", "limpopo", -23.9, 29.45),
    weeklyRate: steady(0.7),
  },
  {
    facility: fac("clinic-611", "Clinic 611", "clinic", "mpumalanga", -25.47, 30.97),
    weeklyRate: steady(0.45),
  },
  {
    facility: fac("saps-703", "Station 703", "police_station", "northern_cape", -28.74, 24.76),
    weeklyRate: steady(0.25),
  },
  {
    facility: fac("saps-801", "Station 801", "police_station", "north_west", -25.86, 25.64),
    weeklyRate: steady(0.5),
  },
];

const FACILITIES: Facility[] = FACILITY_SEEDS.map((s) => s.facility);
const FACILITY_BY_ID = new Map(FACILITIES.map((f) => [f.id, f]));

const INTERVENTIONS: Intervention[] = [
  {
    id: "int-01",
    facilityId: "clinic-031",
    kind: "complaint_filed",
    date: "2026-07-20",
    note: "Complaint to the district health office about document checks before ARVs and PEP.",
  },
  {
    id: "int-02",
    facilityId: "saps-014",
    kind: "training",
    date: "2026-08-18",
    note: "Two-day GRIT training on same-day statements and forensic referrals.",
  },
  {
    id: "int-03",
    facilityId: "saps-305",
    kind: "training",
    date: "2026-09-15",
    note: "GRIT training on opening dockets without delay.",
  },
  {
    id: "int-04",
    facilityId: "saps-014",
    kind: "meeting",
    date: "2026-10-20",
    note: "Follow-up meeting with station management.",
  },
];

// ---------------------------------------------------------------------------
// Synthetic words. Plain English, no names, no places.
// ---------------------------------------------------------------------------

const QUOTES: Record<FailureType, string[]> = {
  told_to_return_later: [
    "The officer said the doctor is not here today and I must come back tomorrow. I told him it happened last night.",
    "They told me to go home and come back on Monday.",
  ],
  refused_to_open_docket: [
    "He said there is no case here and I should sort it out at home.",
    "They would not write down my statement. They said to get a lawyer first.",
  ],
  no_forensic_kit_or_examiner: [
    "The nurse said there are no kits left and I must try another place.",
    "They said nobody can do the exam until next week.",
  ],
  refused_pep_or_arv: [
    "I asked for the pills to stop HIV and they said they cannot give them to me.",
  ],
  refused_maternal_care: ["They said I am not on their list and sent me away while I was pregnant."],
  refused_due_to_documents_or_nationality: [
    "They asked for my passport before they would help me. I did not have it with me.",
    "The lady at the desk said foreigners must go somewhere else.",
  ],
  victim_blaming_or_disbelief: [
    "He asked me what I was wearing and why I was out so late.",
    "They laughed and said I was making it up.",
  ],
  no_interpreter_or_accessibility: [
    "Nobody there could speak my language, so I could not explain what happened.",
  ],
  privacy_breach: ["They asked me about it in front of everyone in the waiting room."],
  asked_for_payment: ["The man said I must pay something first before they open the file."],
  other: ["They did not help me and did not tell me where to go."],
};


const LANGUAGE_NAMES: Record<Language, string> = {
  en: "English", zu: "isiZulu", xh: "isiXhosa", af: "Afrikaans", st: "Sesotho",
  tn: "Setswana", nso: "Sepedi", ts: "Xitsonga", ss: "siSwati", ve: "Tshivenda",
  nr: "isiNdebele", sasl: "South African Sign Language", nl: "Dutch", other: "another language",
};

// ---------------------------------------------------------------------------
// Building one report
// ---------------------------------------------------------------------------

const CHANNEL_WEIGHTS: Partial<Record<Channel, number>> = {
  whatsapp: 0.45, ussd: 0.25, voice_note: 0.12, zuzi: 0.1, assisted: 0.08,
};

const TIME_WEIGHTS: Partial<Record<TimeSinceIncident, number>> = {
  under_24h: 0.3, "24_to_72h": 0.25, "3_to_7_days": 0.2, over_a_week: 0.2, unknown: 0.05,
};

function failuresFor(weights: FailureWeights): FailureType[] {
  const first = weighted(weights);
  const list: FailureType[] = [first];
  // Documents refusals at clinics usually come with a refused ARV or PEP request.
  if (first === "refused_due_to_documents_or_nationality" && chance(0.7)) list.push("refused_pep_or_arv");
  else if (chance(0.25)) {
    const second = weighted(weights);
    if (second !== first) list.push(second);
  }
  return list;
}

function nextStepsFor(failures: FailureType[]): NextStep[] {
  const steps = new Set<NextStep>();
  for (const f of failures) {
    if (f === "no_forensic_kit_or_examiner" || (f === "told_to_return_later" && chance(0.6))) steps.add("forensic_exam");
    if (f === "refused_pep_or_arv") steps.add("pep_or_medical_care");
    if (f === "refused_to_open_docket") steps.add("open_a_case");
    if (f === "refused_due_to_documents_or_nationality" && chance(0.5)) steps.add("legal_help");
  }
  if (chance(0.3)) steps.add(pick(["talk_to_someone", "make_a_complaint", "legal_help"] as const));
  if (steps.size === 0) steps.add(pick(["just_record_it", "make_a_complaint", "talk_to_someone"] as const));
  return [...steps];
}

function accessFor(channel: Channel): { access: AccessNeed[]; sasl: boolean } {
  if (channel === "assisted" && chance(0.3)) return { access: ["sign_language"], sasl: true };
  if (channel === "voice_note" && chance(0.4)) return { access: ["audio_only"], sasl: false };
  if (channel === "ussd" && chance(0.15)) return { access: ["low_literacy_mode"], sasl: false };
  if (chance(0.02)) return { access: ["screen_reader"], sasl: false };
  return { access: ["none"], sasl: false };
}

function statusFor(receivedAt: Date): CaseStatus {
  const ageDays = (DEMO_NOW.getTime() - receivedAt.getTime()) / 864e5;
  if (ageDays < 14) return weighted<CaseStatus>({ new: 0.3, assigned: 0.35, contacted: 0.35 });
  return weighted<CaseStatus>({ resolved: 0.65, closed_no_contact: 0.25, contacted: 0.1 });
}

function fakeHandle(n: number): string {
  // "+27 00" is not a valid South African number range, so this can never reach a real phone.
  return `+27 00 000 ${String(n).padStart(4, "0")}`;
}

let handleCounter = 1;

interface ReportInput {
  receivedAt: Date;
  facility: Facility | null;
  facilityType: FacilityType;
  seed?: FacilitySeed;
}

function buildReport({ receivedAt, facility, facilityType, seed }: ReportInput): RawReport {
  const province = facility?.province ?? pick(["gauteng", "kwazulu_natal", "eastern_cape"] as const);
  const channel = weighted(CHANNEL_WEIGHTS);
  const { access, sasl } = accessFor(channel);
  const language: Language = sasl ? "sasl" : weighted(seed?.languages ?? PROVINCE_LANGUAGES[province] ?? { en: 1 });
  const failureTypes = failuresFor(seed?.failures ?? DEFAULT_FAILURES[facilityType]);
  const nextSteps = nextStepsFor(failureTypes);
  const primary = failureTypes[0] ?? "other";

  const contactMe = chance(0.55);
  const consent = {
    aggregateStats: true as const,
    contactMe,
    litigationUse: chance(seed?.litigationShare ?? 0.35),
    anonymisedQuote: chance(0.4),
  };

  const quote = pick(QUOTES[primary]);
  const foreign = failureTypes.includes("refused_due_to_documents_or_nationality")
    ? 0.85
    : (seed?.foreignShare ?? 0.08);
  const nationalityGroup: NationalityGroup | undefined = chance(0.15)
    ? undefined
    : chance(foreign)
      ? "foreign_national"
      : chance(0.05)
        ? "prefer_not_to_say"
        : "sa_citizen";

  const failureConfidence = Math.round(between(0.6, 0.98) * 100) / 100;
  const caseStatus = statusFor(receivedAt);

  const report: RawReport = {
    id: "", // assigned after sorting by time
    receivedAt: receivedAt.toISOString(),
    channel,
    language,
    accessNeeds: access,
    facility: facility
      ? {
          facilityId: facility.id,
          matchedBy: chance(0.6) ? "user_selected" : chance(0.8) ? "ai_matched" : "human_reviewed",
          matchConfidence: Math.round(between(0.75, 0.99) * 100) / 100,
        }
      : {
          facilityId: null,
          freeText: pick(["the police station near the taxi rank", "the clinic by the market", "the big hospital in town"]),
          matchConfidence: Math.round(between(0.2, 0.5) * 100) / 100,
          matchedBy: "unmatched",
        },
    facilityType,
    incidentTimeSince: weighted(TIME_WEIGHTS),
    failureTypes,
    nextSteps,
    originalText: language === "en" ? quote : `[Synthetic sample. Original message in ${LANGUAGE_NAMES[language]}.]`,
    ...(language === "en" ? {} : { translatedText: quote }),
    ...(channel === "voice_note" ? { originalAudioRef: `blob://demo/encrypted/${intBetween(10000, 99999)}` } : {}),
    // Synthetic quotes contain no personal details, so the redacted excerpt is the quote itself.
    ...(consent.anonymisedQuote ? { redactedSummary: quote } : {}),
    ...(nationalityGroup ? { nationalityGroup } : {}),
    consent,
    ...(contactMe
      ? {
          contact: {
            method: pick(["whatsapp", "sms", "call"] as const),
            handle: fakeHandle(handleCounter++),
            ...(chance(0.4) ? { safeToCallTimes: pick(["after 6pm", "weekday mornings", "only on weekends"]) } : {}),
          },
        }
      : {}),
    ai: {
      classifierVersion: "demo-0.1",
      failureConfidence,
      needsHumanReview: failureConfidence < 0.7,
    },
    caseStatus,
    ...(caseStatus === "new" ? {} : { assignedTo: pick(["cw-01", "cw-02", "cw-03", "cw-04"]) }),
  };

  // isUrgent() ignores how old a report is, so an old forensic or PEP request
  // would sit in the queue forever. Background reports are marked resolved
  // so that only the hand-made cases below show up in Act now.
  if (isUrgent(report)) report.caseStatus = "resolved";
  return report;
}

function randomTimeInWeek(week: number, nightShare: number): Date {
  const dayStart = START.getTime() + week * WEEK_MS + intBetween(0, 6) * 864e5;
  const hour = chance(nightShare) ? pick([20, 21, 22, 23, 0, 1]) : intBetween(7, 19);
  return new Date(dayStart + hour * 36e5 + intBetween(0, 59) * 6e4);
}

// ---------------------------------------------------------------------------
// Generate
// ---------------------------------------------------------------------------

const background: RawReport[] = [];

for (const seed of FACILITY_SEEDS) {
  for (let w = 0; w < WEEKS; w++) {
    const n = poisson(seed.weeklyRate(w));
    for (let i = 0; i < n; i++) {
      const receivedAt = randomTimeInWeek(w, seed.nightShare ?? 0.2);
      if (receivedAt.getTime() > BACKGROUND_CUTOFF) continue;
      background.push(buildReport({ receivedAt, facility: seed.facility, facilityType: seed.facility.type, seed }));
    }
  }
}

// A few reports the AI could not match to a facility. They stay in Tier 1 for a
// caseworker to review and never reach Tier 2.
for (let i = 0; i < 10; i++) {
  const receivedAt = randomTimeInWeek(intBetween(0, WEEKS - 2), 0.2);
  if (receivedAt.getTime() > BACKGROUND_CUTOFF) continue;
  background.push(buildReport({ receivedAt, facility: null, facilityType: pick(["police_station", "clinic", "hospital"] as const) }));
}

background.sort((a, b) => a.receivedAt.localeCompare(b.receivedAt));

// Hand-made urgent cases, newest of all, matching the mockup's Act now queue.
const hoursAgo = (h: number) => new Date(DEMO_NOW.getTime() - h * 36e5).toISOString();

function urgent(
  id: string,
  facilityId: string,
  partial: Pick<RawReport, "channel" | "language" | "incidentTimeSince" | "failureTypes" | "nextSteps" | "caseStatus"> & {
    receivedHoursAgo: number;
    quote: string;
    nationalityGroup?: NationalityGroup;
    assignedTo?: string;
  },
): RawReport {
  const facility = FACILITY_BY_ID.get(facilityId);
  if (!facility) throw new Error(`Unknown facility ${facilityId}`);
  return {
    id,
    receivedAt: hoursAgo(partial.receivedHoursAgo),
    channel: partial.channel,
    language: partial.language,
    accessNeeds: partial.channel === "voice_note" ? ["audio_only"] : ["none"],
    facility: { facilityId, matchedBy: "user_selected", matchConfidence: 0.97 },
    facilityType: facility.type,
    incidentTimeSince: partial.incidentTimeSince,
    failureTypes: partial.failureTypes,
    nextSteps: partial.nextSteps,
    originalText:
      partial.language === "en" ? partial.quote : `[Synthetic sample. Original message in ${LANGUAGE_NAMES[partial.language]}.]`,
    ...(partial.language === "en" ? {} : { translatedText: partial.quote }),
    redactedSummary: partial.quote,
    ...(partial.nationalityGroup ? { nationalityGroup: partial.nationalityGroup } : {}),
    consent: { aggregateStats: true, contactMe: true, litigationUse: true, anonymisedQuote: true },
    contact: { method: "whatsapp", handle: fakeHandle(handleCounter++), safeToCallTimes: "after 6pm" },
    ai: { classifierVersion: "demo-0.1", failureConfidence: 0.93, needsHumanReview: false },
    caseStatus: partial.caseStatus,
    ...(partial.assignedTo ? { assignedTo: partial.assignedTo } : {}),
  };
}

const URGENT: RawReport[] = [
  urgent("R-2280", "saps-305", {
    receivedHoursAgo: 2,
    channel: "voice_note",
    language: "af",
    incidentTimeSince: "under_24h",
    failureTypes: ["refused_to_open_docket"],
    nextSteps: ["pep_or_medical_care", "open_a_case"],
    caseStatus: "new",
    quote: "They sent me away and did not open a case. I still need to see a nurse.",
  }),
  urgent("R-2284", "saps-077", {
    receivedHoursAgo: 4,
    channel: "whatsapp",
    language: "st",
    incidentTimeSince: "24_to_72h",
    failureTypes: ["refused_to_open_docket"],
    nextSteps: ["forensic_exam", "open_a_case"],
    caseStatus: "new",
    quote: "They would not write down my statement. They said to get a lawyer first.",
  }),
  urgent("R-2287", "clinic-031", {
    receivedHoursAgo: 10,
    channel: "ussd",
    language: "en",
    incidentTimeSince: "under_24h",
    failureTypes: ["refused_due_to_documents_or_nationality", "refused_pep_or_arv"],
    nextSteps: ["pep_or_medical_care"],
    caseStatus: "new",
    nationalityGroup: "foreign_national",
    quote: "They asked for my passport before they would give me the pills. I did not have it with me.",
  }),
  urgent("R-2291", "saps-014", {
    receivedHoursAgo: 30,
    channel: "whatsapp",
    language: "zu",
    incidentTimeSince: "under_24h",
    failureTypes: ["told_to_return_later"],
    nextSteps: ["forensic_exam"],
    caseStatus: "assigned",
    assignedTo: "cw-02",
    quote: "The officer said the doctor is not here today and I must come back tomorrow. I told him it happened last night.",
  }),
];

// Number background reports so they end just before the urgent ones.
const firstId = 2280 - background.length;
background.forEach((r, i) => {
  r.id = `R-${firstId + i}`;
});

const tier1: RawReport[] = [...background, ...URGENT].sort((a, b) => a.receivedAt.localeCompare(b.receivedAt));

const tier2: AnalyticsRecord[] = [];
for (const r of tier1) {
  const facility = r.facility.facilityId ? FACILITY_BY_ID.get(r.facility.facilityId) : undefined;
  if (!facility) continue;
  const record = toAnalytics(r, facility);
  if (record) tier2.push(record);
}

// ---------------------------------------------------------------------------
// Safety checks. The script fails loudly rather than write unsafe data.
// ---------------------------------------------------------------------------

const TIER1_ONLY_KEYS = ["originalText", "translatedText", "redactedSummary", "contact", "receivedAt", "originalAudioRef", "assignedTo"];
for (const rec of tier2) {
  for (const key of TIER1_ONLY_KEYS) {
    if (key in rec) throw new Error(`Tier 2 record ${rec.reportId} contains Tier 1 field "${key}"`);
  }
}
const LOCATION_KEYS = /"(lat|lng|latitude|longitude|gps|location|coords?)"\s*:/i;
for (const [label, data] of [["tier1", tier1], ["tier2", tier2]] as const) {
  if (LOCATION_KEYS.test(JSON.stringify(data))) throw new Error(`${label} contains a location field`);
}
const urgentNow = tier1.filter(isUrgent);
if (urgentNow.length < 3 || urgentNow.length > 4) throw new Error(`Expected 3 or 4 urgent reports, got ${urgentNow.length}`);

// ---------------------------------------------------------------------------
// Write
// ---------------------------------------------------------------------------

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const out = join(root, "data");
mkdirSync(out, { recursive: true });
const write = (file: string, data: unknown) => writeFileSync(join(out, file), JSON.stringify(data, null, 2) + "\n");

write("facilities.json", FACILITIES);
write("interventions.json", INTERVENTIONS);
write("tier1-raw-reports.json", tier1);
write("tier2-analytics.json", tier2);

// ---------------------------------------------------------------------------
// Summary, so the stories can be checked at a glance
// ---------------------------------------------------------------------------

const perFacility = new Map<string, number>();
for (const r of tier2) perFacility.set(r.facilityId, (perFacility.get(r.facilityId) ?? 0) + 1);

function weeklyAverage(facilityId: string, fromWeek: number, toWeek: number): string {
  let n = 0;
  for (const r of tier1) {
    if (r.facility.facilityId !== facilityId) continue;
    const w = Math.floor((new Date(r.receivedAt).getTime() - START.getTime()) / WEEK_MS);
    if (w >= fromWeek && w < toWeek) n++;
  }
  return (n / (toWeek - fromWeek)).toFixed(1);
}

const provinces = new Set(tier2.map((r) => r.province));

console.log(`Seed ${SEED}, ${WEEKS} weeks from ${START.toISOString().slice(0, 10)} to ${DEMO_NOW.toISOString()}`);
console.log(`Tier 1 raw reports: ${tier1.length} (${tier1.length - tier2.length} unmatched, kept out of Tier 2)`);
console.log(`Tier 2 analytics records: ${tier2.length} across ${perFacility.size} facilities in ${provinces.size} provinces`);
console.log(`Urgent right now: ${urgentNow.map((r) => r.id).join(", ")}`);
console.log("Reports per facility:");
for (const f of FACILITIES) console.log(`  ${f.name.padEnd(12)} ${f.province.padEnd(14)} ${perFacility.get(f.id) ?? 0}`);
console.log(
  `Station 014 weekly average: 8 weeks before training ${weeklyAverage("saps-014", TRAINING_014_WEEK - 8, TRAINING_014_WEEK)}, 8 weeks after ${weeklyAverage("saps-014", TRAINING_014_WEEK, TRAINING_014_WEEK + 8)}, last 4 weeks ${weeklyAverage("saps-014", WEEKS - 4, WEEKS)}`,
);
console.log(
  `Station 305 weekly average: 8 weeks before training ${weeklyAverage("saps-305", TRAINING_305_WEEK - 8, TRAINING_305_WEEK)}, 8 weeks after ${weeklyAverage("saps-305", TRAINING_305_WEEK, TRAINING_305_WEEK + 8)}`,
);
const c031 = tier2.filter((r) => r.facilityId === "clinic-031");
const c031Docs = c031.filter((r) => r.failureTypes.includes("refused_due_to_documents_or_nationality"));
console.log(
  `Clinic 031: ${c031Docs.length} of ${c031.length} refused over documents, ${c031Docs.filter((r) => r.nationalityGroup === "foreign_national").length} of those from foreign nationals`,
);
const s014 = tier2.filter((r) => r.facilityId === "saps-014");
console.log(
  `Station 014: ${s014.filter((r) => r.failureTypes.includes("told_to_return_later")).length} of ${s014.length} told to return later`,
);
