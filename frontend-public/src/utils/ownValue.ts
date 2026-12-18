/**
 * The value stored under `key` in a label map, or undefined. Reads own properties only, so a stored value named like an object property ("constructor", "toString") never picks up something from the prototype and reaches the page.
 */
export function ownValue<T>(map: Readonly<Record<string, T>>, key: string | null | undefined): T | undefined {
  return key != null && Object.prototype.hasOwnProperty.call(map, key) ? map[key] : undefined;
}

/** Translate function shape the label helpers take; i18next's `t` fits it. Keys are namespace-qualified ("common:…"), so the caller's default namespace does not matter. */
export type Translate = (key: string, options?: Record<string, unknown>) => string;

/** A stored value written the way the backend writes codes (snake_case). Shown raw it reads as "active_contributor", so a code without a label is left out rather than printed. */
export function looksLikeCode(value: string): boolean {
  return /^[a-z0-9]+(?:_[a-z0-9]+)+$/.test(value);
}
