import type { GuidelineMeta } from "../types";

export const GUIDELINE_META: Readonly<Record<string, GuidelineMeta>> = {
  fd: {
    diseaseSlug: "fd",
    version: "3.2",
    locale: "en",
    sectionCount: 12,
    lastReviewed: null,
  },
  mas: {
    diseaseSlug: "mas",
    version: "2.1",
    locale: "en",
    sectionCount: 8,
    lastReviewed: null,
  },
  noonan: {
    diseaseSlug: "noonan",
    version: "0.9-draft",
    locale: "en",
    sectionCount: 6,
    lastReviewed: null,
  },
};
