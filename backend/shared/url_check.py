"""Does a web address answer? HEAD first, GET when HEAD is refused, redirects followed, 2xx/3xx accepted.

The foundations finder listed whatever URL the model wrote: 13 of 25 foundation domains on the live site were dead or wrong. A link a family cannot open is not a found organisation. Stdlib only, so scripts/audit_live.py can use the same rule.
"""

from __future__ import annotations

import re
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

DEFAULT_TIMEOUT_SEC = 8.0
# Sites answer some agents and not others (fdmasalliance.org: 200 to "Mozilla/5.0", 502 to a full Chrome string and to a "compatible; link-check" one), and the question is whether a family's browser opens the page. So: HEAD, GET, then GET as a desktop browser; the first 2xx/3xx wins.
_SHORT_UA = "Mozilla/5.0"
_BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
_ATTEMPTS = (("HEAD", _SHORT_UA), ("GET", _SHORT_UA), ("GET", _BROWSER_UA))

Urlopen = Callable[..., Any]


def _status(url: str, method: str, agent: str, timeout: float, urlopen: Urlopen) -> int | None:
    request = urllib.request.Request(url, method=method, headers={"User-Agent": agent, "Accept": "*/*"})
    try:
        with urlopen(request, timeout=timeout) as resp:
            return int(getattr(resp, "status", None) or resp.getcode())
    except urllib.error.HTTPError as exc:
        return int(exc.code)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None


def as_link(url: str) -> str:
    """The address a page would open: http(s) as given, a bare host ("ifopa.org/about") with https:// in front as FoundationsList.tsx does, anything else (empty, mailto:, javascript:) none."""
    url = (url or "").strip()
    if re.match(r"(?i)^https?://", url):
        return url
    if re.match(r"(?i)^[a-z0-9-]+(\.[a-z0-9-]+)+(/\S*)?$", url):
        return f"https://{url}"
    return ""


def url_resolves(url: str, *, timeout: float = DEFAULT_TIMEOUT_SEC, urlopen: Urlopen = urllib.request.urlopen) -> bool:
    """True when ``url`` (see as_link) answers 2xx/3xx to HEAD, or to GET after HEAD fails (see _ATTEMPTS)."""
    url = as_link(url)
    if not url:
        return False
    for method, agent in _ATTEMPTS:
        status = _status(url, method, agent, timeout, urlopen)
        if status is not None and 200 <= status < 400:
            return True
    return False
