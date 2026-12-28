import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { buildPages, LOCALES, ORIGIN, WAITING_LIST } from "./pages.mjs";

const privacyCatalogue = (locale) =>
  JSON.parse(
    readFileSync(
      fileURLToPath(new URL(`../src/locales/${locale}/privacy.json`, import.meta.url)),
      "utf8",
    ),
  );

/** Visible text of an HTML fragment, whitespace collapsed — what a reader without JavaScript reads. */
const textOf = (html) =>
  html
    .replace(/<[^>]+>/g, "")
    .replaceAll("&quot;", '"')
    .replaceAll("&lt;", "<")
    .replaceAll("&gt;", ">")
    .replaceAll("&amp;", "&")
    .replace(/\s+/g, " ");

/** The catalogue string as it reads once its markup (**bold**, `code`) is applied. */
const plain = (text) => text.replaceAll("**", "").replaceAll("`", "");

/**
 * The failure this guards against is the one that was live until now: a page that
 * returns a title and nothing else. A static page that renders empty is the same
 * bug with more machinery, so every page is held to carrying its own head and a
 * body with the content that makes it worth indexing.
 */
const pages = buildPages();
// The production build (VITE_WAITING_LIST=on): the same pages, with the waiting list at the root.
const waitingListByPath = Object.fromEntries(buildPages(true).map((page) => [page.path, page]));
const byPath = Object.fromEntries(pages.map((page) => [page.path, page]));

describe("prerendered pages", () => {
  it("covers the home page, the about page, the privacy policy and every FD route in both languages", () => {
    expect(pages.map((page) => page.path).sort()).toEqual([
      "/",
      "/about",
      "/diseases/fd",
      "/diseases/fd/map",
      "/diseases/fd/tests",
      "/pl",
      "/pl/about",
      "/pl/diseases/fd",
      "/pl/diseases/fd/map",
      "/pl/diseases/fd/tests",
      "/pl/privacy",
      "/privacy",
    ]);
  });

  it.each([
    ["/pl/privacy", "pl", "21 grudnia 2026", "/privacy"],
    ["/privacy", "en", "21 December 2026", "/pl/privacy"],
  ])("%s carries the whole policy, dated, without JavaScript", (path, locale, date, otherPath) => {
    const page = byPath[path];
    const { policy } = privacyCatalogue(locale);
    const text = textOf(page.body);

    expect(page.body).toContain(`<h1>${policy.title}</h1>`);
    // The date comes from one constant; the draft's placeholder never reaches a reader.
    expect(page.body).toContain(`<time datetime="2026-12-21">${date}</time>`);
    expect(text).not.toMatch(/\[data publikacji\]|\[publication date\]|\{\{date\}\}/);
    expect(page.body).toContain(`href="${otherPath}"`);

    // Every heading and every sentence of the catalogue is on the page, in order of sections.
    expect(policy.sections).toHaveLength(10);
    for (const section of policy.sections) {
      expect(page.body).toContain(`<section id="${section.id}">`);
      expect(page.body).toContain(`<h2>${section.heading}</h2>`);
      for (const block of section.blocks) {
        for (const line of block.p !== undefined ? [block.p] : (block.ol ?? block.ul)) {
          expect(text).toContain(plain(line));
        }
      }
    }

    expect(page.body).toContain('<a href="mailto:kontakt@genequest.org">kontakt@genequest.org</a>');
    expect(page.body).toContain("<code>gg.locale</code>");
    expect(page.body).toContain("<code>gg-sub-ref-…</code>");
    // A page about the site, not about a disease.
    expect(page.jsonLd.about).toBeUndefined();
    expect(page.jsonLd.citation).toBeUndefined();
  });

  it("gives both language versions the same sections, so a #section link works in either", () => {
    const ids = (locale) => privacyCatalogue(locale).policy.sections.map((section) => section.id);
    expect(ids("en")).toEqual(ids("pl"));
    expect(ids("pl")).toContain("clinicians");
  });

  it("builds the full site unless VITE_WAITING_LIST=on", () => {
    expect(WAITING_LIST.on).toBe(false);
    expect(byPath["/"].body).not.toBe(waitingListByPath["/"].body);
  });

  it.each(["/", "/pl"])("%s says what the site is, that AI writes it and that no clinician approved it", (path) => {
    const page = byPath[path];
    expect(page.body).toContain("<h1>");
    expect(page.title).not.toContain(" · GeneGuidelines");
    expect(page.body.toLowerCase()).toMatch(/written by ai|napisane przez ai/);
    expect(page.body.toLowerCase()).toMatch(/no clinician has approved it|żaden lekarz go nie zatwierdził/);
    // The home page is about the site, not about FD.
    expect(page.jsonLd.about).toBeUndefined();
  });

  it.each([
    ["/", "/about"],
    ["/pl", "/pl/about"],
  ])("%s in waiting-list mode says it in its own words, links to /about, and does not lead to the FD page", (path, aboutPath) => {
    const page = waitingListByPath[path];
    expect(page.body).toContain("<h1>");
    expect(page.body).toContain(`href="${aboutPath}"`);
    expect(page.body.toLowerCase()).toMatch(/done by ai|wykonuje ai/);
    expect(page.body.toLowerCase()).toMatch(/nobody officially approves|nikt tych treści oficjalnie nie zatwierdza/);
    expect(page.body).not.toContain("/diseases/");
    expect(page.jsonLd.about).toBeUndefined();
  });

  it.each(["/about", "/pl/about"])("%s leaves out the switched-off case-context panel in full-site mode", (path) => {
    const body = byPath[path].body;
    expect(body).toContain("<h1>");
    expect(body).not.toContain("SHA-256");
    expect(body.toLowerCase()).not.toContain("discharge summary");
    expect(body).toContain("/diseases/fd");
  });

  it.each([
    ["/about", "/"],
    ["/pl/about", "/pl"],
  ])("%s in waiting-list mode carries the streamlined, truthful narrative with no unshipped features or closed routes", (path, homePath) => {
    const page = waitingListByPath[path];
    const body = page.body;
    const lower = body.toLowerCase();
    expect(body).not.toBe(byPath[path].body);
    expect(body).toContain("<h1>");
    expect(body).toContain("39592333");
    expect(body).toContain("0001211461");
    expect(body).toContain("mailto:kontakt@genequest.org");
    expect(body).toContain(`href="${homePath}"`);
    expect(page.jsonLd.about).toBeUndefined();
    for (const forbidden of [
      "six ai workflows",
      "sześć procesów ai",
      "living layer",
      "żywa warstwa",
      "living guideline",
      "żywe wytyczne",
      "gemma",
      "sha-256",
      "discharge summary",
      "demand-driven",
      "/doctors",
      "/diseases/",
      "/start-research",
    ]) {
      expect(lower).not.toContain(forbidden);
    }
  });

  it.each(pages.map((page) => [page.path]))("%s carries a head a crawler can use", (path) => {
    const page = byPath[path];
    expect(page.title.length).toBeGreaterThan(10);
    expect(page.description.length).toBeGreaterThan(50);
    expect(page.url).toBe(`${ORIGIN}${path}`);
    expect(page.alternates.map((alt) => alt.hreflang).sort()).toEqual([...LOCALES].sort());
    expect(page.jsonLd["@type"]).toBe("MedicalWebPage");
  });

  it.each(pages.map((page) => [page.path]))("%s carries a body, not just a title", (path) => {
    const page = byPath[path];
    // 68 characters is what the live page returned before this existed.
    expect(page.body.length).toBeGreaterThan(400);
    expect(page.body).toContain("<h1>");
  });

  it.each(["/diseases/fd/map", "/pl/diseases/fd/map"])(
    "%s carries every question with the sentence behind it",
    (path) => {
      const body = byPath[path].body;
      // Each quotation is marked as English, so a screen reader on the Polish page reads it as English.
      expect((body.match(/<blockquote lang="en">/g) ?? []).length).toBe(6);
      expect(body).toContain("complete staging evaluation");
      expect(body).toContain("31196103");
    },
  );

  it.each(["/diseases/fd/tests", "/pl/diseases/fd/tests"])(
    "%s carries every row of the sheet and says nobody signed it off",
    (path) => {
      const body = byPath[path].body;
      expect((body.match(/<li>/g) ?? []).length).toBe(14);
      expect(body).toContain("31196103");
      expect(body.toLowerCase()).toMatch(/nie przeglądali|have not reviewed/);
    },
  );

  it.each([
    ["/diseases/fd", ""],
    ["/pl/diseases/fd", "/pl"],
  ])(
    "%s carries the Start tab in the app's order: card, tabs, map, questions, contact",
    (path, prefix) => {
      const body = byPath[path].body;
      const at = (needle) => {
        const index = body.indexOf(needle);
        expect(index, needle).toBeGreaterThan(-1);
        return index;
      };
      const card = at("<dd>GNAS</dd>");
      const tabs = at('aria-current="page"');
      const map = at('<ol class="ggp-steps">');
      const questions = at("complete staging evaluation");
      const contact = at('href="mailto:kontakt@genequest.org"');
      expect(card).toBeLessThan(tabs);
      expect(tabs).toBeLessThan(map);
      expect(map).toBeLessThan(questions);
      expect(questions).toBeLessThan(contact);

      // Each of the five steps carries the one link its button follows, to a real address.
      const steps = body.slice(map, body.indexOf("</ol>", map));
      expect((steps.match(/<li>/g) ?? []).length).toBe(5);
      for (const href of [
        `${prefix}/diseases/fd/tests`,
        `${prefix}/doctors?disease=fd`,
        "https://pmc.ncbi.nlm.nih.gov/articles/PMC6567644/",
        "#disease-foundations",
        `${prefix}/trials?disease=fd`,
      ]) {
        expect(steps).toContain(`href="${href}"`);
      }

      // Every question keeps the sentence behind it, quoted as English, and the summary a closed row holds in the app.
      expect((body.match(/<blockquote lang="en">/g) ?? []).length).toBe(6);
      expect(body).not.toContain("<details");
      // Each point: the question, then the summary, then the quote — the full text a closed row holds, readable without opening anything.
      expect((body.match(/<li><p class="ggp-q">[^<]+<\/p><p>[^<]+<\/p><blockquote lang="en">/g) ?? []).length).toBe(6);
      // The list of tests is a tab of its own; the Start page links to it and does not repeat it.
      expect(body).not.toContain('<ul class="ggp-rows">');
      expect(body).toContain("31196103");
      expect(body.toLowerCase()).toMatch(/nie przeglądali|have not reviewed/);
      expect(body.toLowerCase()).toMatch(/nie stawiamy diagnoz|we don't diagnose/);
      expect(body.toLowerCase()).toMatch(/nie rekomendacja|not a recommendation/);
    },
  );

  it.each([
    ["/diseases/fd/tests", ""],
    ["/pl/diseases/fd/tests", "/pl"],
  ])("%s carries the disease card and tabs above the sheet, whose title is the page's one h1", (path, prefix) => {
    const body = byPath[path].body;
    expect((body.match(/<h1>/g) ?? []).length).toBe(1);
    expect(body.indexOf("<dd>GNAS</dd>")).toBeLessThan(body.indexOf("<h1>"));
    expect(body).toContain(`<a href="${prefix}/diseases/fd/tests" aria-current="page">`);
    expect(body).toContain(`<a href="${prefix}/diseases/fd">`);
  });

  it("builds no FD guideline page and links to none", () => {
    // FD's AI summary is not shown to families and guests: its page is not built, and no built page links to it.
    expect(byPath["/diseases/fd/guidelines"]).toBeUndefined();
    expect(byPath["/pl/diseases/fd/guidelines"]).toBeUndefined();
    for (const page of Object.values(byPath)) {
      expect(page.body).not.toContain("/diseases/fd/guidelines");
    }
  });

  it("keeps the withdrawn phrasings out of every page", () => {
    const all = pages.map((page) => `${page.title} ${page.description} ${page.body}`)
      .join(" ")
      .toLowerCase();
    for (const phrase of [
      "kiedy szukać drugiej opinii",
      "sygnały ostrzegawcze",
      "second opinion",
      "red flag",
    ]) {
      expect(all).not.toContain(phrase);
    }
  });
});
