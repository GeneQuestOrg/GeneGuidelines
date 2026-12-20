"""Every pipeline entry point that starts a model call is superadmin-only, bootstrap-disease included.

bootstrap-disease used to be the one pipeline route a visitor could reach ("your disease isn't here yet? run the pipeline"). On 2026-12-20 it was closed: the public pages no longer link to /start-research, and an anonymous call could spend the research budget and rewrite the catalog fields of a disease that already exists. require_superadmin still accepts the GENEGUIDELINES_API_KEY machine key, so scripts keep working.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

_API_KEY = "machine-secret"

_MODEL_RUN_ENDPOINTS = [
    "/api/pipeline/bootstrap-disease",
    "/api/pipeline/guideline-run",
    "/api/pipeline/diseases/fd/guideline-shelf/run",
    "/api/pipeline/diseases/fd/guideline-synthesis/run",
    "/api/pipeline/diseases/fd/guideline-suggestions/run",
    "/api/pipeline/diseases/fd/guideline-factcheck/run",
]


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GENEGUIDELINES_API_KEY", _API_KEY)
    from backend.main import app

    with TestClient(app) as test_client:
        yield test_client


@pytest.mark.parametrize("path", _MODEL_RUN_ENDPOINTS)
def test_anonymous_caller_is_refused(client: TestClient, path: str) -> None:
    """No key, no bearer: refused before the body is even validated."""
    assert client.post(path, json={}).status_code == 401


@pytest.mark.parametrize("path", _MODEL_RUN_ENDPOINTS)
def test_machine_key_passes_the_gate(client: TestClient, path: str) -> None:
    """A caller holding the key is not turned away at the gate (the empty body then fails validation or lookup)."""
    resp = client.post(path, json={}, headers={"X-API-Key": _API_KEY})

    assert resp.status_code not in (401, 403)
