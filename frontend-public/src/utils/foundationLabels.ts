import { countryName } from "./countryName";
import { ownValue, type Translate } from "./ownValue";

const SCOPE_KEYS: Readonly<Record<string, string>> = {
  global: "disease-map:foundationScopeGlobal",
  regional: "disease-map:foundationScopeRegional",
  city: "disease-map:foundationScopeCity",
};

interface FoundationPlace {
  readonly scope: string;
  readonly city: string | null;
  readonly country: string | null;
}

/**
 * The organisation's reach under its name. The finder stores a scope of global, regional, country or city; for "country" the reach is the country itself, so its name is shown, and nothing when no country is recorded. Any other stored value (older seed labels such as "International") shows nothing rather than raw text.
 */
export function foundationScopeLabel(f: FoundationPlace, t: Translate, lang: string): string {
  const scope = f.scope.trim().toLowerCase();
  if (scope === "country") return countryName(f.country, lang);
  const key = ownValue(SCOPE_KEYS, scope);
  return key ? t(key) : "";
}

/** City and country below the name; the country is left out when the reach line already names it. */
export function foundationLocationLine(f: FoundationPlace, lang: string): string {
  const isCountryScope = f.scope.trim().toLowerCase() === "country";
  return [f.city, isCountryScope ? "" : countryName(f.country, lang)].filter(Boolean).join(" · ");
}
