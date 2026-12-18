import type {
  ClinicalSpecialty,
  DoctorTier,
  Practice,
  PublicDoctor,
  PubmedRole,
  RecencyBand,
} from "../types/doctor";
import { countryName, isCountryCode } from "./countryName";
import { looksLikeCode, ownValue, type Translate } from "./ownValue";

export const VALID_PUBMED_ROLES = new Set<string>([
  "research_leader",
  "research_participant",
  "case_study_author",
  "unknown",
]);

/**
 * Per-disease experience tier with a global-role fallback: experienceByDisease keys can
 * legitimately be a subset of diseases[] (curated rows without the map, merged rows).
 */
export function tierForDisease(doctor: PublicDoctor, diseaseSlug: string): DoctorTier {
  return doctor.experienceByDisease?.[diseaseSlug] ?? doctor.pubmedRole;
}

/**
 * Returns a bare i18n key (not a display string) — every caller must translate it via
 * `t(`common:${pubmedRoleLabel(role)}`)` (or `t(pubmedRoleLabel(role))` when already
 * scoped to the "common" namespace). Kept key-only rather than pre-translated because this
 * is a plain util with no hook access to `t`.
 */
export function pubmedRoleLabel(role: PubmedRole): string {
  switch (role) {
    case "research_leader":
      return "doctorLabels.pubmedRole.researchLeader";
    case "research_participant":
      return "doctorLabels.pubmedRole.researchParticipant";
    case "case_study_author":
      return "doctorLabels.pubmedRole.caseStudyAuthor";
    default:
      return "doctorLabels.pubmedRole.unknown";
  }
}

// Every label below is a namespace-qualified i18n key with an English and a Polish entry; frontend-public/src/utils/enumLabels.test.ts checks each value the backend can return (generated/backendEnums.json).
const RECENCY_KEYS: Readonly<Record<RecencyBand, string>> = {
  active_2y: "common:doctorLabels.recency.active2y",
  active_5y: "common:doctorLabels.recency.active5y",
  older: "common:doctorLabels.recency.older",
  unknown: "common:doctorLabels.recency.unknown",
};

/** Recency band with a fallback derived from the newest publication year on the profile. A stored band the page does not know is ignored, not trusted. */
export function recencyBandOf(doctor: PublicDoctor): RecencyBand {
  if (doctor.recencyBand && ownValue(RECENCY_KEYS, doctor.recencyBand)) return doctor.recencyBand;
  const year = doctor.lastCentralPaperYear ?? doctor.lastPaperYear ?? null;
  if (year == null) return "unknown";
  const delta = new Date().getFullYear() - year;
  if (delta <= 2) return "active_2y";
  if (delta <= 5) return "active_5y";
  return "older";
}

/** Short label for the recency band, e.g. shown on a card next to disease experience; an unknown band reads "Recency unknown". */
export function recencyLabel(band: string, t: Translate): string {
  return t(ownValue(RECENCY_KEYS, band) ?? RECENCY_KEYS.unknown);
}

/**
 * The types of disease-relevant work a profile carries, derived from existing evidence flags —
 * no new data source. Powers the "type of work" facet (multi-select).
 */
export type WorkType =
  | "guideline"
  | "original"
  | "review"
  | "trial"
  | "case_report";

export const WORK_TYPE_ORDER: readonly WorkType[] = [
  "guideline",
  "original",
  "review",
  "trial",
  "case_report",
];

/** Returns a bare i18n key — see {@link pubmedRoleLabel} for the caller-wrapping convention. */
export function workTypeLabel(workType: WorkType): string {
  switch (workType) {
    case "guideline":
      return "doctorLabels.workType.guideline";
    case "original":
      return "doctorLabels.workType.original";
    case "review":
      return "doctorLabels.workType.review";
    case "trial":
      return "doctorLabels.workType.trial";
    case "case_report":
      return "doctorLabels.workType.caseReport";
  }
}

/** Which work types a doctor has, from already-computed evidence (never fabricated). */
export function workTypesOf(doctor: PublicDoctor): Set<WorkType> {
  const out = new Set<WorkType>();
  const ev = doctor.evidence;
  if (ev?.guidelineOrConsensusCoauthor) out.add("guideline");
  if ((ev?.firstOrLastAuthorPapers ?? 0) > 0) out.add("original");
  if ((ev?.reviewPapers ?? 0) > 0) out.add("review");
  if (ev?.runsClinicalTrial) out.add("trial");
  if (doctor.pubmedRole === "case_study_author") out.add("case_report");
  return out;
}

// --- Phase 1 clinical axis -----------------------------------------------------------------

/** Verified clinical specialties (confidence high|medium). Empty when nothing is verified yet. */
export function verifiedSpecialties(doctor: PublicDoctor): readonly ClinicalSpecialty[] {
  return (doctor.clinicalSpecialties ?? []).filter(
    (s) => s.confidence === "high" || s.confidence === "medium",
  );
}

/** The distinct NUCC classification groups a doctor's verified specialties fall under. */
export function specialtyGroupsOf(doctor: PublicDoctor): Set<string> {
  const out = new Set<string>();
  for (const s of verifiedSpecialties(doctor)) {
    const g = (s.group || s.labelEn || "").trim();
    if (g) out.add(g);
  }
  return out;
}

// How a specialty was sourced. A registry entry (NPPES, NIL) is what the doctor registered, not something checked here, so the badge names the source instead of saying "verified". Any value this map does not know (the backend's vocabulary had a "consortium" value nothing ever wrote) gets the neutral label.
const SPECIALTY_SOURCE_KEYS: Readonly<Record<string, string>> = {
  nppes: "common:doctorLabels.specialtySource.nppes",
  nil: "common:doctorLabels.specialtySource.nil",
  curated: "common:doctorLabels.specialtySource.curated",
  clinic_llm: "common:doctorLabels.specialtySource.clinicLlm",
  orcid: "common:doctorLabels.specialtySource.orcid",
  inferred: "common:doctorLabels.specialtySource.inferred",
};
const SPECIALTY_SOURCE_UNSPECIFIED = "common:doctorLabels.specialtySource.unspecified";

/** Short honest badge for how a specialty was sourced; "source not specified" for a source the page cannot vouch for. */
export function specialtySourceBadge(source: string, t: Translate): string {
  return t(ownValue(SPECIALTY_SOURCE_KEYS, source) ?? SPECIALTY_SOURCE_UNSPECIFIED);
}

// The doctor finder's research-role codes (backend/flows/doctor_finder/role_classifier.py). Shown raw they read as "active_contributor" on the profile, in both languages.
const FINDER_ROLE_KEYS: Readonly<Record<string, string>> = {
  guideline_author: "doctorLabels.finderRole.guidelineAuthor",
  senior_investigator: "doctorLabels.finderRole.seniorInvestigator",
  active_contributor: "doctorLabels.finderRole.activeContributor",
  case_reporter: "doctorLabels.finderRole.caseReporter",
  peripheral: "doctorLabels.finderRole.peripheral",
};

/**
 * Display text for `doctor.role`: a finder role code becomes its translated label, a curated role (an official post such as "National Consultant in maxillofacial surgery") is shown as written, and a code this map does not know yet (snake_case, as the finder writes them) shows nothing rather than the code. `t` must resolve `common:`-prefixed keys.
 */
export function doctorRoleText(role: string | null | undefined, t: (key: string) => string): string {
  const trimmed = (role ?? "").trim();
  if (!trimmed) return "";
  const key = ownValue(FINDER_ROLE_KEYS, trimmed);
  if (key) return t(`common:${key}`);
  return looksLikeCode(trimmed) ? "" : trimmed;
}

const REACHABILITY_KEYS: Readonly<Record<string, string>> = {
  sees_patients: "common:doctorLabels.reachability.seesPatients",
  expert_reachable: "common:doctorLabels.reachability.expertReachable",
};

/** Availability line; "" (render nothing) when availability is unknown or a value the page does not know. */
export function reachabilityLabel(r: string | null | undefined, t: Translate): string {
  const key = ownValue(REACHABILITY_KEYS, r);
  return key ? t(key) : "";
}

// How the entry got here. Missing or unknown gets no badge: the backend's "pubmed" default must not turn into a provenance claim on the page.
const ADDED_VIA_KEYS: Readonly<Record<string, string>> = {
  pubmed: "doctor-profile:provenance.pubmed",
  parent: "doctor-profile:provenance.parent",
  curated: "doctor-profile:provenance.curated",
  nil: "doctor-profile:provenance.nil",
};

/** i18n key of the provenance badge, or null (no badge) when the provenance is missing or unknown. */
export function addedViaLabelKey(addedVia: string | null | undefined): string | null {
  return ownValue(ADDED_VIA_KEYS, addedVia) ?? null;
}

export interface IdentityBadge {
  readonly labelKey: string;
  readonly titleKey: string;
  readonly ok: boolean;
}

/** What the identity badge needs to know about how the entry was made. */
export interface IdentityEntry {
  readonly addedVia?: string | null;
  readonly executionId?: string | null;
}

/** Whether a hand-added entry also carries papers the doctor finder matched to it (the backend merges a finder row into a curated one). */
function hasFinderPapers(entry: IdentityEntry): boolean {
  return Boolean(entry.executionId && entry.executionId.trim());
}

/**
 * Identity badge for the profile hero. Nobody checks who a doctor is, so no badge says "verified" (until 2026-12-18 "high" read "Verified identity").
 *
 * - An entry added by hand (GeneQuest or a family): the backend ranks it "high" only because a person typed it in. The provenance badge says how it was added; this badge appears only when finder papers were matched to it by name, as a caution.
 * - A finder entry ranked "high" has an ORCID on its papers in PubMed: a fact about the papers, said as such.
 * - "low" is a name-only match (caution). "medium", a missing value and any value the page does not know get no badge, never the positive one.
 */
export function identityBadgeOf(confidence: string | null | undefined, entry: IdentityEntry = {}): IdentityBadge | null {
  if (entry.addedVia === "curated" || entry.addedVia === "parent") {
    return hasFinderPapers(entry)
      ? { labelKey: "doctor-profile:identity.papersByNameLabel", titleKey: "doctor-profile:identity.papersByNameTitle", ok: false }
      : null;
  }
  if (confidence === "high") {
    return { labelKey: "doctor-profile:identity.orcidLabel", titleKey: "doctor-profile:identity.orcidTitle", ok: true };
  }
  if (confidence === "low") {
    return { labelKey: "doctor-profile:identity.nameMatchedLabel", titleKey: "doctor-profile:identity.nameMatchedTitle", ok: false };
  }
  return null;
}

// Parts of publicSource that name the finder, not the public source a person used.
const FINDER_SOURCE_PARTS = new Set(["pubmed", "doctor finder"]);

/** The public source(s) a person used to add the entry, from publicSource without the finder's own parts; "" when the entry names none. */
export function curatedSourceOf(publicSource: string | null | undefined): string {
  const parts: string[] = [];
  for (const raw of (publicSource ?? "").split(" · ")) {
    const part = raw.trim();
    if (part && !FINDER_SOURCE_PARTS.has(part.toLowerCase()) && !parts.includes(part)) parts.push(part);
  }
  return parts.join(" · ");
}

export interface ProvenanceBadge {
  readonly label: string;
  readonly title: string | null;
}

/** The "how this entry got here" badge: for an entry GeneQuest added by hand it names the public source it came from, and says it is neither an identity check nor an endorsement. null when the provenance is missing or unknown. */
export function provenanceBadgeOf(doctor: { readonly addedVia?: string | null; readonly publicSource?: string | null }, t: Translate): ProvenanceBadge | null {
  if (doctor.addedVia === "curated") {
    const source = curatedSourceOf(doctor.publicSource);
    return source
      ? { label: t("doctor-profile:provenance.curatedFromSource"), title: t("doctor-profile:provenance.curatedTitle", { source }) }
      : { label: t("doctor-profile:provenance.curated"), title: t("doctor-profile:provenance.curatedNoSourceTitle") };
  }
  const key = addedViaLabelKey(doctor.addedVia);
  return key ? { label: t(key), title: null } : null;
}

/** Whether the profile must say the entry is a paper co-author, not a clinic to call. Any stored value other than "clinician" counts; an absent field (older fixtures) does not. */
export function isResearchAuthorEntry(doctor: { readonly listedAs?: string }): boolean {
  return doctor.listedAs != null && doctor.listedAs !== "clinician";
}

// Presentation tags (backend/doctor_scope.py) and the EU register's paediatric capabilities (backend/facility_capability.py) share one vocabulary.
const SCOPE_KEYS: Readonly<Record<string, string>> = {
  craniofacial: "common:doctorCard.scope.craniofacial",
  skeletal: "common:doctorCard.scope.skeletal",
  endocrine: "common:doctorCard.scope.endocrine",
  paediatric: "common:doctorCard.scope.paediatric",
};

/** i18n key of a scope tag or ward capability; null for a key the page has no label for (i18next would print the key path). */
export function doctorScopeLabelKey(key: string): string | null {
  return ownValue(SCOPE_KEYS, key) ?? null;
}

const PRACTICE_TYPE_KEYS: Readonly<Record<string, string>> = {
  primary: "common:doctorLabels.practiceType.primary",
  hospital: "common:doctorLabels.practiceType.hospital",
  clinic: "common:doctorLabels.practiceType.clinic",
};

/** Kind of practice location ("Main practice", "Hospital"); "" for a type the page does not know. */
export function practiceTypeLabel(type: string | null | undefined, t: Translate): string {
  const key = ownValue(PRACTICE_TYPE_KEYS, (type ?? "").trim().toLowerCase());
  return key ? t(key) : "";
}

const AUTHOR_POSITION_KEYS: Readonly<Record<string, string>> = {
  first: "common:doctorCard.authorPosition.first",
  last: "common:doctorCard.authorPosition.last",
  middle: "common:doctorCard.authorPosition.middle",
};

/** Author position on a paper; "" when it was not recorded (the catalog stores "author" then) or is a value the page does not know. */
export function authorPositionLabel(position: string | null | undefined, t: Translate): string {
  const key = ownValue(AUTHOR_POSITION_KEYS, (position ?? "").trim().toLowerCase());
  return key ? t(key) : "";
}

// US state / territory abbreviations the finder's geo step sometimes mis-stores as a country.
const US_STATE_ABBREVS = new Set([
  "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID", "IL", "IN", "IA",
  "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
  "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT",
  "VA", "WA", "WV", "WI", "WY", "DC",
]);

/** The parts of a place a label is built from: a doctor row, a practice, a trial site. */
export interface PlaceParts {
  readonly city?: string | null;
  /** US state (USPS code), set on registry (NPPES) practices. */
  readonly state?: string | null;
  /** ISO 3166-1 alpha-2 code as the finders store it, or a country name as older rows hold it. */
  readonly country?: string | null;
}

function placeText(value: string | null | undefined): string {
  const text = (value ?? "").trim();
  return text === "—" ? "" : text;
}

/**
 * "City, Country" with the country named in the reader's language ("Rome, Italy" / "Rome, Włochy"), never as its ISO code. Place data itself (the city) is shown as stored.
 *
 * - A registry practice with a US state reads "City, ST" ("Washington, DC").
 * - A country code becomes the country's name (see {@link countryName}); a stored name is shown as written; a code no country has is shown as stored.
 * - A US state abbreviation in the country field (the finder's geo step stores "MD" for Maryland) reads "City, ST" when the code is not also a country. When it is ("MD" is Moldova, "CA" Canada, "DE" Germany), the code alone cannot say which place is meant, so only the city is shown: a wrong country is worse than none.
 * - "City, City" duplication collapses ("MD, MD" → "MD"). Returns "" when nothing usable is known.
 */
export function placeLabel(place: PlaceParts, lang: string): string {
  const city = placeText(place.city);
  const cityUP = city.toUpperCase();
  const state = placeText(place.state).toUpperCase();
  if (city && state) {
    return `${city}, ${state}`;
  }
  const country = placeText(place.country);
  const countryUP = country.toUpperCase();
  let region = "";
  if (country && countryUP !== cityUP) {
    if (!/^[A-Z]{2}$/.test(countryUP)) {
      region = country;
    } else if (!US_STATE_ABBREVS.has(countryUP)) {
      region = countryName(countryUP, lang);
    } else if (!isCountryCode(countryUP) && !US_STATE_ABBREVS.has(cityUP)) {
      region = countryUP;
    }
  }
  return [city, region].filter(Boolean).join(", ");
}

/**
 * Honest, clean "where they practise" label in the reader's language. Prefers a real NPPES practice (City, ST) over the noisy PubMed-affiliation guess; the rest is {@link placeLabel}.
 *
 * Place data (the city) is never translated; the country is named in `lang`, and the one fallback phrase ("Location not listed") is localized when `t` is passed. `t` is never called on the place itself: i18next would print a data string that is not a key ("common:Washington, DC") back onto the page. Omitted, the fallback is the historical English text.
 */
export function doctorLocation(
  doctor: PublicDoctor,
  t?: (key: string) => string,
  lang = "en",
): string {
  const notListed = t ? t("common:doctorLabels.locationNotListed") : "Location not listed";
  const nppes = (doctor.practices ?? []).find((p) => p.source === "nppes" && p.city);
  const label = placeLabel(nppes ?? doctor, lang);
  return label || notListed;
}

/** Where one practice is, for a map popup or a venue row. A practice without its own country (the primary-affiliation fallback, curated practices) takes the doctor's. "" when nothing usable is known. */
export function practiceLocation(
  practice: Practice,
  doctor: { readonly country?: string | null },
  lang: string,
): string {
  return placeLabel({ city: practice.city, state: practice.state, country: practice.country ?? doctor.country }, lang);
}

/**
 * How much publication evidence stands behind a listing: "1 paper · middle author · 2017".
 *
 * The per-disease heading reads "Specialists". For a doctor whose whole record is one
 * case report they co-signed in the middle of an author list, that word claims more
 * than the data holds — and the data was already in the payload, just never rendered.
 * Showing the weight next to the name lets a family judge it instead of trusting a
 * heading. Returns "" when there is nothing measured to show, so nothing is implied.
 */
export function doctorEvidenceLine(
  doctor: { readonly publications?: readonly { readonly year: number | null; readonly position: string }[] },
  t: (key: string, opts?: Record<string, unknown>) => string,
): string {
  const publications = doctor.publications ?? [];
  if (publications.length === 0) return "";

  const parts = [t("doctorCard.paperCount", { count: publications.length })];

  // Author position is only meaningful when it is the same story throughout; a mixed
  // record is summarised by its strongest position, which is what ranking uses too.
  const positions = new Set(publications.map((p) => p.position));
  const best = positions.has("first") ? "first" : positions.has("last") ? "last" : "middle";
  const positionKey = `doctorCard.authorPosition.${best}`;
  const positionLabel = t(positionKey);
  if (positionLabel !== positionKey) parts.push(positionLabel);

  const years = publications.map((p) => p.year).filter((y): y is number => typeof y === "number");
  if (years.length > 0) parts.push(String(Math.max(...years)));

  return parts.join(" · ");
}
