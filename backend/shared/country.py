"""Country values the finders store: an ISO 3166-1 alpha-2 code whenever the source names a country pycountry knows.

The public site turns a two-letter code into the country's name in the reader's language, so a finder that stores "United States", "US" or "USA" for the same country makes the page show three different things. ClinicalTrials.gov sends full English names and a model sends whatever it likes; both go through :func:`stored_country` before they are written.
"""

from __future__ import annotations

import pycountry

# Names and codes that pycountry's lookup does not resolve but that registries and models write.
_ALIASES: dict[str, str] = {
    "uk": "GB",
    "u.k.": "GB",
    "great britain": "GB",
    "england": "GB",
    "scotland": "GB",
    "wales": "GB",
    "northern ireland": "GB",
    "u.s.": "US",
    "u.s.a.": "US",
    "united states of america": "US",
    "turkey": "TR",
    "russia": "RU",
    "korea": "KR",
    "republic of korea": "KR",
    "the netherlands": "NL",
    "holland": "NL",
    "macedonia, the former yugoslav republic of": "MK",
}


# What a model writes when it has no country; stored as no country rather than as text.
_PLACEHOLDERS = frozenset({"none", "null", "unknown", "n/a"})


def country_iso2(value: str | None) -> str | None:
    """Return the ISO 3166-1 alpha-2 code for a country name or code, or None when the value names no country pycountry knows."""
    raw = (value or "").strip()
    if not raw:
        return None
    alias = _ALIASES.get(raw.casefold())
    if alias is not None:
        return alias
    try:
        return str(pycountry.countries.lookup(raw).alpha_2)
    except LookupError:
        return None


def stored_country(value: str | None) -> str | None:
    """Return what a finder stores for a country: the ISO-2 code when the value names a known country, otherwise the text as written.

    An empty value, a placeholder ("unknown", "?") and a two-letter value that is not a country code (such as "UN", a cut-off "United States") give None, because the page would read any two letters as a code.
    """
    raw = (value or "").strip()
    if not raw or raw.casefold() in _PLACEHOLDERS or not any(ch.isalpha() for ch in raw):
        return None
    code = country_iso2(raw)
    if code is not None:
        return code
    if len(raw) == 2:
        return None
    return raw


__all__ = ["country_iso2", "stored_country"]
