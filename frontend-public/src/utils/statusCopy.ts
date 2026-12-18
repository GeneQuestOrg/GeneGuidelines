import type { TFunction } from "i18next";

/**
 * Translated label and hover text for a disease's status pill, for the statuses a disease can carry. The shared Status component has English defaults only; a Polish page passed nothing for an AI draft and showed English. An unknown status gets the AI-draft copy, as the component's own fallback does.
 */
export function diseaseStatusCopy(status: string, t: TFunction): { label: string; text: string } {
  const key = status === "pending" ? "pending" : "aiDraft";
  return { label: t(`common:status.${key}.label`), text: t(`common:status.${key}.text`) };
}
