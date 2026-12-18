"""Sentences in public copy that say a named person or institution endorses, tests, reviews or works with us need a source.

about.json once said two specialists "agreed to be among the first to test the platform"; they had only agreed to be named in a grant proposal for a different project. Nothing checked such sentences. The policy (watched names, institutions, verbs, and the allowlist with source pointers) lives in backend/data/people_claims.json; the doctor directory and citations are checked elsewhere and are out of scope. Stdlib only.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
POLICY_PATH = REPO / "backend" / "data" / "people_claims.json"

_SCOPE_GLOBS = (
    "frontend-public/src/**/*.json",
    "frontend-public/src/**/*.ts",
    "frontend-public/src/**/*.tsx",
    "packages/ui/src/**/*.tsx",
    "packages/ui/src/**/*.ts",
    "backend/content_*.json",
    "backend/seo/*.py",
    "*.md",
)
# Tests, the doctor directory and citation records (checked by test_doctor_directory_invariants and test_citation_integrity).
_EXCLUDED = re.compile(
    r"(\.test\.|\.spec\.|/__tests__/|/node_modules/|/dist/|^/backend/content_doctors\.json$|^/frontend-public/src/data/publicDoctors\.ts$|^/frontend-public/src/data/citations\.ts$|^/frontend-public/src/repositories/guidelineBibliographyFixtures\.ts$)"
)
_COMMENT = re.compile(r"/\*.*?\*/|(?<![:\"'\w])//[^\n]*", re.S)
_TAG = re.compile(r"<[^>]+>")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class Claim:
    path: str
    sentence: str
    why: str

    def __str__(self) -> str:
        return f"{self.path}: {self.sentence!r} ({self.why})"


def load_policy(path: Path = POLICY_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def scope_files(repo: Path = REPO) -> list[Path]:
    found = {p for pattern in _SCOPE_GLOBS for p in repo.glob(pattern) if p.is_file()}
    return sorted(p for p in found if not _EXCLUDED.search("/" + p.relative_to(repo).as_posix()))


def _alternation(items: list[str], *, escape: bool) -> str:
    return "|".join(re.escape(i) if escape else i for i in items)


def normalise(sentence: str) -> str:
    return " ".join(sentence.split())


def _json_strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _json_strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from _json_strings(v)


def sentences(path: Path) -> Iterator[str]:
    """Readable sentences of one file: JSON string values, or lines of code/markdown with comments and tags removed."""
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        chunks: list[str] = list(_json_strings(json.loads(text)))
    else:
        if path.suffix in (".ts", ".tsx"):
            text = _COMMENT.sub(" ", text)
        chunks = text.splitlines()
    for chunk in chunks:
        for sentence in _SENTENCE_END.split(_TAG.sub(" ", chunk)):
            if sentence.strip():
                yield normalise(sentence)


class ClaimMatcher:
    def __init__(self, policy: dict[str, Any]) -> None:
        bounded = r"(?<![\w-])(?:{})(?![\w-])"
        self.watched = re.compile(bounded.format(_alternation(policy["people"] + policy["institutions"], escape=True)))
        self.verb = re.compile(r"(?i)\b(?:{})(?!\w)".format(_alternation(policy["verbs"], escape=False)))
        self.anonymous = re.compile(r"(?i)\b(?:{})".format(_alternation(policy["anonymousExperts"], escape=False)))
        self.strong = re.compile(r"(?i)\b(?:{})\b".format(_alternation(policy["strongVerbs"], escape=False)))

    def why(self, sentence: str) -> str | None:
        """Why the sentence needs a source, or None when it makes no claim about a person's participation."""
        who, verb = self.watched.search(sentence), self.verb.search(sentence)
        if who and verb:
            return f"{who.group(0)} + {verb.group(0)}"
        anon, strong = self.anonymous.search(sentence), self.strong.search(sentence)
        if anon and strong:
            return f"{anon.group(0)} + {strong.group(0)}"
        return None


def find_claims(repo: Path = REPO, policy: dict[str, Any] | None = None) -> list[Claim]:
    policy = load_policy() if policy is None else policy
    matcher = ClaimMatcher(policy)
    claims: list[Claim] = []
    for path in scope_files(repo):
        rel = path.relative_to(repo).as_posix()
        for sentence in sentences(path):
            why = matcher.why(sentence)
            if why:
                claims.append(Claim(rel, sentence, why))
    return claims


def unsourced_claims(repo: Path = REPO, policy: dict[str, Any] | None = None) -> tuple[list[Claim], list[str]]:
    """(claims not in the allowlist, allowlist entries that are stale or carry no source)."""
    policy = load_policy() if policy is None else policy
    claims = find_claims(repo, policy)
    allowed = {normalise(a["sentence"]): str(a.get("source") or "").strip() for a in policy["allowed"]}
    unsourced = [c for c in claims if not allowed.get(c.sentence)]
    present = {c.sentence for c in claims}
    bad_entries = [f"no source pointer: {s!r}" for s, src in allowed.items() if not src]
    bad_entries += [f"no longer in the copy (remove it): {s!r}" for s in allowed if s not in present]
    return unsourced, bad_entries
