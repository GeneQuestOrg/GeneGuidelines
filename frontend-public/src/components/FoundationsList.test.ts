import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterAll, describe, expect, it } from "vitest";
import i18n from "../i18n";
import type { Foundation } from "../types/foundation";
import { FoundationsList } from "./FoundationsList";

/**
 * The reach shown under a foundation's name. Pages showed the raw stored word "country" (uppercased by CSS) because the component printed the scope value as is; the reach is now a label, the country's name for a single-country organisation, and nothing for a value the page does not know.
 */
function foundation(overrides: Partial<Foundation>): Foundation {
  return {
    name: "Example Foundation",
    scope: "global",
    url: "example.org",
    city: null,
    country: null,
    services: [],
    diseases: ["fop"],
    ...overrides,
  };
}

async function render(locale: "en" | "pl", foundations: Foundation[]): Promise<string> {
  await i18n.changeLanguage(locale);
  return renderToStaticMarkup(createElement(FoundationsList, { foundations }));
}

function scopes(html: string): string[] {
  return [...html.matchAll(/<span class="foundation-card__scope">([^<]*)<\/span>/g)].map((m) => m[1]);
}

function locations(html: string): string[] {
  return [...html.matchAll(/<p class="foundation-card__loc">([^<]*)<\/p>/g)].map((m) => m[1]);
}

describe("FoundationsList reach", () => {
  afterAll(async () => {
    await i18n.changeLanguage("en");
  });

  it("names the country for a single-country organisation, in the page's language", async () => {
    const list = [foundation({ name: "A", scope: "country", country: "US" })];
    expect(scopes(await render("en", list))).toEqual(["United States"]);
    expect(scopes(await render("pl", list))).toEqual(["Stany Zjednoczone"]);
  });

  it("shows a stored country name as written and nothing when no country is recorded", async () => {
    const html = await render("en", [
      foundation({ name: "A", scope: "country", country: "Germany" }),
      foundation({ name: "B", scope: "country", country: null }),
    ]);
    expect(scopes(html)).toEqual(["Germany"]);
    expect(html).not.toMatch(/>country</i);
  });

  it("translates the other reach values", async () => {
    const list = [
      foundation({ name: "A", scope: "global" }),
      foundation({ name: "B", scope: "regional" }),
      foundation({ name: "C", scope: "city" }),
    ];
    expect(scopes(await render("en", list))).toEqual(["International", "Regional", "Local"]);
    expect(scopes(await render("pl", list))).toEqual(["Międzynarodowa", "Regionalna", "Lokalna"]);
  });

  it("never prints an unknown stored value", async () => {
    const html = await render("en", [
      foundation({ name: "A", scope: "International (clinical)" }),
      foundation({ name: "B", scope: "Poland" }),
    ]);
    expect(scopes(html)).toEqual([]);
    expect(html).not.toContain("International (clinical)");
    expect(html).not.toContain(">Poland<");
  });

  it("puts the city and the country's name on the location line without repeating the reach", async () => {
    const html = await render("en", [
      foundation({ name: "A", scope: "global", city: "Leiden", country: "NL" }),
      foundation({ name: "B", scope: "country", city: "Zielona Góra", country: "PL" }),
      foundation({ name: "C", scope: "global", city: null, country: "UN" }),
    ]);
    expect(locations(html)).toEqual(["Leiden · Netherlands", "Zielona Góra"]);
  });
});
