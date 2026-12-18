"""Alembic ``c5d2e8a4f1b7`` removes the foundations whose links do not resolve, fixes FOP Friends, and touches nothing else."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

_MIGRATION = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "c5d2e8a4f1b7_unlist_foundations_with_dead_links.py"


def _load():
    spec = importlib.util.spec_from_file_location("c5d2e8a4f1b7", _MIGRATION)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def engine(tmp_path):
    eng = sa.create_engine(f"sqlite:///{tmp_path / 'db.sqlite'}")
    with eng.begin() as c:
        c.execute(sa.text("CREATE TABLE foundations (id INTEGER PRIMARY KEY, name TEXT NOT NULL, url TEXT NOT NULL DEFAULT '')"))
        c.execute(sa.text("CREATE TABLE disease_foundations (disease_slug TEXT, foundation_id INTEGER)"))
        c.execute(sa.text("CREATE TABLE content_translations (id TEXT PRIMARY KEY, entity_type TEXT, entity_id TEXT)"))
        rows = [
            (2, "International FD/MAS Consortium", "fdmas-consortium.org", ["fd", "mas"]),
            (461, "European FOP Network", "https://www.orpha.net", ["fop"]),
            (760, "FOP France", "https://www.fop-france.org", ["fop"]),
            (790, "FOP Italia", "https://www.fopitalia.org", ["fop"]),
            (791, "FOP Friends", "https://www.fopfriends.org.uk", ["fop"]),
            (801, "Fibrodysplasia Ossificans Progressiva Association Germany", "", ["fop"]),
            (900, "International FOP Association (IFOPA)", "https://www.ifopa.org", ["fop"]),
            (901, "FOP France", "https://www.fop-france.fr", ["fop"]),
        ]
        for fid, name, url, slugs in rows:
            c.execute(sa.text("INSERT INTO foundations (id, name, url) VALUES (:i, :n, :u)"), {"i": fid, "n": name, "u": url})
            for s in slugs:
                c.execute(sa.text("INSERT INTO disease_foundations VALUES (:s, :i)"), {"s": s, "i": fid})
            c.execute(sa.text("INSERT INTO content_translations VALUES (:k, 'foundation', :i)"), {"k": f"t{fid}", "i": str(fid)})
    return eng


def test_removes_dead_and_invented_rows_and_fixes_fop_friends(engine):
    migration = _load()
    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            migration.upgrade()
    with engine.connect() as c:
        left = dict(c.execute(sa.text("SELECT id, url FROM foundations")).fetchall())
        links = {r[0] for r in c.execute(sa.text("SELECT foundation_id FROM disease_foundations"))}
        translated = {r[0] for r in c.execute(sa.text("SELECT entity_id FROM content_translations"))}
    assert left == {791: "https://fopfriends.com", 900: "https://www.ifopa.org", 901: "https://www.fop-france.fr"}
    assert links == {791, 900, 901}
    assert translated == {"791", "900", "901"}


def test_runs_twice_without_change(engine):
    migration = _load()
    for _ in range(2):
        with engine.begin() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                migration.upgrade()
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT COUNT(*) FROM foundations")).scalar() == 3
