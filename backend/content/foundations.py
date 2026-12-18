"""Foundations vertical — domain + repository + service + contract.

A many-to-many to diseases: the repository hydrates a foundation's ``diseases`` tuple by querying the junction table in a single round trip.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Protocol
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Engine

from ..shared.country import country_iso2
from ..shared.locale import DEFAULT_LOCALE
from ..shared.persistence.base_repo import BaseSqlalchemyRepo
from ..shared.persistence.dialect import nocase_order
from ..shared.persistence.schema import (
    disease_foundations,
)
from ..shared.persistence.schema import (
    foundations as foundations_table,
)
from ._translation_overlay import fresh_list_items, fresh_scalar_text
from .repository import DiseaseRepo, normalize_slug
from .translations_repository import TranslationRepo


@dataclass(frozen=True, slots=True)
class Foundation:
    id: int
    name: str
    scope: str
    url: str
    city: str | None
    country: str | None
    services: tuple[str, ...] = field(default_factory=tuple)
    diseases: tuple[str, ...] = field(default_factory=tuple)
    # Provenance: 'workflow' (foundations_finder, the primary source for a
    # disease page), 'seed' (bundled bootstrap/fallback), or 'reviewer'.
    source: str = "seed"


def _decode_services(value: object) -> tuple[str, ...]:
    if not isinstance(value, str) or not value.strip():
        return ()
    try:
        items = json.loads(value)
    except json.JSONDecodeError:
        return ()
    return tuple(str(s) for s in items if isinstance(s, str))


def foundation_from_row(
    row: Mapping[str, object],
    *,
    diseases: tuple[str, ...] = (),
) -> Foundation:
    return Foundation(
        id=int(row["id"]),  # type: ignore[arg-type]
        name=str(row["name"]),
        scope=str(row["scope"]),
        url=str(row.get("url") or ""),
        city=None if row.get("city") is None else str(row.get("city")),
        country=None if row.get("country") is None else str(row.get("country")),
        services=_decode_services(row.get("services_json")),
        diseases=diseases,
        source=str(row.get("source") or "seed"),
    )


def _prefer_workflow(founds: list[Foundation]) -> list[Foundation]:
    """Foundations-as-workflow: prefer finder output, fall back to the seed.

    When a disease has any ``source='workflow'`` foundations, those are the
    primary source and the bundled ``'seed'`` rows are suppressed. With no
    workflow rows yet, every row (seed/reviewer) is returned so a freshly
    bootstrapped disease still shows its bundled foundations. Input order
    (name-sorted) is preserved.
    """
    workflow = [f for f in founds if f.source == "workflow"]
    return workflow if workflow else founds


# Hosts whose pages describe many organisations (disease directories, social networks): two foundations linking there are not thereby the same organisation, so these hosts never make a match. NORD's own site is one of them because the finder's prompt hands out rarediseases.org pages for other organisations too; NORD itself still matches by name.
_SHARED_HOSTS: tuple[str, ...] = (
    "orpha.net",
    "ncbi.nlm.nih.gov",
    "rarediseases.info.nih.gov",
    "rarediseases.org",
    "facebook.com",
    "instagram.com",
    "linkedin.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "wikipedia.org",
    "google.com",
)

_BRACKETED = re.compile(r"\(([^()]*)\)")
_NOT_A_WORD = re.compile(r"[\W_]+")


def url_host_key(url: str) -> str | None:
    """Return the organisation's web host ("ifopa.org" for "https://www.ifopa.org/about"), or None for an empty, malformed or shared host."""
    raw = (url or "").strip()
    if not raw:
        return None
    try:
        host = urlsplit(raw if "://" in raw else f"//{raw}").hostname or ""
    except ValueError:
        return None
    host = host.rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    if "." not in host:
        return None
    if any(host == shared or host.endswith(f".{shared}") for shared in _SHARED_HOSTS):
        return None
    return host


def _normalise_name(text: str) -> str:
    return " ".join(_NOT_A_WORD.sub(" ", text.casefold()).split())


def _bracket_alias(inner: str) -> str | None:
    """Return the bracketed part as an alias when it is an abbreviation ("IFOPA", "FD/MAS") or a full name ("National Organization for Rare Disorders"); a country ("UK", "USA") or a one-word qualifier ("Europe") is not an alias."""
    text = inner.strip()
    normalised = _normalise_name(text)
    if not normalised or country_iso2(text) is not None:
        return None
    is_abbreviation = (
        " " not in text
        and len(normalised.replace(" ", "")) >= 3
        and text == text.upper()
        and any(ch.isalpha() for ch in text)
    )
    is_full_name = len(normalised.split()) >= 3
    return normalised if is_abbreviation or is_full_name else None


def foundation_name_keys(name: str) -> frozenset[str]:
    """Return the normalised forms a foundation's name is known by: the name without any bracketed part, plus each bracketed abbreviation or full name."""
    keys = set()
    base = _normalise_name(_BRACKETED.sub(" ", name))
    if base:
        keys.add(base)
    for inner in _BRACKETED.findall(name):
        alias = _bracket_alias(inner)
        if alias:
            keys.add(alias)
    if not keys and name.strip():
        keys.add(name.strip().casefold())
    return frozenset(keys)


def foundation_match_keys(name: str, url: str) -> frozenset[str]:
    """Return the keys two records of one organisation share: its web host and the forms of its name.

    "International FOP Association (IFOPA)" and "International Fibrodysplasia Ossificans Progressiva Association" share the host ifopa.org; "NORD (National Organization for Rare Disorders)" and "National Organization for Rare Disorders" share the full name.
    """
    keys = {f"name:{key}" for key in foundation_name_keys(name)}
    host = url_host_key(url)
    if host:
        keys.add(f"host:{host}")
    return frozenset(keys)


def find_matching_foundation(
    rows: Iterable[tuple[int, str, str]], name: str, url: str
) -> int | None:
    """Return the id of the first ``(id, name, url)`` row that is the same organisation as ``name``/``url``, or None."""
    wanted = foundation_match_keys(name, url)
    if not wanted:
        return None
    for row_id, row_name, row_url in rows:
        if wanted & foundation_match_keys(row_name, row_url):
            return row_id
    return None


class FoundationRepo(Protocol):
    def list_for_disease(self, disease_slug: str) -> list[Foundation]: ...
    def list_all(self) -> list[Foundation]: ...


class SqlaFoundationRepo(BaseSqlalchemyRepo):
    def __init__(self, engine: Engine | None = None) -> None:
        super().__init__(engine)

    def _diseases_for(self, ids: list[int]) -> dict[int, tuple[str, ...]]:
        if not ids:
            return {}
        stmt = (
            select(disease_foundations.c.foundation_id, disease_foundations.c.disease_slug)
            .where(disease_foundations.c.foundation_id.in_(ids))
            .order_by(disease_foundations.c.disease_slug)
        )
        with self._conn() as conn:
            rows = conn.execute(stmt).all()
        grouped: dict[int, list[str]] = {}
        for fid, slug in rows:
            grouped.setdefault(int(fid), []).append(str(slug))
        return {k: tuple(v) for k, v in grouped.items()}

    def list_for_disease(self, disease_slug: str) -> list[Foundation]:
        stmt = (
            select(foundations_table)
            .join(
                disease_foundations,
                disease_foundations.c.foundation_id == foundations_table.c.id,
            )
            .where(disease_foundations.c.disease_slug == disease_slug)
            .order_by(nocase_order(foundations_table.c.name))
        )
        with self._conn() as conn:
            rows = conn.execute(stmt).mappings().all()
        ids = [int(r["id"]) for r in rows]
        groups = self._diseases_for(ids)
        founds = [
            foundation_from_row(dict(r), diseases=groups.get(int(r["id"]), ()))
            for r in rows
        ]
        return _prefer_workflow(founds)

    def list_all(self) -> list[Foundation]:
        stmt = select(foundations_table).order_by(
            nocase_order(foundations_table.c.name)
        )
        with self._conn() as conn:
            rows = conn.execute(stmt).mappings().all()
        ids = [int(r["id"]) for r in rows]
        groups = self._diseases_for(ids)
        return [
            foundation_from_row(dict(r), diseases=groups.get(int(r["id"]), ()))
            for r in rows
        ]

    def upsert_and_link(
        self,
        disease_slug: str,
        name: str,
        scope: str,
        url: str,
        city: str | None,
        country: str | None,
        services_json: str,
        source: str = "workflow",
    ) -> int:
        """Find or create a Foundation, link to disease.

        An existing row is the same organisation when it shares a key from :func:`foundation_match_keys` (web host or a form of the name), so a second spelling of one organisation links the existing row instead of adding a duplicate. The oldest matching row wins.

        Returns the foundation id. The disease_foundations link uses
        ON CONFLICT DO NOTHING, so repeated calls are idempotent. ``source``
        defaults to ``'workflow'`` (the finder is the caller); when the finder
        rediscovers a name that was previously seeded, the row is promoted to
        ``'workflow'`` so the disease page starts preferring the finder output.
        """
        with self._conn() as conn:
            existing = conn.execute(
                select(
                    foundations_table.c.id,
                    foundations_table.c.name,
                    foundations_table.c.url,
                ).order_by(foundations_table.c.id)
            ).all()
            matched_id = find_matching_foundation(
                ((int(r[0]), str(r[1]), str(r[2] or "")) for r in existing), name, url
            )

            if matched_id is not None:
                foundation_id = matched_id
                if source == "workflow":
                    conn.execute(
                        foundations_table.update()
                        .where(foundations_table.c.id == foundation_id)
                        .values(source="workflow")
                    )
            else:
                foundation_id = conn.execute(
                    pg_insert(foundations_table)
                    .values(
                        name=name,
                        scope=scope,
                        url=url,
                        city=city,
                        country=country,
                        services_json=services_json,
                        source=source,
                    )
                    .returning(foundations_table.c.id)
                ).scalar_one()

            conn.execute(
                pg_insert(disease_foundations)
                .values(disease_slug=disease_slug, foundation_id=foundation_id)
                .on_conflict_do_nothing()
            )

        return foundation_id


class InMemoryFoundationRepo:
    def __init__(self, seed: Iterable[Foundation] = ()) -> None:
        self._items: list[Foundation] = list(seed)

    def list_for_disease(self, disease_slug: str) -> list[Foundation]:
        matched = sorted(
            (f for f in self._items if disease_slug in f.diseases),
            key=lambda f: f.name.lower(),
        )
        return _prefer_workflow(matched)

    def list_all(self) -> list[Foundation]:
        return sorted(self._items, key=lambda f: f.name.lower())


@dataclass(frozen=True, slots=True)
class FoundationService:
    foundation_repo: FoundationRepo
    disease_repo: DiseaseRepo
    # Optional read-side machine-translation sidecar (INSTALL-1 PR3); None or the
    # EN path → no translation-repo calls, behaviour unchanged.
    translation_repo: TranslationRepo | None = None

    def list_for_disease(
        self, slug: str, locale: str = DEFAULT_LOCALE
    ) -> list[Foundation] | None:
        normalized = normalize_slug(slug)
        if normalized is None:
            return None
        if self.disease_repo.get(normalized) is None:
            return None
        foundations = self.foundation_repo.list_for_disease(normalized)
        if locale == DEFAULT_LOCALE or self.translation_repo is None:
            return foundations
        return [self._localize(f, locale) for f in foundations]

    def list_all(self) -> list[Foundation]:
        return self.foundation_repo.list_all()

    def _localize(self, foundation: Foundation, locale: str) -> Foundation:
        """Overlay translatable ``name`` (scalar) + ``services`` (list); per-field fallback."""
        repo = self.translation_repo
        if repo is None:
            return foundation
        try:
            translations = repo.get_for_entity("foundation", str(foundation.id), locale)
        except Exception:
            return foundation  # English is never at risk
        name = fresh_scalar_text(translations, "name", foundation.name)
        services = fresh_list_items(translations, "services", foundation.services)
        if name is None and services is None:
            return foundation
        return replace(
            foundation,
            name=name if name is not None else foundation.name,
            services=services if services is not None else foundation.services,
        )


__all__ = [
    "Foundation",
    "FoundationRepo",
    "SqlaFoundationRepo",
    "InMemoryFoundationRepo",
    "FoundationService",
    "foundation_from_row",
    "foundation_match_keys",
    "foundation_name_keys",
    "find_matching_foundation",
    "url_host_key",
    "_prefer_workflow",
]
