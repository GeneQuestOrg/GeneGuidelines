import { createContext, useContext, type ReactNode } from "react";
import "./status.css";

/** Every status the pill knows, so an app can give each one its own translated copy (and test that it does). */
export const STATUS_VALUES = [
  "pending",
  "ai-draft",
  "under-review",
  "verified",
  "consensus",
  "superseded",
  "rejected",
  "live",
] as const;

export type StatusValue = (typeof STATUS_VALUES)[number];

interface StatusMeta {
  label: string;
  dot: string;
  text: string;
  pulse?: boolean;
}

/** Label and hover text for one status, in the app's language. */
export interface StatusCopy {
  readonly label: string;
  readonly text: string;
}

export type StatusCopyMap = Readonly<Partial<Record<StatusValue, StatusCopy>>>;

const StatusCopyContext = createContext<StatusCopyMap>({});

export interface StatusCopyProviderProps {
  readonly copy: StatusCopyMap;
  readonly children: ReactNode;
}

/**
 * The pill's copy in the app's language. This package has no i18n of its own: the English text below is the default, an app with translations (the public site) provides its own here once, and a caller's `label`/`text` props still win for a meaning the default does not fit. Without it a Polish page showed "Live" on a running research run.
 */
export function StatusCopyProvider({ copy, children }: StatusCopyProviderProps) {
  return <StatusCopyContext.Provider value={copy}>{children}</StatusCopyContext.Provider>;
}

// What a disease written by bootstrap carries (status 'ai-draft'). It claims nothing about sources: such a page can have none yet.
const AI_DRAFT: StatusMeta = {
  label: "AI draft",
  dot: "var(--st-slate)",
  text: "Drafted by AI; nobody has approved it — read with a clinician; not an official guideline.",
};

// Defaults claim nothing a caller has not proven. "pending" used to read "Source-backed" and "verified"/"consensus" "Clinician-rated": every caller that passed them for another meaning (a change request awaiting review, a merged change, a finished research run) put a claim about sources or clinician ratings on the page. A caller that can prove a claim passes its own label and text (the public site's disease pill shows "Source-backed" only when it counts sources on the page).
const ACCEPTED_TEXT = "Accepted by an editor — not an official sign-off and not a clinical review.";

const STATUS_META: Record<StatusValue, StatusMeta> = {
  pending: { label: "Pending", dot: "var(--st-slate)", text: "Nothing has been decided yet." },
  "ai-draft": AI_DRAFT,
  "under-review": { label: "Under review", dot: "var(--st-amber)", text: "Submitted for review, awaiting decision" },
  verified: { label: "Accepted", dot: "var(--st-green)", text: ACCEPTED_TEXT },
  consensus: { label: "Accepted", dot: "var(--st-blue)", text: ACCEPTED_TEXT },
  superseded: { label: "Superseded", dot: "var(--st-orange)", text: "A newer version exists" },
  rejected: { label: "Rejected", dot: "var(--st-slate)", text: "Rejected by reviewer" },
  live: { label: "Live", dot: "var(--st-green)", text: "Running", pulse: true },
};

export interface StatusProps {
  status: StatusValue;
  /** Optional revision date shown after the label (draft12: label + optional date — no names channel). */
  date?: string;
  compact?: boolean;
  /**
   * Optional overrides for the pill label and hover text, for a caller whose meaning the status's own copy does not fit. Translations for every status come from {@link StatusCopyProvider}; the admin app, which has no i18n, uses the built-in English defaults.
   */
  label?: string;
  text?: string;
}

export function Status({ status, date, compact = false, label, text }: StatusProps) {
  const copy = useContext(StatusCopyContext);
  // A status this list does not know (the API returns whatever the row holds) gets the AI-draft pill: it is true of every page on the site and claims nothing more, where the old fallback said "Source-backed". Its dot and class are the AI-draft ones too, so an unknown value never borrows a colour.
  const known = Object.prototype.hasOwnProperty.call(STATUS_META, status);
  const shown: StatusValue = known ? status : "ai-draft";
  const m = STATUS_META[shown];
  const provided = Object.prototype.hasOwnProperty.call(copy, shown) ? copy[shown] : undefined;
  const resolvedLabel = label ?? provided?.label ?? m.label;
  const resolvedText = text ?? provided?.text ?? m.text;
  return (
    <span
      className={`status status--${shown}${compact ? " status--compact" : ""}`}
      title={resolvedText}
    >
      <span className="status__dot" style={{ background: m.dot }} aria-hidden />
      <span className="status__label">{resolvedLabel}</span>
      {date != null && !compact ? <span className="status__date">{" · " + date}</span> : null}
    </span>
  );
}
