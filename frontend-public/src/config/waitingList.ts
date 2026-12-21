import config from "./waitingList.json";
import { splitLocale, withLocalePrefix } from "../router/locale";

/**
 * Waiting-list mode (2026-12-21): every public address shows the waiting-list page except the few listed in waitingList.json. It is on only in a build made with VITE_WAITING_LIST=on, which the production deploy sets; a local run, the tests and the labs get the full site. The server reads the same lists from the bundle for its redirects, sitemap and noindex header (backend/seo/waiting_list.py); this side keeps in-app navigation in step.
 */
export const WAITING_LIST_ON: boolean = import.meta.env.VITE_WAITING_LIST === "on";

const OPEN_PATHS: readonly string[] = [...config.indexed, ...config.unlisted];

/** An entry is an exact path, a path with one required query value (`/doctors?disease=fd`), or a prefix ending in `/*`. */
export function isOpenPath(path: string, search: string, entries: readonly string[] = OPEN_PATHS): boolean {
  const params = new URLSearchParams(search);
  return entries.some((entry) => {
    const [base, query] = entry.split("?");
    if (base.endsWith("/*")) {
      const prefix = base.slice(0, -1);
      return path.startsWith(prefix) && path.length > prefix.length;
    }
    if (path !== base) {
      return false;
    }
    if (query == null) {
      return true;
    }
    const [key, value] = query.split("=");
    return params.get(key) === value;
  });
}

/** Where a closed address sends the visitor in waiting-list mode: the waiting-list page in the address's language. Null when the address is open or the mode is off. */
export function waitingListRedirect(pathname: string, search: string, on: boolean = WAITING_LIST_ON): string | null {
  if (!on) {
    return null;
  }
  const { locale, pathname: bare } = splitLocale(pathname);
  const path = bare.length > 1 ? bare.replace(/\/+$/, "") : bare;
  return isOpenPath(path, search) ? null : withLocalePrefix("/", locale);
}
