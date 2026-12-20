import { useTranslation } from "react-i18next";
import type { OfficialGuideline } from "../types/officialGuideline";
import "./official-guideline-block.css";

export interface OfficialGuidelineBlockProps {
  pointer: OfficialGuideline;
}

function pubmedUrl(pmid: string): string {
  return `https://pubmed.ncbi.nlm.nih.gov/${encodeURIComponent(pmid)}/`;
}

/** The official guideline as a plain card: what it is, where it was published and a link to its full text. It says nothing about who entered or checked the pointer, and promises no AI document read against it: nobody signs either off. */
export function OfficialGuidelineBlock({ pointer }: OfficialGuidelineBlockProps) {
  const { t } = useTranslation("common");
  return (
    <article className="ogb">
      <header className="ogb__head">
        <div className="ogb__eyebrow">
          <span className="ogb__dot" aria-hidden />
          {t("officialGuidelineBlock.eyebrow")}
        </div>
      </header>
      <h2 className="ogb__title">{pointer.title}</h2>
      <p className="ogb__meta">
        {pointer.authors} · <em>{pointer.journal}</em> · {pointer.year} ·{" "}
        <code>PMID {pointer.pmid}</code>
      </p>
      {pointer.summary ? (
        <p className="ogb__summary">{pointer.summary}</p>
      ) : null}
      <div className="ogb__actions">
        {pointer.url ? (
          <a
            className="ogb__cta"
            href={pointer.url}
            target="_blank"
            rel="noopener noreferrer"
          >
            {t("officialGuidelineBlock.readConsensusPaper")}
          </a>
        ) : null}
        <a
          className="ogb__pubmed"
          href={pubmedUrl(pointer.pmid)}
          target="_blank"
          rel="noopener noreferrer"
        >
          {t("officialGuidelineBlock.openOnPubmed")}
        </a>
      </div>
    </article>
  );
}
