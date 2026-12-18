import type { GuidelineDocument } from "../types/guidelineDocument";

/**
 * Fixture-mode reader content (VITE_DATA_SOURCE unset). Production reads the API.
 *
 * This used to hold a "living guideline v3.2" for FD "based on" the 2019 consensus credited to Boyce "plus 23 approved update PRs", paragraphs "verified by specialist network", a paediatric denosumab schedule attributed to an invented change request (PR-142) and a citation to a 2002 paper for a claim it does not make. None of that happened: the 2019 consensus is Javaid et al. (PMID 31196103), there is no review network and nobody approves changes on this platform (ADR 008). What is left is one placeholder paragraph so the reader renders in fixture mode.
 */
export const GUIDELINE_DOCUMENTS: Readonly<Record<string, GuidelineDocument>> = {
  fd: {
    slug: "fd",
    title: "Fibrous dysplasia — development fixture",
    version: "fixture",
    lastUpdated: "2026-12-18",
    basedOn: "Development placeholder, not guideline text. The international consensus is Javaid et al. 2019 (PMID 31196103).",
    status: "pending",
    statusBy: null,
    sections: [
      {
        id: "diagnosis",
        title: "1. Diagnosis",
        paragraphs: [
          {
            id: "fixture-1",
            text: "Placeholder paragraph for the reader in fixture mode. The guideline text a reader sees in production is generated from the sources and served by the API.",
            citations: ["31196103"],
          },
        ],
      },
    ],
  },
};
