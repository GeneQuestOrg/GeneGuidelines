"""scripts/audit_live.py fails on the live-site defects found on 2026-12-18. Payloads are canned and HTTP is replaced: no network."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

import pytest

_PATH = Path(__file__).resolve().parents[2] / "scripts" / "audit_live.py"
_spec = importlib.util.spec_from_file_location("audit_live", _PATH)
assert _spec and _spec.loader
audit_live = importlib.util.module_from_spec(_spec)
sys.modules["audit_live"] = audit_live
_spec.loader.exec_module(audit_live)


class _CannedAudit(audit_live.Audit):
    def __init__(self, responses: dict[str, tuple[int, Any]]) -> None:
        super().__init__("https://audit.invalid")
        self.responses = responses

    def get(self, path: str) -> tuple[int, Any]:
        code, body = self.responses.get(path, (404, None))
        if code == 200:
            self.payloads[path] = body
        return code, body


def _doctor(slug: str, name: str, country: str = "US", **extra: Any) -> dict[str, Any]:
    return {"slug": slug, "name": name, "country": country, "score": None, "publications": [], "endorsements": [], **extra}


def test_doctor_checks_catch_invented_authority_and_duplicates() -> None:
    surgeon = _doctor("dowgierd", "Dr hab. Krzysztof Dowgierd", "PL", score=78)
    endorsed = _doctor("x", "Some One", endorsements=["FDMAS Alliance"])
    boyce_a = _doctor("orcid-1", "Alison Boyce")
    boyce_b = _doctor("boyce-a-us", "Dr. Alison M Boyce")
    audit = _CannedAudit({"/api/doctors": (200, [surgeon, endorsed, boyce_a, boyce_b]), "/api/diseases/fd/doctors": (200, {"doctors": [surgeon]})})
    audit.payloads["/api/diseases/fd/doctors"] = {"doctors": [surgeon]}
    audit_live.check_doctors(audit, ["fd"])
    assert any("Dowgierd" in m for m in audit.failures["doctor score without publications"])
    assert any("FDMAS Alliance" in m for m in audit.failures["endorsement without source"])
    assert any("orcid-1" in m and "boyce-a-us" in m for m in audit.failures["duplicate doctors"])


def test_a_listed_disease_with_a_missing_guideline_endpoint_fails() -> None:
    ok = (200, {})
    responses = {"/api/diseases": (200, [{"slug": "fop", "status": "ai-draft", "listed": True}, {"slug": "hidden", "listed": False}])}
    for suffix in ("", "/guideline", "/doctors", "/trials", "/foundations", "/source-documents", "/official-guideline"):
        responses[f"/api/diseases/fop{suffix}"] = ok
    audit = _CannedAudit(responses)
    assert audit_live.check_diseases(audit) == ["fop"]
    failures = audit.failures["guideline endpoints"]
    assert any("/guideline/document -> 404" in m for m in failures)
    # The status says an AI draft exists, so the synthesis must be there too.
    assert any("/guideline-synthesis -> 404" in m for m in failures)
    assert not any("hidden" in m for m in failures)


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({"country": "country"}, "standalone 'country'"),
        ([{"city": "Bethesda", "location": "Bethesda, UN"}], ", UN"),
        ({"countries": ["UN"]}, "country 'UN'"),
        ({"text": "TODO: write this"}, "TODO"),
        ({"text": "Lorem ipsum dolor"}, "lorem"),
        ({"text": "Placeholder paragraph"}, "placeholder"),
        ({"url": "https://example.com/x"}, "example.com"),
    ],
)
def test_placeholder_strings_fail(payload: Any, expected: str) -> None:
    audit = _CannedAudit({})
    audit.payloads["/api/x"] = payload
    audit_live.check_placeholders(audit)
    assert any(expected in m for m in audit.failures["placeholder strings"])


def test_a_foundation_scope_of_country_is_an_enum_not_a_placeholder() -> None:
    audit = _CannedAudit({})
    audit.payloads["/api/foundations"] = [{"name": "Org", "scope": "country", "country": "PL"}]
    audit_live.check_placeholders(audit)
    assert not audit.failures


def test_pmids_are_checked_against_the_cache_and_pubmed(monkeypatch: pytest.MonkeyPatch) -> None:
    audit = _CannedAudit({})
    audit.payloads["/api/doctors/dowgierd"] = {"publications": [{"pmid": "12065933", "title": "Orthognathic surgery in craniofacial fibrous dysplasia"}]}
    audit.payloads["/api/diseases/fd/guideline-synthesis"] = {"text": "See PMID 31196103.", "quotes": [{"pmid": "11111111"}, {"pmid": "22222222", "title": "A real title"}]}
    monkeypatch.setattr(audit_live, "_pubmed_lookup", lambda pmids: {"22222222": "Something else entirely"})
    assert audit_live.check_pmids(audit, strict_cache=False) == 4
    assert any("12065933" in m for m in audit.failures["PMID with a title that is not the paper's"])
    assert any("22222222" in m for m in audit.failures["PMID with a title that is not the paper's"])
    assert any("11111111" in m for m in audit.failures["PMID unknown to PubMed"])
    strict = _CannedAudit({})
    strict.payloads = dict(audit.payloads)
    audit_live.check_pmids(strict, strict_cache=True)
    assert {m.split()[1] for m in strict.failures["PMID not in the committed cache"]} == {"11111111", "22222222"}


def test_dead_foundation_urls_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    audit = _CannedAudit({"/api/foundations": (200, [{"name": "IFOPA", "url": "https://www.ifopa.org"}, {"name": "FOP Italia", "url": "https://www.fopitalia.org", "diseases": ["fop"]}])})
    monkeypatch.setattr(audit_live, "url_resolves", lambda url: url == "https://www.ifopa.org")
    audit_live.check_foundations(audit, skip_urls=False)
    assert audit.failures["foundation URL does not answer"] == ["FOP Italia — https://www.fopitalia.org — diseases: fop"]
