from __future__ import annotations

import unittest

from backend.evidence_metrics import compute_pubmed_corpus_metrics
from backend.evidence_tiering import tier_from_text


class EvidenceMetricsTests(unittest.TestCase):
    def test_metrics_are_deterministic_for_high_quality_corpus(self) -> None:
        articles = [
            {"title": "Systematic review in fibrous dysplasia", "abstract": "clinical trial"},
            {"title": "Randomized controlled trial", "abstract": "treatment"},
        ]
        m = compute_pubmed_corpus_metrics(
            articles,
            total_found_estimate=2,
            total_requested=2,
            fallback_used=False,
        )
        self.assertEqual(m["evidence_level"], "high")
        self.assertEqual(m["evidence_score"], 90)
        self.assertEqual(m["confidence_index"], 95)
        self.assertEqual(m["metric_breakdown"]["tier_counts"]["high"], 2)
        self.assertFalse(m["coverage_gap"])
        self.assertTrue(m["metric_breakdown"]["sparse_literature"])

    def test_metrics_are_monotonic_when_upgrading_tier(self) -> None:
        high_paper = {"title": "Randomized controlled trial", "abstract": "outcome"}
        mid_paper = {"title": "Retrospective cohort study", "abstract": "outcome"}
        low_paper = {"title": "Case report", "abstract": "outcome"}

        all_high = compute_pubmed_corpus_metrics(
            [high_paper] * 10,
            total_found_estimate=10,
            total_requested=10,
            fallback_used=False,
        )
        eight_high_two_mid = compute_pubmed_corpus_metrics(
            [high_paper] * 8 + [mid_paper] * 2,
            total_found_estimate=10,
            total_requested=10,
            fallback_used=False,
        )
        all_mid = compute_pubmed_corpus_metrics(
            [mid_paper] * 10,
            total_found_estimate=10,
            total_requested=10,
            fallback_used=False,
        )
        all_low = compute_pubmed_corpus_metrics(
            [low_paper] * 10,
            total_found_estimate=10,
            total_requested=10,
            fallback_used=False,
        )

        self.assertGreater(all_high["evidence_score"], eight_high_two_mid["evidence_score"])
        self.assertGreater(eight_high_two_mid["evidence_score"], all_mid["evidence_score"])
        self.assertGreater(all_mid["evidence_score"], all_low["evidence_score"])
        self.assertEqual(all_high["evidence_level"], "high")
        self.assertEqual(all_low["evidence_level"], "very_low")

    def test_tier_from_text_does_not_promote_negated_clinical_trial(self) -> None:
        self.assertEqual(
            tier_from_text("Case report of FD. No clinical trial was conducted."),
            "low",
        )
        self.assertEqual(
            tier_from_text("Absence of randomized controlled trials in this condition."),
            "other",
        )
        self.assertEqual(
            tier_from_text("A non-randomized trial of bisphosphonates."),
            "other",
        )
        self.assertEqual(
            tier_from_text("A randomized controlled trial of burosumab."),
            "high",
        )

    def test_metrics_penalize_empty_articles_deterministically(self) -> None:
        m = compute_pubmed_corpus_metrics(
            [],
            total_found_estimate=30,
            total_requested=30,
            fallback_used=False,
        )
        self.assertEqual(m["evidence_score"], 0)
        self.assertEqual(m["confidence_index"], 5)
        self.assertEqual(m["evidence_level"], "very_low")

    def test_metrics_include_coverage_gap_and_fallback_penalty(self) -> None:
        articles = [{"title": "Case report", "abstract": ""}]
        m = compute_pubmed_corpus_metrics(
            articles,
            total_found_estimate=40,
            total_requested=20,
            fallback_used=True,
        )
        self.assertEqual(m["evidence_level"], "very_low")
        self.assertEqual(m["evidence_score"], 0)
        self.assertEqual(m["confidence_index"], 2)
        self.assertTrue(m["coverage_gap"])


if __name__ == "__main__":
    unittest.main()
