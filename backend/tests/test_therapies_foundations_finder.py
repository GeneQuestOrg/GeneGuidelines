"""Foundations finder: a model failure stores nothing and is recorded as a failed run; stored rows carry the scope enum, an ISO-2 country and one row per organisation."""
from __future__ import annotations

import asyncio
import unittest
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from backend.services import foundations_finder as ff


def _found(name: str, url: str, *, scope: str = "global", country: str | None = None, confidence: float = 0.9) -> ff._Foundation:
    return ff._Foundation(name=name, scope=scope, url=url, country=country, confidence=confidence)


class FoundationsFinderFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_find_foundations_stores_nothing_on_timeout(self) -> None:
        with patch.object(ff, "_lookup_orphanet_id", return_value="ORPHA:70"), patch.object(
            ff, "resolve_gemma_or_fallback_spec", return_value="test-spec"
        ):
            with patch.object(
                ff,
                "run_structured_with_ollama_fallback",
                side_effect=asyncio.TimeoutError(),
            ):
                with patch.object(ff, "_persist_foundations", return_value=2) as mock_persist:
                    with patch.object(ff, "_log_run") as mock_log:
                        inserted = await ff.find_foundations_for_disease(
                            "spinal-muscular-atrophy",
                            "Spinal Muscular Atrophy",
                            execution_id="fdn-test-failure",
                        )
        self.assertEqual(inserted, 0)
        mock_persist.assert_not_called()
        self.assertEqual(mock_log.call_args[0][2], "failed")
        self.assertIn("TimeoutError", mock_log.call_args[1]["error"])


def test_scope_is_one_of_the_four_reach_values() -> None:
    """A legacy label such as "International" is not a scope the page can show."""
    assert _found("EURORDIS", "https://www.eurordis.org", scope="regional").scope == "regional"
    with pytest.raises(ValidationError):
        _found("EURORDIS", "https://www.eurordis.org", scope="International")


def test_one_entry_per_organisation_in_a_batch() -> None:
    batch = [
        _found("International Fibrodysplasia Ossificans Progressiva Association", "https://www.ifopa.org"),
        _found("International FOP Association (IFOPA)", "https://ifopa.org/"),
        _found("NORD (National Organization for Rare Disorders)", "https://rarediseases.org", scope="country", country="US"),
        _found("National Organization for Rare Disorders", "https://rarediseases.org/organizations/", scope="country", country="US"),
        _found("EURORDIS", "https://www.eurordis.org"),
        _found("EURORDIS – Rare Diseases Europe", "https://www.eurordis.org/en/"),
        _found("Unsure Org", "https://unsure.org", confidence=0.4),
        _found("Another Org", "https://www.orpha.net/en/disease/detail/337"),
        _found("Different Org", "https://www.orpha.net/en/disease/detail/337"),
    ]
    names = [f.name for f in ff._distinct_foundations(batch)]
    assert names == [
        "International Fibrodysplasia Ossificans Progressiva Association",
        "NORD (National Organization for Rare Disorders)",
        "EURORDIS",
        "Another Org",
        "Different Org",
    ]


def test_persist_stores_the_scope_and_an_iso2_country() -> None:
    calls: list[dict] = []

    class _Repo:
        def upsert_and_link(self, **kwargs) -> int:  # noqa: ANN003
            calls.append(kwargs)
            return len(calls)

    batch = [
        _found("Polish Org", "https://polish.org.pl", scope="country", country="Poland"),
        _found("German Org", "https://german.de", scope="country", country="DE"),
        _found("Somewhere Org", "https://somewhere.org", scope="country", country="UN"),
        _found("Global Org", "https://global.org", scope="global", country=None),
    ]
    with patch("backend.content.foundations.SqlaFoundationRepo", _Repo):
        inserted = ff._persist_foundations("fop", batch)
    assert inserted == 4
    assert [(c["scope"], c["country"]) for c in calls] == [
        ("country", "PL"),
        ("country", "DE"),
        ("country", None),
        ("global", None),
    ]


if __name__ == "__main__":
    unittest.main()
