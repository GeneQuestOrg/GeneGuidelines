"""Alembic ``b4e7d2a9c6f3`` lists only FD and points the FD/MAS guideline at its PMC full text, and touches nothing else."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

_MIGRATION = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "b4e7d2a9c6f3_fd_only_catalog_and_guideline_full_text.py"
_SPRINGER = "https://link.springer.com/article/10.1186/s13023-019-1102-9"
_PMC = "https://pmc.ncbi.nlm.nih.gov/articles/PMC6567644/"


def _load():
    spec = importlib.util.spec_from_file_location("b4e7d2a9c6f3", _MIGRATION)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _upgrade(engine) -> None:
    migration = _load()
    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            migration.upgrade()


@pytest.fixture()
def engine(tmp_path):
    eng = sa.create_engine(f"sqlite:///{tmp_path / 'db.sqlite'}")
    with eng.begin() as c:
        c.execute(sa.text("CREATE TABLE diseases (slug TEXT PRIMARY KEY, listed INTEGER NOT NULL DEFAULT 1)"))
        c.execute(sa.text("CREATE TABLE official_guideline_pointers (disease_slug TEXT PRIMARY KEY, pmid TEXT, url TEXT)"))
        for slug, listed in (("fd", 1), ("mas", 1), ("noonan", 1), ("fop", 1), ("pending-one", 0)):
            c.execute(sa.text("INSERT INTO diseases VALUES (:s, :l)"), {"s": slug, "l": listed})
        for slug, pmid, url in (
            ("fd", "31196103", _SPRINGER),
            ("mas", "31196103", _SPRINGER),
            ("noonan", "23312968", "https://pubmed.ncbi.nlm.nih.gov/23312968/"),
        ):
            c.execute(sa.text("INSERT INTO official_guideline_pointers VALUES (:s, :p, :u)"), {"s": slug, "p": pmid, "u": url})
    return eng


def test_lists_only_fd_and_links_the_guideline_full_text(engine):
    _upgrade(engine)
    with engine.connect() as c:
        listed = dict(c.execute(sa.text("SELECT slug, listed FROM diseases")).fetchall())
        urls = dict(c.execute(sa.text("SELECT disease_slug, url FROM official_guideline_pointers")).fetchall())
    assert listed == {"fd": 1, "mas": 0, "noonan": 0, "fop": 0, "pending-one": 0}
    assert urls == {"fd": _PMC, "mas": _PMC, "noonan": "https://pubmed.ncbi.nlm.nih.gov/23312968/"}


def test_leaves_a_pointer_someone_changed_by_hand(engine):
    with engine.begin() as c:
        c.execute(sa.text("UPDATE official_guideline_pointers SET url = 'https://example.org/own' WHERE disease_slug = 'fd'"))
    _upgrade(engine)
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT url FROM official_guideline_pointers WHERE disease_slug = 'fd'")).scalar() == "https://example.org/own"


def test_runs_twice_without_change(engine):
    _upgrade(engine)
    _upgrade(engine)
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT COUNT(*) FROM diseases WHERE listed = 1")).scalar() == 1
