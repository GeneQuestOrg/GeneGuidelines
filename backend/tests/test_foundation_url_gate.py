"""A foundation is listed only when its URL answers; 13 of 25 foundation domains on the live site were dead or wrong. HTTP is mocked: these tests never touch the network."""

from __future__ import annotations

import asyncio
import io
import urllib.error
from typing import Any
from unittest.mock import patch

from backend.content.foundations import Foundation
from backend.scripts.recheck_foundation_urls import dead_foundations
from backend.services import foundations_finder as ff
from backend.shared.url_check import url_resolves


class _Resp:
    def __init__(self, status: int) -> None:
        self.status = status

    def __enter__(self) -> _Resp:
        return self

    def __exit__(self, *exc: object) -> None:
        return None


def _fake_urlopen(responses: dict[tuple[str, str], Any], calls: list[tuple[str, str, float]]):
    def urlopen(request: Any, timeout: float) -> _Resp:
        key = (request.get_method(), request.full_url)
        calls.append((*key, timeout))
        outcome = responses.get(key, urllib.error.URLError("no route"))
        if isinstance(outcome, int) and outcome >= 400:
            raise urllib.error.HTTPError(request.full_url, outcome, "err", {}, io.BytesIO())  # type: ignore[arg-type]
        if isinstance(outcome, BaseException):
            raise outcome
        return _Resp(outcome)

    return urlopen


def test_head_ok_is_enough() -> None:
    calls: list[tuple[str, str, float]] = []
    assert url_resolves("https://ifopa.org", urlopen=_fake_urlopen({("HEAD", "https://ifopa.org"): 200}, calls))
    assert calls == [("HEAD", "https://ifopa.org", 8.0)]


def test_get_is_tried_when_head_is_refused() -> None:
    calls: list[tuple[str, str, float]] = []
    opener = _fake_urlopen({("HEAD", "https://fdmas.org"): 405, ("GET", "https://fdmas.org"): 200}, calls)
    assert url_resolves("https://fdmas.org", urlopen=opener)
    assert [c[0] for c in calls] == ["HEAD", "GET"]


def test_a_redirect_status_counts_as_answering() -> None:
    assert url_resolves("http://old.org", urlopen=_fake_urlopen({("HEAD", "http://old.org"): 301}, []))


def test_dead_domains_errors_and_timeouts_do_not_resolve() -> None:
    assert not url_resolves("https://gone.org", urlopen=_fake_urlopen({("HEAD", "https://gone.org"): 404, ("GET", "https://gone.org"): 404}, []))
    assert not url_resolves("https://nxdomain.example", urlopen=_fake_urlopen({}, []))
    assert not url_resolves("https://slow.org", urlopen=_fake_urlopen({("HEAD", "https://slow.org"): TimeoutError(), ("GET", "https://slow.org"): TimeoutError()}, []))


def test_empty_or_non_web_urls_never_resolve_and_never_hit_the_network() -> None:
    calls: list[tuple[str, str, float]] = []
    for url in ("", "   ", "mailto:info@ifopa.org", "javascript:alert(1)", "not a url"):
        assert not url_resolves(url, urlopen=_fake_urlopen({}, calls))
    assert calls == []


def test_a_bare_host_is_checked_as_the_page_links_it() -> None:
    """FoundationsList.tsx puts https:// in front of a stored "ifopa.org"; the check opens the same address."""
    calls: list[tuple[str, str, float]] = []
    assert url_resolves("ifopa.org", urlopen=_fake_urlopen({("HEAD", "https://ifopa.org"): 200}, calls))
    assert calls == [("HEAD", "https://ifopa.org", 8.0)]


def test_a_site_that_refuses_short_agents_is_tried_as_a_browser() -> None:
    seen: list[str] = []

    def urlopen(request: Any, timeout: float) -> _Resp:
        agent = request.get_header("User-agent")
        seen.append(f"{request.get_method()} {agent}")
        if "Chrome" not in agent:
            raise urllib.error.HTTPError(request.full_url, 502, "bad gateway", {}, io.BytesIO())  # type: ignore[arg-type]
        return _Resp(200)

    assert url_resolves("https://picky.org", urlopen=urlopen)
    assert [s.split(" ")[0] for s in seen] == ["HEAD", "GET", "GET"]


def _found(name: str, url: str) -> ff._Foundation:
    return ff._Foundation(name=name, scope="global", url=url, confidence=0.9)


def test_the_finder_lists_only_foundations_whose_url_answers() -> None:
    batch = [_found("IFOPA", "https://www.ifopa.org"), _found("Dead Org", "https://dead-org.org"), _found("No URL Org", "")]
    alive = {"https://www.ifopa.org"}
    listable, unreachable = ff._reachable_foundations(batch, check=lambda url: url in alive)
    assert [f.name for f in listable] == ["IFOPA"]
    assert [f.name for f in unreachable] == ["Dead Org", "No URL Org"]


def test_find_foundations_persists_only_reachable_rows() -> None:
    parsed = ff._FoundationList(foundations=[_found("IFOPA", "https://www.ifopa.org"), _found("Dead Org", "https://dead-org.org")])

    async def fake_llm(**_: Any) -> tuple[ff._FoundationList, str]:
        return parsed, "test-spec"

    persisted: list[list[str]] = []
    with patch.object(ff, "_lookup_orphanet_id", return_value=None), patch.object(ff, "resolve_gemma_or_fallback_spec", return_value="test-spec"), patch.object(
        ff, "run_structured_with_ollama_fallback", side_effect=fake_llm
    ), patch.object(ff, "url_resolves", side_effect=lambda url: url == "https://www.ifopa.org"), patch.object(
        ff, "_persist_foundations", side_effect=lambda slug, fs: persisted.append([f.name for f in fs]) or len(fs)
    ), patch.object(ff, "_log_run"):
        inserted = asyncio.run(ff.find_foundations_for_disease("fop", "FOP", execution_id="fdn-t"))
    assert inserted == 1
    assert persisted == [["IFOPA"]]


def test_recheck_script_reports_dead_stored_foundations() -> None:
    rows = [
        Foundation(id=1, name="IFOPA", scope="global", url="https://www.ifopa.org", city=None, country=None),
        Foundation(id=2, name="Dead Org", scope="country", url="https://dead-org.org", city=None, country="US"),
    ]
    assert [f.id for f in dead_foundations(rows, check=lambda url: url == "https://www.ifopa.org")] == [2]
