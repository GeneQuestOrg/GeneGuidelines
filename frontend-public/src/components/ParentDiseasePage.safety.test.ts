import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

/**
 * Safety guard for the parent and guest view of a disease page.
 *
 * The therapies list was an AI draft that nobody had checked against the disease's guideline. On 2026-11-28 an independent review found that for FOP it listed stretching exercises and surgery (sourced to a paper on bunions), while the FOP guideline tells families to avoid passive stretching and elective surgery. A parent cannot tell such an entry from a sound one, so the list was first hidden from parents and guests and then removed from the product.
 *
 * If therapies come back to this page, they come back behind a check against the guideline, and this test is changed on purpose.
 */
describe("ParentDiseasePage does not show therapies to parents and guests", () => {
  const source = readFileSync(fileURLToPath(new URL("./ParentDiseasePage.tsx", import.meta.url)), "utf8");

  it("neither loads nor renders a therapies list", () => {
    expect(source).not.toMatch(/useDiseaseTherapies/);
    expect(source).not.toMatch(/TherapiesList/);
    expect(source).not.toMatch(/therap/i);
  });
});

/**
 * FD's AI guideline summary is not shown to families and guests (decided 2026-12-20): the page shows the official guideline instead. Both pages a parent reaches the summary from must go through the same switch.
 */
describe("FD's AI summary stays off the family and guest pages", () => {
  const read = (path: string) => readFileSync(fileURLToPath(new URL(path, import.meta.url)), "utf8");

  it("the disease page and the guideline page both check summaryHiddenFromParents", () => {
    expect(read("./ParentDiseasePage.tsx")).toMatch(/summaryHiddenFromParents\(slug\)/);
    expect(read("../views/GuidelinesView.tsx")).toMatch(/parentSide && summaryHiddenFromParents\(slug\)/);
    expect(read("./DiseaseHeader.tsx")).toMatch(/isParentSide\(role\) && summaryHiddenFromParents\(slug\)/);
  });
});
