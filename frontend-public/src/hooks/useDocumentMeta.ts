import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import type { Route } from "../router/types";
import { withLocalePrefix, type Locale } from "../router/locale";
import { WAITING_LIST_ON } from "../config/waitingList";

const ORIGIN = "https://geneguidelines.genequest.org";

/**
 * Which `seo.json` entry describes a route.
 *
 * Only the pages prerendered at build time (frontend-public/prerender): the about and privacy pages and the four FD pages. This keeps what the browser shows after an in-app navigation identical to what the server already served. The home page and every other route keep the site-level title rather than inheriting a stale one.
 */
function seoKeyFor(route: Route): string | null {
  if (route.name === "home" && WAITING_LIST_ON) {
    return "waitingList";
  }
  if (route.name === "about") {
    return "about";
  }
  if (route.name === "privacy") {
    return "privacy";
  }
  if (route.name === "disease" && route.slug === "fd") {
    return "fd";
  }
  if (route.name === "diseaseMap" && route.slug === "fd") {
    return "fdMap";
  }
  if (route.name === "diseaseTests" && route.slug === "fd") {
    return "fdTests";
  }
  if (route.name === "guidelines" && route.slug === "fd") {
    return "fdGuidelines";
  }
  return null;
}

/** The in-app path a route was reached by, for the canonical/og:url tags. */
function pathFor(route: Route): string {
  switch (route.name) {
    case "disease":
      return `/diseases/${route.slug}`;
    case "diseaseMap":
      return `/diseases/${route.slug}/map`;
    case "diseaseTests":
      return `/diseases/${route.slug}/tests`;
    case "guidelines":
      return `/diseases/${route.slug}/guidelines`;
    case "about":
      return "/about";
    case "privacy":
      return "/privacy";
    default:
      return "/";
  }
}

/**
 * The canonical URL. A described page and the home page have a fixed one; any other route is its own page, so it names itself. Pointing it at "/" — what this used to do — tells a search engine /diseases/mas is a copy of the home page.
 */
function canonicalFor(route: Route, key: string | null, locale: Locale): string {
  if (key != null) {
    return `${ORIGIN}${withLocalePrefix(pathFor(route), locale)}`;
  }
  if (route.name === "home") {
    return `${ORIGIN}${withLocalePrefix("/", locale)}`;
  }
  // A disease filter selects the content, so it is part of the page's address (the server renders /doctors?disease=fd as its own page).
  if ((route.name === "doctors" || route.name === "trials") && route.disease != null) {
    return `${ORIGIN}${window.location.pathname}?disease=${route.disease}`;
  }
  return `${ORIGIN}${window.location.pathname}`;
}

interface ServedHead {
  readonly path: string;
  readonly title: string;
  readonly description: string;
  readonly canonical: string;
}

/**
 * The head the server rendered for the page the visitor landed on (backend/seo), captured before the app touches it. Those pages have no `seo.json` entry, so without this the effect below would replace a page-specific title with the site title — which is also what a search engine that runs JavaScript would then read.
 */
const servedHead: ServedHead | null = (() => {
  if (typeof document === "undefined") {
    return null;
  }
  const path = document.head.querySelector<HTMLMetaElement>('meta[name="gg-ssr-path"]')?.content;
  if (!path) {
    return null;
  }
  return {
    path,
    title: document.title,
    description:
      document.head.querySelector<HTMLMetaElement>('meta[name="description"]')?.content ?? "",
    canonical: document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]')?.href ?? "",
  };
})();

function setMeta(selector: string, attribute: string, value: string): void {
  document.head.querySelector(selector)?.setAttribute(attribute, value);
}

/** The shell served for most routes has no canonical link, so create it once. */
function setCanonical(url: string): void {
  let link = document.head.querySelector<HTMLLinkElement>('link[rel="canonical"]');
  if (link == null) {
    link = document.createElement("link");
    link.rel = "canonical";
    document.head.appendChild(link);
  }
  link.href = url;
}

/**
 * Keep the document head in step with the route. The served HTML already carries
 * the right tags for a crawler or a link unfurler; this is for the browser, which
 * otherwise keeps the title of whichever page the visitor landed on first.
 */
export function useDocumentMeta(route: Route, locale: Locale): void {
  const { t } = useTranslation("seo");
  const key = seoKeyFor(route);

  useEffect(() => {
    const here = `${window.location.pathname}${window.location.search}`;
    const served =
      key == null && servedHead != null && servedHead.path === here ? servedHead : null;
    const title =
      served?.title ?? (key == null ? t("siteTitle") : `${t(`${key}.title`)}${t("titleSuffix")}`);
    const description =
      served?.description ?? (key == null ? t("siteDescription") : t(`${key}.description`));
    const url = served?.canonical ?? canonicalFor(route, key, locale);

    document.title = title;
    setMeta('meta[name="description"]', "content", description);
    setCanonical(url);
    setMeta('meta[property="og:title"]', "content", title);
    setMeta('meta[property="og:description"]', "content", description);
    setMeta('meta[property="og:url"]', "content", url);
    setMeta('meta[name="twitter:title"]', "content", title);
    setMeta('meta[name="twitter:description"]', "content", description);
  }, [key, route, locale, t]);
}
