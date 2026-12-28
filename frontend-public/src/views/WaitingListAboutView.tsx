import type { MouseEvent } from "react";
import { useTranslation } from "react-i18next";
import { privacyPolicyHref } from "../content/privacyPolicy.mjs";
import { withLocalePrefix, type Locale } from "../router/locale";
import "./waiting-list.css";

export interface WaitingListAboutViewProps {
  locale: Locale;
  onSetLocale: (locale: Locale) => void;
  onNav: (path: string) => void;
}

const CITATIONS = {
  orphanet: "https://www.nature.com/articles/s41431-019-0508-0",
  lancet: "https://www.thelancet.com/journals/langlo/article/PIIS2214-109X(24)00056-1/fulltext",
  nlm: "https://www.nlm.nih.gov/bsd/medline_pubmed_production_stats.html",
  berg: "https://pubmed.ncbi.nlm.nih.gov/39592333/",
} as const;

/**
 * Streamlined, truthful `/about` page shown while waiting-list mode is on.
 * Reuses the verified origins, scale, and specialist copy from `about.json`
 * without promising unshipped live-site features (living layer, clinician rating,
 * demand-driven pipelines, or redirected routes).
 */
export function WaitingListAboutView({ locale, onSetLocale, onNav }: WaitingListAboutViewProps) {
  const { t } = useTranslation("waiting-list");
  const { t: tAbout } = useTranslation("about");
  const other: Locale = locale === "pl" ? "en" : "pl";
  const originsParagraphs = tAbout("origins.paragraphs", { returnObjects: true }) as string[];

  const go = (path: string) => (e: MouseEvent<HTMLAnchorElement>) => {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) {
      return;
    }
    e.preventDefault();
    onNav(path);
  };

  const switchLocale = (e: MouseEvent<HTMLAnchorElement>) => {
    if (e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) {
      return;
    }
    e.preventDefault();
    onSetLocale(other);
  };

  return (
    <div className="wl">
      <div className="wl-page wl-page--about">
        <div className="wl-top">
          <a className="wl-brand" href={withLocalePrefix("/", locale)} onClick={go("/")}>
            GeneGuidelines
          </a>
          <a href={withLocalePrefix("/about", other)} lang={other} onClick={switchLocale}>
            {t("otherLanguage")}
          </a>
        </div>

        <main className="wl-about">
          <p className="wl-back">
            <a href={withLocalePrefix("/", locale)} onClick={go("/")}>
              ← {t("about.back")}
            </a>
          </p>

          <header className="wl-about-hero">
            <p className="wl-about-meta">
              <span className="wl-about-eyebrow">{tAbout("hero.eyebrow")}</span>
              <span aria-hidden="true"> · </span>
              <span>{t("about.readTime")}</span>
            </p>
            <h1>
              {tAbout("hero.leadText1")}
              <strong>{tAbout("hero.leadNum")}</strong>
              {tAbout("hero.leadText2")}
            </h1>
            <p className="wl-about-lead">{tAbout("hero.leadLine2")}</p>
          </header>

          <section className="wl-about-sec">
            <h2>{tAbout("origins.heading")}</h2>
            {originsParagraphs.map((para, i) => (
              <p key={i}>{para}</p>
            ))}
          </section>

          <section className="wl-about-sec">
            <h2>{tAbout("scale.heading")}</h2>

            <div className="wl-stats">
              <div className="wl-stat">
                <div className="wl-stat-num">{tAbout("scale.stats.people.num")}</div>
                <div className="wl-stat-label">
                  {tAbout("scale.stats.people.text1")}
                  <strong>{tAbout("scale.stats.people.pct1")}</strong>
                  {tAbout("scale.stats.people.text2")}
                  <strong>{tAbout("scale.stats.people.pct2")}</strong>
                  {tAbout("scale.stats.people.text3")}
                  <span className="wl-cite">
                    (
                    <a href={CITATIONS.orphanet} target="_blank" rel="noopener noreferrer">
                      {tAbout("scale.stats.people.cite1")}
                    </a>
                    ;{" "}
                    <a href={CITATIONS.lancet} target="_blank" rel="noopener noreferrer">
                      {tAbout("scale.stats.people.cite2")}
                    </a>
                    )
                  </span>
                </div>
              </div>

              <div className="wl-stat">
                <div className="wl-stat-num">{tAbout("scale.stats.described.num")}</div>
                <div className="wl-stat-label">{tAbout("scale.stats.described.label")}</div>
              </div>

              <div className="wl-stat">
                <div className="wl-stat-num">{tAbout("scale.stats.pubs.num")}</div>
                <div className="wl-stat-label">
                  {tAbout("scale.stats.pubs.text1")}
                  <span className="wl-cite">
                    (
                    <a href={CITATIONS.nlm} target="_blank" rel="noopener noreferrer">
                      {tAbout("scale.stats.pubs.cite")}
                    </a>
                    ).
                  </span>{" "}
                  {tAbout("scale.stats.pubs.text2")}
                </div>
              </div>

              <div className="wl-stat">
                <div className="wl-stat-num">{tAbout("scale.stats.lag.num")}</div>
                <div className="wl-stat-label">
                  {tAbout("scale.stats.lag.text1")}
                  <span className="wl-cite">
                    ({tAbout("scale.stats.lag.citePrefix")}
                    <a href={CITATIONS.berg} target="_blank" rel="noopener noreferrer">
                      {tAbout("scale.stats.lag.citeLink")}
                    </a>
                    )
                  </span>
                </div>
              </div>

              <div className="wl-stat">
                <div className="wl-stat-num">{tAbout("scale.stats.diagnosis.num")}</div>
                <div className="wl-stat-label">
                  {tAbout("scale.stats.diagnosis.text1")}
                  <span className="wl-cite">
                    (
                    <a href={CITATIONS.lancet} target="_blank" rel="noopener noreferrer">
                      {tAbout("scale.stats.diagnosis.citeLink")}
                    </a>
                    )
                  </span>
                </div>
              </div>
            </div>

            <p>{tAbout("scale.closing")}</p>
          </section>

          <section className="wl-about-sec">
            <h2>{tAbout("specialist.heading")}</h2>

            <h3>{tAbout("specialist.families.heading")}</h3>
            <p>
              {tAbout("specialist.families.p1Lead")}
              <em>{tAbout("specialist.families.p1Em")}</em>
              {tAbout("specialist.families.p1Rest")}
            </p>
            <p>{tAbout("specialist.families.p2")}</p>

            <h3>{tAbout("specialist.clinicians.heading")}</h3>
            <p>{tAbout("specialist.clinicians.p1")}</p>
          </section>

          <section className="wl-about-sec wl-about-sec--last">
            <h2>{tAbout("who.heading")}</h2>
            <p>{t("footer")}</p>
            <p>{t("about.whoNote")}</p>
            <p>
              <a href="mailto:kontakt@genequest.org">kontakt@genequest.org</a>
            </p>

            <div className="wl-about-cta">
              <h3>{t("about.ctaTitle")}</h3>
              <p>{t("about.ctaBody")}</p>
              <a className="wl-cta-btn" href={withLocalePrefix("/", locale)} onClick={go("/")}>
                {t("about.ctaButton")}
              </a>
            </div>
          </section>
        </main>

        <footer className="wl-footer">
          <a className="wl-foundation" href="https://genequest.org">
            <img src="/genequest-logo.png" alt={t("logoAlt")} width={124} height={40} />
          </a>
          <p>{t("footer")}</p>
          <p>
            <a href="https://genequest.org">genequest.org</a>
            <a href={withLocalePrefix("/", locale)} onClick={go("/")}>
              {t("about.back")}
            </a>
            <a href={privacyPolicyHref(locale)} onClick={go("/privacy")}>
              {t("privacy")}
            </a>
            <a href="mailto:kontakt@genequest.org">{t("contact")}</a>
          </p>
        </footer>
      </div>
    </div>
  );
}
