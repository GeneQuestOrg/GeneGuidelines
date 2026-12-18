import { readFileSync } from "node:fs";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import type { TFunction } from "i18next";
import { afterAll, describe, expect, it } from "vitest";
import { Status, STATUS_VALUES } from "@gene-guidelines/ui";
import i18n from "../i18n";
import { TranslatedStatusCopy } from "../components/TranslatedStatusCopy";
import { uiStatusCopy, uiStatusKey } from "./statusCopy";

/** A running research run showed "Live" on Polish pages: the shared pill's copy was English and that caller passed none. Every status the pill knows needs its own copy in both locales. */
type Locale = "en" | "pl";
const common: Record<Locale, Record<string, unknown>> = {
  en: JSON.parse(readFileSync(new URL("../locales/en/common.json", import.meta.url), "utf-8")),
  pl: JSON.parse(readFileSync(new URL("../locales/pl/common.json", import.meta.url), "utf-8")),
};

function localeT(locale: Locale): TFunction {
  const t = (key: string) => {
    let node: unknown = common[locale];
    for (const part of key.replace(/^common:/, "").split(".")) {
      node = node != null && typeof node === "object" ? (node as Record<string, unknown>)[part] : undefined;
    }
    return typeof node === "string" && node.trim() ? node : `MISSING:${key}`;
  };
  return t as unknown as TFunction;
}

function pill(status: string, label?: string): string {
  return renderToStaticMarkup(
    createElement(TranslatedStatusCopy, null, createElement(Status, { status: status as never, compact: true, label })),
  );
}

describe("the shared status pill in the page's language", () => {
  afterAll(async () => {
    await i18n.changeLanguage("en");
  });

  it.each(["en", "pl"] as const)("has a label and a hover text for every status (%s)", (locale) => {
    const copy = uiStatusCopy(localeT(locale));
    for (const status of STATUS_VALUES) {
      expect(uiStatusKey(status)).not.toBeNull();
      expect(copy[status]?.label).not.toMatch(/MISSING/);
      expect(copy[status]?.text).not.toMatch(/MISSING/);
      // The labels claim no sign-off, as the English defaults do not.
      expect(copy[status]?.label ?? "").not.toMatch(/source|clinician|rated|verified|approved|expert|zweryfikowan|zatwierdz|ekspert|lekarz/i);
    }
  });

  it("shows the Polish label on a running research run's pill, and the English one in English", async () => {
    await i18n.changeLanguage("pl");
    const pl = pill("live");
    expect(pl).toContain(">W toku<");
    expect(pl).not.toContain(">Live<");
    await i18n.changeLanguage("en");
    expect(pill("live")).toContain(">Live<");
  });

  it("keeps a caller's own label and gives an unknown status the AI-draft copy", async () => {
    await i18n.changeLanguage("pl");
    expect(pill("live", "Zatrzymany")).toContain(">Zatrzymany<");
    expect(pill("approved")).toContain(">Szkic AI<");
  });

  it("does not read a status named like an object property", () => {
    expect(uiStatusKey("constructor")).toBeNull();
  });
});
