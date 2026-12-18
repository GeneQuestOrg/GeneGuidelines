import { describe, expect, it } from "vitest";
import { PUBLIC_DOCTORS } from "../data/publicDoctors";
import type { PublicDoctor } from "../types/doctor";
import { addedViaOf, filterDoctors } from "./doctorFilters";
import { attachDoctorDistances, type DoctorWithDistance } from "./doctorSort";

const rows: readonly DoctorWithDistance[] = attachDoctorDistances(PUBLIC_DOCTORS, null);

const slugs = (result: readonly DoctorWithDistance[]): string[] =>
  result.map((d) => d.slug);

describe("addedViaOf", () => {
  it("returns the explicit provenance when present", () => {
    expect(addedViaOf({ addedVia: "parent" })).toBe("parent");
  });

  it("falls back to pubmed when addedVia is missing", () => {
    expect(addedViaOf({})).toBe("pubmed");
  });
});

describe("filterDoctors", () => {
  it("returns every doctor when no disease is set", () => {
    const result = filterDoctors(rows, {});
    expect(result).toHaveLength(PUBLIC_DOCTORS.length);
  });

  it("filters to the subset matching a disease slug", () => {
    const all = filterDoctors(rows, {});
    const result = filterDoctors(rows, { diseaseSlug: "mas" });
    expect(result.length).toBeLessThan(all.length);
    expect(result.every((d) => d.diseases.includes("mas"))).toBe(true);
    // allecou/podstawski are fd-only, so they must drop out.
    expect(slugs(result)).not.toContain("allecou");
  });

  it("filters by source, treating missing addedVia as pubmed", () => {
    // Every fixture row is curated by hand; none was found by the PubMed finder.
    const curated = filterDoctors(rows, { source: "curated" });
    expect(slugs(curated)).toContain("dowgierd");
    expect(slugs(curated)).toContain("allecou");
    expect(filterDoctors(rows, { source: "pubmed" })).toHaveLength(0);
    const legacy: DoctorWithDistance = {
      ...(PUBLIC_DOCTORS[0] as PublicDoctor),
      slug: "legacy",
      km: null,
      addedVia: undefined,
    };
    expect(slugs(filterDoctors([legacy], { source: "pubmed" }))).toEqual(["legacy"]);
    // No fixture is parent-added, so the parent source yields nothing.
    expect(filterDoctors(rows, { source: "parent" })).toHaveLength(0);
  });

  it("keeps only doctors with a parent signal when parentOnly is set", () => {
    // No fixture carries a recommendation (the one that did was never submitted by anyone).
    expect(filterDoctors(rows, { parentOnly: true })).toHaveLength(0);
    const base = PUBLIC_DOCTORS[0] as PublicDoctor;
    const recommended: DoctorWithDistance = {
      ...base,
      slug: "recommended",
      km: null,
      parentRecs: [{ text: "A family's moderated recommendation.", by: "parent", region: "", date: "2026-12-01" }],
    };
    const result = filterDoctors([...rows, recommended], { parentOnly: true });
    expect(slugs(result)).toEqual(["recommended"]);
  });

  it("ignores maxKm for rows without a known distance", () => {
    // No user location → every km is null → distance filter is a no-op.
    const result = filterDoctors(rows, { maxKm: 25 });
    expect(result).toHaveLength(PUBLIC_DOCTORS.length);
  });

  it("applies maxKm only when a row has a known distance", () => {
    const near: DoctorWithDistance = { ...(PUBLIC_DOCTORS[0] as PublicDoctor), km: 10 };
    const far: DoctorWithDistance = { ...(PUBLIC_DOCTORS[1] as PublicDoctor), km: 800 };
    const unknown: DoctorWithDistance = { ...(PUBLIC_DOCTORS[2] as PublicDoctor), km: null };
    const result = filterDoctors([near, far, unknown], { maxKm: 100 });
    expect(slugs(result)).toEqual([near.slug, unknown.slug]);
  });

  it("filters by verified clinical specialty group and country", () => {
    const base = PUBLIC_DOCTORS[0] as PublicDoctor;
    const surgeonUS: DoctorWithDistance = {
      ...base, slug: "surg-us", country: "US", km: null,
      clinicalSpecialties: [
        { canonicalCode: "207X00000X", labelEn: "Orthopaedic Surgery", group: "Surgery",
          source: "nppes", confidence: "high" },
      ],
    };
    const endoPL: DoctorWithDistance = {
      ...base, slug: "endo-pl", country: "PL", km: null,
      clinicalSpecialties: [
        { canonicalCode: "207RE0101X", labelEn: "Endocrinology", group: "Internal Medicine",
          source: "nppes", confidence: "high" },
      ],
    };
    const rows = [surgeonUS, endoPL];
    expect(slugs(filterDoctors(rows, { specialtyGroup: "Surgery" }))).toEqual(["surg-us"]);
    expect(slugs(filterDoctors(rows, { country: "PL" }))).toEqual(["endo-pl"]);
    // A low-confidence specialty is not "verified" and won't match the group filter.
    const lowConf: DoctorWithDistance = {
      ...base, slug: "low", km: null,
      clinicalSpecialties: [
        { canonicalCode: "207X00000X", labelEn: "Orthopaedic Surgery", group: "Surgery",
          source: "inferred", confidence: "low" },
      ],
    };
    expect(filterDoctors([lowConf], { specialtyGroup: "Surgery" })).toHaveLength(0);
  });

  it("seesPatientsOnly keeps sees_patients AND expert_reachable (the 'Mara' rule)", () => {
    const base = PUBLIC_DOCTORS[0] as PublicDoctor;
    const clinician: DoctorWithDistance = { ...base, slug: "clin", reachability: "sees_patients", km: null };
    const expert: DoctorWithDistance = { ...base, slug: "mara", reachability: "expert_reachable", km: null };
    const unknown: DoctorWithDistance = { ...base, slug: "unk", reachability: "unknown", km: null };
    const result = filterDoctors([clinician, expert, unknown], { seesPatientsOnly: true });
    expect(slugs(result)).toEqual(["clin", "mara"]); // expert must NOT be hidden
  });
});
