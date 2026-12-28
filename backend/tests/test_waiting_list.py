"""The waiting list (2026-12-21): an email address and nothing else, the same double opt-in as a disease subscription, and a server that, while the mode is on, sends every closed public address to the waiting-list page."""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from fastapi.testclient import TestClient

from backend.content.service import DiseaseService
from backend.main import app
from backend.subscriptions import email as email_module
from backend.subscriptions.deps import provide_subscription_service
from backend.subscriptions.repository import InMemorySubscriptionRepo
from backend.subscriptions.service import SubscriptionService

_ROOT = Path(__file__).resolve().parents[2]
_SWITCH = _ROOT / "frontend-public" / "src" / "config" / "waitingList.json"
_MIGRATION = _ROOT / "alembic" / "versions" / "c8f1e3a5d7b9_waiting_list_signups.py"


@pytest.fixture
def sent(monkeypatch: pytest.MonkeyPatch) -> list[dict]:
    outbox: list[dict] = []
    monkeypatch.setattr(email_module, "send_email", lambda **kwargs: outbox.append(kwargs) or True)
    return outbox


@pytest.fixture
def repo() -> InMemorySubscriptionRepo:
    return InMemorySubscriptionRepo()


@pytest.fixture
def api_client(repo: InMemorySubscriptionRepo):
    service = SubscriptionService(repo=repo, disease_service=MagicMock(spec=DiseaseService))
    app.dependency_overrides[provide_subscription_service] = lambda: service
    yield TestClient(app)
    app.dependency_overrides.pop(provide_subscription_service, None)


def test_sign_up_keeps_the_address_and_no_disease(api_client: TestClient, repo: InMemorySubscriptionRepo, sent: list[dict]) -> None:
    response = api_client.post("/api/waiting-list", json={"email": " Parent@Example.com ", "lang": "pl", "disease": "fd", "name": "X"})
    assert response.status_code == 201, response.text
    assert response.json()["dev_confirm_url"] is None
    (sub,) = repo._rows.values()
    assert (sub.email, sub.disease_slug, sub.status, sub.radius_km) == ("parent@example.com", None, "pending", None)
    assert not any((sub.prefs.guidelines, sub.prefs.trials, sub.prefs.therapies, sub.prefs.doctors, sub.prefs.community))
    (mail,) = sent
    assert mail["to"] == "parent@example.com"
    assert "listę oczekujących" in mail["subject"]
    assert "listę oczekujących GeneGuidelines" in mail["text"]
    assert f"token={sub.confirm_token}&lang=pl" in mail["text"]


def test_the_english_mail_says_what_the_list_is(api_client: TestClient, sent: list[dict]) -> None:
    api_client.post("/api/waiting-list", json={"email": "parent@example.com"})
    (mail,) = sent
    assert mail["subject"] == "Confirm your place on the GeneGuidelines waiting list"
    assert "waiting list" in mail["text"] and "&lang=en" in mail["text"]


def test_a_second_sign_up_does_not_add_a_second_row(api_client: TestClient, repo: InMemorySubscriptionRepo, sent: list[dict]) -> None:
    for _ in range(2):
        api_client.post("/api/waiting-list", json={"email": "parent@example.com", "lang": "en"})
    assert len(repo._rows) == 1


def test_a_failed_send_never_hands_out_the_confirm_link(api_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(email_module, "send_email", lambda **kwargs: False)
    monkeypatch.setattr("backend.config.RESEND_API_KEY", "re_test")
    response = api_client.post("/api/waiting-list", json={"email": "someone@example.com"})
    assert response.status_code == 502 and "token=" not in response.text
    monkeypatch.setattr("backend.config.RESEND_API_KEY", "")
    assert "token=" in api_client.post("/api/waiting-list", json={"email": "dev@example.com"}).json()["dev_confirm_url"]


def test_rejects_what_is_not_an_address(api_client: TestClient, sent: list[dict]) -> None:
    assert api_client.post("/api/waiting-list", json={"email": "nobody"}).status_code == 422
    assert api_client.post("/api/waiting-list", json={"email": "a@b.c", "lang": "de"}).status_code == 422
    assert sent == []


def test_one_caller_cannot_send_mail_without_limit(api_client: TestClient, sent: list[dict]) -> None:
    codes = [api_client.post("/api/waiting-list", json={"email": f"p{i}@example.com"}).status_code for i in range(6)]
    assert codes == [201] * 5 + [429]


def test_confirm_and_unsubscribe_land_on_the_waiting_list_in_its_language(api_client: TestClient, repo: InMemorySubscriptionRepo, sent: list[dict]) -> None:
    api_client.post("/api/waiting-list", json={"email": "parent@example.com", "lang": "pl"})
    token = next(iter(repo._rows.values())).confirm_token
    confirmed = api_client.get(f"/api/subscriptions/confirm?token={token}&lang=pl", follow_redirects=False)
    assert confirmed.status_code == 302
    assert confirmed.headers["location"].endswith("/pl?waitlist=confirmed")
    assert next(iter(repo._rows.values())).status == "confirmed"
    gone = api_client.get(f"/api/subscriptions/unsubscribe?token={token}", follow_redirects=False)
    assert gone.headers["location"].endswith("/?waitlist=unsubscribed")
    assert repo._rows == {}


def test_a_waiting_list_address_never_gets_a_disease_alert(repo: InMemorySubscriptionRepo, sent: list[dict]) -> None:
    service = SubscriptionService(repo=repo, disease_service=None)
    sub = service.join_waiting_list(email="parent@example.com", lang="en").subscription
    service.confirm(sub.confirm_token)
    sent.clear()
    assert service.notify_summary_changed(disease_slug="fd", disease_name="Fibrous dysplasia") == 0
    assert sent == []


# -- the mode, as the server reads it -------------------------------------------------------


@pytest.fixture
def site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """A bundle like the production build writes (VITE_WAITING_LIST=on): the open addresses from the repo with the mode on, a prerendered FD page, and the shell."""
    (tmp_path / "_waiting-list.json").write_text(json.dumps({**json.loads(_SWITCH.read_text(encoding="utf-8")), "on": True}), encoding="utf-8")
    (tmp_path / "index.html").write_text("<!doctype html><title>waiting list</title>", encoding="utf-8")
    (tmp_path / "_shell.html").write_text("<!doctype html><title>shell</title><div id=root></div>", encoding="utf-8")
    (tmp_path / "robots.txt").write_text("User-agent: *\n", encoding="utf-8")
    for page in ("pl", "privacy", "pl/privacy", "diseases/fd", "pl/diseases/fd", "about", "pl/about"):
        (tmp_path / page).mkdir(parents=True, exist_ok=True)
        (tmp_path / page / "index.html").write_text(f"<!doctype html><title>{page}</title>", encoding="utf-8")

    import backend.main as main

    monkeypatch.setattr(main, "_static_dir", tmp_path)
    monkeypatch.setattr(main, "_static_root", tmp_path.resolve())
    monkeypatch.setattr("backend.seo.render_for_path", lambda *args: None)
    return TestClient(main.app)


def test_only_the_production_deploy_turns_the_mode_on() -> None:
    assert "on" not in json.loads(_SWITCH.read_text(encoding="utf-8"))
    workflow = (_ROOT / ".github" / "workflows" / "deploy-azure.yml").read_text(encoding="utf-8")
    assert 'VITE_WAITING_LIST: "on"' in workflow and 'VITE_WAITING_LIST="${VITE_WAITING_LIST}"' in workflow


@pytest.mark.parametrize("path", ["/", "/pl", "/about", "/pl/about", "/privacy", "/pl/privacy"])
def test_the_waiting_list_about_and_policy_are_served_and_indexable(site: TestClient, path: str) -> None:
    response = site.get(path, follow_redirects=False)
    assert response.status_code == 200
    assert "x-robots-tag" not in response.headers


@pytest.mark.parametrize("path", ["/diseases/fd", "/pl/diseases/fd/", "/pl/diseases/fd/tests", "/doctors?disease=fd", "/pl/trials?disease=fd", "/doctor/dowgierd"])
def test_the_fd_page_and_what_it_links_to_open_by_direct_link_only(site: TestClient, path: str) -> None:
    response = site.get(path, follow_redirects=False)
    assert response.status_code == 200, path
    assert response.headers["x-robots-tag"] == "noindex"


@pytest.mark.parametrize(
    ("path", "target"),
    [("/diseases", "/"), ("/pl/diseases/mas", "/pl"), ("/diseases/fd/guidelines", "/"), ("/doctors", "/"), ("/doctors?disease=mas", "/"), ("/start-research", "/"), ("/account", "/")],
)
def test_every_other_address_goes_to_the_waiting_list(site: TestClient, path: str, target: str) -> None:
    response = site.get(path, follow_redirects=False)
    assert response.status_code == 302, path
    assert response.headers["location"] == target


def test_files_and_the_api_are_untouched(site: TestClient) -> None:
    assert site.get("/robots.txt").status_code == 200
    assert site.get("/api/does-not-exist").status_code == 404


def test_the_sitemap_lists_only_the_waiting_list_about_and_policy(site: TestClient) -> None:
    xml = site.get("/sitemap.xml").text
    locs = sorted(line.strip()[5:-6] for line in xml.splitlines() if line.strip().startswith("<loc>"))
    assert [loc.split(".org", 1)[1] for loc in locs] == ["/", "/about", "/pl", "/pl/about", "/pl/privacy", "/privacy"]


def test_without_the_switch_file_nothing_changes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "index.html").write_text("<!doctype html>", encoding="utf-8")
    import backend.main as main

    monkeypatch.setattr(main, "_static_dir", tmp_path)
    monkeypatch.setattr(main, "_static_root", tmp_path.resolve())
    monkeypatch.setattr("backend.seo.render_for_path", lambda *args: None)
    response = TestClient(main.app).get("/diseases", follow_redirects=False)
    assert response.status_code == 200
    assert "x-robots-tag" not in response.headers


# -- the migration ---------------------------------------------------------------------------


def test_migration_lets_a_sign_up_have_no_disease_and_only_once() -> None:
    url = os.environ.get("DB_URL", "")
    if not url.startswith("postgresql"):
        pytest.skip("needs the Postgres the CI job provides (ALTER COLUMN and partial indexes)")
    spec = importlib.util.spec_from_file_location("c8f1e3a5d7b9", _MIGRATION)
    assert spec and spec.loader
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    engine = sa.create_engine(url.replace("postgresql://", "postgresql+psycopg://", 1))
    with engine.begin() as conn:
        conn.execute(sa.text("DROP SCHEMA IF EXISTS wl_migration_check CASCADE"))
        conn.execute(sa.text("CREATE SCHEMA wl_migration_check"))
        conn.execute(sa.text("SET LOCAL search_path TO wl_migration_check"))
        conn.execute(sa.text("CREATE TABLE disease_alert_subscriptions (id TEXT PRIMARY KEY, disease_slug TEXT NOT NULL, email TEXT NOT NULL)"))
        conn.execute(sa.text("INSERT INTO disease_alert_subscriptions VALUES ('1', 'fd', 'a@example.com')"))
        with Operations.context(MigrationContext.configure(conn)):
            migration.upgrade()
        conn.execute(sa.text("INSERT INTO disease_alert_subscriptions VALUES ('2', NULL, 'a@example.com')"))
        conn.execute(sa.text("INSERT INTO disease_alert_subscriptions VALUES ('3', 'mas', 'a@example.com')"))
        with pytest.raises(sa.exc.IntegrityError):
            with conn.begin_nested():
                conn.execute(sa.text("INSERT INTO disease_alert_subscriptions VALUES ('4', NULL, 'a@example.com')"))
        with Operations.context(MigrationContext.configure(conn)):
            migration.downgrade()
        rows = conn.execute(sa.text("SELECT id, disease_slug FROM disease_alert_subscriptions ORDER BY id")).fetchall()
        conn.execute(sa.text("DROP SCHEMA wl_migration_check CASCADE"))
    assert [tuple(row) for row in rows] == [("1", "fd"), ("3", "mas")]
