"""Does a web address answer? HEAD first, GET when HEAD is refused, redirects followed, 2xx/3xx accepted.

The foundations finder listed whatever URL the model wrote: 13 of 25 foundation domains on the live site were dead or wrong. A link a family cannot open is not a found organisation. Stdlib only, so scripts/audit_live.py can use the same rule.
"""

from __future__ import annotations

import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any

DEFAULT_TIMEOUT_SEC = 8.0
# Some sites refuse urllib's default agent outright; this one says what it is.
_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; GeneGuidelines-link-check/1.0)", "Accept": "*/*"}

Urlopen = Callable[..., Any]


def _status(url: str, method: str, timeout: float, urlopen: Urlopen) -> int | None:
    request = urllib.request.Request(url, method=method, headers=_HEADERS)
    try:
        with urlopen(request, timeout=timeout) as resp:
            return int(getattr(resp, "status", None) or resp.getcode())
    except urllib.error.HTTPError as exc:
        return int(exc.code)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None


def url_resolves(url: str, *, timeout: float = DEFAULT_TIMEOUT_SEC, urlopen: Urlopen = urllib.request.urlopen) -> bool:
    """True when ``url`` is http(s) and answers 2xx/3xx to HEAD, or to GET after HEAD fails."""
    url = (url or "").strip()
    if not url.lower().startswith(("http://", "https://")):
        return False
    for method in ("HEAD", "GET"):
        status = _status(url, method, timeout, urlopen)
        if status is not None and 200 <= status < 400:
            return True
    return False
