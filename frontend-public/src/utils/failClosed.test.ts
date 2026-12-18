import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import type { StatusValue } from "@gene-guidelines/ui";
import { afterAll, beforeEach, describe, expect, it } from "vitest";
import i18n from "../i18n";
import { DiseaseCard } from "../components/DiseaseCard";
import { DiseaseOpenPrList } from "../components/DiseaseOpenPrList";
import { DoctorCard } from "../components/DoctorCard";
import { TrialsList } from "../components/TrialsList";
import { GuidelineParagraphBlock } from "../components/guidelines/GuidelineParagraphBlock";
import type { Disease } from "../types";
import type { ContentPrSummary } from "../types/contentPr";
import type { PublicDoctor } from "../types/doctor";
import type { GuidelineParagraph } from "../types/guidelineDocument";
import type { Trial } from "../types/trial";
import {
  addedViaLabelKey,
  doctorRoleText,
  identityBadgeOf,
  isResearchAuthorEntry,
  reachabilityLabel,
  recencyBandOf,
  specialtySourceBadge,
} from "./doctorLabels";
import { knownCount } from "./knownCount";
import { diseaseStatusCopy, prStatusCopy } from "./statusCopy";
import { trialStatusVariant } from "./trialLabels";

/**
 * Missing or unknown data must never become a positive claim. On 2026-12-18 an unknown disease status fell back to the "Source-backed" pill, a PR awaiting review would have read "Source-backed" and a merged one "Clinician-rated", and a paragraph with any change type but two read "Rated helpful by a clinician". Nobody approves or verifies anything on this platform, so "verified", "approved", "consensus" or "source-backed" may appear only where the data proves it.
 */
const t = i18n.t.bind(i18n);
const POSITIVE = /source-backed|ze źródłami|clinician-rated|rated helpful|verified|zweryfikowan|approved|zatwierdz|consensus|konsensus/i;

beforeEach(async () => {
  await i18n.changeLanguage("en");
});

afterAll(async () => {
  await i18n.changeLanguage("en");
});

const disease: Disease = {
  slug: "x",
  name: "Example disease",
  nameShort: "EX",
  omim: "",
  gene: "GENE1",
  inheritance: "",
  summary: "",
  types: [],
  related: [],
  prevalenceText: "",
  status: "ai-draft",
  statusDate: null,
  aiDraftDate: null,
  openPRs: 0,
  doctorsCount: 4,
  trialsCount: 2,
  coverage: "skeleton",
  accent: "teal",
  listed: true,
};

const doctor: PublicDoctor = {
  slug: "doe",
  name: "Jane Doe",
  specialty: "",
  role: "",
  institution: "Example Hospital",
  city: "Leiden",
  country: "NL",
  lat: null,
  lng: null,
  diseases: ["x"],
  pubmedRole: "unknown",
  score: null,
  bio: "",
  publicSource: "",
  endorsements: [],
  contact: "form",
};

describe("disease status pill", () => {
  it.each(["en", "pl"] as const)("an unknown or seeded status is an AI draft with the neutral dot (%s)", async (locale) => {
    await i18n.changeLanguage(locale);
    for (const status of ["something-new", "verified", "consensus", "ai-draft", "constructor"]) {
      const pill = diseaseStatusCopy(status, t, 12);
      expect(pill.status).toBe("ai-draft");
      expect(pill.label).toBe(t("common:status.aiDraft.label"));
      expect(`${pill.label} ${pill.text}`).not.toMatch(/source-backed|ze źródłami|clinician-rated|rated helpful/i);
    }
  });

  it("says Source-backed only when the page counted sources", () => {
    expect(diseaseStatusCopy("pending", t).label).toBe("AI draft");
    expect(diseaseStatusCopy("pending", t, null).label).toBe("AI draft");
    expect(diseaseStatusCopy("pending", t, 0).label).toBe("AI draft");
    expect(diseaseStatusCopy("pending", t, 3)).toEqual({
      status: "pending",
      label: "Source-backed",
      text: t("common:status.pending.text"),
    });
  });

  it("the list card never says Source-backed and never borrows a green or blue dot", () => {
    for (const status of ["pending", "verified", "consensus", "brand-new"]) {
      const html = renderToStaticMarkup(
        createElement(DiseaseCard, { disease: { ...disease, status: status as StatusValue }, onNav: () => undefined }),
      );
      expect(html).toContain("status--ai-draft");
      expect(html).toContain("AI draft");
      expect(html).not.toMatch(/Source-backed|Clinician|Accepted|st-green|st-blue/);
    }
  });
});

describe("counts", () => {
  it("a count the API did not send is unknown, not zero", () => {
    expect([undefined, null, Number.NaN, -1, 1.5, "3"].map(knownCount)).toEqual([null, null, null, null, null, null]);
    expect(knownCount(0)).toBe(0);
    expect(knownCount(7)).toBe(7);
  });

  it("the disease card leaves out a missing count", () => {
    const html = renderToStaticMarkup(
      createElement(DiseaseCard, {
        disease: { ...disease, doctorsCount: undefined, trialsCount: undefined } as unknown as Disease,
        onNav: () => undefined,
      }),
    );
    expect(html).not.toMatch(/undefined|NaN/);
    expect(html).not.toMatch(/specialist|trial/i);
  });
});

describe("change request status pill", () => {
  const pr = (status: string): ContentPrSummary => ({ id: "PR-1", disease: "x", title: "A change", opened: "2026-12-18", status: status as StatusValue });

  it.each(["en", "pl"] as const)("a proposal is a proposal, an accepted change is not a clinician rating (%s)", async (locale) => {
    await i18n.changeLanguage(locale);
    for (const status of ["pending", "under-review", "verified", "rejected", "brand-new"]) {
      const copy = prStatusCopy(status, t);
      expect(`${copy.label} ${copy.text}`).not.toMatch(/source-backed|ze źródłami|clinician-rated|rated helpful/i);
    }
    expect(prStatusCopy("brand-new", t)).toEqual(prStatusCopy("pending", t));
  });

  it("renders the translated copy, not the shared pill's defaults", async () => {
    await i18n.changeLanguage("en");
    const html = renderToStaticMarkup(
      createElement(DiseaseOpenPrList, {
        prs: [pr("pending"), pr("verified")],
        loading: false,
        error: null,
        diseaseSlug: "x",
        onNav: () => undefined,
      }),
    );
    expect(html).toContain("Proposed");
    expect(html).toContain("Accepted");
    expect(html).not.toMatch(/Source-backed|Clinician-rated/);
  });
});

describe("doctor provenance and badges", () => {
  it("a missing or unknown provenance gets no badge, not the PubMed default", () => {
    expect(addedViaLabelKey(undefined)).toBeNull();
    expect(addedViaLabelKey(null)).toBeNull();
    expect(addedViaLabelKey("consortium")).toBeNull();
    expect(addedViaLabelKey("constructor")).toBeNull();
    expect(addedViaLabelKey("pubmed")).toBe("doctor-profile:provenance.pubmed");
  });

  it("only a high identity confidence gets the positive badge", () => {
    for (const value of [undefined, null, "", "medium", "orcid", "verified", "constructor"]) {
      expect(identityBadgeOf(value)).toBeNull();
    }
    expect(identityBadgeOf("high")?.ok).toBe(true);
    expect(identityBadgeOf("low")?.ok).toBe(false);
  });

  it("a specialty source is named, never called verified; an unknown one reads 'source not specified'", async () => {
    for (const locale of ["en", "pl"] as const) {
      await i18n.changeLanguage(locale);
      for (const source of ["nppes", "nil", "curated", "clinic_llm", "orcid", "consortium", "brand_new"]) {
        expect(specialtySourceBadge(source, t)).not.toMatch(/(?<!un)verified|(?<!nie)zweryfikowan|consortium|konsorcj/i);
      }
      expect(specialtySourceBadge("consortium", t)).toBe(t("common:doctorLabels.specialtySource.unspecified"));
    }
  });

  it("unknown availability shows nothing", () => {
    expect(reachabilityLabel(undefined, t)).toBe("");
    expect(reachabilityLabel("unknown", t)).toBe("");
    expect(reachabilityLabel("always_available", t)).toBe("");
  });

  it("an unknown stored recency band is ignored and derived from the papers instead", () => {
    const year = new Date().getFullYear();
    expect(recencyBandOf({ ...doctor, recencyBand: "active_1y" as never, lastPaperYear: year - 10 })).toBe("older");
    expect(recencyBandOf({ ...doctor, recencyBand: "active_1y" as never })).toBe("unknown");
  });

  it("an unlabelled finder code is not printed; a written role is", () => {
    expect(doctorRoleText("trial_investigator", t)).toBe("");
    expect(doctorRoleText("Head of paediatric surgery", t)).toBe("Head of paediatric surgery");
  });

  it("any listedAs other than clinician gets the research-author note", () => {
    expect(isResearchAuthorEntry({ listedAs: "research_author" })).toBe(true);
    expect(isResearchAuthorEntry({ listedAs: "something_else" })).toBe(true);
    expect(isResearchAuthorEntry({ listedAs: "clinician" })).toBe(false);
    expect(isResearchAuthorEntry({})).toBe(false);
  });

  it.each(["en", "pl"] as const)("the doctor card prints no raw code and no positive claim for unknown data (%s)", async (locale) => {
    await i18n.changeLanguage(locale);
    const odd: PublicDoctor = {
      ...doctor,
      role: "trial_investigator",
      reachability: "always_available" as never,
      recencyBand: "active_1y" as never,
      clinicalSpecialties: [{ canonicalCode: "X", labelEn: "Endocrinology", source: "consortium" as never, confidence: "high" }],
      scope: [{ key: "dental" as never, basis: "stored text" }],
      facility: { name: "H", city: "C", capabilities: [], paediatricCapabilities: ["neonatal_icu"], source: "", release: "" },
      ernCentres: [{ ern: "ERN BOND", roleDetail: "member", centre: "H", city: "C", sourceUrl: "https://example.org", verifiedOn: "" }],
    };
    const html = renderToStaticMarkup(createElement(DoctorCard, { doctor: odd, km: null, onNav: () => undefined }));
    expect(html).not.toMatch(/trial_investigator|always_available|active_1y|neonatal_icu|doctorCard\.scope|>dental</);
    expect(html).not.toMatch(/>consortium<|NPPES-verified|Verified \d|Zweryfikowano/);
    expect(html).toContain(t("common:doctorLabels.specialtySource.unspecified"));
    // No facility line: its only ward has no label.
    expect(html).not.toContain("doc__facility");
  });
});

describe("trials", () => {
  let serial = 0;
  const trial = (status: string, phase: string): Trial => ({
    nct: `NCT0000000${(serial += 1)}`,
    title: "T",
    phase,
    status,
    sponsor: "S",
    city: null,
    country: null,
    lat: null,
    lng: null,
    ageRange: null,
    principalInvestigator: null,
    eligibilitySummary: "",
    enrollmentTarget: null,
    enrolled: null,
    contact: null,
    lastSeen: null,
    diseases: [],
  });

  it("an unknown status is never shown as running", () => {
    expect(trialStatusVariant("brand_new")).toBe("default");
    expect(trialStatusVariant(undefined)).toBe("default");
    expect(trialStatusVariant("RECRUITING")).toBe("ok");
  });

  it.each(["en", "pl"] as const)("the trial card translates status and phase and drops what it cannot label (%s)", async (locale) => {
    await i18n.changeLanguage(locale);
    const html = renderToStaticMarkup(
      createElement(TrialsList, { trials: [trial("ACTIVE_NOT_RECRUITING", "PHASE1, PHASE2"), trial("weird_status", "Unknown")] }),
    );
    expect(html).not.toMatch(/ACTIVE_NOT_RECRUITING|active not recruiting|weird_status|weird status|>Unknown<|PHASE1/);
    expect(html).toContain(t("common:trialLabels.status.activeNotRecruiting"));
    expect(html).toContain(t("common:trialLabels.status.unknown"));
    expect(html).toContain(t("common:trialLabels.phase.numbered", { phase: "1/2" }));
    expect(html.match(/trial-card__phase/g)?.length).toBe(1);
  });
});

describe("guideline paragraph provenance", () => {
  const render = (type: string): string => {
    const para: GuidelineParagraph = { id: "p1", text: "Text.", lastChange: { type: type as never, by: "Dr Someone", date: "2026-12-18" } };
    return renderToStaticMarkup(
      createElement(GuidelineParagraphBlock, {
        para,
        orderedPmids: [],
        isActive: false,
        diffMode: false,
        diffPrId: null,
        inPrTarget: false,
        onFocusPara: () => undefined,
        onCitationClick: () => undefined,
      }),
    );
  };

  it("a merged change is 'Updated', not a clinician rating, and names nobody", () => {
    for (const type of ["verified", "consensus"]) {
      const html = render(type);
      expect(html).toContain("Updated · 2026-12-18");
      expect(html).not.toMatch(POSITIVE);
      expect(html).not.toMatch(/clinician|Dr Someone/i);
    }
  });

  it("an unknown change type shows no provenance line", () => {
    const html = render("approved");
    expect(html).not.toContain("gl__para-prov");
    expect(html).not.toMatch(POSITIVE);
  });
});
