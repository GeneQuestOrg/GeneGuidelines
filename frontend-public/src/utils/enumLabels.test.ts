import { readFileSync } from "node:fs";
import type { TFunction } from "i18next";
import { describe, expect, it } from "vitest";
import backendEnums from "../generated/backendEnums.json";
import type { PubmedRole } from "../types/doctor";
import { bibliographyCategoryLabel } from "./bibliography";
import {
  addedViaLabelKey,
  authorPositionLabel,
  doctorRoleText,
  doctorScopeLabelKey,
  identityBadgeOf,
  isResearchAuthorEntry,
  practiceTypeLabel,
  pubmedRoleLabel,
  reachabilityLabel,
  recencyLabel,
  specialtySourceBadge,
} from "./doctorLabels";
import { foundationScopeLabel } from "./foundationLabels";
import { looksLikeCode, type Translate } from "./ownValue";
import { clinicalSpecialtyLabel, specialtyGroupLabel, specialtyText } from "./specialtyLabels";
import { diseaseStatusCopy, prStatusCopy } from "./statusCopy";
import { trialPhaseLabel, trialStatusLabel } from "./trialLabels";

/**
 * Raw codes reached the live site on 2026-12-18: finder role codes such as "active_contributor" on doctor profiles, the word "country" on foundation cards. generated/backendEnums.json lists every value the backend can return for a field the public site renders (backend/scripts/export_ui_enums.py; backend/tests/test_ui_enum_export.py keeps it current). Each value must get a label from the helper the page uses, in English and in Polish, read from the locale files themselves; an unknown value must get a neutral label or nothing, never the code.
 */
type Locale = "en" | "pl";
const LOCALES: readonly Locale[] = ["en", "pl"];
const MISSING = "MISSING_TRANSLATION:";

const catalogs = new Map<string, unknown>();
function catalog(locale: Locale, ns: string): unknown {
  const id = `${locale}/${ns}`;
  if (!catalogs.has(id)) {
    catalogs.set(id, JSON.parse(readFileSync(new URL(`../locales/${id}.json`, import.meta.url), "utf-8")));
  }
  return catalogs.get(id);
}

/** A `t` that reads the locale JSON directly: a namespace-qualified key resolves to its string (with {{x}} filled in) or to a marker the assertions catch. */
function localeT(locale: Locale): Translate {
  return (key, options) => {
    const sep = key.indexOf(":");
    if (sep < 0) return `${MISSING}${key}`;
    let node: unknown = catalog(locale, key.slice(0, sep));
    for (const part of key.slice(sep + 1).split(".")) {
      node = node != null && typeof node === "object" ? (node as Record<string, unknown>)[part] : undefined;
    }
    if (typeof node !== "string" || node.trim() === "") return `${MISSING}${key}`;
    return node.replace(/{{\s*(\w+)\s*}}/g, (_match, name: string) => String(options?.[name] ?? ""));
  };
}

const asTFunction = (t: Translate): TFunction => t as unknown as TFunction;
const orEmpty = (key: string | null, t: Translate): string => (key ? t(key) : "");

/** The label each field gets on the page, from the helper the page calls. "" means the page renders nothing. */
const LABEL: Readonly<Record<string, (value: string, t: Translate, locale: Locale) => string>> = {
  "bibliography.shelfKind": (v, t) => bibliographyCategoryLabel(v, t),
  "disease.status": (v, t) => diseaseStatusCopy(v, asTFunction(t)).label,
  "doctor.addedVia": (v, t) => orEmpty(addedViaLabelKey(v), t),
  "doctor.clinicalSpecialty.code": (v, t, locale) => clinicalSpecialtyLabel({ canonicalCode: v, labelEn: "" }, t, locale),
  "doctor.clinicalSpecialty.group": (v, t) => specialtyGroupLabel(v, t),
  "doctor.clinicalSpecialty.source": (v, t) => specialtySourceBadge(v, t),
  "doctor.experienceByDisease": (v, t) => t(`common:${pubmedRoleLabel(v as PubmedRole)}`),
  "doctor.facility.paediatricCapability": (v, t) => orEmpty(doctorScopeLabelKey(v), t),
  "doctor.identityConfidence": (v, t) => orEmpty(identityBadgeOf(v)?.labelKey ?? null, t),
  "doctor.listedAs": (v, t) => (isResearchAuthorEntry({ listedAs: v }) ? t("doctor-profile:researchAuthor.title") : ""),
  "doctor.practice.type": (v, t) => practiceTypeLabel(v, t),
  "doctor.publication.position": (v, t) => authorPositionLabel(v, t),
  "doctor.pubmedRole": (v, t) => t(`common:${pubmedRoleLabel(v as PubmedRole)}`),
  "doctor.reachability": (v, t) => reachabilityLabel(v, t),
  "doctor.recencyBand": (v, t) => recencyLabel(v, t),
  "doctor.role.finderCode": (v, t) => doctorRoleText(v, t),
  "doctor.scope.key": (v, t) => orEmpty(doctorScopeLabelKey(v), t),
  "doctor.specialty.text": (v, t) => specialtyText(v, t),
  // A single-country organisation's reach is the country's name.
  "foundation.scope": (v, t, locale) => foundationScopeLabel({ scope: v, city: null, country: "PL" }, t, locale),
  "guidelinePr.status": (v, t) => prStatusCopy(v, asTFunction(t)).label,
  "trial.phase": (v, t) => trialPhaseLabel(v, t),
  "trial.status": (v, t) => trialStatusLabel(v, t),
};

/** Values the page deliberately shows nothing for, each with the reason. */
const SILENT: Readonly<Record<string, readonly string[]>> = {
  // Only the two ends of the identity scale carry a signal; "medium" gets no badge.
  "doctor.identityConfidence": ["medium"],
  // The profile only says something when the entry is NOT a clinician.
  "doctor.listedAs": ["clinician"],
  // No availability line when availability is unknown.
  "doctor.reachability": ["unknown"],
  // A phase nobody recorded is not shown.
  "trial.phase": ["Unknown"],
};

const fields = backendEnums.fields as Readonly<Record<string, readonly string[]>>;

describe("every backend enum value the public site renders has a label in English and Polish", () => {
  it("covers every exported field", () => {
    expect(Object.keys(fields).length).toBeGreaterThan(0);
    expect(Object.keys(fields).filter((field) => !(field in LABEL))).toEqual([]);
  });

  for (const [field, values] of Object.entries(fields)) {
    describe(field, () => {
      for (const value of values) {
        it.each(LOCALES)(`${value} (%s)`, (locale) => {
          const label = LABEL[field](value, localeT(locale), locale);
          if ((SILENT[field] ?? []).includes(value)) {
            expect(label).toBe("");
            return;
          }
          expect(label).not.toContain(MISSING);
          expect(label.trim()).not.toBe("");
          expect(looksLikeCode(label)).toBe(false);
          // A stored code ("withdrawn", "active_2y") must come back as a label. A stored value that is already words ("Phase 2", "Observational") may read the same once it has come through the locale file.
          if (/^[a-z0-9_-]+$/.test(value)) {
            expect(label).not.toBe(value);
          }
        });
      }
    });
  }
});

describe("an unknown value gets a neutral label or nothing, never the code", () => {
  const UNKNOWN = "brand_new_value";

  for (const field of Object.keys(LABEL)) {
    it.each(LOCALES)(`${field} (%s)`, (locale) => {
      const label = LABEL[field](UNKNOWN, localeT(locale), locale);
      expect(label).not.toContain(MISSING);
      expect(label).not.toContain(UNKNOWN);
      expect(label).not.toContain("brand new value");
    });
  }

  it.each(LOCALES)("names the neutral label where the page shows one (%s)", (locale) => {
    const t = localeT(locale);
    expect(specialtySourceBadge(UNKNOWN, t)).toBe(t("common:doctorLabels.specialtySource.unspecified"));
    expect(recencyLabel(UNKNOWN, t)).toBe(t("common:doctorLabels.recency.unknown"));
    expect(trialStatusLabel(UNKNOWN, t)).toBe(t("common:trialLabels.status.unknown"));
    expect(t(`common:${pubmedRoleLabel(UNKNOWN as PubmedRole)}`)).toBe(t("common:doctorLabels.pubmedRole.unknown"));
    expect(diseaseStatusCopy(UNKNOWN, asTFunction(t)).label).toBe(t("common:status.aiDraft.label"));
    expect(prStatusCopy(UNKNOWN, asTFunction(t)).label).toBe(t("common:prStatus.pending.label"));
  });

  it("does not read a value named like an object property", () => {
    const t = localeT("en");
    for (const field of Object.keys(LABEL)) {
      for (const name of ["constructor", "toString", "__proto__", "hasOwnProperty"]) {
        expect(LABEL[field](name, t, "en")).not.toMatch(/function|\[object|native code/i);
      }
    }
  });
});

describe("labels the helpers' own normalising handles", () => {
  it.each(LOCALES)("trial statuses as ClinicalTrials.gov writes them (%s)", (locale) => {
    const t = localeT(locale);
    expect(trialStatusLabel("ACTIVE_NOT_RECRUITING", t)).toBe(trialStatusLabel("active_not_recruiting", t));
    expect(trialStatusLabel("Active, not recruiting", t)).toBe(trialStatusLabel("active_not_recruiting", t));
    expect(trialStatusLabel("ENROLLING_BY_INVITATION", t)).not.toBe(t("common:trialLabels.status.unknown"));
  });

  it("trial phases written in other ways", () => {
    const en = localeT("en");
    const pl = localeT("pl");
    expect(trialPhaseLabel("PHASE1, PHASE2", en)).toBe("Phase 1/2");
    expect(trialPhaseLabel("Phase 1/2", pl)).toBe("Faza 1/2");
    expect(trialPhaseLabel("EARLY_PHASE1", en)).toBe("Early phase 1");
    expect(trialPhaseLabel("N/A", en)).toBe("");
    expect(trialPhaseLabel(null, en)).toBe("");
  });

  it("a curated role is shown as written, a finder code is translated", () => {
    const pl = localeT("pl");
    expect(doctorRoleText("National Consultant in maxillofacial surgery", pl)).toBe("National Consultant in maxillofacial surgery");
    expect(doctorRoleText("active_contributor", pl)).toBe("Aktywny autor publikacji");
    expect(doctorRoleText("orthopaedic surgeon", pl)).toBe("orthopaedic surgeon");
  });

  it("a set-aside paper's free-text tag is shown as written", () => {
    expect(bibliographyCategoryLabel("off-topic", localeT("en"))).toBe("off-topic");
    expect(bibliographyCategoryLabel("", localeT("en"))).toBe("");
  });
});
