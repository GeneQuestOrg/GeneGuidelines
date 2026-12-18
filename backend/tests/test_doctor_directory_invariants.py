"""Claims about a real doctor reach the page only with what backs them.

The live directory showed, all from the hackathon seed in backend/content_doctors.json: "PubMed 78/100" for a surgeon with no publications, an "FDMAS Alliance" endorsement nobody gave, a "Consortium" provenance badge, a courtesy e-mail dated 2026-04-28 that was never sent, and a parent recommendation nobody submitted. The August purge cleaned database tables, not this file, and backend/doctor_catalog.py merges the file into live responses.

The rules, held twice: the seed must satisfy them outright (a test fails), and the response model drops whatever breaks them (the API fails closed rather than 500).

- score only with computed evidence: publications or an evidence block
- endorsements only with a source URL
- rodo.emailSent / status "informed" only with emailRef, a reference to the sent-mail record
- addedVia within the model's enum
- parent recommendation only with the moderated submission's id
"""

from __future__ import annotations

import json
import pathlib
import typing
from typing import Any

import pytest
from pydantic import ValidationError

from backend.content_models import PublicDoctorResponse

_SEED = pathlib.Path(__file__).resolve().parents[1] / "content_doctors.json"
_ADDED_VIA = set(typing.get_args(PublicDoctorResponse.model_fields["addedVia"].annotation))
_BASE: dict[str, Any] = {"slug": "x", "name": "X Y", "specialty": "", "institution": "I", "city": "C", "country": "PL", "diseases": ["fd"], "pubmedRole": "unknown"}


def _rows() -> list[dict[str, Any]]:
    data = json.loads(_SEED.read_text(encoding="utf-8"))
    return data.get("doctors", data) if isinstance(data, dict) else data


def violations(row: dict[str, Any]) -> list[str]:
    """Every invariant a raw directory row breaks (used on the seed and on serializer output)."""
    out: list[str] = []
    if row.get("score") is not None and not row.get("publications") and not row.get("evidence"):
        out.append(f"score {row['score']} without publications or an evidence block")
    for e in row.get("endorsements") or []:
        if not isinstance(e, dict) or not str(e.get("sourceUrl") or "").startswith(("https://", "http://")):
            out.append(f"endorsement without a source URL: {e!r}")
    rodo = row.get("rodo") or {}
    if (rodo.get("emailSent") or rodo.get("status") == "informed") and not rodo.get("emailRef"):
        out.append("rodo claims a sent e-mail without emailRef")
    if row.get("addedVia", "pubmed") not in _ADDED_VIA:
        out.append(f"addedVia {row.get('addedVia')!r} not in {sorted(_ADDED_VIA)}")
    for rec in row.get("parentRecs") or []:
        if not str((rec or {}).get("submissionId") or "").strip():
            out.append("parent recommendation without a submissionId")
    return out


@pytest.mark.parametrize("row", _rows(), ids=lambda r: str(r.get("slug")))
def test_seeded_doctor_satisfies_the_invariants(row: dict[str, Any]) -> None:
    assert violations(row) == []


@pytest.mark.parametrize("row", _rows(), ids=lambda r: str(r.get("slug")))
def test_seeded_doctor_passes_the_model_without_losing_a_claim(row: dict[str, Any]) -> None:
    """If the model had to drop something, the seed is carrying a claim it cannot back."""
    out = PublicDoctorResponse.model_validate(row).model_dump()
    assert out["score"] == row.get("score")
    assert len(out["endorsements"]) == len(row.get("endorsements") or [])
    assert len(out["parentRecs"]) == len(row.get("parentRecs") or [])
    assert (out["rodo"] or {}).get("emailSent") == (row.get("rodo") or {}).get("emailSent")


# --- the model fails closed ---------------------------------------------------------------------


def test_a_score_without_evidence_is_not_served() -> None:
    assert PublicDoctorResponse.model_validate({**_BASE, "score": 78}).score is None
    evidence = {"firstOrLastAuthorPapers": 2, "reviewPapers": 0}
    assert PublicDoctorResponse.model_validate({**_BASE, "score": 41, "evidence": evidence}).score == 41
    pubs = [{"pmid": "31196103", "title": "t", "year": 2019}]
    assert PublicDoctorResponse.model_validate({**_BASE, "score": 41, "publications": pubs}).score == 41


@pytest.mark.parametrize(
    ("endorsements", "kept"),
    [
        (["FDMAS Alliance"], 0),
        ([{"name": "FDMAS Alliance", "sourceUrl": ""}], 0),
        ([{"name": "Org", "sourceUrl": "https://example.org/statement"}], 1),
    ],
)
def test_an_endorsement_needs_a_source_url(endorsements: list[Any], kept: int) -> None:
    assert len(PublicDoctorResponse.model_validate({**_BASE, "endorsements": endorsements}).endorsements) == kept


def test_a_mail_date_without_a_sent_mail_record_is_not_served() -> None:
    claimed = PublicDoctorResponse.model_validate({**_BASE, "rodo": {"status": "informed", "emailSent": "2026-04-28"}})
    assert claimed.rodo is not None and claimed.rodo.emailSent is None and claimed.rodo.status == "pending"
    sent = PublicDoctorResponse.model_validate({**_BASE, "rodo": {"status": "informed", "emailSent": "2026-04-28", "emailRef": "outbox:42"}})
    assert sent.rodo is not None and sent.rodo.emailSent == "2026-04-28" and sent.rodo.status == "informed"


def test_a_parent_recommendation_needs_its_submission() -> None:
    evidence = {"firstOrLastAuthorPapers": 1, "reviewPapers": 0}
    recs = [{"text": "Helped us a lot", "by": "parent"}, {"text": "Moderated", "by": "parent", "submissionId": "rec-1"}]
    doc = PublicDoctorResponse.model_validate({**_BASE, "evidence": evidence, "parentRecs": recs})
    assert [r.submissionId for r in doc.parentRecs] == ["rec-1"]
    assert doc.evidence is not None and doc.evidence.parentRecCount == 1


@pytest.mark.parametrize("value", ["consortium", "alliance", "verified", ""])
def test_added_via_outside_the_enum_is_refused(value: str) -> None:
    with pytest.raises(ValidationError):
        PublicDoctorResponse.model_validate({**_BASE, "addedVia": value})


# --- the catalogue serializer -------------------------------------------------------------------


def test_the_merge_keeps_no_bare_endorsement() -> None:
    from backend.doctor_catalog import _merge_public_doctor_rows

    seed = {"slug": "a", "name": "A B", "endorsements": ["FDMAS Alliance"]}
    finder = {"slug": "a", "name": "A B", "endorsements": [{"name": "Org", "sourceUrl": "https://example.org/s"}]}
    merged = _merge_public_doctor_rows(seed, finder, disease_slug="fd")
    assert merged["endorsements"] == [{"name": "Org", "sourceUrl": "https://example.org/s"}]
    assert violations(merged) == []


def test_approved_recommendations_carry_their_submission_id(monkeypatch: pytest.MonkeyPatch) -> None:
    from backend import doctor_catalog
    from backend.doctor_contributions import repository
    from backend.doctor_contributions.models import ParentRec, RecRelation, ReviewStatus

    rec = ParentRec(id="rec-7", doctor_slug="dowgierd", submitted_by="u1", text="Saw our son quickly.", region="PL", relation=RecRelation.PARENT, review_status=ReviewStatus.APPROVED, created_at="2026-12-01T10:00:00", reviewed_by="admin", reviewed_at="2026-12-02")

    class _Repo:
        def list_submissions(self, review_status: Any = None) -> list[Any]:
            return []

        def list_parent_recs(self, review_status: Any = None) -> list[Any]:
            return [rec]

    monkeypatch.setattr(repository, "SqlaDoctorContributionsRepo", _Repo)
    doctor_catalog.clear_finder_docs_index()
    try:
        _subs, recs = doctor_catalog._load_approved_contributions()
        assert recs["dowgierd"][0]["submissionId"] == "rec-7"
    finally:
        doctor_catalog.clear_finder_docs_index()
