import type { TFunction } from "i18next";
import { STATUS_VALUES, type StatusCopyMap, type StatusValue } from "@gene-guidelines/ui";
import { ownValue } from "./ownValue";

/** Props for the shared Status pill: the value that picks its dot, plus translated label and hover text. */
export interface StatusPillCopy {
  readonly status: StatusValue;
  readonly label: string;
  readonly text: string;
}

/**
 * The status pill for a disease. Every disease page is an AI draft; "Source-backed" is a claim about sources, so it is shown only when the caller can count sources on the page (the disease page's source shelf) and the stored status is "pending". A list card cannot count them and gets the AI-draft pill, as does any other stored value (the seeded "verified" and "consensus" rows included), with the neutral dot: the green and blue dots belong to statuses nothing on this platform proves.
 */
export function diseaseStatusCopy(status: string, t: TFunction, sourceCount?: number | null): StatusPillCopy {
  const sourced = status === "pending" && typeof sourceCount === "number" && sourceCount > 0;
  const key = sourced ? "pending" : "aiDraft";
  return {
    status: sourced ? "pending" : "ai-draft",
    label: t(`common:status.${key}.label`),
    text: t(`common:status.${key}.text`),
  };
}

const PR_STATUS_KEYS: Readonly<Record<string, string>> = {
  pending: "pending",
  "under-review": "underReview",
  verified: "verified",
  rejected: "rejected",
};

/**
 * The status pill for a proposed guideline change. The shared pill's defaults spoke of sources and clinician ratings ("pending" read "Source-backed", "verified" read "Clinician-rated"); a change request is neither, so it gets its own translated copy. A status this map does not know reads as a proposal, the weakest thing any change request is.
 */
export function prStatusCopy(status: string, t: TFunction): StatusPillCopy {
  const key = ownValue(PR_STATUS_KEYS, status);
  return {
    status: key ? (status as StatusValue) : "pending",
    label: t(`common:prStatus.${key ?? "pending"}.label`),
    text: t(`common:prStatus.${key ?? "pending"}.text`),
  };
}

// Locale keys of the shared pill's own copy (common:uiStatus.*), one per status the pill knows.
const UI_STATUS_KEYS: Readonly<Record<StatusValue, string>> = {
  pending: "pending",
  "ai-draft": "aiDraft",
  "under-review": "underReview",
  verified: "verified",
  consensus: "consensus",
  superseded: "superseded",
  rejected: "rejected",
  live: "live",
};

/** The i18n key prefix for a status's default copy, or null for a status the pill does not know. */
export function uiStatusKey(status: string): string | null {
  const key = ownValue(UI_STATUS_KEYS, status);
  return key ? `common:uiStatus.${key}` : null;
}

/**
 * The shared pill's copy for every status, in the page's language, for StatusCopyProvider. The pill's built-in text is English, and the callers that did not pass a label (the research run's "Live" pill, the component gallery) showed it on Polish pages. The pill's claims are unchanged: "verified" and "consensus" still read "Accepted", never "Verified".
 */
export function uiStatusCopy(t: TFunction): StatusCopyMap {
  return Object.fromEntries(
    STATUS_VALUES.map((status) => {
      const prefix = uiStatusKey(status) as string;
      return [status, { label: t(`${prefix}.label`), text: t(`${prefix}.text`) }];
    }),
  );
}
