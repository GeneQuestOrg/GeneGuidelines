"""Unit tests for the foundation service using in-memory repositories."""

from __future__ import annotations

import pytest

from backend.content.foundations import (
    Foundation,
    FoundationService,
    InMemoryFoundationRepo,
)
from backend.content.models import Disease
from backend.content.repository import InMemoryDiseaseRepo


def _disease(slug: str) -> Disease:
    return Disease(
        slug=slug,
        name=slug.upper(),
        name_short=slug.upper(),
        omim="0",
        gene="G",
        inheritance="x",
        summary="",
        prevalence_text="",
        status="consensus",
        coverage="full",
        accent="teal",
    )


def _foundation(
    *,
    id: int,
    name: str,
    diseases: tuple[str, ...],
    scope: str = "International",
    source: str = "seed",
) -> Foundation:
    return Foundation(
        id=id,
        name=name,
        scope=scope,
        url="example.org",
        city=None,
        country=None,
        services=(),
        diseases=diseases,
        source=source,
    )


def _service(*, diseases, foundations) -> FoundationService:
    return FoundationService(
        foundation_repo=InMemoryFoundationRepo(foundations),
        disease_repo=InMemoryDiseaseRepo(diseases),
    )


def test_list_for_disease_filters_by_m2m_membership():
    svc = _service(
        diseases=[_disease("fd"), _disease("noonan")],
        foundations=[
            _foundation(id=1, name="FDMAS Alliance", diseases=("fd", "mas")),
            _foundation(id=2, name="GeneQuest", diseases=("fd", "mas", "noonan")),
            _foundation(id=3, name="Team Noonan", diseases=("noonan",)),
        ],
    )
    fd = svc.list_for_disease("fd")
    assert fd is not None
    assert sorted(f.name for f in fd) == ["FDMAS Alliance", "GeneQuest"]


def test_list_for_disease_returns_none_for_unknown_slug():
    svc = _service(diseases=[_disease("fd")], foundations=[])
    assert svc.list_for_disease("nope") is None


def test_list_for_disease_normalises_case():
    svc = _service(
        diseases=[_disease("fd")],
        foundations=[_foundation(id=1, name="A", diseases=("fd",))],
    )
    assert svc.list_for_disease("FD") is not None


def test_list_all_sorts_by_name():
    svc = _service(
        diseases=[],
        foundations=[
            _foundation(id=1, name="Zebra", diseases=()),
            _foundation(id=2, name="Alpha", diseases=()),
        ],
    )
    assert [f.name for f in svc.list_all()] == ["Alpha", "Zebra"]


def test_list_for_disease_prefers_workflow_over_seed():
    """foundations-as-workflow: once finder rows exist, seed rows are suppressed."""
    svc = _service(
        diseases=[_disease("fd")],
        foundations=[
            _foundation(id=1, name="Bundled Seed Org", diseases=("fd",), source="seed"),
            _foundation(id=2, name="Finder Org", diseases=("fd",), source="workflow"),
        ],
    )
    fd = svc.list_for_disease("fd")
    assert fd is not None
    assert [f.name for f in fd] == ["Finder Org"]


def test_list_for_disease_falls_back_to_seed_when_no_workflow():
    """With no finder output yet, the bundled seed rows still show (bootstrap)."""
    svc = _service(
        diseases=[_disease("fd")],
        foundations=[
            _foundation(id=1, name="Seed A", diseases=("fd",), source="seed"),
            _foundation(id=2, name="Seed B", diseases=("fd",), source="seed"),
        ],
    )
    fd = svc.list_for_disease("fd")
    assert fd is not None
    assert sorted(f.name for f in fd) == ["Seed A", "Seed B"]


# ── one row per organisation: match on web host or a form of the name ──


@pytest.mark.parametrize(
    ("url", "host"),
    [
        ("https://www.ifopa.org", "ifopa.org"),
        ("https://www.ifopa.org/about/", "ifopa.org"),
        ("HTTP://IFOPA.ORG/", "ifopa.org"),
        ("fibrousdysplasia.org", "fibrousdysplasia.org"),
        ("", None),
        ("not a url", None),
        ("https://www.orpha.net/en/disease/detail/337", None),
        ("https://www.ncbi.nlm.nih.gov/books/NBK1116/", None),
        ("https://rarediseases.info.nih.gov/diseases/6445", None),
        ("https://rarediseases.org/rare-diseases/fibrodysplasia-ossificans-progressiva/", None),
        ("https://www.facebook.com/groups/fopfamilies", None),
        ("https://en.wikipedia.org/wiki/FOP", None),
    ],
)
def test_url_host_key(url, host):
    from backend.content.foundations import url_host_key

    assert url_host_key(url) == host


@pytest.mark.parametrize(
    ("name", "keys"),
    [
        ("International FOP Association (IFOPA)", {"international fop association", "ifopa"}),
        ("NORD (National Organization for Rare Disorders)", {"nord", "national organization for rare disorders"}),
        ("EURORDIS – Rare Diseases Europe", {"eurordis rare diseases europe"}),
        ("Fibrous Dysplasia Foundation (FD/MAS)", {"fibrous dysplasia foundation", "fd mas"}),
        ("Brittle Bone Society (UK)", {"brittle bone society"}),
        ("Alliance (USA)", {"alliance"}),
        ("Patient Group (Europe)", {"patient group"}),
    ],
)
def test_foundation_name_keys(name, keys):
    from backend.content.foundations import foundation_name_keys

    assert foundation_name_keys(name) == keys


def test_find_matching_foundation_on_host_or_name():
    from backend.content.foundations import find_matching_foundation

    rows = [
        (1, "International Fibrodysplasia Ossificans Progressiva Association", "https://www.ifopa.org"),
        (2, "National Organization for Rare Disorders", "https://rarediseases.org"),
        (3, "EURORDIS", "https://www.eurordis.org"),
        (4, "Brittle Bone Society (UK)", "https://www.orpha.net/en/disease/detail/666"),
    ]
    assert find_matching_foundation(rows, "International FOP Association (IFOPA)", "https://ifopa.org/") == 1
    assert find_matching_foundation(rows, "NORD (National Organization for Rare Disorders)", "") == 2
    assert find_matching_foundation(rows, "European Organisation for Rare Diseases (EURORDIS)", "") == 3
    assert find_matching_foundation(rows, "EURORDIS-Rare Diseases Europe", "https://www.eurordis.org/en/") == 3
    # A shared directory page is not an identity, and a country in brackets is not an alias.
    assert find_matching_foundation(rows, "Osteogenesis Trust (UK)", "https://www.orpha.net/en/disease/detail/666") is None
    assert find_matching_foundation(rows, "Brand New Org", "https://brand-new.org") is None


@pytest.fixture
def sqlite_engine():
    from sqlalchemy import create_engine, insert
    from sqlalchemy.pool import StaticPool

    from backend.shared.persistence.schema import diseases, metadata

    eng = create_engine("sqlite://", future=True, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    metadata.create_all(eng)
    with eng.begin() as conn:
        for slug in ("fop", "fd"):
            conn.execute(
                insert(diseases).values(
                    slug=slug, name=slug, name_short=slug, omim="0", gene="G", inheritance="AD",
                    summary="", prevalence_text="", status="ai-draft", coverage="skeleton", accent="teal",
                )
            )
    return eng


def test_upsert_and_link_reuses_the_row_of_the_same_organisation(sqlite_engine):
    from backend.content.foundations import SqlaFoundationRepo

    repo = SqlaFoundationRepo(sqlite_engine)
    first = repo.upsert_and_link("fop", "International Fibrodysplasia Ossificans Progressiva Association", "global", "https://www.ifopa.org", None, "US", "[]", source="seed")
    second = repo.upsert_and_link("fop", "International FOP Association (IFOPA)", "global", "https://www.ifopa.org/", None, "US", "[]")
    third = repo.upsert_and_link("fd", "international fibrodysplasia ossificans progressiva association.", "global", "", None, "US", "[]")
    other = repo.upsert_and_link("fop", "National Organization for Rare Disorders", "country", "https://rarediseases.org", None, "US", "[]")

    assert first == second == third
    assert other != first
    rows = repo.list_all()
    assert [(f.name, f.source, f.diseases) for f in rows] == [
        ("International Fibrodysplasia Ossificans Progressiva Association", "workflow", ("fd", "fop")),
        ("National Organization for Rare Disorders", "workflow", ("fop",)),
    ]
