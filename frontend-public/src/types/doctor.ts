export interface DoctorScope {
  readonly key: "craniofacial" | "skeletal" | "endocrine" | "paediatric";
  readonly basis: string;
}

export interface DoctorErnCentre {
  readonly ern: string;
  readonly roleDetail: string;
  readonly centre: string;
  readonly city: string;
  readonly sourceUrl: string;
  readonly verifiedOn: string;
}

export interface DoctorFacility {
  readonly name: string;
  readonly city: string;
  readonly capabilities: readonly string[];
  readonly paediatricCapabilities: readonly string[];
  readonly source: string;
  readonly release: string;
}

export type PubmedRole =
  | "research_leader"
  | "research_participant"
  | "case_study_author"
  | "unknown";

export type DoctorListSource =
  | "doctor_finder"
  | "content_seed"
  | "merged"
  | "none";

/** True when list or profile includes Doctor Finder workflow data (including curated merge). */
export function isWorkflowDoctorSource(source: string | undefined): boolean {
  return source === "doctor_finder" || source === "merged";
}

/** Per-disease experience tier — same vocabulary as the global pubmedRole. */
export type DoctorTier = PubmedRole;

/** "curated" = added by hand by the GeneQuest team. No consortium or organisation adds or endorses anyone. */
export type AddedVia = "pubmed" | "parent" | "curated" | "nil";

/** "Is this person on top of the disease now" band, derived from newest publication year. */
export type RecencyBand = "active_2y" | "active_5y" | "older" | "unknown";

/** How a clinical specialty was sourced. No consortium or organisation supplies specialties, so there is no such value. */
export type SpecialtySource =
  | "nppes"
  | "nil"
  | "clinic_llm"
  | "orcid"
  | "curated"
  | "inferred";

/** A canonical clinical specialty (NUCC code) — a separate axis from the PubMed research role. */
export interface ClinicalSpecialty {
  readonly canonicalCode: string;
  readonly labelEn: string;
  readonly labelPl?: string | null;
  readonly group?: string | null;
  readonly source: SpecialtySource;
  readonly confidence: "high" | "medium" | "low";
  readonly asOf?: string | null;
  readonly snomedId?: string | null;
}

/** Availability signal. "expert_reachable" (e.g. a scientist who answers consults) is NEVER hidden. */
export type Reachability = "sees_patients" | "expert_reachable" | "unknown";

export type RodoStatus = "published_optout" | "informed" | "pending";

export interface DoctorEvidence {
  readonly firstOrLastAuthorPapers: number;
  readonly reviewPapers: number;
  readonly citesRecentGuidelines: boolean;
  readonly activeLast2y: boolean;
  readonly guidelineOrConsensusCoauthor: boolean;
  /** True only when ClinicalTrials.gov links this doctor to a trial for the disease. */
  readonly runsClinicalTrial?: boolean;
  /** Sixth grid signal — how many families recommended this doctor. */
  readonly parentRecCount?: number;
}

/** One place a doctor practises (a doctor may have several). */
export interface Practice {
  readonly type: string;
  readonly name: string;
  readonly address?: string;
  readonly city: string;
  /** null when the location is unknown (map skips the pin rather than plotting a wrong default). */
  readonly lat: number | null;
  readonly lng: number | null;
  readonly website?: string;
  /** Phase 1: real practice country + provenance (e.g. an NPPES LOCATION address). */
  readonly country?: string;
  readonly state?: string;
  readonly source?: "nppes" | "nil" | "clinic_llm" | "curated" | "affiliation";
  readonly confidence?: "high" | "medium" | "low";
}

/** A recommendation left by a parent/carer — a signal PubMed mining cannot surface. */
export interface ParentRec {
  readonly text: string;
  readonly by: string;
  readonly region: string;
  readonly date: string;
  /** The moderated submission this came from; the API drops a recommendation without one. */
  readonly submissionId?: string;
}

/** An organisation's endorsement with the public page that states it. */
export interface Endorsement {
  readonly name: string;
  readonly sourceUrl: string;
}

/** RODO/GDPR provenance for a directory entry (inform-don't-ask-consent, ADR 009). */
export interface Rodo {
  readonly status: RodoStatus;
  readonly emailSent?: string | null;
  /** Reference to the sent-mail record; the API returns no emailSent (and no "informed") without it. */
  readonly emailRef?: string | null;
  readonly note?: string | null;
}

export interface DoctorPublication {
  readonly pmid: string;
  readonly title: string;
  readonly year: number | null;
  readonly journal: string;
  readonly position: string;
  /** Disease is a MAJOR MeSH topic of this paper — it is about the disease. */
  readonly meshMajor?: boolean;
}

export interface PublicDoctor {
  readonly slug: string;
  readonly name: string;
  readonly specialty: string;
  readonly role: string;
  readonly institution: string;
  readonly city: string;
  readonly country: string;
  /** null when the location is unknown (map skips the pin rather than plotting a wrong default). */
  readonly lat: number | null;
  readonly lng: number | null;
  readonly diseases: readonly string[];
  readonly pubmedRole: PubmedRole;
  /** The doctor finder's computed PubMed score; null when no run scored this person (render nothing). */
  readonly score: number | null;
  /**
   * Publication metrics, ONLY when they were actually measured.
   *
   * Optional because "we did not measure this" is a real state and used to be
   * unsayable: seeded records carried invented figures (one real scientist was shown
   * as having 19 first/last-author papers, a number nobody counted) and the profile
   * rendered them as fact. Zero would have been just as false, so absence has to be
   * representable — a doctor with no measured record now shows nothing there.
   */
  readonly evidence?: DoctorEvidence;
  /** Papers behind the profile. Omitted from the directory list response (weight);
   *  present on `/api/doctors/{slug}`, which is what the profile view fetches. */
  readonly publications?: readonly DoctorPublication[];
  /**
   * Which presentation of the disease this doctor handles, derived from the record.
   * A parent with a craniofacial child is asking a narrower question than "has this
   * doctor seen FD"; `basis` carries the stored text the tag was read from so the
   * claim can be checked rather than trusted.
   */
  readonly scope?: readonly DoctorScope[];
  /**
   * European Reference Network centres this doctor practises at. Institution-level
   * by nature — the networks accredit hospitals, never individuals — and the copy
   * must keep that distinction. For a clinician with no publications this is often
   * the only strong, checkable signal that exists.
   */
  readonly ernCentres?: readonly DoctorErnCentre[];
  /**
   * What this doctor's hospital is equipped for, per the EU facility register.
   * Null when they could not be matched to a registered facility with confidence.
   * A property of the place, never of the person.
   */
  readonly facility?: DoctorFacility | null;
  readonly bio: string;
  readonly publicSource: string;
  /** Empty today: nobody endorses doctors here. The API keeps an item only with the public page that states it. Not rendered. */
  readonly endorsements: readonly Endorsement[];
  readonly contact: string;
  readonly source?: string;
  readonly executionId?: string | null;
  /**
   * `YYYY-MM-DD` of the event that produced this entry — the literature search that found
   * the doctor, or the day a family submitted them. Null/absent for a hand-curated row,
   * which has no event to date. Never a review date: nobody has checked these entries.
   */
  readonly dataAsOf?: string | null;
  /** How certain we are this profile is one real person (ORCID > name match). */
  readonly identityConfidence?: "high" | "medium" | "low" | null;
  // draft9 directory fields. Optional on the type so fixtures and older API responses stay
  // valid; the backend always returns them (practices has ≥1 entry). Use practicesOf() /
  // tierForDisease() helpers to read with a fallback rather than touching these directly.
  readonly practices?: readonly Practice[];
  readonly experienceByDisease?: Readonly<Record<string, DoctorTier>>;
  readonly addedVia?: AddedVia;
  readonly rodo?: Rodo | null;
  readonly parentRecs?: readonly ParentRec[];
  readonly reviewStatus?: "pending" | null;
  /** Research-axis recency (backend-derived from publications). Optional so older API/fixtures stay valid. */
  readonly lastPaperYear?: number | null;
  readonly lastCentralPaperYear?: number | null;
  readonly recencyBand?: RecencyBand;
  /** Phase 1 clinical axis — canonical NUCC specialties (separate from the PubMed research role). */
  readonly clinicalSpecialties?: readonly ClinicalSpecialty[];
  /** Patient-facing availability signal; "expert_reachable" is never hidden by the "sees patients" toggle. */
  readonly reachability?: Reachability;
  /**
   * Which axis the entry sits on, decided by the backend (`backend/doctor_axis.py`) with the
   * same predicate that decides what the directory lists. `"research_author"` means the entry
   * exists because the person co-authored a paper about the condition — reachable by direct
   * link, never offered as a doctor to go to.
   */
  readonly listedAs?: "clinician" | "research_author";
}

export interface DiseaseDoctorsPayload {
  readonly diseaseSlug: string;
  readonly source: DoctorListSource;
  readonly doctors: readonly PublicDoctor[];
}

export type ContributionReviewStatus = "pending" | "approved" | "rejected";

export type RecRelation = "parent" | "carer";

/** Body of `POST /api/doctors/submissions` — a parent proposes a missing clinician. */
export interface DoctorSubmissionInput {
  readonly name: string;
  readonly specialty?: string;
  readonly institution?: string;
  readonly city?: string;
  readonly country?: string;
  readonly diseaseSlug?: string;
  readonly note?: string;
  /** What this clinician got right — a fact about judgement, not a rating. */
  readonly what_helped?: string;
  /** How the family reached them. No registry records who sends whom. */
  readonly how_found?: string;
}

/** Body of `POST /api/doctors/{slug}/parent-recs` — a parent recommends a doctor. */
export interface ParentRecInput {
  readonly text: string;
  readonly region?: string;
  readonly relation?: RecRelation;
}

/** Response of `POST /api/doctors/submissions` — the submission awaiting moderation. */
export interface DoctorSubmissionResult {
  readonly id: string;
  readonly slug: string;
  readonly name: string;
  readonly reviewStatus: ContributionReviewStatus;
  readonly possibleDuplicate: boolean;
}

/** Response of `POST /api/doctors/{slug}/parent-recs` — the rec awaiting moderation. */
export interface ParentRecResult {
  readonly id: string;
  readonly doctorSlug: string;
  readonly reviewStatus: ContributionReviewStatus;
}
