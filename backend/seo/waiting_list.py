"""Waiting-list mode: one switch that turns the public site into its waiting-list page.

The switch and the addresses that stay open are in frontend-public/src/config/waitingList.json; the build copies that file into the bundle as ``_waiting-list.json`` (frontend-public/prerender/build.mjs), and this module reads it there, so the server, the prerendered pages and the app follow one file. No file, or ``"on": false``, means the mode is off: an older bundle, or a local run without a bundle, behaves as before.

In the mode, a closed address is redirected to the waiting-list page in its language; an ``indexed`` address is served as usual and is the whole sitemap; an ``unlisted`` one (the FD page and what it links to) is served with ``X-Robots-Tag: noindex`` and is reachable only by a direct link.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .document import DEFAULT_LOCALE, LOCALES

log = logging.getLogger(__name__)

CONFIG_FILE = "_waiting-list.json"


@dataclass(frozen=True, slots=True)
class WaitingList:
    indexed: tuple[str, ...]
    unlisted: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Gate:
    """What the mode decides for one address: send the visitor elsewhere, or serve it and say whether search engines may index it."""

    redirect: str | None
    noindex: bool


def load(static_dir: Path) -> WaitingList | None:
    """The mode's settings from the bundle, or None when the mode is off."""
    path = static_dir / CONFIG_FILE
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        log.exception("waiting list: %s is unreadable; the mode stays off", path)
        return None
    if not isinstance(data, dict) or data.get("on") is not True:
        return None
    return WaitingList(indexed=tuple(data.get("indexed") or ()), unlisted=tuple(data.get("unlisted") or ()))


def matches(path: str, query: Mapping[str, str], entries: tuple[str, ...]) -> bool:
    """An entry is an exact path, a path with one required query value (``/doctors?disease=fd``), or a prefix ending in ``/*`` (frontend-public/src/config/waitingList.ts reads it the same way)."""
    for entry in entries:
        base, _, required = entry.partition("?")
        if base.endswith("/*"):
            prefix = base[:-1]
            if path.startswith(prefix) and len(path) > len(prefix):
                return True
            continue
        if path != base:
            continue
        if not required:
            return True
        key, _, value = required.partition("=")
        if query.get(key) == value:
            return True
    return False


def gate(full_path: str, query: Mapping[str, str], static_dir: Path) -> Gate | None:
    """None when the mode is off; otherwise what to do with this page address."""
    settings = load(static_dir)
    if settings is None:
        return None
    parts = [p for p in full_path.split("/") if p]
    locale = DEFAULT_LOCALE
    if parts and parts[0] in LOCALES:
        locale, parts = parts[0], parts[1:]
    path = "/" + "/".join(parts)
    if matches(path, query, settings.indexed):
        return Gate(redirect=None, noindex=False)
    if matches(path, query, settings.unlisted):
        return Gate(redirect=None, noindex=True)
    return Gate(redirect="/" if locale == DEFAULT_LOCALE else f"/{locale}", noindex=False)


__all__ = ["CONFIG_FILE", "Gate", "WaitingList", "gate", "load", "matches"]
