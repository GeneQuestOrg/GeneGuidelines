/**
 * The labels the backend needs to server-render a page (backend/seo/), taken from the locale catalogues the app itself reads.
 *
 * The Docker image ships only `dist/` (Dockerfile.backend copies frontend-public/dist to /app/static), not `src/locales`, so build.mjs writes this map to `dist/_ssr-strings.json`. One source of truth: a label changed in a catalogue changes in the server-rendered page on the next build, and nothing is translated twice.
 *
 * Each entry is `flatKey: [catalogue, dotted.path]`. The `ssr.*` block in seo.json holds the few strings no view needed before.
 */
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

export const SSR_LOCALES = ["en", "pl"];

const SOURCES = {
  siteTitle: ["seo", "siteTitle"],
  siteDescription: ["seo", "siteDescription"],
  titleSuffix: ["seo", "titleSuffix"],
  linkGuidelines: ["seo", "linkGuidelines"],
  linkDiseases: ["seo", "linkDiseases"],
  linkAllDoctors: ["seo", "linkAllDoctors"],
  linkAbout: ["seo", "linkAbout"],
  footerDesc: ["common", "footer.desc"],
  notListed: ["disease", "notListedBadge"],
  factGene: ["disease-map", "factGene"],
  factOmim: ["disease-map", "factOmim"],
  factInheritance: ["disease-map", "factInheritance"],
  factPrevalence: ["disease-map", "factPrevalence"],
  diseasesTitle: ["disease-index", "title"],
  guidelinesTitle: ["guidelines", "titleWhatGuidelinesSay"],
  versionNoGuideline: ["guidelines", "versionNoGuideline"],
  noGuidelineTitle: ["guidelines", "gateNoSourcesTitle"],
  noGuidelineBody: ["guidelines", "gateNoSourcesBody"],
  sectionNoSourceNote: ["guidelines", "sectionNoSourceNote"],
  clinicalSummaryHeading: ["guidelines", "clinicalSummaryToggle"],
  clinicalSummaryNote: ["guidelines", "clinicalSummaryNote"],
  shelfTitle: ["guidelines", "sourceShelfTitleParent"],
  basedOn: ["guidelines", "basedOnLabel"],
  pmidLabel: ["guidelines", "pmidLabel"],
  doctorsTitle: ["doctors-page", "title"],
  doctorsLead: ["doctors-page", "lead"],
  doctorsProvenance: ["doctors-page", "provenance.lead"],
  doctorDiseases: ["doctor-profile", "diseases.title"],
  trialsTitle: ["trials", "title"],
  trialsLead: ["trials", "lead"],
  trialsProvenance: ["trials", "provenance"],
  trialsRegistryLink: ["trials", "openOnClinicalTrials"],
  trialsStatus: ["trials", "filterStatusLabel"],
  trialsPhase: ["trials", "filterPhaseLabel"],
  // One label per stored trial status, so server-rendered pages never print the code (backend/seo/pages.py _trial).
  trialStatus_recruiting: ["common", "trialLabels.status.recruiting"],
  trialStatus_active_not_recruiting: ["common", "trialLabels.status.activeNotRecruiting"],
  trialStatus_completed: ["common", "trialLabels.status.completed"],
  trialStatus_not_yet_recruiting: ["common", "trialLabels.status.notYetRecruiting"],
  trialStatus_enrolling_by_invitation: ["common", "trialLabels.status.enrollingByInvitation"],
  trialStatus_suspended: ["common", "trialLabels.status.suspended"],
  trialStatus_terminated: ["common", "trialLabels.status.terminated"],
  trialStatus_withdrawn: ["common", "trialLabels.status.withdrawn"],
};

// Codes Intl names that are not countries (the same list as src/utils/countryName.ts).
const NOT_A_COUNTRY = new Set(["EU", "EZ", "UN", "QO", "XA", "XB", "ZZ"]);

function regionName(locale, code) {
  const name = new Intl.DisplayNames([locale], { type: "region", fallback: "none" }).of(code);
  return name && name !== code ? name : undefined;
}

/** Every two-letter code ICU names in all SSR locales (a code named in one language only, such as Sark, is left out so the locales keep the same keys). */
function countryCodes() {
  const codes = [];
  for (let a = 65; a <= 90; a += 1) {
    for (let b = 65; b <= 90; b += 1) {
      const code = String.fromCharCode(a, b);
      if (!NOT_A_COUNTRY.has(code) && SSR_LOCALES.every((locale) => regionName(locale, code))) codes.push(code);
    }
  }
  return codes;
}

/** `country_IT: "Italy"` for every country code, so a server-rendered page says "Italy" / "Włochy" where the app does, never "IT" (backend/seo/pages.py _region). Node's ICU carries the same CLDR names the browser's Intl.DisplayNames uses. */
function countryNames(locale, codes) {
  return Object.fromEntries(codes.map((code) => [`country_${code}`, regionName(locale, code)]));
}

/** `specialty_nucc_<code>` and `specialty_text_<slug>` from the specialties catalogue, the labels the app's specialtyLabels.ts reads (backend/seo/pages.py _specialty). */
function specialtyLabels(locale) {
  const catalogue = load(locale, "specialties");
  const out = {};
  for (const [code, label] of Object.entries(catalogue.nucc ?? {})) out[`specialty_nucc_${code}`] = label;
  for (const [slug, label] of Object.entries(catalogue.text ?? {})) out[`specialty_text_${slug}`] = label;
  return out;
}

function load(locale, catalogue) {
  const path = fileURLToPath(
    new URL(`../src/locales/${locale}/${catalogue}.json`, import.meta.url),
  );
  return JSON.parse(readFileSync(path, "utf8"));
}

function pick(object, dotted) {
  return dotted.split(".").reduce((node, key) => (node == null ? undefined : node[key]), object);
}

/** `{ en: { flatKey: label }, pl: { … } }`; throws when a catalogue lost a key, so the build fails instead of the page. */
export function buildSsrStrings() {
  const out = {};
  const codes = countryCodes();
  for (const locale of SSR_LOCALES) {
    const cache = {};
    const labels = {};
    for (const [flatKey, [catalogue, dotted]] of Object.entries(SOURCES)) {
      cache[catalogue] ??= load(locale, catalogue);
      const value = pick(cache[catalogue], dotted);
      if (typeof value !== "string" || value.trim() === "") {
        throw new Error(`ssr-strings: ${locale}/${catalogue}.json has no "${dotted}"`);
      }
      labels[flatKey] = value;
    }
    const ssr = (cache.seo ??= load(locale, "seo")).ssr ?? {};
    for (const [key, value] of Object.entries(ssr)) {
      labels[key] = value;
    }
    Object.assign(labels, countryNames(locale, codes), specialtyLabels(locale));
    out[locale] = labels;
  }
  return out;
}
