"""Public doctor directory — curated seed merged with latest doctor_finder workflow results."""
from __future__ import annotations

import html
import json
import re
import threading
import unicodedata
from datetime import date
from pathlib import Path
from typing import Any, Literal

try:
    from .config import BACKEND_DIR
    from .content_db import get_disease_by_slug, list_diseases_catalog, normalize_disease_slug
    from .doctor_axis import clinical_entries
    from .doctor_removals import without_removed
    from .doctor_geo_coords import coords_for_city_country, normalize_country_iso2, resolve_location
    from .doctor_scope import derive_scope
    from .ern_membership import memberships_for
    from .facility_lookup import capability_for as facility_capability_for
except ImportError:
    from config import BACKEND_DIR
    from content_db import get_disease_by_slug, list_diseases_catalog, normalize_disease_slug
    from doctor_axis import clinical_entries
    from doctor_removals import without_removed
    from doctor_geo_coords import coords_for_city_country, normalize_country_iso2, resolve_location
    from doctor_scope import derive_scope
    from ern_membership import memberships_for
    from facility_lookup import capability_for as facility_capability_for

CONTENT_DOCTORS_PATH = BACKEND_DIR / "content_doctors.json"

PubmedRole = Literal[
    "research_leader",
    "research_participant",
    "case_study_author",
    "unknown",
]

_SLUG_RE = re.compile(r"[^a-z0-9]+")
_TOKEN_RE = re.compile(r"[a-z0-9]+", re.I)
_MIN_CATALOG_NAME_MATCH_SCORE = 45

_FINDER_DOCS_INDEX: dict[str, list[dict[str, Any]] | None] | None = None
# Version key the cached index was built at (row_count, max_finished_at) — see
# B3a. Lets any process self-invalidate when the persistent doctor_finder store
# changes, even though clear_finder_docs_index() only fires in the worker.
_FINDER_DOCS_INDEX_VERSION: tuple[int, str] | None = None
_ALL_DOCTORS_CACHE: list[dict[str, Any]] | None = None
# Finding 2: version-gate the global all-doctors cache off the same finder key,
# so the home-page global doctorCount also refreshes cross-process (not only
# per-disease counts) without a restart.
_ALL_DOCTORS_CACHE_VERSION: tuple[int, str] | None = None
_CONTENT_DOCTORS_CACHE: list[dict[str, Any]] | None = None
# DOC-5 approved contributions, cached per process alongside the finder index.
_APPROVED_SUBMISSIONS_CACHE: list[dict[str, Any]] | None = None
_APPROVED_RECS_BY_SLUG_CACHE: dict[str, list[dict[str, Any]]] | None = None
# Profile slugs folded into another profile by the cross-disease same-person pass (old slug -> surviving slug), so a shared /doctor/<old-slug> link keeps resolving. Rebuilt with the directory.
_MERGED_SLUG_ALIASES: dict[str, str] = {}
_CATALOG_CACHE_LOCK = threading.RLock()


def clear_finder_docs_index() -> None:
    """Drop cached doctor_finder rows (call after a run finishes)."""
    global _FINDER_DOCS_INDEX, _FINDER_DOCS_INDEX_VERSION
    global _ALL_DOCTORS_CACHE, _ALL_DOCTORS_CACHE_VERSION, _CONTENT_DOCTORS_CACHE
    global _APPROVED_SUBMISSIONS_CACHE, _APPROVED_RECS_BY_SLUG_CACHE
    with _CATALOG_CACHE_LOCK:
        _FINDER_DOCS_INDEX = None
        _FINDER_DOCS_INDEX_VERSION = None
        _ALL_DOCTORS_CACHE = None
        _ALL_DOCTORS_CACHE_VERSION = None
        _CONTENT_DOCTORS_CACHE = None
        _APPROVED_SUBMISSIONS_CACHE = None
        _APPROVED_RECS_BY_SLUG_CACHE = None


# Diacritics NFKD doesn't decompose (Latin letters with strokes/ligatures). Everything else
# (ą ć ę ń ó ś ź ż, accents) folds via NFKD + combining-mark strip below.
_TRANSLIT = {
    "ł": "l", "Ł": "l", "ø": "o", "Ø": "o", "đ": "d", "Đ": "d",
    "ß": "ss", "æ": "ae", "Æ": "ae", "œ": "oe", "Œ": "oe", "ð": "d", "þ": "th",
}


def _ascii_fold(text: str) -> str:
    """Transliterate diacritics/special letters to ASCII so slugs never carry non-ASCII
    (e.g. ``Błaszyk`` → ``blaszyk``). Prevents ``%C5%82``-style URLs that 404 the profile page."""
    mapped = "".join(_TRANSLIT.get(ch, ch) for ch in text)
    decomposed = unicodedata.normalize("NFKD", mapped)
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def slugify_doctor_name(display_name: str, author_key: str | None = None) -> str:
    """Stable, ASCII-only URL slug for a clinician profile."""
    if author_key:
        cleaned = _ascii_fold(author_key.replace("name:", "").replace("_", "-")).lower()
        cleaned = _SLUG_RE.sub("-", cleaned).strip("-")
        if cleaned:
            return cleaned[:64].strip("-")
    base = _ascii_fold(display_name).lower().strip()
    slug = _SLUG_RE.sub("-", base).strip("-")
    return slug[:64] if slug else "clinician"


def _role_to_pubmed_role(role: str) -> str:
    lowered = role.lower()
    if "leader" in lowered or "senior" in lowered or "consensus" in lowered:
        return "research_leader"
    if "case" in lowered:
        return "case_study_author"
    if role:
        return "research_participant"
    return "unknown"


def _name_tokens(s: str) -> set[str]:
    return set(_TOKEN_RE.findall((s or "").lower()))


def _decode_stored_text(text: str) -> str:
    """Fix legacy doctor_finder rows that stored PubMed numeric entities literally."""
    if not text or "&" not in text:
        return text
    return html.unescape(text)


def as_of_date(value: Any) -> str | None:
    """A stored timestamp reduced to the calendar date it happened on, or None.

    The only dates this directory may show are the ones a real event left behind — a
    doctor_finder run, a family's submission. So this accepts an ISO timestamp (the shape
    every producer writes) and returns its ``YYYY-MM-DD`` head; anything else, including
    an empty string or a free-text date, becomes None and the page shows nothing. Showing
    a wrong date about medical data is worse than showing none, and truncating to the day
    also stops an hour-precise timestamp implying the catalog is watched continuously.
    """
    text = str(value or "").strip()
    if len(text) < 10:
        return None
    head = text[:10]
    try:
        date.fromisoformat(head)
    except ValueError:
        return None
    return head


def _entry_to_public_doctor(
    entry: dict[str, Any],
    *,
    diseases: list[str],
    source: str,
    execution_id: str | None = None,
    data_as_of: str | None = None,
) -> dict[str, Any]:
    flags = entry.get("flags") or {}
    if not isinstance(flags, dict):
        flags = {}
    evidence_summary = entry.get("evidence_summary") or {}
    if not isinstance(evidence_summary, dict):
        evidence_summary = {}
    display_name = _decode_stored_text(str(entry.get("display_name") or "Unknown"))
    author_key = entry.get("author_key")
    slug = slugify_doctor_name(display_name, str(author_key) if author_key else None)
    affiliation_raw = entry.get("affiliation")
    affiliation = (
        _decode_stored_text(str(affiliation_raw)) if affiliation_raw is not None else None
    )
    explicit_city = _decode_stored_text(str(entry.get("city") or "").strip())
    country_raw = str(entry.get("country") or "").strip().upper()
    country_iso = country_raw[:2] if len(country_raw) >= 2 and country_raw[:2].isalpha() else ""

    if explicit_city and len(country_iso) == 2:
        city, country = explicit_city, country_iso
    else:
        city, country = _parse_affiliation_location(
            str(affiliation) if affiliation else "",
            country_iso or str(entry.get("country") or ""),
        )
        if explicit_city and (not city or city == "—"):
            city = explicit_city
    _loc = resolve_location(city, country)
    if _loc is not None:
        lat, lng, _resolved_iso2 = _loc
        # Backfill a country the source record lacked (bucket B: a real city, no country) so the
        # card + country filter stay consistent with the pin the gazetteer just placed.
        if _resolved_iso2 and not (len(country) == 2 and country.isalpha()):
            country = _resolved_iso2
    else:
        lat, lng = None, None
    key_papers = entry.get("key_papers") or []
    publications = [
        {
            "pmid": str(p.get("pmid") or ""),
            "title": _decode_stored_text(str(p.get("title") or "")),
            "year": p.get("year"),
            "journal": _decode_stored_text(str(p.get("article_type") or "")),
            "position": str(p.get("author_position") or "author"),
            "meshMajor": bool(p.get("mesh_major", False)),
        }
        for p in key_papers
        if isinstance(p, dict) and p.get("pmid")
    ]
    pubmed_role = _role_to_pubmed_role(str(entry.get("role") or ""))
    # Phase 0: the PubMed role is NOT a clinical specialty. Leave ``specialty`` empty unless
    # Phase 1 specialty enrichment (NPPES) attached a verified NUCC specialty, in which case the
    # deprecated ``specialty`` display string mirrors the top canonical label. ``role``/
    # ``pubmedRole`` still carry the research axis independently.
    clinical_specialties = [
        s for s in (entry.get("clinical_specialties") or []) if isinstance(s, dict)
    ]
    specialty_display = str(clinical_specialties[0].get("labelEn") or "") if clinical_specialties else ""
    reachability = str(entry.get("reachability") or "unknown")
    # A real NPPES practice address supersedes the noisy affiliation-derived city.
    resolved_practice = entry.get("resolved_practice")
    practices: list[dict[str, Any]] = []
    if isinstance(resolved_practice, dict) and resolved_practice.get("city"):
        p_city = str(resolved_practice.get("city") or city)
        p_country = str(resolved_practice.get("country") or country)
        _p_coords = coords_for_city_country(p_city, p_country)
        p_lat, p_lng = _p_coords if _p_coords is not None else (None, None)
        p_state = str(resolved_practice.get("state") or "")
        practices = [{
            "type": str(resolved_practice.get("type") or "primary"),
            "name": str(resolved_practice.get("name") or affiliation or "Practice location"),
            # The NPPES street address stays in the backend: the public profile names the city and state only (RODO review 2026-11-20 — a street address is more than a family needs to choose a doctor).
            "address": None,
            "city": p_city,
            "state": p_state,
            "country": p_country,
            "lat": p_lat,
            "lng": p_lng,
            "source": str(resolved_practice.get("source") or "nppes"),
            "confidence": str(resolved_practice.get("confidence") or "medium"),
        }]
        city, country, lat, lng = p_city, p_country, p_lat, p_lng
    return {
        "slug": slug,
        "name": display_name,
        "specialty": specialty_display,
        "clinicalSpecialties": clinical_specialties,
        "reachability": reachability,
        "practices": practices,
        "role": str(entry.get("role") or ""),
        "institution": str(affiliation or "Affiliation not listed"),
        "city": city,
        "country": country,
        "lat": lat,
        "lng": lng,
        "diseases": diseases,
        "pubmedRole": pubmed_role,
        "experienceByDisease": {d: pubmed_role for d in diseases},
        "addedVia": "pubmed",
        "score": int(round(float(entry.get("score") or 0))),
        "evidence": {
            "firstOrLastAuthorPapers": int(
                evidence_summary.get("original_papers", 0)
                + evidence_summary.get("review_papers", 0)
            ),
            "reviewPapers": int(evidence_summary.get("review_papers", 0)),
            "citesRecentGuidelines": bool(flags.get("cites_current_guidelines")),
            "activeLast2y": bool(flags.get("active_last_2y")),
            "guidelineOrConsensusCoauthor": bool(flags.get("guideline_author")),
            "runsClinicalTrial": bool(flags.get("runs_clinical_trial")),
        },
        "publications": publications,
        "bio": entry.get("ai_justification") or "",
        "publicSource": "PubMed · Doctor Finder",
        "endorsements": [],
        "contact": "form",
        "source": source,
        "executionId": execution_id,
        # When the run that produced this row gathered its data. Carried per row rather
        # than per response: the directory mixes diseases researched months apart, so one
        # "catalog updated" date for all of them would overstate the oldest.
        "dataAsOf": as_of_date(data_as_of),
        "identityConfidence": str(entry.get("identity_confidence") or "low"),
    }


_ROLE_PRECEDENCE: dict[str, int] = {
    "research_leader": 0,
    "case_study_author": 1,
    "research_participant": 2,
    "unknown": 3,
}

# Repeated honorifics, including the Polish "dr hab." and the Dutch "Prof. dr.": a curated "Dr hab. Krzysztof Dowgierd" must still match a PubMed "Krzysztof Dowgierd".
_NAME_PREFIX_RE = re.compile(
    r"^(?:(?:prof|professor|dr|doctor|md|phd|msc|mgr)\.?\s+(?:hab\.?\s+)?)+",
    re.I,
)


def _canonical_name_key(display_name: str) -> str:
    """Normalize display names for matching seed rows to doctor_finder rows."""
    s = (display_name or "").strip().lower()
    s = re.sub(r"[.'`’]", " ", s)
    s = _NAME_PREFIX_RE.sub("", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def _loose_name_key(display_name: str) -> str:
    """First + last name token only, dropping middle names/initials.

    PubMed renders the same person inconsistently ("Edward Hsiao" vs "Edward C Hsiao" vs
    "Edward C. Hsiao"), which defeats the exact ``_canonical_name_key`` match and leaves a curated
    seed row un-merged next to its finder row (flagship experts appearing twice). This looser key
    collapses those variants. Used only as a SECONDARY match tier, and only when both keys have a
    real first + last token (single-token names are too collision-prone to loose-match).
    """
    canon = _canonical_name_key(display_name)
    tokens = [t for t in canon.split(" ") if t]
    if len(tokens) < 2:
        return ""
    return f"{tokens[0]} {tokens[-1]}"


def _pick_pubmed_role(a: str, b: str) -> str:
    ra = (a or "unknown").strip()
    rb = (b or "unknown").strip()
    return ra if _ROLE_PRECEDENCE.get(ra, 9) <= _ROLE_PRECEDENCE.get(rb, 9) else rb


def _merge_evidence_dicts(
    seed_ev: dict[str, Any], finder_ev: dict[str, Any]
) -> dict[str, Any] | None:
    """Measured publication metrics, or None when neither side measured anything.

    Returning zeros for an unmeasured doctor is the same false claim as inventing a
    number: the profile renders "First / last author papers: 0" as a finding, when
    the truth is that nobody counted. Seeded records carry no evidence at all now, so
    without this the merge would manufacture that block of zeros for every one of
    them.
    """
    a, b = seed_ev or {}, finder_ev or {}
    if not a and not b:
        return None
    return {
        "firstOrLastAuthorPapers": max(int(a.get("firstOrLastAuthorPapers") or 0), int(b.get("firstOrLastAuthorPapers") or 0)),
        "reviewPapers": max(int(a.get("reviewPapers") or 0), int(b.get("reviewPapers") or 0)),
        "citesRecentGuidelines": bool(a.get("citesRecentGuidelines")) or bool(b.get("citesRecentGuidelines")),
        "activeLast2y": bool(a.get("activeLast2y")) or bool(b.get("activeLast2y")),
        "guidelineOrConsensusCoauthor": bool(a.get("guidelineOrConsensusCoauthor"))
        or bool(b.get("guidelineOrConsensusCoauthor")),
        "runsClinicalTrial": bool(a.get("runsClinicalTrial")) or bool(b.get("runsClinicalTrial")),
    }


def _nppes_practice(row: dict[str, Any]) -> dict[str, Any] | None:
    """The row's NPPES-sourced practice (authoritative government address), if any."""
    for p in row.get("practices") or []:
        if isinstance(p, dict) and str(p.get("source") or "") == "nppes" and p.get("city"):
            return p
    return None


def _merge_publication_lists(seed_pubs: list[Any], finder_pubs: list[Any]) -> list[dict[str, Any]]:
    by_pmid: dict[str, dict[str, Any]] = {}
    for pub in (seed_pubs or []) + (finder_pubs or []):
        if not isinstance(pub, dict):
            continue
        pmid = str(pub.get("pmid") or "").strip()
        if not pmid:
            continue
        if pmid not in by_pmid:
            by_pmid[pmid] = pub
    return list(by_pmid.values())


_IDENTITY_CONF_RANK: dict[str, int] = {"low": 0, "medium": 1, "high": 2}
_IDENTITY_RANK_CONF: dict[int, str] = {0: "low", 1: "medium", 2: "high"}


def _identity_conf_rank_of_row(row: dict[str, Any]) -> int:
    """Rank a public-doctor row's identity confidence.

    A curated seed row (and a family submission, which carries the same ``source``) ranks "high": a person put the entry in by hand, so it is one named person. That is not an identity check, and the papers a name-matched finder row brings along are not checked against it; the public site therefore labels "high" by how the entry was made (frontend-public identityBadgeOf / curatedProvenance), never as "verified".
    """
    if str(row.get("source") or "") == "content_seed":
        return _IDENTITY_CONF_RANK["high"]
    return _IDENTITY_CONF_RANK.get(str(row.get("identityConfidence") or "low"), 0)


def _merge_public_doctor_rows(
    seed: dict[str, Any],
    finder: dict[str, Any],
    *,
    disease_slug: str,
) -> dict[str, Any]:
    """Combine curated seed with a doctor_finder hit (same person).

    Also reused for cross-disease self-merge of the same profile slug, so the
    merged identity confidence must be derived from the inputs (take the best of
    the two) rather than assumed — otherwise two name-matched finder rows would
    be falsely promoted to "verified".
    """
    slug = str(seed.get("slug") or finder.get("slug") or "").strip()
    diseases = list(dict.fromkeys([*(seed.get("diseases") or []), disease_slug, *(finder.get("diseases") or [])]))
    diseases = [str(d).strip().lower() for d in diseases if str(d).strip()]

    seed_ev = seed.get("evidence") if isinstance(seed.get("evidence"), dict) else {}
    finder_ev = finder.get("evidence") if isinstance(finder.get("evidence"), dict) else {}
    merged_ev = _merge_evidence_dicts(seed_ev, finder_ev)

    pubs = _merge_publication_lists(
        seed.get("publications") if isinstance(seed.get("publications"), list) else [],
        finder.get("publications") if isinstance(finder.get("publications"), list) else [],
    )

    seed_bio = str(seed.get("bio") or "")
    finder_bio = str(finder.get("bio") or "")
    bio = finder_bio if len(finder_bio) > len(seed_bio) else seed_bio

    seed_inst = str(seed.get("institution") or "").strip()
    finder_inst = str(finder.get("institution") or "").strip()
    institution = finder_inst if len(finder_inst) > len(seed_inst) else (seed_inst or finder_inst)

    # Prefer a clean, authoritative location. An NPPES-sourced practice (real government address)
    # beats a PubMed-affiliation guess, and a clean ISO2 country beats a US-state-abbrev artifact
    # ("MD") or "—". This stops the dedup merge from regressing "Washington, US" to "WASHINGTON, MD".
    seed_pr = _nppes_practice(seed)
    finder_pr = _nppes_practice(finder)
    authoritative = seed_pr or finder_pr

    seed_city = str(seed.get("city") or "").strip()
    finder_city = str(finder.get("city") or "").strip()
    seed_country = str(seed.get("country") or "").strip()
    finder_country = str(finder.get("country") or "").strip()

    if authoritative:
        city = str(authoritative.get("city") or "").strip() or finder_city or seed_city or "—"
        country = str(authoritative.get("country") or "").strip() or "—"
    else:
        city = finder_city if seed_city in {"", "—"} else seed_city
        if not city:
            city = finder_city or seed_city or "—"
        # A clean 2-letter ISO country wins over a state-abbrev/"—" bucket.
        cc = [c for c in (seed_country, finder_country) if _country_bucket(c)]
        country = cc[0] if cc else (finder_country or seed_country or "—")

    # Preserve a precise (seed-curated) coordinate, else the finder's; when neither knows the
    # location keep it None so the map skips the pin instead of dropping it onto null island (0,0).
    _lat_val = seed.get("lat") or finder.get("lat")
    _lng_val = seed.get("lng") or finder.get("lng")
    lat = float(_lat_val) if _lat_val is not None else None
    lng = float(_lng_val) if _lng_val is not None else None

    # Only endorsements that carry the public page stating them (none do today); a bare name is dropped, as the response model does.
    endorsements: list[dict[str, str]] = []
    for src in (seed.get("endorsements"), finder.get("endorsements")):
        if isinstance(src, list):
            for e in src:
                if not isinstance(e, dict) or not str(e.get("sourceUrl") or "").strip():
                    continue
                item = {"name": str(e.get("name") or "").strip(), "sourceUrl": str(e["sourceUrl"]).strip()}
                if item not in endorsements:
                    endorsements.append(item)

    # Split on the join separator before deduping: the directory self-merges a profile once per disease, and joining whole strings grew "lumc.nl · lumc.nl · PubMed · Doctor Finder · lumc.nl · …" on live profiles.
    ps_parts: list[str] = []
    for whole in (str(seed.get("publicSource") or ""), str(finder.get("publicSource") or "")):
        for p in (part.strip() for part in whole.split(" · ")):
            if p and p not in ps_parts:
                ps_parts.append(p)
    public_source = " · ".join(ps_parts)

    # Only a score the finder computed; None when neither side has one (a curated row carries no score — the hand-typed ones were invented).
    computed_scores = [int(v) for v in (seed.get("score"), finder.get("score")) if isinstance(v, (int, float)) and not isinstance(v, bool)]
    score = max(computed_scores) if computed_scores else None
    # Curated seed specialty WINS: the finder has no verified clinical-specialty source (Phase 0
    # leaves its ``specialty`` empty), so a name-matched finder hit must never overwrite a
    # hand-curated clinical specialty (regression: Riminucci/Appelman-Dijkstra lost theirs).
    specialty = str(seed.get("specialty") or finder.get("specialty") or "")
    # A curated role (an official post, checked against a public source) wins over the finder's research-role code ("active_contributor"), which the public site translates when it is all there is.
    role = str(seed.get("role") or finder.get("role") or "")

    # draft9 directory fields: seed (curated) wins, finder fills gaps. parentRecs/rodo only
    # come from the curated seed today; experienceByDisease merges per-disease (seed overrides).
    experience_by_disease = {
        **(finder.get("experienceByDisease") if isinstance(finder.get("experienceByDisease"), dict) else {}),
        **(seed.get("experienceByDisease") if isinstance(seed.get("experienceByDisease"), dict) else {}),
    }
    # An NPPES practice (authoritative address) wins; else curated seed practices; else finder's.
    if authoritative is not None:
        practices = [authoritative]
    else:
        practices = (
            seed.get("practices")
            if isinstance(seed.get("practices"), list) and seed.get("practices")
            else finder.get("practices")
        ) or []
    # Dedup like publications/endorsements above: the global directory self-merges the same
    # seed row once per disease, so a plain concat would multiply each recommendation.
    parent_recs: list[dict[str, Any]] = []
    seen_recs: set[tuple[str, str, str]] = set()
    for rec in [
        *(seed.get("parentRecs") if isinstance(seed.get("parentRecs"), list) else []),
        *(finder.get("parentRecs") if isinstance(finder.get("parentRecs"), list) else []),
    ]:
        if not isinstance(rec, dict):
            continue
        key = (str(rec.get("text") or ""), str(rec.get("by") or ""), str(rec.get("date") or ""))
        if key in seen_recs:
            continue
        seen_recs.add(key)
        parent_recs.append(rec)
    added_via = str(seed.get("addedVia") or finder.get("addedVia") or "pubmed")
    rodo = seed.get("rodo") or finder.get("rodo")
    review_status = seed.get("reviewStatus") or finder.get("reviewStatus")

    # Clinical specialties: union seed (curated) + finder (NPPES), deduped by canonical code;
    # curated entries listed first so a hand-verified specialty wins the display slot.
    clinical_specialties: list[dict[str, Any]] = []
    seen_codes: set[str] = set()
    for s in [
        *(seed.get("clinicalSpecialties") if isinstance(seed.get("clinicalSpecialties"), list) else []),
        *(finder.get("clinicalSpecialties") if isinstance(finder.get("clinicalSpecialties"), list) else []),
    ]:
        if not isinstance(s, dict):
            continue
        code = str(s.get("canonicalCode") or "")
        if not code or code in seen_codes:
            continue
        seen_codes.add(code)
        clinical_specialties.append(s)
    # Availability: prefer the strongest known signal, but expert_reachable must never be lost.
    _reach_rank = {"sees_patients": 2, "expert_reachable": 1, "unknown": 0}
    reachability = max(
        (str(seed.get("reachability") or "unknown"), str(finder.get("reachability") or "unknown")),
        key=lambda r: _reach_rank.get(r, 0),
    )

    return {
        "slug": slug,
        "name": str(seed.get("name") or finder.get("name") or "Unknown"),
        "specialty": specialty,
        "clinicalSpecialties": clinical_specialties,
        "reachability": reachability,
        "role": role,
        "institution": institution,
        "city": city,
        "country": country,
        "lat": lat,
        "lng": lng,
        "diseases": diseases,
        "pubmedRole": _pick_pubmed_role(str(seed.get("pubmedRole") or ""), str(finder.get("pubmedRole") or "")),
        "score": score,
        "evidence": merged_ev,
        "publications": pubs,
        "bio": bio,
        "publicSource": public_source,
        "endorsements": endorsements,
        "contact": str(seed.get("contact") or finder.get("contact") or "form"),
        "source": "merged",
        # The directory merges one profile once per disease; a disease whose rows carry no run must not erase the run another disease's rows came from.
        "executionId": finder.get("executionId") or seed.get("executionId"),
        # Best of the two inputs: a curated seed verifies identity (high), but two
        # name-matched finder rows stay name-matched — never falsely "verified".
        "identityConfidence": _IDENTITY_RANK_CONF[
            max(_identity_conf_rank_of_row(seed), _identity_conf_rank_of_row(finder))
        ],
        "practices": practices,
        "experienceByDisease": experience_by_disease,
        "addedVia": added_via,
        "rodo": rodo,
        "parentRecs": parent_recs,
        "reviewStatus": review_status,
        # Newest of the two inputs: a merged row is as current as the most recent thing
        # that touched it. ``None`` when neither side carries a real timestamp (a curated
        # seed row changes only when someone edits the file, which leaves no date behind).
        "dataAsOf": max(
            filter(None, (as_of_date(seed.get("dataAsOf")), as_of_date(finder.get("dataAsOf")))),
            default=None,
        ),
    }


def _identity_country(value: Any) -> str:
    """ISO-2 country of a row for identity checks, or "" when unknown ("—", empty, unparseable)."""
    text = str(value or "").strip()
    if not text or text == "—":
        return ""
    return normalize_country_iso2(text) or ""


def _seed_and_finder_agree(seed: dict[str, Any], finder: dict[str, Any]) -> bool:
    """Whether a curated seed and a finder row with the same name are the same person.

    The merge hands the finder row's PubMed papers to the curated profile, so a name alone is not enough: two people can share one. They must not name different countries, and must either name the same country or share a paper (the test the cross-disease fold uses: same name and same paper is the same author). A US state abbreviation in the finder's country field ("MD", the geo step's artifact) counts as the US when the seed is in the US, and as unknown otherwise.
    """
    seed_country = _identity_country(seed.get("country"))
    finder_raw = str(finder.get("country") or "").strip().upper()
    if finder_raw in _US_STATE_ABBREVS:
        finder_country = "US" if seed_country == "US" else ""
    else:
        finder_country = _identity_country(finder_raw)
    if seed_country and finder_country:
        return seed_country == finder_country
    return bool(_pmids_of(seed) & _pmids_of(finder))


def _finder_index_matching_seed(seed: dict[str, Any], finder_docs: list[dict[str, Any]], used: set[int]) -> int | None:
    """The finder row that is the same person as ``seed``: the same profile slug, else the same name (exact, then without middle initials) when :func:`_seed_and_finder_agree`."""
    sslug = str(seed.get("slug") or "").strip().lower()
    snk = _canonical_name_key(str(seed.get("name") or ""))
    slk = _loose_name_key(str(seed.get("name") or ""))
    for i, f in enumerate(finder_docs):
        if i in used:
            continue
        if sslug and str(f.get("slug") or "").strip().lower() == sslug:
            return i
    for i, f in enumerate(finder_docs):
        if i in used:
            continue
        if snk and _canonical_name_key(str(f.get("name") or "")) == snk and _seed_and_finder_agree(seed, f):
            return i
    # Secondary tier: collapse middle-initial variants ("Edward Hsiao" ~ "Edward C Hsiao") so a
    # curated seed expert merges with their finder row instead of appearing twice.
    for i, f in enumerate(finder_docs):
        if i in used:
            continue
        if slk and _loose_name_key(str(f.get("name") or "")) == slk and _seed_and_finder_agree(seed, f):
            return i
    return None


def _ensure_experience_key(row: dict[str, Any], disease_slug: str) -> None:
    """Make sure ``row["experienceByDisease"]`` has ``disease_slug`` (default: the row's pubmedRole).

    Mutates the local ``row`` copy only. Called whenever a disease is appended to ``row["diseases"]``
    so per-disease tiers stay complete (consumer still has tierForDisease fallback, but data should
    not depend on it).
    """
    if not disease_slug:
        return
    experience = row.get("experienceByDisease")
    if not isinstance(experience, dict):
        experience = {}
    else:
        experience = dict(experience)
    experience.setdefault(disease_slug, str(row.get("pubmedRole") or "unknown"))
    row["experienceByDisease"] = experience


# US state / territory abbreviations that the finder geo step sometimes mis-stores in the country
# field (e.g. "MD" for Maryland). Treated as "country unknown" for dedup so a state-vs-ISO2 quirk
# doesn't keep the same person split.
_US_STATE_ABBREVS = frozenset({
    "AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID", "IL", "IN", "IA",
    "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ",
    "NM", "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT",
    "VA", "WA", "WV", "WI", "WY", "DC",
})


def _country_bucket(country: str) -> str:
    """Normalize a country value for dedup: dirty/unknown (empty, "—", a US state abbrev) → ""."""
    c = (country or "").strip().upper()
    if not c or c == "—" or c in _US_STATE_ABBREVS:
        return ""
    return c[:2] if len(c) >= 2 and c[:2].isalpha() else ""


def _dedup_finder_docs(finder_docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collapse finder rows that are the same real person split across author clusters.

    PubMed disambiguation fragments one person into several ``author_key`` clusters (ORCID-keyed +
    initials-keyed), so "Michael T Collins" / "Alison Boyce" appeared 2–3× in the public list. We
    merge rows sharing the same loose name key (first+last), UNLESS both carry a real, *different*
    ISO country (then they're probably distinct same-surname people). The finder's geo step often
    mis-stores a US state abbrev ("MD") or "—" as the country, so those count as unknown and never
    block a merge. Single-token names never loose-merge (too collision-prone).
    """
    order: list[str] = []
    by_key: dict[str, dict[str, Any]] = {}
    # Track the known country for each merged bucket to guard against fusing distinct people.
    key_country: dict[str, str] = {}

    for f in finder_docs:
        if not isinstance(f, dict):
            continue
        slug = str(f.get("slug") or "").strip().lower()
        loose = _loose_name_key(str(f.get("name") or ""))
        cbucket = _country_bucket(str(f.get("country") or ""))

        key: str | None = None
        if loose:
            # Reuse an existing loose-name bucket if country is compatible (one side unknown, or
            # both the same known country).
            cand = f"name:{loose}"
            existing_c = key_country.get(cand)
            if cand in by_key and (not existing_c or not cbucket or existing_c == cbucket):
                key = cand
            elif cand not in by_key:
                key = cand
        if key is None:
            # Distinct known country on a same-name row, or no usable loose name → keep standalone
            # (fall back to slug identity so identical slugs still collapse).
            key = f"slug:{slug}" if slug else f"row:{len(order)}"

        if key in by_key:
            by_key[key] = _merge_public_doctor_rows(by_key[key], f, disease_slug="")
            if cbucket and not key_country.get(key):
                key_country[key] = cbucket
        else:
            by_key[key] = f
            key_country[key] = cbucket
            order.append(key)
    return [by_key[k] for k in order]


def _merge_seed_and_finder_docs(
    disease_slug: str,
    seeded: list[dict[str, Any]],
    finder_docs: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Curated seed + workflow hits: match by slug or normalized name; append unmatched finder rows."""
    finder_docs = _dedup_finder_docs(finder_docs)
    used_finder: set[int] = set()
    out: list[dict[str, Any]] = []

    for seed in seeded:
        if not isinstance(seed, dict):
            continue
        j = _finder_index_matching_seed(seed, finder_docs, used_finder)
        if j is None:
            row = dict(seed)
            row.setdefault("diseases", [])
            if disease_slug not in (row.get("diseases") or []):
                row["diseases"] = [*list(row.get("diseases") or []), disease_slug]
            _ensure_experience_key(row, disease_slug)
            out.append(row)
            continue
        used_finder.add(j)
        out.append(_merge_public_doctor_rows(seed, finder_docs[j], disease_slug=disease_slug))

    for i, f in enumerate(finder_docs):
        if i in used_finder or not isinstance(f, dict):
            continue
        row = dict(f)
        row["diseases"] = list(dict.fromkeys([*(row.get("diseases") or []), disease_slug]))
        _ensure_experience_key(row, disease_slug)
        out.append(row)

    out.sort(key=lambda d: -int(d.get("score") or 0))
    return out


def _parse_affiliation_location(affiliation: str, country_code: str) -> tuple[str, str]:
    country = (country_code or "—").upper()[:2] if country_code else "—"
    if "·" in affiliation:
        parts = [p.strip() for p in affiliation.split("·") if p.strip()]
        if len(parts) >= 2:
            city_guess = parts[-1].split(",")[0].strip()
            if len(city_guess) <= 40:
                return city_guess, country
    try:
        from .doctor_geo_coords import _CITY_COORDS_LOWER
    except ImportError:
        from doctor_geo_coords import _CITY_COORDS_LOWER

    for city_name in _CITY_COORDS_LOWER:
        if city_name in affiliation.lower():
            return city_name.title(), country
    return "—", country


def _load_content_doctors_file() -> list[dict[str, Any]]:
    """Load curated doctors seed once per process (invalidated with finder index)."""
    global _CONTENT_DOCTORS_CACHE
    with _CATALOG_CACHE_LOCK:
        if _CONTENT_DOCTORS_CACHE is not None:
            return _CONTENT_DOCTORS_CACHE
        path = Path(CONTENT_DOCTORS_PATH)
        if not path.exists():
            _CONTENT_DOCTORS_CACHE = []
            return _CONTENT_DOCTORS_CACHE
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = data.get("doctors", data) if isinstance(data, dict) else data
        if not isinstance(rows, list):
            _CONTENT_DOCTORS_CACHE = []
            return _CONTENT_DOCTORS_CACHE
        _CONTENT_DOCTORS_CACHE = [r for r in rows if isinstance(r, dict)]
        return _CONTENT_DOCTORS_CACHE


# ---------------------------------------------------------------------------
# DOC-5 — approved parent contributions mixed into the public catalogue.
#
# Pending/rejected contributions are NEVER public. Approved doctor submissions
# enter as standalone ``addedVia:"parent"`` rows that do NOT merge with finder
# hits (separate line — manual merge is post-V1). Approved parent recommendations
# attach to whichever doctor (catalogue, seed, or parent-added) carries the
# recommended slug, and ``parentRecCount`` syncs through the existing
# ``PublicDoctorResponse`` validator.
# ---------------------------------------------------------------------------


def _load_approved_contributions() -> tuple[
    list[dict[str, Any]], dict[str, list[dict[str, Any]]]
]:
    """Read approved submissions + recs once per process (best-effort, never raises).

    Returns ``(approved_submission_doctor_rows, approved_recs_by_doctor_slug)``.
    A missing/unconfigured DB yields empty results so the public read path keeps
    working with seed + finder data alone.
    """
    global _APPROVED_SUBMISSIONS_CACHE, _APPROVED_RECS_BY_SLUG_CACHE
    with _CATALOG_CACHE_LOCK:
        if (
            _APPROVED_SUBMISSIONS_CACHE is not None
            and _APPROVED_RECS_BY_SLUG_CACHE is not None
        ):
            return _APPROVED_SUBMISSIONS_CACHE, _APPROVED_RECS_BY_SLUG_CACHE

        submissions: list[dict[str, Any]] = []
        recs_by_slug: dict[str, list[dict[str, Any]]] = {}
        try:
            from .doctor_contributions.models import ReviewStatus
            from .doctor_contributions.repository import SqlaDoctorContributionsRepo
        except ImportError:  # pragma: no cover - flat-layout import shim
            from doctor_contributions.models import ReviewStatus  # type: ignore[no-redef]
            from doctor_contributions.repository import (  # type: ignore[no-redef]
                SqlaDoctorContributionsRepo,
            )

        try:
            repo = SqlaDoctorContributionsRepo()
            for s in repo.list_submissions(review_status=ReviewStatus.APPROVED):
                submissions.append(_submission_to_public_doctor(s))
            for r in repo.list_parent_recs(review_status=ReviewStatus.APPROVED):
                recs_by_slug.setdefault(r.doctor_slug, []).append(
                    {
                        "text": r.text,
                        "by": (r.relation.value if r.relation else "parent"),
                        "region": r.region or "",
                        "date": (r.created_at or "")[:10],
                        "submissionId": str(r.id),
                    }
                )
        except Exception:  # noqa: BLE001 - no DB / unconfigured engine -> seed+finder only
            submissions = []
            recs_by_slug = {}

        _APPROVED_SUBMISSIONS_CACHE = submissions
        _APPROVED_RECS_BY_SLUG_CACHE = recs_by_slug
        return submissions, recs_by_slug


# The specialty a family's submission gets when the family left the field empty. The public site translates it like any other specialty it can show (backend/scripts/export_ui_enums.py).
SUBMISSION_DEFAULT_SPECIALTY = "Clinician"


def _submission_to_public_doctor(submission: Any) -> dict[str, Any]:
    """Map an approved :class:`DoctorSubmission` to a public-doctor row."""
    city = str(getattr(submission, "city", "") or "").strip() or "—"
    country = str(getattr(submission, "country", "") or "").strip().upper()[:2] or "—"
    _coords = coords_for_city_country(city, country)
    lat, lng = _coords if _coords is not None else (None, None)
    disease_slug = str(getattr(submission, "disease_slug", "") or "").strip().lower()
    diseases = [disease_slug] if disease_slug else []
    return {
        "slug": str(submission.slug),
        "name": str(submission.name),
        "specialty": str(getattr(submission, "specialty", "") or SUBMISSION_DEFAULT_SPECIALTY),
        "role": str(getattr(submission, "specialty", "") or ""),
        "institution": str(getattr(submission, "institution", "") or "Affiliation not listed"),
        "city": city,
        "country": country,
        "lat": lat,
        "lng": lng,
        "diseases": diseases,
        "pubmedRole": "unknown",
        "experienceByDisease": {d: "unknown" for d in diseases},
        "addedVia": "parent",
        # Nobody scored or counted anything for a family's submission: no score and no evidence block, rather than zeros the profile would show as findings.
        "score": None,
        "evidence": None,
        "publications": [],
        "bio": str(getattr(submission, "note", "") or ""),
        "publicSource": "Family submission",
        "endorsements": [],
        "contact": "form",
        "source": "content_seed",
        "executionId": None,
        # A family submission is as of the day the family sent it.
        "dataAsOf": as_of_date(getattr(submission, "created_at", None)),
        "parentRecs": [],
        "reviewStatus": None,
    }


def _apply_approved_recs(row: dict[str, Any]) -> dict[str, Any]:
    """Append approved parent recs (by slug) to a doctor row, deduped by content."""
    _submissions, recs_by_slug = _load_approved_contributions()
    slug = str(row.get("slug") or "").strip().lower()
    extra = recs_by_slug.get(slug)
    if not extra:
        return row
    merged = list(row.get("parentRecs") or [])
    seen = {
        (str(r.get("text") or ""), str(r.get("by") or ""), str(r.get("date") or ""))
        for r in merged
        if isinstance(r, dict)
    }
    for rec in extra:
        key = (str(rec.get("text") or ""), str(rec.get("by") or ""), str(rec.get("date") or ""))
        if key in seen:
            continue
        seen.add(key)
        merged.append(rec)
    out = dict(row)
    out["parentRecs"] = merged
    return out


def _approved_submission_rows_for_disease(normalized: str) -> list[dict[str, Any]]:
    """Approved parent-added doctors that list ``normalized`` (recs applied)."""
    submissions, _recs = _load_approved_contributions()
    rows: list[dict[str, Any]] = []
    for sub in submissions:
        if normalized in (sub.get("diseases") or []):
            rows.append(_apply_approved_recs(sub))
    return rows


def _disease_slug_for_name(disease_name: str) -> str | None:
    """Map doctor_finder free-text disease input to a catalog slug (DB + keyword heuristics)."""
    lowered = disease_name.strip().lower()
    if not lowered:
        return None
    # Whole words only, and no bare "dysplasia": substring matching sent "Fibrodysplasia Ossificans Progressiva" to fd, so the FOP doctor search ran on the FD gene (GNAS) and filled the FOP directory with FD/MAS experts and GNAS oncologists. It also sent every other "…dysplasia" to fd and "mastocytosis" to mas.
    aliases = {
        "fd": ("fibrous dysplasia", "fd"),
        "mas": ("mccune", "mc cune", "albright", "mas"),
        "noonan": ("noonan",),
    }
    padded = f" {' '.join(_TOKEN_RE.findall(lowered))} "
    for slug, parts in aliases.items():
        if any(f" {part} " in padded for part in parts):
            return slug

    compact = lowered.replace(" ", "-").replace("/", "-")
    for candidate in (lowered, compact, compact.replace("--", "-")):
        ns = normalize_disease_slug(candidate)
        if ns and get_disease_by_slug(ns) is not None:
            return ns

    tokens = _name_tokens(lowered)
    best_slug: str | None = None
    best_score = 0
    try:
        catalog = list_diseases_catalog()
    except Exception:
        catalog = []
    for d in catalog:
        slug = str(d.get("slug") or "").strip().lower()
        if not slug:
            continue
        name_l = str(d.get("name") or "").strip().lower()
        short_l = str(d.get("nameShort") or "").strip().lower()
        gene_l = str(d.get("gene") or "").strip().lower()
        score = 0
        if slug == lowered:
            score = 5000
        elif slug in tokens and len(slug) >= 2:
            score = 1500
        elif short_l and short_l in tokens and len(short_l) >= 2:
            score = 1200
        elif name_l and name_l in lowered and len(name_l) >= 8:
            score = 800 + min(len(name_l), 120)
        elif name_l and lowered in name_l and len(lowered) >= 6:
            score = 700 + min(len(lowered), 120)
        elif short_l and len(short_l) >= 3 and (lowered.startswith(short_l) or short_l in lowered):
            score = 600
        elif gene_l and len(gene_l) >= 3 and gene_l.lower() in tokens:
            score = 200
        if score > best_score:
            best_score = score
            best_slug = slug
    if best_slug is not None and best_score >= _MIN_CATALOG_NAME_MATCH_SCORE:
        return best_slug

    row = get_disease_by_slug(lowered.replace(" ", "-"))
    if row is not None:
        return str(row["slug"])
    return None


def catalog_slug_for_finder_input(disease_name: str) -> str | None:
    """Map doctor_finder disease input to content catalog slug (for DB persistence)."""
    return _disease_slug_for_name(disease_name)


def _public_doctors_from_finder_report(
    disease_slug: str,
    report: dict[str, Any],
    *,
    execution_id: str | None,
    data_as_of: str | None = None,
) -> list[dict[str, Any]] | None:
    authors = report.get("top_authors") or []
    if not isinstance(authors, list) or not authors:
        return None
    return [
        _entry_to_public_doctor(
            entry if isinstance(entry, dict) else {},
            diseases=[disease_slug],
            source="doctor_finder",
            execution_id=execution_id or None,
            data_as_of=data_as_of,
        )
        for entry in authors
        if isinstance(entry, dict)
    ]


def _build_finder_docs_index() -> dict[str, list[dict[str, Any]] | None]:
    """One pass over the PERSISTENT doctor_finder store (cached per process).

    Reads ONLY ``doctor_finder_run_results`` (the durable store). With the
    dedicated research worker (plan §4.5) the in-memory ``DOCTOR_FINDER_RUNS``
    map lives in a different process and never holds the worker's runs, so
    merging it here is both useless and the source of the 2026-06-24 500-error
    class (comparing two sources with different key shapes). The persistent
    store is the single source of truth for the catalog.
    """
    try:
        from .doctor_finder_store import load_successful_reports_for_catalog_index
    except ImportError:
        from doctor_finder_store import load_successful_reports_for_catalog_index

    index: dict[str, list[dict[str, Any]] | None] = {}
    for slug, (eid, report, started) in load_successful_reports_for_catalog_index().items():
        index[slug] = _public_doctors_from_finder_report(
            slug,
            report,
            execution_id=eid or None,
            # The run's own start time, straight from the persisted snapshot. Not the
            # deploy, not the request: the moment this disease's literature was actually
            # searched. ``started_at`` rather than ``finished_at`` because a re-persist of
            # the same execution re-stamps the latter, and a date must not move without
            # the data moving.
            data_as_of=started,
        )
    return index


def _finder_docs_index() -> dict[str, list[dict[str, Any]] | None]:
    """Return the cached persistent finder index, rebuilding it when the DB moved.

    B3a: the index is a process-lifetime memoized global. ``clear_finder_docs_index``
    only fires in the worker, so the read-serving process would otherwise pin a
    stale index (``doctorsCount=0`` for a freshly bootstrapped disease) until a
    restart. We compare a cheap DB version key (row count + newest ``finished_at``)
    and rebuild in ANY process when it changes. If the probe fails we fall back to
    plain memoisation (rebuild only when unset) rather than thrash.
    """
    global _FINDER_DOCS_INDEX, _FINDER_DOCS_INDEX_VERSION
    try:
        from .doctor_finder_store import finder_results_version_key
    except ImportError:
        from doctor_finder_store import finder_results_version_key

    version = finder_results_version_key()
    with _CATALOG_CACHE_LOCK:
        stale = version is not None and version != _FINDER_DOCS_INDEX_VERSION
        if _FINDER_DOCS_INDEX is None or stale:
            _FINDER_DOCS_INDEX = _build_finder_docs_index()
            _FINDER_DOCS_INDEX_VERSION = version
        return _FINDER_DOCS_INDEX


def _merged_doctors_for_catalog_slug(
    normalized: str,
    finder_index: dict[str, list[dict[str, Any]] | None],
    *,
    seeded_docs: list[dict[str, Any]] | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    """Merge seed file + doctor_finder hits for one catalog disease slug, minus clinicians who asked to be removed.

    Every per-disease list and count goes through here, so this is where the removal list (``doctor_removals``) is applied on read.
    """
    source, doctors = _merged_doctors_for_catalog_slug_unfiltered(normalized, finder_index, seeded_docs=seeded_docs)
    return source, without_removed(doctors)


def _merged_doctors_for_catalog_slug_unfiltered(
    normalized: str,
    finder_index: dict[str, list[dict[str, Any]] | None],
    *,
    seeded_docs: list[dict[str, Any]] | None = None,
) -> tuple[str, list[dict[str, Any]]]:
    """Merge seed file + doctor_finder hits for one catalog disease slug."""
    doctors_seed = seeded_docs if seeded_docs is not None else _load_content_doctors_file()
    seeded = [
        doc
        for doc in doctors_seed
        if normalized in (doc.get("diseases") or [])
    ]
    live = finder_index.get(normalized)
    # DOC-5: approved parent-added doctors are a separate line — they do NOT merge
    # with finder hits — appended after the seed/finder result.
    parent_added = _approved_submission_rows_for_disease(normalized)

    if live and seeded:
        merged = _merge_seed_and_finder_docs(normalized, seeded, live)
        merged = [_apply_approved_recs(d) for d in merged]
        return "merged", merged + parent_added
    if live:
        # Dedup finder-only rows too (same person split across author clusters).
        live_with_recs = [_apply_approved_recs(d) for d in _dedup_finder_docs(live)]
        return "doctor_finder", live_with_recs + parent_added
    if seeded:
        seeded_with_recs = [_apply_approved_recs(d) for d in seeded]
        return "content_seed", seeded_with_recs + parent_added
    if parent_added:
        return "content_seed", parent_added
    return "none", []


def _doctors_from_live_doctor_finder(disease_slug: str) -> list[dict[str, Any]] | None:
    normalized = normalize_disease_slug(disease_slug)
    if normalized is None:
        return None
    return _finder_docs_index().get(normalized)


def _listed_under(normalized: str, directory: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The entries of ``directory`` listed under ``normalized`` — the test the directory's own disease filter applies (``doctor.diseases.includes(slug)`` in frontend-public)."""
    return [row for row in directory if normalized in (row.get("diseases") or [])]


def public_doctors_for_disease(disease_slug: str) -> list[dict[str, Any]]:
    """The directory entries listed under one disease: what ``/doctors?disease=<slug>`` shows.

    The single definition of "the doctors who know this disease". The disease record's ``doctorsCount``, the stored ``diseases.doctors_count`` column and ``GET /api/diseases/{slug}/doctors`` are all this list (or its length), so none of them can disagree with the directory a family is sent to.

    The clinician gate (``doctor_axis``) is the directory's: it is applied to a person's profile merged across every disease, so a doctor whose verified specialty was found under another disease's research is still a clinician here. Gating each disease's own rows instead gave the disease 33 doctors over a directory listing 40 for it.

    Returns the cached directory rows themselves; callers must copy a row before changing it.
    """
    normalized = normalize_disease_slug(disease_slug)
    if normalized is None:
        return []
    return _listed_under(normalized, list_public_doctors())


def _catalog_source_for_slug(normalized: str, finder_index: dict[str, list[dict[str, Any]] | None]) -> str:
    """Where a disease's doctors come from, named as :func:`_merged_doctors_for_catalog_slug_unfiltered` names it, without doing the merge."""
    seeded = any(normalized in (doc.get("diseases") or []) for doc in _load_content_doctors_file())
    live = bool(finder_index.get(normalized))
    if live and seeded:
        return "merged"
    if live:
        return "doctor_finder"
    if seeded or _approved_submission_rows_for_disease(normalized):
        return "content_seed"
    return "none"


def get_doctors_for_disease(disease_slug: str) -> dict[str, Any]:
    """Doctors for a disease: the directory entries listed under it (:func:`public_doctors_for_disease`), best evidence first, each described for a family."""
    normalized = normalize_disease_slug(disease_slug)
    if normalized is None:
        return {"diseaseSlug": disease_slug, "source": "none", "doctors": []}

    source = _catalog_source_for_slug(normalized, _finder_docs_index())
    # Copies: the directory rows are a process-wide cache and the enrichment below adds keys.
    doctors = sorted(
        (dict(row) for row in public_doctors_for_disease(normalized)),
        key=lambda d: -int(d.get("score") or 0),
    )
    # Which presentation each doctor handles, derived from what the record already
    # holds. Computed here, after the merge, so seeded and pipeline-found doctors are
    # described the same way — and so it stays a pure function of stored data rather
    # than something a run has to remember to write.
    for doctor in doctors:
        doctor["scope"] = [
            {"key": tag.key, "basis": tag.basis} for tag in derive_scope(doctor)
        ]
        # Membership is a property of the hospital, not the person, and is presented
        # that way. It is the one strong signal available for a clinician PubMed
        # cannot see at all.
        # What the doctor's hospital is equipped for, per the EU register. Independent
        # of the doctor's own record: a surgeon can be the right person at a place
        # without the ward, and a place can have the ward with nobody listed.
        facility = facility_capability_for(doctor)
        doctor["facility"] = (
            {
                "name": facility.name,
                "city": facility.city,
                "capabilities": list(facility.capabilities),
                "paediatricCapabilities": list(facility.paediatric_capabilities),
                "source": facility.source,
                "release": facility.release,
            }
            if facility
            else None
        )
        doctor["ernCentres"] = [
            {
                "ern": m.ern,
                "roleDetail": m.role_detail,
                "centre": m.centre,
                "city": m.city,
                "sourceUrl": m.source_url,
                "verifiedOn": m.verified_on,
            }
            for m in memberships_for(doctor)
        ]
    return {"diseaseSlug": normalized, "source": source, "doctors": doctors}


def effective_public_doctor_count_for_disease(disease_slug: str) -> int:
    """How many doctors the directory lists under one disease (:func:`public_doctors_for_disease`)."""
    return len(public_doctors_for_disease(disease_slug))


def public_doctor_counts_by_slug(slugs: list[str] | tuple[str, ...]) -> dict[str, int]:
    """How many doctors the directory lists under each of many diseases, from one read of the directory.

    Used by GET /api/diseases so listing the catalog reads the (cached) directory once rather than once per disease row.

    Each count is the length of :func:`public_doctors_for_disease` — the same entries GET /api/diseases/{slug}/doctors returns and ``/doctors?disease=<slug>`` lists. A disease card promising more specialists than the directory shows, or fewer, would be its own lie, and the numbers come from one filter for that reason.
    """
    wanted: list[str] = []
    for raw in slugs:
        normalized = normalize_disease_slug(str(raw or ""))
        if normalized is not None and normalized not in wanted:
            wanted.append(normalized)
    if not wanted:
        return {}
    directory = list_public_doctors()
    return {slug: len(_listed_under(slug, directory)) for slug in wanted}


def total_distinct_public_doctor_profiles() -> int:
    """Distinct specialist profile slugs across all diseases (union for home-page stats)."""
    return len(list_public_doctors())


def _merge_global_doctor_entries(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """Combine the same profile slug when listed under multiple diseases."""
    return _merge_public_doctor_rows(a, b, disease_slug="")


def _pmids_of(row: dict[str, Any]) -> set[str]:
    return {
        str(p.get("pmid") or "").strip()
        for p in (row.get("publications") or [])
        if isinstance(p, dict) and str(p.get("pmid") or "").strip()
    }


def _survivor_rank(row: dict[str, Any]) -> tuple[int, int, int]:
    """Which of two same-person profiles keeps its slug (and, in the merge, its name, role and curated fields): a hand-curated one, else an ORCID-keyed one, else the one with the longer publication record."""
    return (
        1 if str(row.get("addedVia") or "") == "curated" else 0,
        1 if str(row.get("slug") or "").startswith("orcid-") else 0,
        len(_pmids_of(row)),
    )


def _collapse_same_person_across_diseases(
    rows: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """Fold profiles that are one person found under different diseases under different slugs.

    PubMed splits one author into several clusters (ORCID-keyed, initials-keyed), and which cluster comes first differs per disease, so the per-disease merge can give the same person a different slug under each disease. The directory then listed Alison Boyce twice: ``orcid-0000-0003-2987-3887`` under FD and ``boyce-a-us`` under MAS. The global merge matched identical slugs only.

    Two rows are folded only when all three hold: the same first + last name (``_loose_name_key``), no conflicting known country (``_country_bucket``), and at least one PMID in common. Same name and same paper is the same author; the name alone is not, which is why the shared paper is required.

    Returns the folded rows (input order kept, survivors in place of the first member) and the map of folded-away slug -> surviving slug.
    """
    groups: dict[str, list[int]] = {}
    for i, row in enumerate(rows):
        loose = _loose_name_key(str(row.get("name") or ""))
        if loose and _pmids_of(row):
            groups.setdefault(loose, []).append(i)

    absorbed: dict[int, int] = {}  # row index -> index of the row it was folded into
    merged_rows: dict[int, dict[str, Any]] = {}
    aliases: dict[str, str] = {}
    for members in groups.values():
        if len(members) < 2:
            continue
        clusters: list[list[int]] = []
        for i in members:
            row = rows[i]
            country = _country_bucket(str(row.get("country") or ""))
            pmids = _pmids_of(row)
            home = None
            for cluster in clusters:
                c_countries = {_country_bucket(str(rows[j].get("country") or "")) for j in cluster} - {""}
                if country and c_countries and country not in c_countries:
                    continue
                if any(pmids & _pmids_of(rows[j]) for j in cluster):
                    home = cluster
                    break
            if home is None:
                clusters.append([i])
            else:
                home.append(i)
        for cluster in clusters:
            if len(cluster) < 2:
                continue
            ordered = sorted(cluster, key=lambda j: _survivor_rank(rows[j]), reverse=True)
            survivor = rows[ordered[0]]
            for j in ordered[1:]:
                survivor = _merge_public_doctor_rows(survivor, rows[j], disease_slug="")
            first = min(cluster)
            merged_rows[first] = survivor
            keep_slug = str(survivor.get("slug") or "")
            for j in cluster:
                old = str(rows[j].get("slug") or "")
                if old and old != keep_slug:
                    aliases[old] = keep_slug
                if j != first:
                    absorbed[j] = first
    out = [merged_rows.get(i, row) for i, row in enumerate(rows) if i not in absorbed]
    return out, aliases


def list_all_doctors() -> list[dict[str, Any]]:
    """All doctors: seed file + per-disease doctor_finder merge, deduped by slug."""
    global _ALL_DOCTORS_CACHE, _ALL_DOCTORS_CACHE_VERSION, _MERGED_SLUG_ALIASES
    try:
        from .doctor_finder_store import finder_results_version_key
    except ImportError:
        from doctor_finder_store import finder_results_version_key
    version = finder_results_version_key()
    with _CATALOG_CACHE_LOCK:
        stale = version is not None and version != _ALL_DOCTORS_CACHE_VERSION
        if _ALL_DOCTORS_CACHE is not None and not stale:
            return _ALL_DOCTORS_CACHE

        by_slug: dict[str, dict[str, Any]] = {}
        for doc in _load_content_doctors_file():
            if not isinstance(doc, dict):
                continue
            key = str(doc.get("slug") or "").strip().lower()
            if key:
                by_slug[key] = doc

        finder_index = _finder_docs_index()
        catalog_slugs: set[str] = set(finder_index.keys())

        try:
            rows = list_diseases_catalog()
        except Exception:
            rows = []
        for row in rows:
            normalized = normalize_disease_slug(str(row.get("slug") or "").strip())
            if normalized:
                catalog_slugs.add(normalized)

        for doc in by_slug.values():
            for disease in doc.get("diseases") or []:
                dslug = str(disease).strip().lower()
                if dslug:
                    catalog_slugs.add(dslug)

        # Sorted, so a profile merged across several diseases comes out the same in every process (set order varies with the hash seed).
        for normalized in sorted(catalog_slugs):
            source, doctors = _merged_doctors_for_catalog_slug(normalized, finder_index)
            if source == "none":
                continue
            for doc in doctors:
                if not isinstance(doc, dict):
                    continue
                key = str(doc.get("slug") or "").strip().lower()
                if not key:
                    continue
                if key not in by_slug:
                    by_slug[key] = doc
                else:
                    by_slug[key] = _merge_global_doctor_entries(by_slug[key], doc)

        folded, aliases = _collapse_same_person_across_diseases(list(by_slug.values()))
        by_slug = {str(doc.get("slug") or "").strip().lower(): doc for doc in folded}
        _MERGED_SLUG_ALIASES = aliases

        # DOC-5: ensure every approved parent-added doctor appears (even one with
        # no disease slug, which no per-disease pass would have surfaced).
        approved_subs, _recs = _load_approved_contributions()
        for sub in approved_subs:
            key = str(sub.get("slug") or "").strip().lower()
            if not key or key in by_slug:
                continue
            by_slug[key] = sub

        # DOC-5: apply approved parent recs to every row (seed-file rows that
        # carry no disease never went through the per-disease merge above).
        # The removal list applies to the global list too, so a removed profile URL resolves to nothing.
        _ALL_DOCTORS_CACHE = without_removed([_apply_approved_recs(doc) for doc in by_slug.values()])
        _ALL_DOCTORS_CACHE_VERSION = version
        return _ALL_DOCTORS_CACHE


def list_public_doctors() -> list[dict[str, Any]]:
    """The directory a family is shown: clinical-axis rows only (see ``doctor_axis``).

    Separate from :func:`list_all_doctors`, which stays complete on purpose — profile
    deep-links must keep resolving and the duplicate check behind family submissions has
    to see every row it might collide with. The cut is made here, at the one boundary
    every public listing goes through, so no caller and no query parameter can re-admit a
    row whose only claim to being a doctor is that they co-signed a paper.
    """
    return clinical_entries(list_all_doctors())


def get_doctor_by_slug(slug: str) -> dict[str, Any] | None:
    """Single doctor profile from merged catalog."""
    trimmed = slug.strip().lower()
    if not trimmed:
        return None
    directory = list_all_doctors()
    found = next((doc for doc in directory if doc.get("slug") == trimmed), None)
    if found is not None:
        return found
    # A profile folded into another one (same person found under another disease) still answers at its old URL.
    survivor = _MERGED_SLUG_ALIASES.get(trimmed)
    if survivor:
        return next((doc for doc in directory if doc.get("slug") == survivor), None)
    return None
