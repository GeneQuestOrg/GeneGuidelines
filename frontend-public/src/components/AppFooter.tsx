import { useState } from "react";
import { useTranslation } from "react-i18next";
import { FeedbackModal } from "./FeedbackModal";
import { WAITING_LIST_ON } from "../config/waitingList";
import "./app-footer.css";

export interface AppFooterProps {
  onNav: (path: string) => void;
}

export function AppFooter({ onNav }: AppFooterProps) {
  const { t } = useTranslation("common");
  const [showFeedback, setShowFeedback] = useState(false);
  const link = (path: string, label: string) => (
    <a
      href={path}
      onClick={(e) => {
        e.preventDefault();
        onNav(path);
      }}
    >
      {label}
    </a>
  );

  return (
    <footer className="site-footer">
      <div>
        <div className="site-footer__brand">{t("footer.brand")}</div>
        <p className="site-footer__desc">{t("footer.desc")}</p>
        <p className="site-footer__desc">
          {t("footer.poweredByLead")}
          <strong>{t("footer.poweredByModel")}</strong>
          {t("footer.poweredByTail")}
        </p>
      </div>
      <nav className="site-footer__links" aria-label={t("footer.navLabel")}>
        {link("/", t("footer.home"))}
        {/* In waiting-list mode the about and account pages send the visitor to the waiting list. */}
        {WAITING_LIST_ON ? null : link("/about", t("footer.about"))}
        {link("/privacy", t("footer.privacy"))}
        {WAITING_LIST_ON ? null : link("/account", t("footer.account"))}
        <button
          type="button"
          className="site-footer__feedback-btn"
          onClick={() => setShowFeedback(true)}
        >
          {t("footer.feedback")}
        </button>
        <a
          href="https://github.com/GeneQuestOrg/GeneGuidelines"
          target="_blank"
          rel="noopener"
        >
          {t("footer.github")}
        </a>
      </nav>
      {showFeedback ? <FeedbackModal onClose={() => setShowFeedback(false)} /> : null}
    </footer>
  );
}
