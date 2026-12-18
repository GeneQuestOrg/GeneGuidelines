"""Find recruiting clinical trials for a disease via ClinicalTrials.gov + Gemma extraction.

Pattern mirrors :mod:`backend.services.official_guidelines_finder`:

1. Query ClinicalTrials.gov public API for studies matching the disease name.
2. Gemma 4 (structured output) projects each study into our schema —
   filtering out trials that don't actually target this disease and
   normalising sponsor names.
3. Persist matching rows to ``trials`` + ``disease_trials`` so the public
   detail page picks them up via the existing apiTrialRepository.

Only studies the model scored as relevant are stored. When the model call fails for a batch, those studies are left out and the run is recorded as failed: storing them unscored linked unrelated trials to a disease (a pressure-ulcer dressing trial and a craniotomy trial showed on a PUS3 page).

The function logs to ``guideline_run_results`` so it shows up in
``GET /api/research-runs`` next to the other live workflows.
"""

from __future__ import annotations

import asyncio
import json
import logging
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ..config import FINDER_LLM_TIMEOUT_SEC
from ..flows.doctor_finder.pubmed_relevance import _normalize_gene
from ..shared.country import stored_country
from ._model_resolver import (
    resolve_gemma_or_fallback_spec,
    run_structured_with_ollama_fallback,
)

log = logging.getLogger(__name__)

_CT_GOV_API = "https://clinicaltrials.gov/api/v2/studies"
_MAX_STUDIES = 8
# Smaller LLM batches finish faster on remote Gemma; one slow batch must not lose all trials.
_EXTRACT_BATCH_SIZE = 2
_EXTRACT_MAX_RETRIES = 1


class _ExtractedTrial(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nct: str = Field(..., description="The NCT identifier from the candidate list — never invent.")
    title: str
    phase: str = Field(..., description="One of: Phase 1, Phase 2, Phase 3, Phase 4, Observational, Early Phase 1, Expanded Access, Unknown.")
    status: str = Field(..., description="One of: recruiting, active_not_recruiting, completed, terminated, suspended, withdrawn, not_yet_recruiting, unknown.")
    sponsor: str
    city: str | None = None
    country: str | None = None
    age_range: str | None = None
    principal_investigator: str | None = None
    eligibility_summary: str = Field(..., description="2-3 sentence plain-language summary of who qualifies.")
    enrollment_target: int | None = None
    relevance: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description=(
            "How well this trial actually targets the named disease. "
            "0.0 = unrelated, accidentally matched on a keyword. "
            "1.0 = primary indication is exactly this disease."
        ),
    )


class _TrialList(BaseModel):
    model_config = ConfigDict(extra="forbid")
    trials: list[_ExtractedTrial] = Field(default_factory=list)


_EXTRACTION_SYSTEM_PROMPT = """\
You normalise clinical trial records into a structured schema for a rare
disease registry. You receive a list of studies from ClinicalTrials.gov
for a named disease. For each study:

1. Decide whether the trial actually targets this disease — or its causative
   gene when one is named in the prompt (a gene-therapy or gene-directed trial
   for that gene counts as targeting the disease, even if it never uses the
   disease name). A trial for a genuinely DIFFERENT condition that only mentions
   the disease or gene as a secondary outcome is off-topic — reject it by
   setting ``relevance < 0.3``.
2. Project the fields into the schema. Use the literal NCT identifier
   from the candidate list — never invent.
3. Eligibility summary: one or two plain sentences a parent can read.
   Avoid jargon. No specific dates.
4. Status enum: map to one of the eight values above. If ClinicalTrials.gov
   says "RECRUITING" return ``recruiting``; "COMPLETED" → ``completed``;
   "ACTIVE_NOT_RECRUITING" → ``active_not_recruiting``; otherwise pick the
   closest match or ``unknown``.
5. Phase enum: map "PHASE2" → ``Phase 2``, etc.; ``Observational`` for
   observational studies.

Return ALL studies passed in — including ones you classify as off-topic
(``relevance < 0.3``). The downstream layer will filter on relevance.
"""


_CT_GOV_FIELDS = [
    "NCTId",
    "BriefTitle",
    "OverallStatus",
    "Phase",
    "LeadSponsorName",
    "LocationCity",
    "LocationCountry",
    "MinimumAge",
    "MaximumAge",
    "OverallOfficialName",
    "EligibilityCriteria",
    "EnrollmentCount",
    "Condition",
]


def _resolve_gene_for_slug(disease_slug: str) -> str:
    """Causative gene symbol for the disease row (''=absent/unresolved → condition-only)."""
    try:
        from ..content_db import get_disease_gene
    except ImportError:  # pragma: no cover - flat-layout import shim
        from content_db import get_disease_gene  # type: ignore[no-redef]
    return get_disease_gene(disease_slug)


def _ctgov_fetch(query_params: dict[str, str]) -> list[dict[str, Any]]:
    """One ClinicalTrials.gov API v2 studies request → list of raw study records."""
    params = {
        **query_params,
        "pageSize": _MAX_STUDIES,
        "format": "json",
        "fields": ",".join(_CT_GOV_FIELDS),
    }
    url = f"{_CT_GOV_API}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": "GeneGuidelines/0.1"})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.load(r)
    return list(data.get("studies", []))


def _raw_nct(study: dict[str, Any]) -> str:
    ident = ((study.get("protocolSection") or {}).get("identificationModule") or {})
    return str(ident.get("nctId") or "").strip()


def _fetch_clinicaltrials(disease_name: str, gene: str | None = None) -> list[dict[str, Any]]:
    """Studies for the disease, unioned with gene-indexed studies when a gene is known.

    ClinicalTrials.gov ANDs ``query.cond`` with ``query.term``, so the gene cannot be added
    to the condition search without narrowing it. Instead we run a SEPARATE ``query.term=<gene>``
    search — surfacing gene-therapy / gene-indexed trials that never name the (ultra-rare)
    disease — and merge by NCT. Condition hits come first; the merged list is capped at
    ``_MAX_STUDIES`` so the downstream LLM budget is unchanged. Empty / too-short gene →
    condition-only (graceful). The LLM relevance-extraction still drops trials that merely
    mention the gene/disease but do not target it.
    """
    studies = _ctgov_fetch({"query.cond": disease_name})
    gene_sym = _normalize_gene(gene)
    if gene_sym and len(studies) < _MAX_STUDIES:
        seen = {n for n in (_raw_nct(s) for s in studies) if n}
        for s in _ctgov_fetch({"query.term": gene_sym}):
            nct = _raw_nct(s)
            if nct and nct not in seen:
                seen.add(nct)
                studies.append(s)
                if len(studies) >= _MAX_STUDIES:
                    break
    return studies[:_MAX_STUDIES]


def _flatten_study(study: dict[str, Any]) -> dict[str, Any]:
    """Project a ClinicalTrials.gov v2 study into a flat candidate dict."""
    proto = study.get("protocolSection", {}) or {}
    ident = proto.get("identificationModule", {}) or {}
    status = proto.get("statusModule", {}) or {}
    sponsor = proto.get("sponsorCollaboratorsModule", {}) or {}
    design = proto.get("designModule", {}) or {}
    contacts = proto.get("contactsLocationsModule", {}) or {}
    eligibility = proto.get("eligibilityModule", {}) or {}
    locations = contacts.get("locations") or []
    first_loc = locations[0] if locations else {}

    return {
        "nct": ident.get("nctId", ""),
        "title": ident.get("briefTitle", ""),
        "phase": ", ".join(design.get("phases", [])) or "Unknown",
        "status": status.get("overallStatus", "UNKNOWN"),
        "sponsor": (sponsor.get("leadSponsor") or {}).get("name", "Unknown sponsor"),
        "city": first_loc.get("city"),
        "country": first_loc.get("country"),
        "age_range": f"{eligibility.get('minimumAge', '?')} – {eligibility.get('maximumAge', '?')}",
        "principal_investigator": next(
            (
                o.get("name")
                for o in (contacts.get("overallOfficials") or [])
                if o.get("name")
            ),
            None,
        ),
        "eligibility_text": (eligibility.get("eligibilityCriteria") or "")[:800],
        "enrollment_target": (design.get("enrollmentInfo") or {}).get("count"),
        "conditions": proto.get("conditionsModule", {}).get("conditions", []),
    }


def _format_studies_for_gemma(studies: list[dict[str, Any]]) -> str:
    out: list[str] = []
    for i, s in enumerate(studies, 1):
        out.append(
            f"[{i}] {s['nct']} — {s['title']}\n"
            f"     Phase: {s['phase']} · Status: {s['status']} · Sponsor: {s['sponsor']}\n"
            f"     Location: {s.get('city') or '?'}, {s.get('country') or '?'}\n"
            f"     Ages: {s.get('age_range', '?')} · PI: {s.get('principal_investigator', '—')}\n"
            f"     Conditions: {', '.join(s.get('conditions', []))[:200]}\n"
            f"     Eligibility (first 400 chars): {s.get('eligibility_text', '')[:400]}\n"
            f"     Enrollment target: {s.get('enrollment_target', '?')}"
        )
    return "\n\n".join(out)


async def _extract_batch_with_gemma(
    disease_name: str,
    studies: list[dict[str, Any]],
    *,
    primary_spec: str,
    gene: str | None = None,
) -> tuple[list[_ExtractedTrial], str, str | None]:
    """Extract one batch; returns (trials, model_spec, error). On a model failure the batch gives no trials and ``error`` says why."""
    # Name the causative gene so gene-therapy / gene-directed trials for the gene are scored
    # relevant instead of dropped for "doesn't name the disease" (same reasoning as doctor-finder).
    gene_sym = _normalize_gene(gene)
    gene_ctx = f" (causative gene: {gene_sym})" if gene_sym else ""
    user_prompt = (
        f"Disease: {disease_name}{gene_ctx}\n\n"
        f"ClinicalTrials.gov studies:\n\n"
        f"{_format_studies_for_gemma(studies)}\n\n"
        "Return all studies, with relevance score for each. NCT ids must "
        "be copied verbatim from the list above."
    )
    last_exc: Exception | None = None
    for attempt in range(_EXTRACT_MAX_RETRIES + 1):
        try:
            result, model_spec = await run_structured_with_ollama_fallback(
                system_prompt=_EXTRACTION_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                result_type=_TrialList,
                primary_spec=primary_spec,
                max_tokens=2000,
                timeout_sec=FINDER_LLM_TIMEOUT_SEC,
            )
            return list(result.trials), model_spec, None
        except (asyncio.TimeoutError, TimeoutError) as exc:
            last_exc = exc
            if attempt < _EXTRACT_MAX_RETRIES:
                log.warning(
                    "trials_finder: batch LLM timeout (attempt %d), retrying",
                    attempt + 1,
                )
                continue
        except Exception as exc:
            last_exc = exc
            break
    ncts = ", ".join(str(s.get("nct") or "?") for s in studies)
    log.warning(
        "trials_finder: batch LLM failed (%s), %d study(ies) left unscored and not stored: %s",
        last_exc,
        len(studies),
        ncts,
    )
    return [], primary_spec, f"{ncts}: {last_exc!r}"


async def _extract_with_gemma(
    disease_name: str, studies: list[dict[str, Any]], gene: str | None = None
) -> tuple[_TrialList, str, list[str]]:
    """Score every study in batches; returns (trials, model_spec, errors) with one error per batch the model failed on."""
    primary_spec = resolve_gemma_or_fallback_spec()
    merged: list[_ExtractedTrial] = []
    errors: list[str] = []
    model_spec = primary_spec
    for offset in range(0, len(studies), _EXTRACT_BATCH_SIZE):
        batch = studies[offset : offset + _EXTRACT_BATCH_SIZE]
        batch_trials, model_spec, batch_error = await _extract_batch_with_gemma(
            disease_name,
            batch,
            primary_spec=primary_spec,
            gene=gene,
        )
        merged.extend(batch_trials)
        if batch_error is not None:
            errors.append(batch_error)
    return _TrialList(trials=merged), model_spec, errors


def _persist_trials(disease_slug: str, trials: list[_ExtractedTrial], min_relevance: float = 0.5) -> int:
    """Upsert each on-topic trial into ``trials`` + ``disease_trials``."""
    try:
        from ..database import get_connection
    except ImportError:
        from database import get_connection  # type: ignore[no-redef]

    now = datetime.now(timezone.utc).date().isoformat()
    inserted = 0
    conn = get_connection()
    cur = conn.cursor()
    try:
        for t in trials:
            if t.relevance < min_relevance or not t.nct.strip():
                continue
            cur.execute(
                """
                INSERT INTO trials
                  (nct, title, phase, status, sponsor, city, country, age_range,
                   principal_investigator, eligibility_summary, enrollment_target,
                   enrolled, contact, last_seen)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, NULL, NULL, %s) ON CONFLICT DO NOTHING""",
                (
                    t.nct,
                    t.title,
                    t.phase,
                    t.status,
                    t.sponsor,
                    t.city,
                    stored_country(t.country),
                    t.age_range,
                    t.principal_investigator,
                    t.eligibility_summary,
                    t.enrollment_target,
                    now,
                ),
            )
            cur.execute(
                "INSERT INTO disease_trials (disease_slug, nct) VALUES (%s, %s) ON CONFLICT DO NOTHING",
                (disease_slug, t.nct),
            )
            inserted += 1
        conn.commit()
    finally:
        conn.close()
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
        cur.execute(
            "SELECT 1 FROM guideline_run_results WHERE execution_id = %s",
            (execution_id,),
        )
        if cur.fetchone() is None:
            cur.execute(
                """
                INSERT INTO guideline_run_results
                  (execution_id, pipeline, flow_key, disease_slug, label,
                   done, started_at, finished_at, error)
                VALUES (%s, 'trials_finder', 'trials_finder',
                        %s, %s, %s, %s, %s, %s)
                """,
                (
                    execution_id,
                    disease_slug,
                    f"Trials — {disease_slug}",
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


async def find_trials_for_disease(
    disease_slug: str,
    disease_name: str,
    *,
    execution_id: str | None = None,
    gene: str | None = None,
) -> int:
    """Run the trials finder workflow. Returns the number of trials persisted."""
    exec_id = execution_id or f"trf-{uuid.uuid4().hex[:12]}"
    _log_run(exec_id, disease_slug, "running")

    # Causative gene: explicit arg wins; otherwise resolve it from the disease row so
    # ultra-rare diseases (cond → ~0 trials) still surface gene-therapy / gene-indexed trials.
    resolved_gene = (gene or "").strip() or _resolve_gene_for_slug(disease_slug)

    try:
        raw_studies = _fetch_clinicaltrials(disease_name, resolved_gene)
    except Exception as exc:
        log.exception("ClinicalTrials.gov fetch failed for %s", disease_name)
        _log_run(exec_id, disease_slug, "failed", error=f"ct.gov: {exc}")
        return 0

    if not raw_studies:
        _log_run(exec_id, disease_slug, "ready")
        return 0

    studies = [_flatten_study(s) for s in raw_studies]
    studies = [s for s in studies if s["nct"]]
    if not studies:
        _log_run(exec_id, disease_slug, "ready")
        return 0

    try:
        result, model_spec, errors = await _extract_with_gemma(
            disease_name, studies, resolved_gene
        )
    except Exception as exc:
        # Nothing is stored when the model fails: an unscored study is not known to be about this disease.
        log.exception("Model extraction failed for trials of %s, nothing stored", disease_name)
        _log_run(exec_id, disease_slug, "failed", error=f"model: {exc!r}")
        return 0

    # Only what the model scored is stored, and only studies from the candidate list (an invented NCT id is dropped). A study the model judged off-topic stays off the page even when that leaves the disease with no trials.
    candidate_ncts = {s["nct"] for s in studies}
    scored = [t for t in result.trials if t.nct in candidate_ncts]
    inserted = _persist_trials(disease_slug, scored) if scored else 0

    if errors:
        _log_run(
            exec_id,
            disease_slug,
            "failed",
            error=f"model failed for {len(errors)} batch(es), those studies not stored: " + "; ".join(errors),
        )
    else:
        _log_run(exec_id, disease_slug, "ready")
    log.info(
        "trials_finder: %d candidate(s), %d scored, %d persisted (model=%s, failed batches=%d)",
        len(studies),
        len(scored),
        inserted,
        model_spec,
        len(errors),
    )
    return inserted


__all__ = ["find_trials_for_disease"]
