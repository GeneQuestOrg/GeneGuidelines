"""Find patient advocacy foundations for a disease using Gemma's knowledge + Orphanet hint.

Foundations are not well-indexed in PubMed. We rely on Gemma's training
knowledge anchored by an Orphanet identifier when supplied. The
extraction prompt forbids URLs that are not from a small allow-list of
well-known directories (Orphanet, NORD, GeneReviews / NCBI Bookshelf),
so the model does not hallucinate vanity domains.

Caveat we surface in the demo writeup: foundation results from this
workflow are flagged ``source=workflow`` and require reviewer
confirmation before they appear without a "draft" badge in the UI.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from ..config import FINDER_LLM_TIMEOUT_SEC
from ..shared.country import stored_country
from ..shared.url_check import url_resolves
from ._model_resolver import (
    resolve_gemma_or_fallback_spec,
    run_structured_with_ollama_fallback,
)

log = logging.getLogger(__name__)

_EXTRACT_MAX_RETRIES = 1


class _Foundation(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(..., description="Official organisation name (no abbreviation).")
    scope: Literal["global", "regional", "country", "city"] = Field(
        ...,
        description="The organisation's reach: global, regional, country or city.",
    )
    url: str = Field(
        ...,
        description=(
            "Canonical home URL. Must be from a directory you can vouch for: "
            "orpha.net, rarediseases.org (NORD), ncbi.nlm.nih.gov/books, or the "
            "org's own .org domain that you have high confidence exists. "
            "Empty string if unsure — do not guess."
        ),
    )
    city: str | None = None
    country: str | None = Field(
        None,
        description="ISO 3166-1 alpha-2 code of the country the organisation is based in (e.g. US, PL, DE); null if unknown.",
    )
    services: list[str] = Field(
        default_factory=list,
        description="Short list (2–6 items) of services: 'helpline', 'research grants', 'patient registry', etc.",
    )
    confidence: float = Field(
        ..., ge=0.0, le=1.0,
        description="Self-rated confidence this organisation exists and serves this disease. "
                    "Below 0.6 will be dropped by the persistence layer.",
    )


class _FoundationList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    foundations: list[_Foundation] = Field(default_factory=list)


_EXTRACTION_SYSTEM_PROMPT = """\
You list patient advocacy foundations and support organisations for a
named rare disease. Strict rules:

- Return only organisations you are highly confident exist and serve
  this specific disease. If you are not sure, leave URL empty and lower
  confidence — the persistence layer will drop low-confidence entries.
- URLs MUST be from directories you can vouch for: orpha.net,
  rarediseases.org (NORD), ncbi.nlm.nih.gov/books (GeneReviews), or the
  organisation's own .org website you are confident exists.
- Scope: global = international (e.g. EURORDIS), regional = continental
  or multi-country, country = single nation, city = local chapter.
- Country: the ISO 3166-1 alpha-2 code of the country the organisation is
  based in (US, PL, DE), or null if you do not know it. Give it whenever
  scope is "country": the page shows that country as the reach.
- List each organisation once, under one name.
- Services: short labels. Examples: "helpline", "patient registry",
  "annual conference", "research grants", "family support groups".
- Return 0–6 foundations. Quality over quantity. It is correct to return
  an empty list if you don't have high confidence.
"""


def _lookup_orphanet_id(disease_slug: str, disease_name: str) -> str | None:
    """Resolve ORPHA code from disease_index when bootstrap did not pass a hint."""
    try:
        from ..database import get_connection
    except ImportError:
        from database import get_connection  # type: ignore[no-redef]

    conn = get_connection()
    cur = conn.cursor()
    try:
        cur.execute(
            """
            SELECT primary_id, orpha_url FROM disease_index
            WHERE local_slug = %s OR lower(canonical_name) = lower(%s)
            ORDER BY CASE WHEN local_slug = %s THEN 0 ELSE 1 END
            LIMIT 1
            """,
            (disease_slug, disease_name.strip(), disease_slug),
        )
        row = cur.fetchone()
        if row is None:
            return None
        primary_id = str(row.get("primary_id") or "")
        if primary_id.upper().startswith("ORPHA:"):
            return primary_id
        orpha_url = str(row.get("orpha_url") or "")
        if "/detail/" in orpha_url:
            code = orpha_url.rstrip("/").rsplit("/", 1)[-1]
            if code.isdigit():
                return f"ORPHA:{code}"
        return None
    finally:
        conn.close()


def _distinct_foundations(foundations: list[_Foundation]) -> list[_Foundation]:
    """Keep the confident entries, each organisation once: a later entry sharing a web host or a form of the name with an earlier one is dropped (same keys as the repository's match)."""
    from ..content.foundations import foundation_match_keys

    seen: set[str] = set()
    distinct: list[_Foundation] = []
    for f in foundations:
        if f.confidence < 0.6 or not f.name.strip():
            continue
        keys = foundation_match_keys(f.name.strip(), f.url.strip())
        if keys & seen:
            continue
        seen |= keys
        distinct.append(f)
    return distinct


def _reachable_foundations(
    foundations: list[_Foundation],
    check: Callable[[str], bool] | None = None,
) -> tuple[list[_Foundation], list[_Foundation]]:
    """(listable, unreachable): a foundation is listed only when its URL answers (shared/url_check.py). 13 of 25 foundation domains on the live site were dead or wrong; an empty URL is not a link either."""
    check = check or url_resolves
    candidates = _distinct_foundations(foundations)
    with ThreadPoolExecutor(max_workers=min(8, max(1, len(candidates)))) as pool:
        alive = list(pool.map(lambda f: check(f.url.strip()), candidates))
    return (
        [f for f, ok in zip(candidates, alive) if ok],
        [f for f, ok in zip(candidates, alive) if not ok],
    )


def _persist_foundations(disease_slug: str, foundations: list[_Foundation]) -> int:
    """Insert distinct foundations (one row per organisation, see :func:`_distinct_foundations`), link to disease."""
    import json as _json

    try:
        from ..content.foundations import SqlaFoundationRepo
    except ImportError:
        from content.foundations import SqlaFoundationRepo  # type: ignore[no-redef]

    repo = SqlaFoundationRepo()
    inserted = 0
    for f in _distinct_foundations(foundations):
        repo.upsert_and_link(
            disease_slug=disease_slug,
            name=f.name.strip(),
            scope=f.scope,
            url=f.url.strip(),
            city=(f.city or "").strip() or None,
            country=stored_country(f.country),
            services_json=_json.dumps(f.services[:6]),
            # foundations-as-workflow: finder output is the primary source for
            # the disease page; seed rows are suppressed once these exist.
            source="workflow",
        )
        inserted += 1
    return inserted


def _log_run(execution_id: str, disease_slug: str, status: str, error: str | None = None) -> None:
    try:
        from ..database import get_connection
    except ImportError:
        from database import get_connection  # type: ignore[no-redef]

    conn = get_connection()
    cur = conn.cursor()
    now = datetime.now(timezone.utc).isoformat()
    try:
        cur.execute("SELECT 1 FROM guideline_run_results WHERE execution_id = %s", (execution_id,))
        if cur.fetchone() is None:
            cur.execute(
                """INSERT INTO guideline_run_results
                   (execution_id, pipeline, flow_key, disease_slug, label,
                    done, started_at, finished_at, error)
                   VALUES (%s, 'foundations_finder', 'foundations_finder', %s, %s, %s, %s, %s, %s)""",
                (
                    execution_id,
                    disease_slug,
                    f"Foundations — {disease_slug}",
                    1 if status in ("ready", "failed") else 0,
                    now,
                    now if status in ("ready", "failed") else None,
                    error,
                ),
            )
        else:
            cur.execute(
                """UPDATE guideline_run_results
                   SET done = %s, finished_at = %s, error = COALESCE(%s, error)
                   WHERE execution_id = %s""",
                (
                    1 if status in ("ready", "failed") else 0,
                    now if status in ("ready", "failed") else None,
                    error,
                    execution_id,
                ),
            )
        conn.commit()
    finally:
        conn.close()


async def find_foundations_for_disease(
    disease_slug: str,
    disease_name: str,
    *,
    orphanet_id: str | None = None,
    execution_id: str | None = None,
) -> int:
    exec_id = execution_id or f"fdn-{uuid.uuid4().hex[:12]}"
    _log_run(exec_id, disease_slug, "running")

    orphanet_hint = orphanet_id or _lookup_orphanet_id(disease_slug, disease_name)
    user_prompt = (
        f"Disease: {disease_name}\n"
        f"Orphanet ID hint: {orphanet_hint or 'unknown'}\n\n"
        "List patient advocacy foundations per the rules. 0–6 entries."
    )

    primary_spec = resolve_gemma_or_fallback_spec()
    result: _FoundationList | None = None
    model_spec = primary_spec
    last_exc: Exception | None = None

    for attempt in range(_EXTRACT_MAX_RETRIES + 1):
        try:
            parsed, model_spec = await run_structured_with_ollama_fallback(
                system_prompt=_EXTRACTION_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                result_type=_FoundationList,
                primary_spec=primary_spec,
                max_tokens=1500,
                timeout_sec=FINDER_LLM_TIMEOUT_SEC,
            )
            result = parsed  # type: ignore[assignment]
            break
        except (asyncio.TimeoutError, TimeoutError) as exc:
            last_exc = exc
            if attempt < _EXTRACT_MAX_RETRIES:
                log.warning(
                    "foundations_finder: LLM timeout (attempt %d), retrying",
                    attempt + 1,
                )
                continue
        except Exception as exc:
            last_exc = exc
            break

    if result is None:
        # Nothing is stored when the model fails: a made-up directory entry would show on the disease page as if it were a found organisation.
        log.warning(
            "foundations_finder: LLM failed (%s) for %s, nothing stored",
            last_exc,
            disease_name,
        )
        _log_run(exec_id, disease_slug, "failed", error=f"model: {last_exc!r}")
        return 0

    listable, unreachable = await asyncio.to_thread(_reachable_foundations, result.foundations)
    for f in unreachable:
        log.info("foundations_finder: not listing %r, its URL %r does not answer", f.name, f.url)
    inserted = _persist_foundations(disease_slug, listable)
    _log_run(exec_id, disease_slug, "ready")
    log.info(
        "foundations_finder: %d candidate(s), %d unreachable, %d inserted (model=%s)",
        len(result.foundations),
        len(unreachable),
        inserted,
        model_spec,
    )
    return inserted


__all__ = ["find_foundations_for_disease"]
