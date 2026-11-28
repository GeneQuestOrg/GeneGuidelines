"""Foundations finder resilience (fallback on model failure)."""
from __future__ import annotations

import asyncio
import unittest
from unittest.mock import patch

from backend.services import foundations_finder as ff


class FoundationsFinderFallbackTests(unittest.TestCase):
    def test_fallback_foundations_includes_orphanet_link(self) -> None:
        foundations = ff._fallback_foundations(
            "Spinal Muscular Atrophy",
            orphanet_id="ORPHA:70",
        )
        self.assertGreaterEqual(len(foundations), 1)
        self.assertIn("/detail/70", foundations[0].url)
        self.assertGreaterEqual(foundations[0].confidence, 0.6)


class FoundationsFinderFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_find_foundations_persists_directory_fallback_on_timeout(self) -> None:
        with patch.object(ff, "_lookup_orphanet_id", return_value="ORPHA:70"):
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
                            execution_id="fdn-test-fallback",
                        )
        self.assertEqual(inserted, 2)
        mock_persist.assert_called_once()
        persisted = mock_persist.call_args[0][1]
        self.assertGreaterEqual(len(persisted), 1)
        self.assertEqual(mock_log.call_args[0][2], "ready")


if __name__ == "__main__":
    unittest.main()
