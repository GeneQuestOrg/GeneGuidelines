import { afterAll, describe, expect, it } from "vitest";
import i18n from "../i18n";
import { curatedSourceOf, identityBadgeOf, provenanceBadgeOf } from "./doctorLabels";
import type { Translate } from "./ownValue";

/**
 * Until 2026-12-18 every hand-added doctor showed "Verified identity" ("Zweryfikowana tożsamość"): the backend ranks a curated entry "high" because a person typed it in, and the page read "high" as a check. Nobody checks who a doctor is, and the papers on a curated profile come from a name match in PubMed. The badges now say how the entry was made and what the papers rest on.
 */
const t: Translate = (key, options) => i18n.t(key, options);
const CLAIM = /verified|zweryfikowan|approved|zatwierdz|endorsed|rekomendowan|confirmed identity|potwierdzon/i;

describe("identity and provenance badges", () => {
  afterAll(async () => {
    await i18n.changeLanguage("en");
  });

  it("a hand-added entry gets no identity badge of its own", () => {
    expect(identityBadgeOf("high", { addedVia: "curated" })).toBeNull();
    expect(identityBadgeOf("high", { addedVia: "parent", executionId: null })).toBeNull();
  });

  it("a hand-added entry with papers the finder matched by name gets the caution", () => {
    const badge = identityBadgeOf("high", { addedVia: "curated", executionId: "cc36723f-3e44-422e-8117-0de6c371f3c4" });
    expect(badge?.ok).toBe(false);
    expect(badge?.labelKey).toBe("doctor-profile:identity.papersByNameLabel");
  });

  it("a finder entry ranked high names the ORCID on its papers", () => {
    expect(identityBadgeOf("high", { addedVia: "pubmed" })?.labelKey).toBe("doctor-profile:identity.orcidLabel");
    expect(identityBadgeOf("high")?.labelKey).toBe("doctor-profile:identity.orcidLabel");
  });

  it("the curated provenance names the public source without the finder's parts", () => {
    expect(curatedSourceOf("uniroma1.it · PubMed · Doctor Finder")).toBe("uniroma1.it");
    expect(curatedSourceOf("lumc.nl · PubMed · Doctor Finder · lumc.nl")).toBe("lumc.nl");
    expect(curatedSourceOf("gov.pl (national consultants), krzysztofdowgierd.pl, wssd.olsztyn.pl")).toBe("gov.pl (national consultants), krzysztofdowgierd.pl, wssd.olsztyn.pl");
    expect(curatedSourceOf("PubMed · Doctor Finder")).toBe("");
    expect(curatedSourceOf("")).toBe("");
    expect(curatedSourceOf(null)).toBe("");
  });

  it.each(["en", "pl"] as const)("no badge claims a check or an endorsement (%s)", async (locale) => {
    await i18n.changeLanguage(locale);
    const withSource = provenanceBadgeOf({ addedVia: "curated", publicSource: "uniroma1.it · PubMed · Doctor Finder" }, t);
    const noSource = provenanceBadgeOf({ addedVia: "curated", publicSource: "" }, t);
    expect(withSource?.title).toContain("uniroma1.it");
    expect(withSource?.title).not.toContain("PubMed");
    expect(noSource?.label).toBe(t("doctor-profile:provenance.curated"));
    expect(noSource?.title).toBeTruthy();
    for (const badge of [withSource, noSource]) {
      expect(badge?.label).not.toMatch(CLAIM);
    }
    for (const entry of [{ addedVia: "curated", executionId: "x" }, { addedVia: "pubmed" }, {}]) {
      for (const confidence of ["high", "low"]) {
        const badge = identityBadgeOf(confidence, entry);
        if (!badge) continue;
        expect(t(badge.labelKey)).not.toMatch(CLAIM);
        expect(t(badge.titleKey)).not.toMatch(CLAIM);
      }
    }
  });

  it("a parent or finder entry keeps its plain provenance label", () => {
    expect(provenanceBadgeOf({ addedVia: "parent", publicSource: "Family submission" }, t)).toEqual({ label: t("doctor-profile:provenance.parent"), title: null });
    expect(provenanceBadgeOf({ addedVia: "brand_new" }, t)).toBeNull();
    expect(provenanceBadgeOf({}, t)).toBeNull();
  });
});
