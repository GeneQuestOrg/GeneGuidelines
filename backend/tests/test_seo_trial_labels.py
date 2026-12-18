"""Server-rendered trial pages show a translated status and phase, never the stored code ("active_not_recruiting" reached the SEO HTML)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.content.trials_models import Trial
from backend.seo.pages import _trial
from backend.seo.strings import FALLBACK_EN

_REPO = Path(__file__).resolve().parents[2]


def _t(status: str, phase: str) -> Trial:
    return Trial(nct="NCT00000001", title="A trial", phase=phase, status=status, sponsor="NIH", city="Bethesda", country="US", lat=None, lng=None, age_range=None, principal_investigator=None, eligibility_summary="", enrollment_target=None, enrolled=None, contact=None, last_seen=None)


@pytest.mark.parametrize(
    ("status", "phase", "shown", "hidden"),
    [
        ("active_not_recruiting", "PHASE1, PHASE2", ["Status: Active, not recruiting", "Phase 1/2"], ["active_not_recruiting", "PHASE1"]),
        ("ACTIVE_NOT_RECRUITING", "Phase 2", ["Active, not recruiting", "Phase 2"], ["ACTIVE_NOT_RECRUITING"]),
        ("some_new_code", "N/A", [], ["some_new_code", "N/A", "Status:"]),
    ],
)
def test_trial_facts_use_labels(status: str, phase: str, shown: list[str], hidden: list[str]) -> None:
    html = _trial(_t(status, phase), FALLBACK_EN)
    for text in shown:
        assert text in html
    for text in hidden:
        assert text not in html


def test_every_exported_trial_status_has_an_ssr_label() -> None:
    statuses = json.loads((_REPO / "frontend-public/src/generated/backendEnums.json").read_text(encoding="utf-8"))["fields"]["trial.status"]
    mapping = (_REPO / "frontend-public/prerender/ssr-strings.mjs").read_text(encoding="utf-8")
    for status in statuses:
        if status == "unknown":
            continue  # not stated: rendered as nothing
        assert f"trialStatus_{status}" in FALLBACK_EN, status
        assert f"trialStatus_{status}:" in mapping, status
