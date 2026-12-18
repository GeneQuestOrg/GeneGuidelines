import { describe, expect, it } from "vitest";
import { countryName, isCountryCode } from "./countryName";

describe("countryName", () => {
  it("turns a two-letter code into the country's name in the reader's language", () => {
    expect(countryName("US", "en")).toBe("United States");
    expect(countryName("pl", "en")).toBe("Poland");
    expect(countryName("DE", "pl")).toBe("Niemcy");
  });

  it("shows a stored name as written", () => {
    expect(countryName("United States", "en")).toBe("United States");
    expect(countryName("  Germany ", "pl")).toBe("Germany");
  });

  it("shows nothing for an empty value or a code that names no country", () => {
    expect(countryName(null, "en")).toBe("");
    expect(countryName(undefined, "en")).toBe("");
    expect(countryName("  ", "en")).toBe("");
    expect(countryName("UN", "en")).toBe("");
    expect(countryName("EU", "pl")).toBe("");
  });

  it("falls back to the code when the language or the code is unknown", () => {
    expect(countryName("XY", "en")).toBe("XY");
    expect(countryName("FR", "not a language tag!")).toBe("FR");
  });
});

describe("isCountryCode", () => {
  it("is true only for a two-letter code that names a country or territory", () => {
    expect(isCountryCode("IT")).toBe(true);
    expect(isCountryCode("md")).toBe(true);
    expect(isCountryCode("NY")).toBe(false);
    expect(isCountryCode("EU")).toBe(false);
    expect(isCountryCode("XY")).toBe(false);
    expect(isCountryCode("Italy")).toBe(false);
    expect(isCountryCode(null)).toBe(false);
  });
});
