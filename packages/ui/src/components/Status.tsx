import "./status.css";

export type StatusValue =
  | "pending"
  | "ai-draft"
  | "under-review"
  | "verified"
  | "consensus"
  | "superseded"
  | "rejected"
  | "live";

interface StatusMeta {
  label: string;
  dot: string;
  text: string;
  pulse?: boolean;
}

// What a disease written by bootstrap carries (status 'ai-draft'). It claims nothing about sources: such a page can have none yet.
const AI_DRAFT: StatusMeta = {
  label: "AI draft",
  dot: "var(--st-slate)",
  text: "Drafted by AI; nobody has approved it — read with a clinician; not an official guideline.",
};

const STATUS_META: Record<StatusValue, StatusMeta> = {
  pending: { label: "Source-backed", dot: "var(--st-slate)", text: "AI-drafted from cited peer-reviewed sources — read with a clinician; not an official guideline." },
  "ai-draft": AI_DRAFT,
  "under-review": { label: "Under review", dot: "var(--st-amber)", text: "Submitted for review, awaiting decision" },
  verified: { label: "Clinician-rated", dot: "var(--st-green)", text: "Rated helpful by a clinician — a signal for the next reader, not an official sign-off." },
  consensus: { label: "Clinician-rated (2+)", dot: "var(--st-blue)", text: "Rated helpful by 2+ clinicians — a signal for the next reader, not an official sign-off." },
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
   * Optional locale-aware overrides for the pill label and hover text. The shared
   * `packages/ui` stays i18n-agnostic; consumers (e.g. the public site in Polish)
   * pass translated strings, while the admin app uses the built-in English defaults.
   */
  label?: string;
  text?: string;
}

export function Status({ status, date, compact = false, label, text }: StatusProps) {
  // A status this list does not know (the API returns whatever the row holds) gets the AI-draft pill: it is true of every page on the site and claims nothing more, where the old fallback said "Source-backed".
  const m = Object.prototype.hasOwnProperty.call(STATUS_META, status) ? STATUS_META[status] : AI_DRAFT;
  const resolvedLabel = label ?? m.label;
  const resolvedText = text ?? m.text;
  return (
    <span
      className={`status status--${status}${compact ? " status--compact" : ""}`}
      title={resolvedText}
    >
      <span className="status__dot" style={{ background: m.dot }} aria-hidden />
      <span className="status__label">{resolvedLabel}</span>
      {date != null && !compact ? <span className="status__date">{" · " + date}</span> : null}
    </span>
  );
}
