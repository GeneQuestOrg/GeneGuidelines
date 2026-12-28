import { lazy, Suspense, useEffect, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { userLocationFromCity } from "./config/cities";
import { useHistoryRouter } from "./router/useHistoryRouter";
import i18n from "./i18n";
import { useTweaks } from "./hooks/useTweaks";
import { useDocumentMeta } from "./hooks/useDocumentMeta";
import { PublicHeader } from "./components/PublicHeader";
import { AppFooter } from "./components/AppFooter";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { TweaksPanel } from "./components/TweaksPanel";
import { TranslatedStatusCopy } from "./components/TranslatedStatusCopy";
import { routeContent } from "./views/routeContent";
import { WaitingListView } from "./views/WaitingListView";
import { WaitingListAboutView } from "./views/WaitingListAboutView";
import { WAITING_LIST_ON } from "./config/waitingList";
import { AccountProvider } from "./auth/AccountProvider";
import { ViewAsProvider } from "./auth/ViewAsProvider";
import { useViewAsContext } from "./auth/viewAsContext";
import { useAccountContext } from "./auth/accountContext";
import { audienceForRole, isClinicianView, resolveRole } from "./auth/resolveRole";
import { RolePickerModal } from "./auth/RolePickerModal";
import { getPendingInviteToken } from "./auth/pendingInvite";
import "./app.css";

const DevComponents = lazy(() => import("./pages/DevComponents"));

/**
 * Shows the one-time role picker after first login (Auth0 mode only). Suppressed
 * while an invite is pending — an invited doctor receives their role from the
 * invite accept flow (JoinView), not by self-selecting it here.
 */
function RolePickerGate() {
  const { needsRoleSelection, selectRole } = useAccountContext();
  if (!needsRoleSelection || getPendingInviteToken() != null) {
    return null;
  }
  return <RolePickerModal onSelect={selectRole} />;
}

export default function App() {
  return (
    <AccountProvider>
      <ViewAsProvider>
        <TranslatedStatusCopy>
          <AppShell />
        </TranslatedStatusCopy>
      </ViewAsProvider>
    </AccountProvider>
  );
}

function AppShell() {
  const { t } = useTranslation("misc");
  const { route, search, navigate, locale, setLocale } = useHistoryRouter();
  /* URL is the source of truth for locale: keep i18next and the document metadata
     in sync with the active URL prefix on every navigation. English is the default
     (unprefixed); Polish is the opt-in alternate under `/pl/`. */
  useEffect(() => {
    if (i18n.language !== locale) {
      void i18n.changeLanguage(locale);
    }
    document.documentElement.lang = locale;
    document
      .querySelector('meta[property="og:locale"]')
      ?.setAttribute("content", locale);
    try {
      localStorage.setItem("gg.locale", locale);
    } catch {
      /* storage blocked (private mode / disabled) — locale still lives in the URL */
    }
  }, [locale]);
  /* The served HTML carries the right head for the FD pages (prerender/); this
     keeps it right after an in-app navigation, which changes no document at all. */
  useDocumentMeta(route, locale);
  const { tweaks, setTweak } = useTweaks();
  const { account, isAuthenticated } = useAccountContext();
  const { viewAs } = useViewAsContext();
  const [authOpen, setAuthOpen] = useState(false);
  const userLoc = useMemo(
    () => userLocationFromCity(tweaks.userCity),
    [tweaks.userCity],
  );
  const role = resolveRole(account, tweaks.previewRole, isAuthenticated, viewAs);
  const view = audienceForRole(role);

  const main =
    route.name === "devComponents" ? (
      <Suspense fallback={<p className="page__loading">Loading…</p>}>
        <DevComponents />
      </Suspense>
    ) : (
      routeContent({
        route,
        view,
        role,
        userLoc,
        search,
        onNav: navigate,
        onSignIn: () => setAuthOpen(true),
        onSetLocale: setLocale,
        t,
      })
    );

  // Waiting-list mode: the home and about addresses use the standalone waiting-list aesthetic, without the full-site header and footer that contain redirected routes.
  if (WAITING_LIST_ON && route.name === "home") {
    return (
      <WaitingListView locale={locale} search={search} onSetLocale={setLocale} onNav={navigate} />
    );
  }
  if (WAITING_LIST_ON && route.name === "about") {
    return <WaitingListAboutView locale={locale} onSetLocale={setLocale} onNav={navigate} />;
  }

  return (
    <div className="app-shell">
      <PublicHeader
        route={route}
        onNav={navigate}
        locale={locale}
        onSetLocale={setLocale}
        authOpen={authOpen}
        onAuthOpenChange={setAuthOpen}
        showBetaPill={isClinicianView(role)}
      />
      <main className="app-main">
        <ErrorBoundary>{main}</ErrorBoundary>
      </main>
      <AppFooter onNav={navigate} />
      <RolePickerGate />
      {import.meta.env.DEV ? <TweaksPanel tweaks={tweaks} onTweak={setTweak} /> : null}
      {import.meta.env.DEV && route.name !== "devComponents" ? (
        <a className="dev-link" href="/dev/components">
          dev/components →
        </a>
      ) : null}
    </div>
  );
}
