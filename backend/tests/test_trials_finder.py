"""Trials finder: only studies the model scored as relevant are stored; a model failure stores nothing for the studies it left unscored and records the run as failed."""
from __future__ import annotations

import asyncio
import unittest
from unittest.mock import patch

from backend.services import trials_finder as tf


def _ctgov_study(nct: str, title: str = "Test trial", country: str = "France") -> dict:
    return {
        "protocolSection": {
            "identificationModule": {"nctId": nct, "briefTitle": title},
            "statusModule": {"overallStatus": "RECRUITING"},
            "sponsorCollaboratorsModule": {"leadSponsor": {"name": "Sponsor Inc"}},
            "designModule": {"phases": ["PHASE2"], "enrollmentInfo": {"count": 50}},
            "contactsLocationsModule": {"locations": [{"city": "Paris", "country": country}]},
            "eligibilityModule": {
                "minimumAge": "18 Years",
                "maximumAge": "65 Years",
                "eligibilityCriteria": "Adults with SMA.",
            },
        }
    }


def _scored(nct: str, relevance: float, country: str | None = None) -> tf._ExtractedTrial:
    return tf._ExtractedTrial(
        nct=nct,
        title=nct,
        phase="Phase 2",
        status="recruiting",
        sponsor="Sponsor Inc",
        country=country,
        eligibility_summary="Adults.",
        relevance=relevance,
    )


class TrialsFinderModelFailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_failed_model_call_stores_nothing_and_fails_the_run(self) -> None:
        with patch.object(tf, "_fetch_clinicaltrials", return_value=[_ctgov_study("NCT99999999")]):
            with patch.object(tf, "_extract_with_gemma", side_effect=asyncio.TimeoutError()):
                with patch.object(tf, "_persist_trials", return_value=1) as mock_persist:
                    with patch.object(tf, "_log_run") as mock_log:
                        inserted = await tf.find_trials_for_disease(
                            "spinal-muscular-atrophy",
                            "Spinal Muscular Atrophy",
                            execution_id="trf-test-failure",
                        )
        self.assertEqual(inserted, 0)
        mock_persist.assert_not_called()
        self.assertEqual(mock_log.call_args[0][2], "failed")
        self.assertIn("TimeoutError", mock_log.call_args[1]["error"])

    async def test_a_batch_the_model_failed_on_is_left_out_and_the_run_fails(self) -> None:
        """Two batches: the model scores the first, times out on the second. Only the scored study is stored."""
        raw = [_ctgov_study(f"NCT0000000{i}") for i in range(1, 5)]
        async def _flaky(**kwargs):  # noqa: ANN003
            if "NCT00000001" in kwargs["user_prompt"]:
                return tf._TrialList(trials=[_scored("NCT00000001", 0.9), _scored("NCT00000002", 0.1)]), "spec"
            raise asyncio.TimeoutError()

        with patch.object(tf, "_fetch_clinicaltrials", return_value=raw):
            with patch.object(tf, "_resolve_gene_for_slug", return_value=""):
                with patch.object(tf, "resolve_gemma_or_fallback_spec", return_value="test-spec"):
                    with patch.object(tf, "run_structured_with_ollama_fallback", _flaky):
                        with patch.object(tf, "_persist_trials", return_value=1) as mock_persist:
                            with patch.object(tf, "_log_run") as mock_log:
                                inserted = await tf.find_trials_for_disease(
                                    "spinal-muscular-atrophy",
                                    "Spinal Muscular Atrophy",
                                    execution_id="trf-test-partial",
                                )
        self.assertEqual(inserted, 1)
        persisted = mock_persist.call_args[0][1]
        self.assertEqual([t.nct for t in persisted], ["NCT00000001", "NCT00000002"])
        self.assertEqual(mock_log.call_args[0][2], "failed")
        error = mock_log.call_args[1]["error"]
        self.assertIn("NCT00000003", error)
        self.assertIn("NCT00000004", error)
        self.assertNotIn("NCT00000001", error)

    async def test_studies_the_model_judged_off_topic_are_not_stored_anyway(self) -> None:
        """A pressure-ulcer dressing trial the model scores 0.1 must not reach the disease page through a second, unscored pass."""
        with patch.object(tf, "_fetch_clinicaltrials", return_value=[_ctgov_study("NCT11111111", "Dressing for pressure ulcers")]):
            with patch.object(tf, "_resolve_gene_for_slug", return_value=""):
                with patch.object(
                    tf,
                    "_extract_with_gemma",
                    return_value=(tf._TrialList(trials=[_scored("NCT11111111", 0.1)]), "test-model", []),
                ):
                    with patch.object(tf, "_persist_trials", return_value=0) as mock_persist:
                        with patch.object(tf, "_log_run") as mock_log:
                            inserted = await tf.find_trials_for_disease(
                                "pus3-deficiency",
                                "PUS3 deficiency",
                                execution_id="trf-test-off-topic",
                            )
        self.assertEqual(inserted, 0)
        mock_persist.assert_called_once()
        self.assertEqual([t.relevance for t in mock_persist.call_args[0][1]], [0.1])
        self.assertEqual(mock_log.call_args[0][2], "ready")

    async def test_an_answer_with_no_candidate_ids_stores_nothing(self) -> None:
        with patch.object(tf, "_fetch_clinicaltrials", return_value=[_ctgov_study("NCT22222222")]):
            with patch.object(tf, "_resolve_gene_for_slug", return_value=""):
                with patch.object(
                    tf,
                    "_extract_with_gemma",
                    return_value=(tf._TrialList(trials=[_scored("NCT00000000", 0.9)]), "test-model", []),
                ):
                    with patch.object(tf, "_persist_trials", return_value=1) as mock_persist:
                        with patch.object(tf, "_log_run") as mock_log:
                            inserted = await tf.find_trials_for_disease(
                                "some-disease",
                                "Some disease",
                                execution_id="trf-test-invented",
                            )
        self.assertEqual(inserted, 0)
        mock_persist.assert_not_called()
        self.assertEqual(mock_log.call_args[0][2], "ready")


class _FakeCursor:
    def __init__(self) -> None:
        self.executed: list[tuple[str, tuple]] = []

    def execute(self, sql: str, params: tuple = ()) -> None:
        self.executed.append((sql, params))


class _FakeConnection:
    def __init__(self) -> None:
        self.cur = _FakeCursor()

    def cursor(self) -> _FakeCursor:
        return self.cur

    def commit(self) -> None:
        pass

    def close(self) -> None:
        pass


def test_persist_trials_stores_the_country_as_an_iso2_code() -> None:
    """ClinicalTrials.gov says "United States"; the page turns a two-letter code into the reader's language, so the code is what is stored. A cut-off "UN" is stored as no country."""
    conn = _FakeConnection()
    trials = [
        _scored("NCT00000001", 0.9, country="United States"),
        _scored("NCT00000002", 0.9, country="Korea, Republic of"),
        _scored("NCT00000003", 0.9, country="UN"),
        _scored("NCT00000004", 0.9, country=None),
    ]
    with patch("backend.database.get_connection", return_value=conn):
        inserted = tf._persist_trials("some-disease", trials)
    assert inserted == 4
    countries = [params[6] for sql, params in conn.cur.executed if "INSERT INTO trials" in sql]
    assert countries == ["US", "KR", None, None]


# ── gene-aware trials search (ultra-rare: cond finds ~0 trials, gene-term finds them) ──


def _raw_study(nct: str) -> dict:
    return {"protocolSection": {"identificationModule": {"nctId": nct, "briefTitle": nct}}}


def test_fetch_clinicaltrials_unions_gene_term(monkeypatch) -> None:
    """A separate query.term=<gene> search is unioned with the condition search (deduped)."""
    calls: list[dict] = []

    def _fake_fetch(params: dict) -> list[dict]:
        calls.append(params)
        if "query.cond" in params:
            return [_raw_study("NCT1")]
        return [_raw_study("NCT1"), _raw_study("NCT2")]  # overlap NCT1 + new NCT2

    monkeypatch.setattr(tf, "_ctgov_fetch", _fake_fetch)
    out = tf._fetch_clinicaltrials("Ultra Rare Disease", "ACVR1")
    assert calls[0] == {"query.cond": "Ultra Rare Disease"}
    assert calls[1] == {"query.term": "ACVR1"}  # gene as ADDITIONAL term, not AND'd onto cond
    assert [tf._raw_nct(s) for s in out] == ["NCT1", "NCT2"]  # condition hits first, deduped


def test_fetch_clinicaltrials_condition_only_without_gene(monkeypatch) -> None:
    calls: list[dict] = []
    monkeypatch.setattr(tf, "_ctgov_fetch", lambda params: calls.append(params) or [])
    tf._fetch_clinicaltrials("Fibrous Dysplasia")  # no gene
    tf._fetch_clinicaltrials("Fibrous Dysplasia", "X")  # too short (<3 chars)
    assert calls == [
        {"query.cond": "Fibrous Dysplasia"},
        {"query.cond": "Fibrous Dysplasia"},
    ]  # no query.term search added


def test_fetch_clinicaltrials_respects_cap(monkeypatch) -> None:
    """When the condition search already fills the cap, the gene term is not queried."""
    full = [_raw_study(f"NCT{i}") for i in range(tf._MAX_STUDIES)]
    calls: list[dict] = []

    def _fake_fetch(params: dict) -> list[dict]:
        calls.append(params)
        return full if "query.cond" in params else [_raw_study("NCT_GENE")]

    monkeypatch.setattr(tf, "_ctgov_fetch", _fake_fetch)
    out = tf._fetch_clinicaltrials("Common Disease", "ACVR1")
    assert len(out) == tf._MAX_STUDIES
    assert all("query.cond" in c for c in calls)  # gene term skipped (budget unchanged)


class TrialsFinderGeneResolutionTests(unittest.IsolatedAsyncioTestCase):
    async def test_find_trials_threads_resolved_gene(self) -> None:
        """Gene is resolved from the disease row and threaded into fetch + LLM extraction."""
        seen: dict = {}
        raw = [_raw_study("NCT1")]

        async def _fake_extract(name, studies, gene=None):  # noqa: ANN001
            seen["extract_gene"] = gene
            return tf._TrialList(trials=[]), "spec", []

        with patch.object(tf, "_resolve_gene_for_slug", return_value="ACVR1"):
            with patch.object(
                tf,
                "_fetch_clinicaltrials",
                side_effect=lambda name, gene=None: seen.update(fetch_gene=gene) or raw,
            ):
                with patch.object(tf, "_extract_with_gemma", _fake_extract):
                    with patch.object(tf, "_persist_trials", return_value=0):
                        with patch.object(tf, "_log_run"):
                            await tf.find_trials_for_disease("some-slug", "Some Disease")
        self.assertEqual(seen["fetch_gene"], "ACVR1")
        self.assertEqual(seen["extract_gene"], "ACVR1")


if __name__ == "__main__":
    unittest.main()
