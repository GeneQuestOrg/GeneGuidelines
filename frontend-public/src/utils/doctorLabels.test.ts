import { describe, expect, it } from "vitest";
import { PUBLIC_DOCTORS } from "../data/publicDoctors";
import type { PublicDoctor } from "../types/doctor";
import { doctorLocation, placeLabel, practiceLocation, pubmedRoleLabel, tierForDisease } from "./doctorLabels";

const bySlug = (slug: string): PublicDoctor => {
  const doctor = PUBLIC_DOCTORS.find((d) => d.slug === slug);
  if (!doctor) {
    throw new Error(`fixture doctor not found: ${slug}`);
  }
  return doctor;
};

describe("tierForDisease", () => {
  it("returns the per-disease tier when the experience map has the slug", () => {
    const doctor: PublicDoctor = {
      ...bySlug("dowgierd"),
      pubmedRole: "research_leader",
      experienceByDisease: { mas: "research_participant" },
    };
    expect(tierForDisease(doctor, "mas")).toBe("research_participant");
    expect(tierForDisease(doctor, "fd")).toBe("research_leader");
  });

  it("falls back to the global pubmedRole when the slug is absent from the map", () => {
    const dowgierd = bySlug("dowgierd");
    // "xyz" is not in experienceByDisease → fall back to pubmedRole.
    expect(tierForDisease(dowgierd, "xyz")).toBe(dowgierd.pubmedRole);
  });

  it("falls back to the global pubmedRole when the disease is absent from the experience map", () => {
    const allecou = bySlug("allecou");
    // allecou is FD-only, so "mas" is not in experienceByDisease → fall back to pubmedRole.
    expect(allecou.experienceByDisease?.mas).toBeUndefined();
    expect(tierForDisease(allecou, "mas")).toBe(allecou.pubmedRole);
  });
});

describe("pubmedRoleLabel", () => {
  it("maps each role to its i18n key (callers resolve via t())", () => {
    expect(pubmedRoleLabel("research_leader")).toBe("doctorLabels.pubmedRole.researchLeader");
    expect(pubmedRoleLabel("research_participant")).toBe(
      "doctorLabels.pubmedRole.researchParticipant",
    );
    expect(pubmedRoleLabel("case_study_author")).toBe("doctorLabels.pubmedRole.caseStudyAuthor");
    expect(pubmedRoleLabel("unknown")).toBe("doctorLabels.pubmedRole.unknown");
  });
});

describe("doctorLocation", () => {
  const base = PUBLIC_DOCTORS[0] as PublicDoctor;

  it("prefers a real NPPES practice (City, ST) over the noisy top-level fields", () => {
    const d: PublicDoctor = {
      ...base, city: "WASHINGTON", country: "MD",
      practices: [{ type: "primary", name: "NIH", city: "Washington", state: "DC",
        country: "US", lat: 0, lng: 0, source: "nppes", confidence: "high" }],
    };
    expect(doctorLocation(d)).toBe("Washington, DC");
  });

  it("renders a US-state-abbrev mis-stored as country as City, ST", () => {
    const d: PublicDoctor = { ...base, city: "Houston", country: "TX", practices: [] };
    expect(doctorLocation(d)).toBe("Houston, TX");
  });

  // "MD" is Maryland and Moldova, "CA" California and Canada: the code alone cannot say which, so neither a state nor a country is claimed.
  it("shows only the city when the code is both a US state and a country", () => {
    expect(doctorLocation({ ...base, city: "Bethesda", country: "MD", practices: [] })).toBe("Bethesda");
    expect(doctorLocation({ ...base, city: "Toronto", country: "CA", practices: [] }, undefined, "pl")).toBe("Toronto");
  });

  it("collapses City, City duplication ('MD, MD' → 'MD')", () => {
    const d: PublicDoctor = { ...base, city: "MD", country: "MD", practices: [] };
    expect(doctorLocation(d)).toBe("MD");
  });

  // The audit found "Rome, IT" on the live profile: the ISO code, in both languages.
  it("names a real ISO country in the reader's language, never as its code", () => {
    const d: PublicDoctor = { ...base, city: "Rome", country: "IT", practices: [] };
    expect(doctorLocation(d)).toBe("Rome, Italy");
    expect(doctorLocation(d, undefined, "pl")).toBe("Rome, Włochy");
    expect(doctorLocation({ ...base, city: "Olsztyn", country: "PL", practices: [] }, undefined, "pl")).toBe("Olsztyn, Polska");
  });

  it("shows a stored country name as written and an unknown code as stored", () => {
    expect(doctorLocation({ ...base, city: "Leiden", country: "Netherlands", practices: [] }, undefined, "pl")).toBe("Leiden, Netherlands");
    expect(doctorLocation({ ...base, city: "Somewhere", country: "XY", practices: [] })).toBe("Somewhere, XY");
  });

  it("says location not listed when nothing usable is present", () => {
    const d: PublicDoctor = { ...base, city: "—", country: "—", practices: [] };
    expect(doctorLocation(d)).toBe("Location not listed");
  });
});

describe("practiceLocation", () => {
  const doctor = { country: "IT" };

  it("names the country of a practice in the reader's language, taking the doctor's when the practice has none", () => {
    const practice = { type: "primary", name: "Sapienza", city: "Rome", lat: null, lng: null };
    expect(practiceLocation(practice, doctor, "en")).toBe("Rome, Italy");
    expect(practiceLocation(practice, doctor, "pl")).toBe("Rome, Włochy");
  });

  it("keeps a registry practice as City, ST", () => {
    const practice = { type: "primary", name: "NIH", city: "Bethesda", state: "MD", country: "US", lat: 0, lng: 0, source: "nppes" as const };
    expect(practiceLocation(practice, { country: "US" }, "pl")).toBe("Bethesda, MD");
  });

  it("gives nothing for a practice with no usable place", () => {
    expect(placeLabel({ city: "—", country: "—" }, "en")).toBe("");
    expect(placeLabel({ city: "", country: "UN" }, "en")).toBe("");
  });
});
