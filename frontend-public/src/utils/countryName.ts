/**
 * Display name of a stored country value in the reader's language.
 *
 * The finders store ISO 3166-1 alpha-2 codes ("US", "PL"); older rows hold a name as written ("United States", "Germany"). A two-letter code becomes the country's name in `lang` ("United States", "Stany Zjednoczone"); any other text is shown as stored. Empty values give "".
 */

// Two-letter region codes that name no country (European Union, Eurozone, United Nations, Outlying Oceania, pseudo-locales, unknown region). "UN" is what a cut-off "United States" looked like in the trials seed, so these show nothing rather than a wrong place.
const NOT_A_COUNTRY = new Set(["EU", "EZ", "UN", "QO", "XA", "XB", "ZZ"]);

const displayNamesByLang = new Map<string, Intl.DisplayNames | null>();

function regionNames(lang: string): Intl.DisplayNames | null {
  if (!displayNamesByLang.has(lang)) {
    let names: Intl.DisplayNames | null = null;
    try {
      names = new Intl.DisplayNames([lang], { type: "region", fallback: "none" });
    } catch {
      names = null;
    }
    displayNamesByLang.set(lang, names);
  }
  return displayNamesByLang.get(lang) ?? null;
}

/** True for a two-letter code that names a country or territory ("IT", "US"); false for a grouping ("EU", "UN"), a code no country has ("XY") and anything that is not two letters. */
export function isCountryCode(value: string | null | undefined): boolean {
  const raw = (value ?? "").trim();
  if (!/^[A-Za-z]{2}$/.test(raw)) {
    return false;
  }
  const code = raw.toUpperCase();
  if (NOT_A_COUNTRY.has(code)) {
    return false;
  }
  try {
    return regionNames("en")?.of(code) !== undefined;
  } catch {
    return false;
  }
}

export function countryName(value: string | null | undefined, lang: string): string {
  const raw = (value ?? "").trim();
  if (!raw) {
    return "";
  }
  if (!/^[A-Za-z]{2}$/.test(raw)) {
    return raw;
  }
  const code = raw.toUpperCase();
  if (NOT_A_COUNTRY.has(code)) {
    return "";
  }
  let name: string | undefined;
  try {
    name = regionNames(lang)?.of(code);
  } catch {
    name = undefined;
  }
  return name ?? code;
}
