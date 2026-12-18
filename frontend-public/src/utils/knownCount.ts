/** A count the API actually sent: a non-negative whole number, or null when it is missing or malformed, so the page leaves it out instead of printing "undefined" or a made-up 0. */
export function knownCount(value: unknown): number | null {
  return typeof value === "number" && Number.isInteger(value) && value >= 0 ? value : null;
}
