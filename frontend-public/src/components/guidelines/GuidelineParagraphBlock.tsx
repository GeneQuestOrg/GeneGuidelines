import type { GuidelineParagraph } from "../../types/guidelineDocument";
import {
  citationDisplayIndex,
  isParagraphVisibleInReader,
  type GuidelineReaderOptions,
} from "../../utils/guidelineReader";
import { sanitizeGuidelineHtml } from "../../utils/sanitizeHtml";

export interface GuidelineParagraphBlockProps {
  para: GuidelineParagraph;
  orderedPmids: readonly string[];
  isActive: boolean;
  diffMode: boolean;
  diffPrId: string | null;
  inPrTarget: boolean;
  onFocusPara: (paraId: string) => void;
  onCitationClick: (pmid: string) => void;
}

function looksLikeHtml(value: string): boolean {
  return /<\/?[a-z][\s\S]*>/i.test(value);
}

/**
 * Provenance line under a paragraph. "verified" is what backend/guideline_pr_publish.py writes when an editor merges a change request, and nothing writes "consensus"; neither is a clinician rating or an approval, so both read as a neutral "Updated" (they used to say "Rated helpful by a clinician"). A change type this list does not know shows nothing: unknown must not fall through to a positive claim. Names are left out: a reviewer name next to a paragraph reads as a sign-off.
 */
function provenanceLabel(para: GuidelineParagraph): string {
  const change = para.lastChange;
  if (change == null) {
    return "";
  }
  const date = change.date ? ` · ${change.date}` : "";
  switch (change.type) {
    case "superseded":
      return `Superseded${date}`;
    case "pending":
      return `AI draft${date}`;
    case "verified":
    case "consensus":
      return `Updated${date}`;
    default:
      return "";
  }
}

export function GuidelineParagraphBlock({
  para,
  orderedPmids,
  isActive,
  diffMode,
  diffPrId,
  inPrTarget,
  onFocusPara,
  onCitationClick,
}: GuidelineParagraphBlockProps) {
  const readerOptions: GuidelineReaderOptions | undefined =
    diffPrId != null ? { diffPrId } : undefined;

  if (!isParagraphVisibleInReader(para, readerOptions)) {
    return null;
  }

  const removed = diffMode && para.prInDiff?.removed === true;
  const added = diffMode && para.prInDiff?.added === true;
  const superseded = !diffMode && para.lastChange?.type === "superseded";

  return (
    <div
      data-para-id={para.id}
      className={[
        "gl__para",
        isActive ? "gl__para--active" : "",
        removed ? "gl__para--removed" : "",
        added ? "gl__para--added" : "",
        inPrTarget && !removed && !added ? "gl__para--prtarget" : "",
        superseded ? "gl__para--superseded" : "",
        para.highlight ? "gl__para--highlight" : "",
      ]
        .filter(Boolean)
        .join(" ")}
      tabIndex={0}
      onMouseEnter={() => onFocusPara(para.id)}
      onFocus={() => onFocusPara(para.id)}
    >
      {(removed || added) && (
        <span className="gl__para-mark" aria-hidden="true">
          {removed ? "−" : "+"}
        </span>
      )}
      <div className="gl__para-body">
        {looksLikeHtml(para.text) ? (
          <div
            className="gl__para-html"
            dangerouslySetInnerHTML={{
              __html: sanitizeGuidelineHtml(para.text),
            }}
          />
        ) : (
          <p>{para.text}</p>
        )}
        <p>
          {(para.citations ?? []).map((pmid) => {
            const num = citationDisplayIndex(orderedPmids, pmid);
            return (
              <sup key={pmid}>
                <button
                  type="button"
                  className="gl__cit-ref"
                  onClick={(e) => {
                    e.stopPropagation();
                    onCitationClick(pmid);
                  }}
                  aria-label={`Citation ${num ?? pmid}`}
                >
                  [{num ?? "?"}]
                </button>
              </sup>
            );
          })}
        </p>
        {para.lastChange != null && provenanceLabel(para) ? (
          <div className="gl__para-prov">
            <span>{provenanceLabel(para)}</span>
            {para.lastChange.prId != null && !diffMode ? (
              <>
                {" · "}
                <code>{para.lastChange.prId}</code>
              </>
            ) : null}
          </div>
        ) : null}
      </div>
    </div>
  );
}

