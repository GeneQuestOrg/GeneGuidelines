"""Country values: the finders store ISO-2 codes, and the bundled seeds use the same values the finders write.

A trial card showed "Bethesda, UN" because the trials seed held "UN", a cut-off "United States"; foundation cards showed the raw word "country" because the seed and the finder wrote different scope values.
"""

from __future__ import annotations

import json
from pathlib import Path

import pycountry
import pytest

from backend.shared.country import country_iso2, stored_country

BACKEND = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    ("value", "code"),
    [
        ("United States", "US"),
        ("USA", "US"),
        ("us", "US"),
        ("Korea, Republic of", "KR"),
        ("Turkey", "TR"),
        ("Russia", "RU"),
        ("UK", "GB"),
        ("England", "GB"),
        ("The Netherlands", "NL"),
        ("Poland", "PL"),
        ("UN", None),
        ("", None),
        (None, None),
    ],
)
def test_country_iso2(value, code):
    assert country_iso2(value) == code


@pytest.mark.parametrize(
    ("value", "stored"),
    [
        ("United States", "US"),
        ("  de ", "DE"),
        ("UN", None),
        ("EU", None),
        ("?", None),
        ("—", None),
        ("None", None),
        ("unknown", None),
        ("", None),
        (None, None),
        ("Former Serbia and Montenegro", "Former Serbia and Montenegro"),
    ],
)
def test_stored_country(value, stored):
    assert stored_country(value) == stored


def _is_iso2(value: object) -> bool:
    return isinstance(value, str) and pycountry.countries.get(alpha_2=value) is not None


def test_seeded_trials_store_real_iso2_countries():
    trials = json.loads((BACKEND / "content_trials_seed.json").read_text(encoding="utf-8"))["trials"]
    for trial in trials:
        country = trial.get("country")
        assert country is None or _is_iso2(country), (trial["nct"], country)


def test_seeded_foundations_use_the_finder_scope_values_and_iso2_countries():
    foundations = json.loads((BACKEND / "content_foundations_seed.json").read_text(encoding="utf-8"))["foundations"]
    for foundation in foundations:
        assert foundation["scope"] in {"global", "regional", "country", "city"}, foundation["name"]
        country = foundation.get("country")
        assert country is None or _is_iso2(country), (foundation["name"], country)
        if foundation["scope"] == "country":
            assert country, foundation["name"]
