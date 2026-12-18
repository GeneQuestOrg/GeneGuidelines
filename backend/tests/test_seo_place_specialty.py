"""Server-rendered doctor and trial pages name the country and the specialty in the page's language, as the app does: "Rome, Italy" / "Rome, Włochy", never "Rome, IT", and a Polish page never shows the English NUCC label when the catalogue has the Polish one."""

from __future__ import annotations

import pytest

from backend.content.trials_models import Trial
from backend.seo.pages import _place, _region, _specialty, _trial, doctor_profile, public_doctor
from backend.seo.strings import FALLBACK_EN

# The labels prerender/ssr-strings.mjs writes for Polish (country_* from Intl, specialty_* from the specialties catalogue).
PL = {
    **FALLBACK_EN,
    "country_IT": "Włochy",
    "country_PL": "Polska",
    "country_US": "Stany Zjednoczone",
    "country_MD": "Mołdawia",
    "specialty_nucc_2080P0205X": "Endokrynologia dziecięca",
    "specialty_text_maxillofacial-surgery": "Chirurgia szczękowo-twarzowa",
}


def _doctor(**extra: object):
    row = {"slug": "x", "name": "X", "specialty": "", "institution": "Clinic", "city": "Rome", "country": "IT", "diseases": ["fd"], "pubmedRole": "unknown", **extra}
    doc = public_doctor(row)
    assert doc is not None
    return doc


@pytest.mark.parametrize(
    ("country", "city", "shown"),
    [
        ("IT", "Rome", "Włochy"),
        ("it", "Rome", "Włochy"),
        ("Netherlands", "Leiden", "Netherlands"),  # a stored name is shown as written
        ("TX", "Houston", "TX"),  # a US state that is no country reads as the code
        ("MD", "Bethesda", ""),  # Maryland or Moldova: no country rather than a wrong one
        ("—", "Rome", ""),
        ("", "Rome", ""),
        ("XY", "Rome", "XY"),  # no label: shown as stored, as before
    ],
)
def test_region_names_the_country(country: str, city: str, shown: str) -> None:
    assert _region(country, city, PL) == shown


def test_doctor_place_and_profile_in_polish() -> None:
    doc = _doctor()
    assert _place(doc, PL) == "Clinic, Rome, Włochy"
    page = doctor_profile({"slug": "x", "name": "X", "specialty": "Maxillofacial surgery", "institution": "Clinic", "city": "Olsztyn", "country": "PL", "diseases": [], "pubmedRole": "unknown"}, PL, "pl")
    assert page is not None
    assert "<p>Clinic, Olsztyn, Polska</p>" in page.body and ", PL<" not in page.body
    assert "<p>Chirurgia szczękowo-twarzowa</p>" in page.body and "Maxillofacial surgery" not in page.body
    assert "Chirurgia szczękowo-twarzowa, Clinic, Olsztyn, Polska" in page.description


def test_specialty_reads_a_verified_nucc_code_in_polish() -> None:
    spec = {"canonicalCode": "2080P0205X", "labelEn": "Pediatric Endocrinology", "source": "nppes", "confidence": "high"}
    doc = _doctor(specialty="Pediatric Endocrinology", clinicalSpecialties=[spec])
    assert _specialty(doc, PL, "pl") == "Endokrynologia dziecięca"
    assert _specialty(doc, FALLBACK_EN, "en") == "Pediatric Endocrinology"


def test_specialty_falls_back_to_text_and_hides_codes() -> None:
    unknown = {"canonicalCode": "999X00000X", "labelEn": "New Entry", "labelPl": "Nowa specjalizacja", "source": "nppes", "confidence": "high"}
    assert _specialty(_doctor(clinicalSpecialties=[unknown]), PL, "pl") == "Nowa specjalizacja"
    assert _specialty(_doctor(clinicalSpecialties=[unknown]), PL, "en") == "New Entry"
    assert _specialty(_doctor(specialty="Chirurg dziecięcy"), PL, "pl") == "Chirurg dziecięcy"
    assert _specialty(_doctor(specialty="active_contributor"), PL, "pl") == ""


def test_trial_site_names_the_country() -> None:
    trial = Trial(nct="NCT00000001", title="A trial", phase="Phase 2", status="recruiting", sponsor="NIH", city="Bethesda", country="US", lat=None, lng=None, age_range=None, principal_investigator=None, eligibility_summary="", enrollment_target=None, enrolled=None, contact=None, last_seen=None)
    html = _trial(trial, PL)
    assert "Bethesda, Stany Zjednoczone" in html and "Bethesda, US" not in html
