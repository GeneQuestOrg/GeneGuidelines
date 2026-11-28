"""Foundations finder resilience: a model failure stores nothing and is recorded as a failed run."""
from __future__ import annotations

import asyncio
import unittest
from unittest.mock import patch

from backend.services import foundations_finder as ff


class FoundationsFinderFlowTests(unittest.IsolatedAsyncioTestCase):
    async def test_find_foundations_stores_nothing_on_timeout(self) -> None:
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
                            execution_id="fdn-test-failure",
                        )
        self.assertEqual(inserted, 0)
        mock_persist.assert_not_called()
        self.assertEqual(mock_log.call_args[0][2], "failed")
        self.assertIn("TimeoutError", mock_log.call_args[1]["error"])


if __name__ == "__main__":
    unittest.main()
