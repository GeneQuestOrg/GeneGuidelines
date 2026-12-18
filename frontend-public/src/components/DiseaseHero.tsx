import { useTranslation } from "react-i18next";
import { Button, Status } from "@gene-guidelines/ui";
import type { Disease } from "../types";
import type { DiseaseCopy } from "../copy";
import type { SubscriptionUiStatus } from "../utils/diseaseSubscriptionStorage";
import { MY_CASE_ENABLED } from "../config/features";
import "../styles/disease-page.css";
import { localizeInheritance, localizePrevalence } from "../utils/diseaseFacts";
import { diseaseStatusCopy } from "../utils/statusCopy";

export interface DiseaseHeroProps {
  disease: Disease;
  copy: DiseaseCopy;
  isClinician: boolean;
  subscriptionStatus: SubscriptionUiStatus;
  onNav: (path: string) => void;
  onSubscribe: () => void;
  /** Documents on the page's source shelf; "Source-backed" needs at least one. Omitted means unknown, which counts as none. */
  sourceCount?: number;
}

export function DiseaseHero({
  disease,
  copy,
  isClinician,
  subscriptionStatus,
  onNav,
  onSubscribe,
  sourceCount,
}: DiseaseHeroProps) {
  const { t, i18n } = useTranslation("common");
  const slug = disease.slug;
  // The status carries the safety-critical epistemic frame ("…not an official guideline"); localized for every status a disease can carry, so a Polish reader never gets English framing. "Source-backed" only when the shelf has documents.
  const statusPill = diseaseStatusCopy(disease.status, t, sourceCount);
  const notifyLabel =
    subscriptionStatus === "confirmed"
      ? copy.notifySubscribedCta
      : subscriptionStatus === "pending"
        ? copy.notifyPendingCta
        : copy.notifyCta;

  return (
    <div className={`d-hero d-hero--${disease.accent}`}>
      <div className="d-hero__top">
        <div className="d-hero__abbr">{disease.nameShort}</div>
        <div className="d-hero__title-block">
          <h1 className="d-hero__name">{disease.name}</h1>
        </div>
        <Status {...statusPill} />
      </div>
      <p className="d-hero__summary">{disease.summary}</p>
      <dl className="d-hero__facts">
        <div>
          <dt>{t("diseaseFacts.gene")}</dt>
          <dd>
            <code>{disease.gene}</code>
          </dd>
        </div>
        <div>
          <dt>{t("diseaseFacts.omim")}</dt>
          <dd>
            <code>{disease.omim}</code>
          </dd>
        </div>
        <div>
          <dt>{t("diseaseFacts.inheritance")}</dt>
          <dd>{localizeInheritance(disease.inheritance, i18n.language)}</dd>
        </div>
        <div>
          <dt>{t("diseaseFacts.prevalence")}</dt>
          <dd>{localizePrevalence(disease.prevalenceText, i18n.language)}</dd>
        </div>
        <div>
          <dt>{t("diseaseFacts.types")}</dt>
          <dd>{disease.types.join(" · ")}</dd>
        </div>
        {(disease.statusDate ?? disease.aiDraftDate) != null ? (
          <div>
            <dt>{t("diseaseFacts.lastRevised")}</dt>
            <dd>{disease.statusDate ?? disease.aiDraftDate}</dd>
          </div>
        ) : null}
      </dl>
      {disease.coverage === "skeleton" ? (
        <div className="d-hero__notice" role="note">
          <span aria-hidden>⚠️</span>
          <p>
            <b>{copy.skeletonNoticeTitle}</b> {copy.skeletonNoticeBody}
          </p>
        </div>
      ) : null}
      <div className="d-hero__actions">
        {isClinician ? (
          <Button
            variant="primary"
            type="button"
            onClick={() => onNav(`/diseases/${slug}/guidelines`)}
          >
            {copy.guidelinesCta}
          </Button>
        ) : MY_CASE_ENABLED ? (
          <Button
            variant="primary"
            type="button"
            onClick={() => onNav(`/diseases/${slug}/my-case`)}
          >
            {copy.myCaseCta}
          </Button>
        ) : (
          <Button
            variant="primary"
            type="button"
            onClick={() => onNav(`/diseases/${slug}/guidelines`)}
          >
            {copy.guidelinesCta}
          </Button>
        )}
        <Button
          type="button"
          variant={subscriptionStatus === "confirmed" ? "ghost" : "default"}
          onClick={onSubscribe}
        >
          {notifyLabel}
        </Button>
        <Button type="button" onClick={() => onNav(`/diseases/${slug}/guidelines`)}>
          {copy.synthesisCta}
        </Button>
      </div>
    </div>
  );
}
