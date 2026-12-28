import { useState, type FormEvent, type MouseEvent } from "react";
import { useTranslation } from "react-i18next";
import { joinWaitingList } from "../api/subscriptions";
import { privacyPolicyHref } from "../content/privacyPolicy.mjs";
import { withLocalePrefix, type Locale } from "../router/locale";
import "./waiting-list.css";

export interface WaitingListViewProps {
  locale: Locale;
  /** `?waitlist=confirmed|unsubscribed`: where the confirm and unsubscribe links in the email land (backend/subscriptions/email.py). */
  search: string;
  onSetLocale: (locale: Locale) => void;
  onNav: (path: string) => void;
}

interface TrailStop {
  title: string;
  body: string;
}

type FormState = "idle" | "sending" | "done" | "error";

function splitLead(line: string): [string, string] | null {
  const dot = line.indexOf(". ");
  return dot === -1 ? null : [line.slice(0, dot + 1), line.slice(dot + 2)];
}

/**
 * The waiting-list page (draft16, variant A), shown at every public address while waiting-list mode is on (config/waitingList.ts). Sign-up takes an email address and nothing else. Row 1 is a clean, uncluttered hero; on wide screens Row 2 splits into two balanced columns (the trail on the left, scope and boundaries on the right).
 */
export function WaitingListView({ locale, search, onSetLocale, onNav }: WaitingListViewProps) {
  const { t } = useTranslation("waiting-list");
  const [email, setEmail] = useState("");
  const [state, setState] = useState<FormState>("idle");
  const outcome = new URLSearchParams(search).get("waitlist");
  const other: Locale = locale === "pl" ? "en" : "pl";
  const trail = t("trail", { returnObjects: true }) as TrailStop[];
  const notHere = t("not", { returnObjects: true }) as string[];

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

  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setState("sending");
    try {
      await joinWaitingList(email.trim(), locale);
      setState("done");
    } catch {
      setState("error");
    }
  };

  const status =
    outcome === "confirmed" || outcome === "unsubscribed" ? t(outcome) : state === "done" ? t("done") : null;

  return (
    <div className="wl">
      <div className="wl-page">
        <div className="wl-top">
          <a className="wl-brand" href={withLocalePrefix("/", locale)} onClick={go("/")}>
            GeneGuidelines
          </a>
          <a href={withLocalePrefix("/", other)} lang={other} onClick={switchLocale}>
            {t("otherLanguage")}
          </a>
        </div>

        <main className="wl-layout">
          <div className="wl-hero">
            <h1>{t("title")}</h1>
            <p className="wl-intro">{t("intro")}</p>
            {status != null ? (
              <p className="wl-status" role="status">
                {status}
              </p>
            ) : (
              <form className="wl-form" onSubmit={(e) => void submit(e)}>
                <label htmlFor="wl-email">{t("emailLabel")}</label>
                <div className="wl-row">
                  <input
                    id="wl-email"
                    name="email"
                    type="email"
                    autoComplete="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                  <button type="submit" disabled={state === "sending"}>
                    {t("submit")}
                  </button>
                </div>
                {state === "error" ? (
                  <p className="wl-error" role="alert">
                    {t("error")}
                  </p>
                ) : null}
                <p className="wl-note">
                  {t("note")} <a href={privacyPolicyHref(locale, "subscriptions")}>{t("privacy")}</a>
                </p>
              </form>
            )}
          </div>

          <section className="wl-map">
            <h2>{t("mapTitle")}</h2>
            <p>{t("mapLead")}</p>
            <ul className="wl-trail">
              {trail.map((stop) => (
                <li key={stop.title}>
                  <h3>{stop.title}</h3>
                  <p>{stop.body}</p>
                </li>
              ))}
            </ul>
          </section>

          <section className="wl-start">
            <h2>{t("startTitle")}</h2>
            <p>{t("startBody")}</p>
            <p className="wl-more">
              <a href={withLocalePrefix("/about", locale)} onClick={go("/about")}>
                {t("aboutLink")} →
              </a>
            </p>
          </section>

          <section className="wl-not">
            <h2>{t("notTitle")}</h2>
            <ul className="wl-not-list">
              {notHere.map((line) => {
                const parts = splitLead(line);
                return (
                  <li key={line}>
                    {parts != null ? (
                      <>
                        <strong>{parts[0]}</strong> {parts[1]}
                      </>
                    ) : (
                      line
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        </main>

        <footer className="wl-footer">
          <a className="wl-foundation" href="https://genequest.org">
            <img src="/genequest-logo.png" alt={t("logoAlt")} width={124} height={40} />
          </a>
          <p>{t("footer")}</p>
          <p>
            <a href="https://genequest.org">genequest.org</a>
            <a href={withLocalePrefix("/about", locale)} onClick={go("/about")}>
              {t("aboutFooter")}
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
