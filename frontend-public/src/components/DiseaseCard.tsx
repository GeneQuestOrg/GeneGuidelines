import { useTranslation } from "react-i18next";
import { Status } from "@gene-guidelines/ui";
import type { Disease } from "../types";
import { withCurrentLocale } from "../router/locale";
import { diseaseStatusCopy } from "../utils/statusCopy";
import { knownCount } from "../utils/knownCount";

export interface DiseaseCardProps {
  disease: Disease;
  onNav: (path: string) => void;
}

export function DiseaseCard({ disease, onNav }: DiseaseCardProps) {
  const { t } = useTranslation("common");
  return (
    <a
      href={withCurrentLocale(`/diseases/${disease.slug}`)}
      className={`d-card d-card--${disease.accent}`}
      onClick={(e) => {
        e.preventDefault();
        onNav(`/diseases/${disease.slug}`);
      }}
    >
      <div className="d-card__top">
        <span className="d-card__abbr">{disease.nameShort}</span>
        {/* A list card cannot count the page's sources, so it never says "Source-backed". */}
        <Status compact {...diseaseStatusCopy(disease.status, t)} />
      </div>
      <h3 className="d-card__name">{disease.name}</h3>
      <p className="d-card__summary">{disease.summary}</p>
      <dl className="d-card__facts">
        <div>
          <dt>{t("diseaseFacts.gene")}</dt>
          <dd>
            <code>{disease.gene}</code>
          </dd>
        </div>
        <div>
          <dt>{t("diseaseFacts.prevalence")}</dt>
          <dd>{disease.prevalenceText}</dd>
        </div>
        <div>
          <dt>{t("diseaseFacts.inheritance")}</dt>
          <dd>{disease.inheritance || "—"}</dd>
        </div>
        {disease.types.length > 0 ? (
          <div>
            <dt>{t("diseaseFacts.types")}</dt>
            <dd>{disease.types.join(" · ")}</dd>
          </div>
        ) : null}
      </dl>
      {/* A count the API did not send is left out, never shown as a number. */}
      <div className="d-card__meta">
        {knownCount(disease.doctorsCount) != null ? (
          <span>{t("diseaseCard.specialists", { count: disease.doctorsCount })}</span>
        ) : null}
        {knownCount(disease.trialsCount) != null ? (
          <span>{t("diseaseCard.trials", { count: disease.trialsCount })}</span>
        ) : null}
      </div>
    </a>
  );
}
