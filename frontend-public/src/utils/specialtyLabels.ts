import backendEnums from "../generated/backendEnums.json";
import type { ClinicalSpecialty } from "../types/doctor";
import { looksLikeCode, type Translate } from "./ownValue";

/**
 * Specialty names in the page's language.
 *
 * Polish pages showed the English NUCC label ("Pediatric Endocrinology") because the card, the profile and the map printed `labelEn` or the legacy `specialty` string. Every specialty the backend can send has a key in the `specialties` catalogue: the NUCC codes the NPPES step can attach (by code), the classification each one carries as its filter group, and the free text a human wrote (the curated seed, the default a family's submission gets). The vocabularies come from generated/backendEnums.json (backend/scripts/export_ui_enums.py), and enumLabels.test.ts checks each value has an English and a Polish label.
 */

const fields = backendEnums.fields as Readonly<Record<string, readonly string[]>>;

/** Key for a group or a free-text value: lowercase ASCII words joined by "-" ("Allergy & Immunology" → "allergy-immunology"). */
export function specialtySlug(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

const NUCC_CODES = new Set(fields["doctor.clinicalSpecialty.code"] ?? []);
const GROUP_KEYS = new Set((fields["doctor.clinicalSpecialty.group"] ?? []).map(specialtySlug));
const TEXT_KEYS = new Set((fields["doctor.specialty.text"] ?? []).map(specialtySlug));

/** Text written by a person or a registry, shown as written; "" for nothing or a value shaped like a code. */
function asWritten(text: string | null | undefined): string {
  const trimmed = (text ?? "").trim();
  return trimmed && !looksLikeCode(trimmed) ? trimmed : "";
}

/**
 * The name of a canonical (NUCC) specialty in `lang`. A code the page knows reads from the catalogue. A code it does not know (NPPES can return one our table lacks) falls back to the backend's own label, Polish when it sent one, and never to the code itself; "" when there is no usable label.
 */
export function clinicalSpecialtyLabel(
  specialty: Pick<ClinicalSpecialty, "canonicalCode" | "labelEn" | "labelPl">,
  t: Translate,
  lang: string,
): string {
  const code = (specialty.canonicalCode ?? "").trim();
  if (NUCC_CODES.has(code)) {
    return t(`specialties:nucc.${code}`);
  }
  if (lang.startsWith("pl")) {
    const pl = asWritten(specialty.labelPl);
    if (pl) return pl;
  }
  return asWritten(specialty.labelEn);
}

/** The name of a specialty filter group (a NUCC classification such as "Pediatrics"); a group the page does not know is shown as written, "" when it is empty or code-shaped. */
export function specialtyGroupLabel(group: string | null | undefined, t: Translate): string {
  const text = (group ?? "").trim();
  const key = specialtySlug(text);
  if (key && GROUP_KEYS.has(key)) {
    return t(`specialties:group.${key}`);
  }
  return asWritten(text);
}

/** A specialty a person wrote as free text: a known value (the curated seed's, a family submission's default) is translated, anything else a family typed is shown as written. */
export function specialtyText(text: string | null | undefined, t: Translate): string {
  const trimmed = (text ?? "").trim();
  const key = specialtySlug(trimmed);
  if (key && TEXT_KEYS.has(key)) {
    return t(`specialties:text.${key}`);
  }
  return asWritten(trimmed);
}

const VERIFIED_CONFIDENCE = new Set(["high", "medium"]);

/**
 * The specialty line of a doctor in `lang`, or "" when there is none (the caller says "Specialty not verified").
 *
 * A verified NUCC specialty comes first. A finder row's legacy `specialty` string repeats the label of one of its NUCC entries and is named through that entry's code; any other value is text a person wrote ({@link specialtyText}).
 */
export function doctorSpecialtyLabel(
  doctor: {
    readonly specialty?: string | null;
    readonly clinicalSpecialties?: readonly ClinicalSpecialty[];
  },
  t: Translate,
  lang: string,
): string {
  const specialties = doctor.clinicalSpecialties ?? [];
  const verified = specialties.find((s) => VERIFIED_CONFIDENCE.has(s.confidence));
  if (verified) {
    const label = clinicalSpecialtyLabel(verified, t, lang);
    if (label) return label;
  }
  const text = (doctor.specialty ?? "").trim();
  if (!text) return "";
  const mirrored = specialties.find((s) => (s.labelEn ?? "").trim() === text);
  if (mirrored) {
    return clinicalSpecialtyLabel(mirrored, t, lang) || specialtyText(text, t);
  }
  return specialtyText(text, t);
}
