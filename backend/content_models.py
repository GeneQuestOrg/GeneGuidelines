"""Pydantic models for public content API (camelCase JSON — matches frontend-public types)."""
from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

try:
    from .doctor_axis import is_clinical_entry
except ImportError:  # pragma: no cover - flat-layout import shim
    from doctor_axis import is_clinical_entry  # type: ignore[no-redef]

# Recency bands for "is this person on top of the disease RIGHT NOW" — the signal a family
# needs (a mis-diagnosis is corrected by someone currently active, not merely titled). Derived
# from the newest publication year the profile carries; ``unknown`` when no year is present.
RecencyBand = Literal["active_2y", "active_5y", "older", "unknown"]


def recency_band_for_year(last_year: int | None, *, today: date | None = None) -> RecencyBand:
    """Map the newest publication year to a recency band (Phase 0: whole-profile, not per-disease)."""
    if last_year is None:
        return "unknown"
    current = (today or date.today()).year
    delta = current - int(last_year)
    if delta <= 2:
        return "active_2y"
    if delta <= 5:
        return "active_5y"
    return "older"


class GuidelinePromptProfile(BaseModel):
    """Per-disease instructions injected into pubmed flow prompts."""

    model_config = ConfigDict(extra="forbid")

    clinicalFraming: str = ""
    pubmedRetrieval: str = ""
    synthesisEmphasis: str = ""
    homonymsToAvoid: list[str] = Field(default_factory=list)
    preferredTerms: list[str] = Field(default_factory=list)


class DiseaseListItemResponse(BaseModel):
    """Lightweight disease row for catalog lists (no prompt profile payload)."""

    model_config = ConfigDict(extra="forbid")

    slug: str
    name: str
    nameShort: str
    gene: str
    summary: str
    coverage: Literal["full", "skeleton"]
    accent: Literal["teal", "amber", "indigo"]


class DiseaseResponse(BaseModel):
    """Living guideline disease card — aligned with frontend-public Disease."""

    model_config = ConfigDict(extra="forbid")

    slug: str
    name: str
    nameShort: str
    omim: str
    gene: str
    inheritance: str
    summary: str
    types: list[str]
    related: list[str]
    prevalenceText: str
    status: str
    statusBy: str | None
    statusDate: str | None
    aiDraftDate: str | None
    openPRs: int = Field(ge=0)
    doctorsCount: int = Field(ge=0)
    trialsCount: int = Field(ge=0)
    coverage: Literal["full", "skeleton"]
    accent: Literal["teal", "amber", "indigo"]
    # Public-catalog visibility (RES-1). Defaults to True so admin/pipeline
    # callers that build this from older rows stay valid.
    listed: bool = True


class DiseaseWithPromptProfileResponse(DiseaseResponse):
    """Admin / pipeline — includes internal prompt profile (never on public read routes)."""

    guidelinePromptProfile: GuidelinePromptProfile


class GuidelineParagraphLastChangeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["consensus", "verified", "pending", "superseded"]
    by: str | None = None
    date: str
    prId: str | None = None


class GuidelineParagraphPrDiffResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prId: str
    removed: bool | None = None
    added: bool | None = None


class GuidelineParagraphResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    text: str
    citations: list[str] | None = None
    lastChange: GuidelineParagraphLastChangeResponse | None = None
    highlight: bool | None = None
    prInDiff: GuidelineParagraphPrDiffResponse | None = None


class GuidelineSectionResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    title: str
    intro: str | None = None
    paragraphs: list[GuidelineParagraphResponse]


class GuidelineDocumentResponse(BaseModel):
    """Full guideline document for the public HTML reader."""

    model_config = ConfigDict(extra="forbid")

    slug: str
    title: str
    version: str
    lastUpdated: str
    basedOn: str
    status: str
    statusBy: str | None = None
    sections: list[GuidelineSectionResponse]


class GuidelineMetaResponse(BaseModel):
    """Guideline document metadata (reader HTML in a later phase)."""

    model_config = ConfigDict(extra="forbid")

    diseaseSlug: str
    version: str
    # Widened from Literal["en"] to str for the content-translation architecture
    # (INSTALL-1). The value is read straight from the DB (always 'en' today), so
    # this changes no current output — it only stops the type from rejecting a
    # non-English locale once translated reads land in a later PR.
    locale: str = "en"
    sectionCount: int = Field(ge=0)
    lastReviewed: str | None = None


DoctorTier = Literal[
    "research_leader",
    "research_participant",
    "case_study_author",
    "unknown",
]


class DoctorScopeResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: Literal["craniofacial", "skeletal", "endocrine", "paediatric"]
    # The exact stored text the tag was read from, so the page can show its reason.
    basis: str


class DoctorFacilityResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    city: str
    capabilities: list[str] = Field(default_factory=list)
    paediatricCapabilities: list[str] = Field(default_factory=list)
    source: str = ""
    release: str = ""


class DoctorErnCentreResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ern: str
    roleDetail: str
    centre: str
    city: str
    sourceUrl: str
    verifiedOn: str


class DoctorEvidenceResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    firstOrLastAuthorPapers: int = Field(ge=0)
    reviewPapers: int = Field(ge=0)
    citesRecentGuidelines: bool = False
    activeLast2y: bool = False
    guidelineOrConsensusCoauthor: bool = False
    # True only when ClinicalTrials.gov links this person to a trial for the disease.
    # Gates the doctor page's "Related trials" section so it never implies a trial
    # connection a doctor does not have.
    runsClinicalTrial: bool = False
    # Sixth grid signal: how many families recommended this doctor (derived from parentRecs).
    parentRecCount: int = Field(default=0, ge=0)


class DoctorPublicationResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pmid: str
    title: str
    year: int | None = None
    journal: str = ""
    position: str = ""
    # True when the disease is a MAJOR MeSH topic of this paper — i.e. the paper is
    # genuinely ABOUT the disease, not just mentioning it. Drives a "MeSH-major" badge.
    meshMajor: bool = False


class PracticeResponse(BaseModel):
    """One place a doctor practises (a doctor may have several)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    type: str = "primary"
    name: str
    address: str | None = None
    city: str
    # None when the location is unknown — the map skips the pin instead of plotting a wrong default.
    lat: float | None = None
    lng: float | None = None
    website: str | None = None
    # Phase 1: real practice country + provenance. Default "" / "affiliation" / "low" keeps older
    # rows and fixtures valid while NPPES-sourced rows carry an authoritative address.
    country: str = ""
    state: str = ""  # US state (USPS 2-letter) when known, for an honest "City, ST" label.
    source: Literal["nppes", "nil", "clinic_llm", "curated", "affiliation"] = "affiliation"
    confidence: Literal["high", "medium", "low"] = "low"

    @model_validator(mode="after")
    def _no_registry_street_address(self) -> "PracticeResponse":
        # Defence in depth for the catalogue rule: a registry-sourced (NPPES) practice never carries a street address out of the API.
        if self.source == "nppes":
            self.address = None
        return self


class ClinicalSpecialtyResponse(BaseModel):
    """A canonical clinical specialty (NUCC code) with provenance — a separate axis from the
    PubMed research role. ``canonicalCode`` is a NUCC Provider Taxonomy code (closed vocabulary),
    so specialty names can never duplicate."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    canonicalCode: str
    labelEn: str
    labelPl: str | None = None
    group: str | None = None
    # "consortium" was in this list from the start (2026-07) but nothing ever wrote it: the only producer of clinical specialties is the NPPES step ("nppes"), no seed, fixture or migration carries one, and no consortium supplies specialties. Removed 2026-12-18 so the vocabulary cannot suggest one does.
    source: Literal["nppes", "nil", "clinic_llm", "orcid", "curated", "inferred"]
    confidence: Literal["high", "medium", "low"]
    asOf: str | None = None
    snomedId: str | None = None


class ParentRecResponse(BaseModel):
    """A recommendation left by a parent/carer — a signal PubMed mining cannot surface."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    text: str
    by: str = ""
    region: str = ""
    date: str = ""
    # The moderated doctor_contributions row this came from. A recommendation without one is not shown: the seed once carried a parent recommendation nobody had submitted.
    submissionId: str = ""


class RodoResponse(BaseModel):
    """RODO/GDPR provenance for a directory entry (inform-don't-ask-consent, ADR 009)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: Literal["published_optout", "informed", "pending"]
    emailSent: str | None = None
    # Reference to the sent-mail record (message id or outbox entry) behind ``emailSent``. The seed once dated a courtesy e-mail that was never sent; without a reference neither the date nor "informed" is claimed.
    emailRef: str | None = None
    note: str | None = None

    @model_validator(mode="after")
    def _no_mail_claim_without_a_record(self) -> "RodoResponse":
        if not (self.emailRef or "").strip():
            self.emailRef = None
            self.emailSent = None
            if self.status == "informed":
                self.status = "pending"
        return self


class EndorsementResponse(BaseModel):
    """An organisation's endorsement, shown only with the public page that states it."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str
    sourceUrl: str


def _has_source_url(item: object) -> bool:
    if isinstance(item, EndorsementResponse):
        url = item.sourceUrl
    elif isinstance(item, dict):
        url = str(item.get("sourceUrl") or "")
    else:
        return False
    return url.strip().lower().startswith(("https://", "http://"))


class PublicDoctorResponse(BaseModel):
    """Clinician directory row for public UI (fixture or doctor_finder)."""

    model_config = ConfigDict(extra="forbid")

    slug: str
    name: str
    specialty: str
    role: str = ""
    institution: str
    city: str
    country: str
    # None when the location is unknown — the map skips the pin instead of plotting a wrong default.
    lat: float | None = None
    lng: float | None = None
    diseases: list[str]
    pubmedRole: Literal[
        "research_leader",
        "research_participant",
        "case_study_author",
        "unknown",
    ]
    # The doctor-finder's computed PubMed score, or None when no run scored this person. Curated rows used to carry hand-typed scores (one surgeon with no PubMed record at all was shown as "PubMed 78/100"); a number nobody computed is not shown.
    score: int | None = Field(default=None, ge=0, le=100)
    # Optional because "nobody measured this" is a real state. Seeded records used to
    # carry invented figures — one real scientist was published as having 19
    # first/last-author papers, a number no one counted — and the profile rendered
    # them as measured fact. Zero would have been equally false, so absence has to be
    # representable rather than approximated.
    evidence: DoctorEvidenceResponse | None = None
    publications: list[DoctorPublicationResponse] = Field(default_factory=list)
    # Which presentation of the disease this doctor handles, derived from the record
    # (see backend/doctor_scope.py). Empty when the stored fields do not say — a
    # missing scope costs a family one question, a wrong one sends them elsewhere.
    scope: list[DoctorScopeResponse] = Field(default_factory=list)
    # ERN centres this doctor practises at. Institution-level by nature: the networks
    # accredit hospitals, not individuals, and the wording must not blur that.
    ernCentres: list[DoctorErnCentreResponse] = Field(default_factory=list)
    # None when the doctor could not be matched to a registered facility with
    # confidence — an unmatched doctor loses a badge, a mismatched one gets a claim
    # about a building they have never worked in.
    facility: DoctorFacilityResponse | None = None
    bio: str = ""
    publicSource: str = ""
    # Empty today: no organisation has endorsed any doctor in this directory, and the curated rows that listed "FDMAS Alliance" or "International FD/MAS Consortium" here were invented. An item without a source URL is dropped (see _drop_unsupported_claims). The public site does not render the field.
    endorsements: list[EndorsementResponse] = Field(default_factory=list)
    contact: str = "form"
    source: str = "content_seed"
    executionId: str | None = None
    # ``YYYY-MM-DD`` of the event that produced this row — the doctor_finder run that
    # searched the literature, or the day a family submitted the entry. Never a deploy or
    # request time, and ``None`` (render nothing) when no such event left a timestamp: a
    # curated seed row has no date, and inventing one would be worse than having none.
    # NOT a review date — nobody has checked these entries (ADR 008).
    dataAsOf: str | None = None
    # Author-identity disambiguation confidence for doctor_finder rows: "high"
    # (an ORCID on the papers, or a row merged with a hand-added seed entry), "medium"
    # (PubMed author-id / consistent name cluster), "low" (initials-only /
    # collision-shaped). None for plain curated seed rows. Nobody checks identity: the
    # public site names what "high" rests on (papers linked by ORCID, or an entry added
    # by hand from a public source) and never calls it verified.
    identityConfidence: Literal["high", "medium", "low"] | None = None
    # draft9 directory fields (populated for real in later items; safe empty defaults so the
    # api path never 500s while data catches up).
    practices: list[PracticeResponse] = Field(default_factory=list)
    experienceByDisease: dict[str, DoctorTier] = Field(default_factory=dict)
    # How the entry got here: found by the PubMed doctor finder, sent by a family (moderated), or added by hand by the GeneQuest team ("curated"). There used to be a "consortium" value; no consortium or organisation has added or endorsed anyone.
    addedVia: Literal["pubmed", "parent", "curated", "nil"] = "pubmed"
    rodo: RodoResponse | None = None
    parentRecs: list[ParentRecResponse] = Field(default_factory=list)
    reviewStatus: Literal["pending"] | None = None
    # Phase 0 research-axis recency (derived from ``publications`` when not supplied).
    # ``lastPaperYear`` = newest paper of any kind; ``lastCentralPaperYear`` = newest paper that
    # is genuinely ABOUT the disease (MeSH-major). ``recencyBand`` powers the "on top of the
    # disease now" filter/preset without any new data source.
    lastPaperYear: int | None = None
    lastCentralPaperYear: int | None = None
    recencyBand: RecencyBand = "unknown"
    # Phase 1 clinical axis — canonical NUCC specialties (separate from the PubMed research role)
    # and a patient-facing availability signal.
    clinicalSpecialties: list[ClinicalSpecialtyResponse] = Field(default_factory=list)
    reachability: Literal["sees_patients", "expert_reachable", "unknown"] = "unknown"
    # Which axis this entry sits on (see ``backend/doctor_axis.py``). Derived below from the
    # same predicate that decides what the directory lists, so a profile page can never
    # describe a person differently from the listing that did or did not include them.
    # ``research_author`` = found by authorship alone; not offered as a doctor to go to.
    listedAs: Literal["clinician", "research_author"] = "clinician"

    @model_validator(mode="before")
    @classmethod
    def _drop_unsupported_claims(cls, data: Any) -> Any:
        """Claims about a real person leave the API only with what backs them (fail closed, never 500).

        A score needs computed evidence (publications or an evidence block), an endorsement a source URL, a parent recommendation the moderated submission it came from. The seed once carried each of these without it ("PubMed 78/100" for a surgeon with no PubMed record, an "FDMAS Alliance" endorsement, a recommendation nobody sent). backend/tests/test_doctor_directory_invariants.py holds the seed to the same rules, so this is the net, not the fix.
        """
        if not isinstance(data, dict):
            return data
        out = dict(data)
        if out.get("score") is not None and not out.get("publications") and not out.get("evidence"):
            out["score"] = None
        endorsements = out.get("endorsements")
        if isinstance(endorsements, list):
            out["endorsements"] = [e for e in endorsements if _has_source_url(e)]
        recs = out.get("parentRecs")
        if isinstance(recs, list):
            out["parentRecs"] = [
                r for r in recs
                if str((r.get("submissionId") if isinstance(r, dict) else getattr(r, "submissionId", "")) or "").strip()
            ]
        return out

    @model_validator(mode="after")
    def _derive_directory_defaults(self) -> "PublicDoctorResponse":
        # Every doctor exposes at least one practice (the primary affiliation), so the UI
        # can render "where they practise" uniformly without a per-source fallback.
        if not self.practices:
            self.practices = [
                PracticeResponse(
                    type="primary",
                    name=self.institution,
                    city=self.city,
                    lat=self.lat,
                    lng=self.lng,
                )
            ]
        # Keep the sixth evidence signal in sync with the recommendations themselves.
        if self.evidence is not None:
            self.evidence.parentRecCount = len(self.parentRecs)
        # Derive recency from publications when a producer didn't set it explicitly. Central =
        # MeSH-major (paper is about the disease), so it reflects disease focus, not any activity.
        years = [p.year for p in self.publications if p.year is not None]
        central_years = [p.year for p in self.publications if p.year is not None and p.meshMajor]
        if self.lastPaperYear is None and years:
            self.lastPaperYear = max(years)
        if self.lastCentralPaperYear is None and central_years:
            self.lastCentralPaperYear = max(central_years)
        if self.recencyBand == "unknown":
            basis = self.lastCentralPaperYear or self.lastPaperYear
            self.recencyBand = recency_band_for_year(basis)
        # Always recomputed, never trusted from the input: a producer that forgot to set it
        # would otherwise publish a research author under the default "clinician".
        self.listedAs = (
            "clinician"
            if is_clinical_entry(
                {
                    "specialty": self.specialty,
                    "reachability": self.reachability,
                    "clinicalSpecialties": [
                        {
                            "canonicalCode": s.canonicalCode,
                            "labelEn": s.labelEn,
                            "confidence": s.confidence,
                        }
                        for s in self.clinicalSpecialties
                    ],
                }
            )
            else "research_author"
        )
        return self


class DiseaseDoctorsResponse(BaseModel):
    diseaseSlug: str
    source: Literal["doctor_finder", "content_seed", "merged", "none"]
    doctors: list[PublicDoctorResponse]


class CatalogStatsResponse(BaseModel):
    diseaseCount: int = Field(ge=0)
    doctorCount: int = Field(ge=0)
    recruitingTrialCount: int = Field(ge=0)
    openPrCount: int = Field(ge=0)


PrStatus = Literal["pending", "under-review", "verified", "rejected"]
DiffLineType = Literal["added", "removed"]


class GuidelinePrSummaryResponse(BaseModel):
    """Open guideline change request — list row (matches frontend-public ContentPrSummary)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    disease: str
    title: str
    opened: str
    status: PrStatus


class GuidelinePrDiffLineResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: DiffLineType
    text: str


class GuidelinePrPaperResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pmid: str
    title: str
    year: int = Field(ge=1900, le=2100)


class GuidelinePrParagraphMapResponse(BaseModel):
    """Maps a PR to in-document paragraph anchors for the public diff viewer."""

    model_config = ConfigDict(extra="forbid")

    targetSection: str
    targetParaIds: list[str]
    replaceMode: Literal["replace", "insert-after", "already-applied", "modify"]
    insertAfter: str | None = None
    addedParagraph: GuidelineParagraphResponse | None = None


class GuidelinePrDetailResponse(GuidelinePrSummaryResponse):
    """Review queue detail — diff, citations, and reviewer metadata."""

    author: str
    reviewer: str | None = None
    summary: str
    citationsCount: int = Field(ge=0)
    diff: list[GuidelinePrDiffLineResponse]
    papers: list[GuidelinePrPaperResponse]
    paragraphMap: GuidelinePrParagraphMapResponse | None = None


class ParentPathwayResponse(BaseModel):
    """Parent/caregiver decision-tree chart for a disease."""

    model_config = ConfigDict(extra="forbid")

    diseaseSlug: str
    locale: str
    version: str
    basedOn: str
    generatedAt: str
    sourceGuidelineVersion: str | None = None
    sourceRunId: str | None = None
    tree: dict[str, Any]
