import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import type { ClinicalSpecialty } from "../types/doctor";
import type { Translate } from "./ownValue";
import {
  clinicalSpecialtyLabel,
  doctorSpecialtyLabel,
  specialtyGroupLabel,
  specialtySlug,
  specialtyText,
} from "./specialtyLabels";

/** Polish pages showed the English specialty ("Pediatric Endocrinology", "Maxillofacial surgery"): the card, the profile and the map printed the NUCC label or the stored string. */
type Locale = "en" | "pl";
const catalogs: Record<Locale, unknown> = {
  en: JSON.parse(readFileSync(new URL("../locales/en/specialties.json", import.meta.url), "utf-8")),
  pl: JSON.parse(readFileSync(new URL("../locales/pl/specialties.json", import.meta.url), "utf-8")),
};

function localeT(locale: Locale): Translate {
  return (key) => {
    const [ns, path] = key.split(":");
    if (ns !== "specialties") return `MISSING:${key}`;
    let node: unknown = catalogs[locale];
    for (const part of path.split(".")) {
      node = node != null && typeof node === "object" ? (node as Record<string, unknown>)[part] : undefined;
    }
    return typeof node === "string" ? node : `MISSING:${key}`;
  };
}

const nppes = (code: string, labelEn: string, confidence: ClinicalSpecialty["confidence"] = "high"): ClinicalSpecialty => ({
  canonicalCode: code,
  labelEn,
  group: "Pediatrics",
  source: "nppes",
  confidence,
});

describe("clinicalSpecialtyLabel", () => {
  it("names a NUCC code in the page's language", () => {
    const s = nppes("2080P0205X", "Pediatric Endocrinology");
    expect(clinicalSpecialtyLabel(s, localeT("en"), "en")).toBe("Pediatric Endocrinology");
    expect(clinicalSpecialtyLabel(s, localeT("pl"), "pl")).toBe("Endokrynologia dziecięca");
  });

  it("falls back to the backend's label for a code the page does not know, never to the code", () => {
    const unknown = { canonicalCode: "999X00000X", labelEn: "New Taxonomy Entry", labelPl: null };
    expect(clinicalSpecialtyLabel(unknown, localeT("en"), "en")).toBe("New Taxonomy Entry");
    expect(clinicalSpecialtyLabel({ ...unknown, labelPl: "Nowa specjalizacja" }, localeT("pl"), "pl")).toBe("Nowa specjalizacja");
    expect(clinicalSpecialtyLabel({ canonicalCode: "999X00000X", labelEn: "" }, localeT("pl"), "pl")).toBe("");
    expect(clinicalSpecialtyLabel({ canonicalCode: "999X00000X", labelEn: "some_code" }, localeT("pl"), "pl")).toBe("");
  });
});

describe("doctorSpecialtyLabel", () => {
  it("translates a finder row through its verified NUCC code", () => {
    const doctor = { specialty: "Clinical Genetics (M.D.)", clinicalSpecialties: [nppes("207SG0201X", "Clinical Genetics (M.D.)")] };
    expect(doctorSpecialtyLabel(doctor, localeT("pl"), "pl")).toBe("Genetyka kliniczna (lekarz)");
  });

  it("translates a legacy string that repeats an unverified NUCC entry through that entry", () => {
    const doctor = { specialty: "Ophthalmology", clinicalSpecialties: [nppes("207W00000X", "Ophthalmology", "low")] };
    expect(doctorSpecialtyLabel(doctor, localeT("pl"), "pl")).toBe("Okulistyka");
  });

  it("translates the curated seed's free text and the family-submission default", () => {
    expect(doctorSpecialtyLabel({ specialty: "Maxillofacial surgery" }, localeT("pl"), "pl")).toBe("Chirurgia szczękowo-twarzowa");
    expect(doctorSpecialtyLabel({ specialty: "Pathology · bone biology" }, localeT("pl"), "pl")).toBe("Patologia · biologia kości");
    expect(doctorSpecialtyLabel({ specialty: "Clinician" }, localeT("pl"), "pl")).toBe("Lekarz");
  });

  it("shows what a family typed as written, and nothing for an empty or code-shaped value", () => {
    expect(doctorSpecialtyLabel({ specialty: "Chirurg dziecięcy" }, localeT("pl"), "pl")).toBe("Chirurg dziecięcy");
    expect(doctorSpecialtyLabel({ specialty: "" }, localeT("pl"), "pl")).toBe("");
    expect(doctorSpecialtyLabel({ specialty: "active_contributor" }, localeT("en"), "en")).toBe("");
  });
});

describe("group and text keys", () => {
  it("names a filter group in the page's language", () => {
    expect(specialtyGroupLabel("Pediatrics", localeT("pl"))).toBe("Pediatria");
    expect(specialtyGroupLabel("Psychiatry & Neurology", localeT("pl"))).toBe("Psychiatria i neurologia");
    expect(specialtyGroupLabel("", localeT("pl"))).toBe("");
  });

  it("builds keys i18next can address (no '.' or ':')", () => {
    expect(specialtySlug("Thoracic Surgery (Cardiothoracic Vascular Surgery)")).toBe("thoracic-surgery-cardiothoracic-vascular-surgery");
    expect(specialtySlug("Internal medicine · bone metabolism")).toBe("internal-medicine-bone-metabolism");
    expect(specialtyText("constructor", localeT("en"))).toBe("constructor");
  });
});
