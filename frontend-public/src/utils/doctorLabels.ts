import type {
  ClinicalSpecialty,
  DoctorTier,
  PublicDoctor,
  PubmedRole,
  Reachability,
  RecencyBand,
  SpecialtySource,
} from "../types/doctor";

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

/** Recency band with a fallback derived from the newest publication year on the profile. */
export function recencyBandOf(doctor: PublicDoctor): RecencyBand {
  if (doctor.recencyBand) return doctor.recencyBand;
  const year = doctor.lastCentralPaperYear ?? doctor.lastPaperYear ?? null;
  if (year == null) return "unknown";
  const delta = new Date().getFullYear() - year;
  if (delta <= 2) return "active_2y";
  if (delta <= 5) return "active_5y";
  return "older";
}

/** Short human label for the recency band, e.g. shown on a card next to disease experience. */
export function recencyLabel(band: RecencyBand): string {
  switch (band) {
    case "active_2y":
      return "On top of it (≤2y)";
    case "active_5y":
      return "Recent (≤5y)";
    case "older":
      return "Earlier work";
    default:
      return "Recency unknown";
  }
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

/** Short honest badge for how a specialty was sourced. */
export function specialtySourceBadge(source: SpecialtySource): string {
  switch (source) {
    case "nppes":
      return "NPPES-verified";
    case "nil":
      return "NIL-verified";
    case "curated":
      return "curated";
    case "consortium":
      return "consortium";
    case "clinic_llm":
      return "from clinic page";
    case "orcid":
      return "from ORCID";
    case "inferred":
      return "inferred — unverified";
  }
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
 * Display text for `doctor.role`: a finder role code becomes its translated label, a curated role (an official post such as "National Consultant in maxillofacial surgery") is shown as written. `t` must resolve `common:`-prefixed keys.
 */
export function doctorRoleText(role: string | null | undefined, t: (key: string) => string): string {
  const trimmed = (role ?? "").trim();
  if (!trimmed) return "";
  const key = FINDER_ROLE_KEYS[trimmed];
  return key ? t(`common:${key}`) : trimmed;
}

export function reachabilityLabel(r: Reachability): string {
  switch (r) {
    case "sees_patients":
      return "Sees patients";
    case "expert_reachable":
      return "Expert — reachable for consult";
    default:
      return "";
  }
}

// US state / territory abbreviations the finder's geo step sometimes mis-stores as a country.
const US_STATE_ABBREVS = new Set([
  "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID", "IL", "IN", "IA",
  "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
  "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT",
  "VA", "WA", "WV", "WI", "WY", "DC",
]);

/**
 * Honest, clean "where they practise" label. Prefers a real NPPES practice (City, ST) over the
 * noisy PubMed-affiliation guess, and scrubs the classic artifacts: a US state abbrev parsed as a
 * country ("Washington, MD" → "Washington, DC"), and "City, City" duplication ("MD, MD" → "MD").
 *
 * Unlike the pure label helpers above, this mixes real place data (never translated — city/country
 * names) with ONE translatable fallback phrase ("Location not listed"). Blindly returning a key
 * for every branch and having callers wrap the whole thing in `t()` is unsafe here: calling
 * `t()` on an arbitrary data string (e.g. "Washington, DC") that happens not to be a real key can
 * leak the raw `"common:Washington, DC"` argument back onto the page for i18next's missing-key
 * fallback. So `t` is threaded in as an optional param instead: omitted, this returns the exact
 * historical English fallback text (keeps existing non-i18n callers/tests working); passed, the
 * fallback is localized while the real place-data branches are returned untouched.
 */
export function doctorLocation(
  doctor: PublicDoctor,
  t?: (key: string) => string,
): string {
  const notListed = t ? t("common:doctorLabels.locationNotListed") : "Location not listed";
  const nppes = (doctor.practices ?? []).find((p) => p.source === "nppes" && p.city);
  if (nppes) {
    const st = (nppes.state || "").trim().toUpperCase();
    if (st) return `${nppes.city}, ${st}`;
    return nppes.country ? `${nppes.city}, ${nppes.country}` : nppes.city;
  }
  const city = (doctor.city || "").trim();
  const country = (doctor.country || "").trim();
  const cityUP = city.toUpperCase();
  const countryUP = country.toUpperCase();
  const parts: string[] = [];
  if (city && city !== "—") parts.push(city);
  if (
    country &&
    country !== "—" &&
    countryUP !== cityUP &&
    !US_STATE_ABBREVS.has(countryUP)
  ) {
    // A real country/ISO token distinct from the city.
    parts.push(country);
  } else if (US_STATE_ABBREVS.has(countryUP) && !US_STATE_ABBREVS.has(cityUP)) {
    // The "country" is actually a US state → render "City, ST".
    parts.push(countryUP);
  }
  return parts.length > 0 ? parts.join(", ") : notListed;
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
