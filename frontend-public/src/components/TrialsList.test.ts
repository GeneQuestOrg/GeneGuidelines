import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterAll, describe, expect, it } from "vitest";
import i18n from "../i18n";
import type { Trial } from "../types/trial";
import { TrialsList } from "./TrialsList";

/**
 * A trial card showed "Bethesda, UN": the country was printed as stored, and the seed held "UN", a cut-off "United States". The location now shows the country's name in the page's language, and a code that names no country is left out.
 */
function trial(nct: string, city: string | null, country: string | null): Trial {
  return {
    nct,
    title: nct,
    phase: "Phase 2",
    status: "recruiting",
    sponsor: "Sponsor",
    city,
    country,
    lat: null,
    lng: null,
    ageRange: null,
    principalInvestigator: null,
    eligibilitySummary: "",
    enrollmentTarget: null,
    enrolled: null,
    contact: null,
    lastSeen: null,
    diseases: [],
  };
}

async function locations(locale: "en" | "pl", trials: Trial[]): Promise<string[]> {
  await i18n.changeLanguage(locale);
  const html = renderToStaticMarkup(createElement(TrialsList, { trials }));
  return [...html.matchAll(/<dd>([^<]*)<\/dd>/g)].map((m) => m[1]);
}

describe("TrialsList location", () => {
  afterAll(async () => {
    await i18n.changeLanguage("en");
  });

  it("names the country from its code in the page's language", async () => {
    const list = [trial("NCT1", "Bethesda", "US"), trial("NCT2", null, "FR")];
    expect(await locations("en", list)).toEqual(["Bethesda, United States", "France"]);
    expect(await locations("pl", list)).toEqual(["Bethesda, Stany Zjednoczone", "Francja"]);
  });

  it("keeps a stored name and drops a code that names no country", async () => {
    const list = [trial("NCT1", "Boston", "United States"), trial("NCT2", "Bethesda", "UN"), trial("NCT3", null, "UN")];
    expect(await locations("en", list)).toEqual(["Boston, United States", "Bethesda"]);
  });
});
