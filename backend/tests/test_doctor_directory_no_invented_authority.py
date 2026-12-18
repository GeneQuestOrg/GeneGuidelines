"""The directory shows only what someone could check: no hand-typed scores, no endorsements, no invented provenance.

Found on the live site on 2026-12-18: a maxillofacial surgeon with no PubMed record shown as "PubMed 78/100", an "FDMAS Alliance" endorsement no organisation gave, a "Consortium" provenance badge, a courtesy e-mail dated 2026-04-28 that was never sent, and a parent recommendation nobody submitted. All of it came from backend/content_doctors.json.
"""

from __future__ import annotations

import json
import pathlib

import pytest

_SEED = pathlib.Path(__file__).resolve().parents[1] / "content_doctors.json"


def _seed_rows() -> list[dict]:
    data = json.loads(_SEED.read_text(encoding="utf-8"))
    return data.get("doctors", data) if isinstance(data, dict) else data


def test_seeded_rows_carry_no_hand_typed_score() -> None:
    assert [d["slug"] for d in _seed_rows() if "score" in d] == []


def test_seeded_rows_carry_no_endorsements() -> None:
    assert [d["slug"] for d in _seed_rows() if d.get("endorsements")] == []


def test_seeded_rows_carry_no_parent_recommendations() -> None:
    """Recommendations come only from families, through moderation (doctor_contributions)."""
    assert [d["slug"] for d in _seed_rows() if d.get("parentRecs")] == []


def test_no_row_claims_a_consortium_provenance() -> None:
    assert [d["slug"] for d in _seed_rows() if d.get("addedVia") == "consortium"] == []
    assert {d.get("addedVia") for d in _seed_rows()} == {"curated"}


def test_the_model_refuses_the_consortium_provenance() -> None:
    from pydantic import ValidationError

    from backend.content_models import PublicDoctorResponse

    base = {"slug": "x", "name": "X", "specialty": "", "institution": "I", "city": "C", "country": "PL", "diseases": [], "pubmedRole": "unknown"}
    assert PublicDoctorResponse.model_validate({**base, "addedVia": "curated"}).score is None
    with pytest.raises(ValidationError):
        PublicDoctorResponse.model_validate({**base, "addedVia": "consortium"})


def test_the_model_refuses_a_consortium_specialty_source() -> None:
    """No consortium supplies specialties, and nothing ever wrote "consortium" as a specialty source (2026-12-18 audit)."""
    from pydantic import ValidationError

    from backend.content_models import ClinicalSpecialtyResponse

    spec = {"canonicalCode": "207SG0201X", "labelEn": "Clinical Genetics (M.D.)", "confidence": "high"}
    assert ClinicalSpecialtyResponse.model_validate({**spec, "source": "nppes"}).source == "nppes"
    with pytest.raises(ValidationError):
        ClinicalSpecialtyResponse.model_validate({**spec, "source": "consortium"})


def test_merge_keeps_only_a_computed_score() -> None:
    from backend.doctor_catalog import _merge_public_doctor_rows

    seed = {"slug": "a", "name": "Dr hab. Jan Kowalski", "source": "content_seed", "publicSource": "gov.pl"}
    finder = {"slug": "a", "name": "Jan Kowalski", "score": 41, "publicSource": "PubMed · Doctor Finder"}
    assert _merge_public_doctor_rows(seed, {"slug": "a", "name": "Jan Kowalski"}, disease_slug="fd")["score"] is None
    merged = _merge_public_doctor_rows(seed, finder, disease_slug="fd")
    assert merged["score"] == 41
    # Merging the same profile again (once per disease) must not repeat sources.
    again = _merge_public_doctor_rows(merged, finder, disease_slug="mas")
    assert again["publicSource"] == "gov.pl · PubMed · Doctor Finder"


def test_curated_role_wins_over_the_finder_role_code() -> None:
    from backend.doctor_catalog import _merge_public_doctor_rows

    seed = {"slug": "a", "name": "A B", "role": "National Consultant in maxillofacial surgery"}
    finder = {"slug": "a", "name": "A B", "role": "active_contributor", "score": 10}
    assert _merge_public_doctor_rows(seed, finder, disease_slug="fd")["role"] == "National Consultant in maxillofacial surgery"
    assert _merge_public_doctor_rows({"slug": "a", "name": "A B"}, finder, disease_slug="fd")["role"] == "active_contributor"


@pytest.mark.parametrize(
    ("name", "key"),
    [
        ("Dr hab. Krzysztof Dowgierd", "krzysztof dowgierd"),
        ("Prof. dr. Natasha Appelman-Dijkstra", "natasha appelman-dijkstra"),
        ("Prof. Mara Riminucci", "mara riminucci"),
        ("Krzysztof Dowgierd", "krzysztof dowgierd"),
    ],
)
def test_honorifics_do_not_break_name_matching(name: str, key: str) -> None:
    from backend.doctor_catalog import _canonical_name_key

    assert _canonical_name_key(name) == key


def test_a_curated_profile_survives_a_fold_with_a_longer_finder_record() -> None:
    from backend.doctor_catalog import _collapse_same_person_across_diseases

    curated = {"slug": "hsiao", "name": "Dr. Edward Hsiao", "role": "Endocrinologist", "addedVia": "curated", "country": "US", "diseases": ["fd"], "publications": [{"pmid": "40781626"}]}
    finder = {"slug": "hsiao-ec-us", "name": "Edward C Hsiao", "role": "senior_investigator", "addedVia": "pubmed", "country": "US", "diseases": ["fop"], "publications": [{"pmid": "40781626"}, {"pmid": "5"}, {"pmid": "6"}]}
    rows, aliases = _collapse_same_person_across_diseases([finder, curated])
    assert len(rows) == 1 and rows[0]["slug"] == "hsiao" and rows[0]["name"] == "Dr. Edward Hsiao"
    assert rows[0]["role"] == "Endocrinologist" and set(rows[0]["diseases"]) == {"fd", "fop"}
    assert aliases == {"hsiao-ec-us": "hsiao"}


def test_same_person_under_two_slugs_is_one_profile_when_they_share_a_paper() -> None:
    """Alison Boyce was listed twice: orcid-… under FD and boyce-a-us under MAS/FOP, the same person with five papers in common."""
    from backend.doctor_catalog import _collapse_same_person_across_diseases

    orcid = {"slug": "orcid-0000-0003-2987-3887", "name": "Alison Boyce", "country": "US", "diseases": ["fd"], "publications": [{"pmid": "40781626"}, {"pmid": "1"}]}
    initials = {"slug": "boyce-a-us", "name": "Alison M Boyce", "country": "US", "diseases": ["mas"], "publications": [{"pmid": "40781626"}, {"pmid": "2"}, {"pmid": "3"}]}
    namesake = {"slug": "alison-boyce-gb", "name": "Alison Boyce", "country": "GB", "diseases": ["noonan"], "publications": [{"pmid": "40781626"}]}
    stranger = {"slug": "boyce-a", "name": "Alison Boyce", "country": "US", "diseases": ["oi"], "publications": [{"pmid": "99"}]}

    rows, aliases = _collapse_same_person_across_diseases([orcid, initials, namesake, stranger])

    slugs = [r["slug"] for r in rows]
    assert slugs == ["orcid-0000-0003-2987-3887", "alison-boyce-gb", "boyce-a"]
    assert aliases == {"boyce-a-us": "orcid-0000-0003-2987-3887"}
    merged = rows[0]
    assert set(merged["diseases"]) == {"fd", "mas"}
    assert {p["pmid"] for p in merged["publications"]} == {"40781626", "1", "2", "3"}


@pytest.mark.parametrize(
    ("finder_input", "wrong"),
    [
        ("Fibrodysplasia Ossificans Progressiva", "fd"),
        ("Ectodermal dysplasia", "fd"),
        ("Systemic mastocytosis", "mas"),
    ],
)
def test_disease_names_containing_an_alias_substring_do_not_resolve_to_it(finder_input: str, wrong: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """The FOP doctor search ran on the FD gene because "dysplasia" is a substring of "Fibrodysplasia"."""
    from backend import doctor_catalog

    monkeypatch.setattr(doctor_catalog, "list_diseases_catalog", lambda: [])
    monkeypatch.setattr(doctor_catalog, "get_disease_by_slug", lambda slug: None)
    assert doctor_catalog.catalog_slug_for_finder_input(finder_input) != wrong


def test_known_slug_wins_over_the_name_guess_for_the_gene(monkeypatch: pytest.MonkeyPatch) -> None:
    from backend import content_db
    from backend.routers.doctor_finder import _resolve_disease_gene

    genes = {"fd": "GNAS", "fop": "ACVR1"}
    monkeypatch.setattr(content_db, "get_disease_by_slug", lambda slug: {"gene": genes.get(slug, "")})
    assert _resolve_disease_gene("Fibrodysplasia Ossificans Progressiva", catalog_slug="fop") == "ACVR1"


@pytest.mark.parametrize(
    "pub_types",
    [["Journal Article", "Consensus Statement"], ["Practice Guideline"], ["Consensus Development Conference"]],
)
def test_consensus_statements_count_as_guideline_papers(pub_types: list[str]) -> None:
    """PubMed types the 2019 FD/MAS consensus (PMID 31196103) "Consensus Statement"; its authors showed "Guideline / consensus co-author: —"."""
    from backend.flows.doctor_finder.author_aggregator import _classify_article_type
    from backend.flows.doctor_finder.paper_scoring import _classify_pub_type
    from backend.flows.doctor_finder.report_builder import _article_type_from_pub_types

    assert _classify_article_type(pub_types) == "guideline"
    assert _classify_pub_type(pub_types) == "guideline"
    assert _article_type_from_pub_types(pub_types) == "guideline"
