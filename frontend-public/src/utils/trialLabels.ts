import { ownValue, type Translate } from "./ownValue";

// The trials finder asks the model for one of these (backend/services/trials_finder.py, _ExtractedTrial.status); ClinicalTrials.gov writes them in capitals ("ACTIVE_NOT_RECRUITING"), and a model sometimes passes that through, so the stored value is normalised before the lookup.
const STATUS_KEYS: Readonly<Record<string, string>> = {
  recruiting: "common:trialLabels.status.recruiting",
  active_not_recruiting: "common:trialLabels.status.activeNotRecruiting",
  completed: "common:trialLabels.status.completed",
  not_yet_recruiting: "common:trialLabels.status.notYetRecruiting",
  enrolling_by_invitation: "common:trialLabels.status.enrollingByInvitation",
  suspended: "common:trialLabels.status.suspended",
  terminated: "common:trialLabels.status.terminated",
  withdrawn: "common:trialLabels.status.withdrawn",
  unknown: "common:trialLabels.status.unknown",
};

/** "Active, not recruiting", "ACTIVE_NOT_RECRUITING" and "active_not_recruiting" are one status. */
export function normalizeTrialStatus(status: string | null | undefined): string {
  return (status ?? "").trim().toLowerCase().replace(/,/g, "").replace(/[\s-]+/g, "_");
}

/** Translated recruitment status; "Status not stated" for a value the page does not know, never the stored code. */
export function trialStatusLabel(status: string | null | undefined, t: Translate): string {
  return t(ownValue(STATUS_KEYS, normalizeTrialStatus(status)) ?? STATUS_KEYS.unknown);
}

/** Badge colour: only a status that says the trial is running gets the positive variant. */
export function trialStatusVariant(status: string | null | undefined): "ok" | "default" {
  const s = normalizeTrialStatus(status);
  return s === "recruiting" || s === "active_not_recruiting" ? "ok" : "default";
}

const PHASE_NUMBERED = /^phase\s*(\d)(?:\s*[/,&-]\s*(?:phase\s*)?(\d))?$/;

/**
 * Translated trial phase: "Phase 2", "Phase 1/2" ("PHASE1, PHASE2" as ClinicalTrials.gov writes it), "Early phase 1", "Observational", "Expanded access". "Unknown", "N/A" and anything else show nothing rather than the stored text.
 */
export function trialPhaseLabel(phase: string | null | undefined, t: Translate): string {
  const text = (phase ?? "").trim().toLowerCase().replace(/_/g, " ").replace(/\s+/g, " ");
  if (!text) return "";
  if (text === "observational") return t("common:trialLabels.phase.observational");
  if (text === "expanded access") return t("common:trialLabels.phase.expandedAccess");
  if (/^early\s*phase\s*1$/.test(text)) return t("common:trialLabels.phase.early");
  const match = PHASE_NUMBERED.exec(text);
  if (match == null) return "";
  const digits = [...new Set([match[1], match[2]].filter((d): d is string => d != null))].sort();
  return t("common:trialLabels.phase.numbered", { phase: digits.join("/") });
}
