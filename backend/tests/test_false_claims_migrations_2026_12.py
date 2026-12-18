"""Alembic ``a3f7c2e9d5b8`` and ``e8b3f5a1c7d4`` change the production rows they describe, and nothing else.

Seed and code fixes cannot reach rows production already holds, so the two revisions are exercised end to end on a throwaway SQLite file, as in test_purge_fabricated_review_data_migration: minimal tables, rows shaped like the live ones (checked against the live API on 2026-12-18), stamp at the prior head, upgrade, compare.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy import text

REPO_ROOT = Path(__file__).resolve().parents[2]

_PRIOR_HEAD = "d7e1a4c9b2f6"
_FIRST = "a3f7c2e9d5b8"
_SECOND = "e8b3f5a1c7d4"

PUS3 = "severe-growth-deficiency-strabismus-extensive-dermal-melanocytos"
FOP_RUN = "5c3f886f-32cc-4e8b-b93c-edf770ecb5f5"

_DDL = (
    "CREATE TABLE diseases (slug TEXT PRIMARY KEY, listed INTEGER NOT NULL DEFAULT 1)",
    "CREATE TABLE trials (nct TEXT PRIMARY KEY, city TEXT, country TEXT)",
    "CREATE TABLE disease_trials (disease_slug TEXT NOT NULL, nct TEXT NOT NULL, PRIMARY KEY (disease_slug, nct))",
    """
    CREATE TABLE foundations (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL UNIQUE, scope TEXT NOT NULL,
        url TEXT NOT NULL DEFAULT '', city TEXT, country TEXT, services_json TEXT NOT NULL DEFAULT '[]',
        source TEXT NOT NULL DEFAULT 'seed'
    )
    """,
    "CREATE TABLE disease_foundations (disease_slug TEXT NOT NULL, foundation_id INTEGER NOT NULL, PRIMARY KEY (disease_slug, foundation_id))",
    """
    CREATE TABLE content_translations (
        id TEXT PRIMARY KEY, entity_type TEXT NOT NULL, entity_id TEXT NOT NULL, field TEXT NOT NULL,
        locale TEXT NOT NULL, text TEXT NOT NULL, source_hash TEXT NOT NULL, source_model TEXT NOT NULL DEFAULT '',
        translated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE doctor_finder_run_results (
        execution_id TEXT PRIMARY KEY, disease_name TEXT NOT NULL, catalog_slug TEXT, doctor_report_json TEXT,
        error TEXT, done INTEGER NOT NULL DEFAULT 0, started_at TEXT, finished_at TEXT
    )
    """,
)

_FOUNDATIONS = (
    # name, scope, url, country, services, linked diseases
    ("Fibrous Dysplasia Research Foundation", "country", "https://www.fibrousdysplasia.org", None, ["research grants"], ["fd"]),
    ("Fibrous Dysplasia Patient Foundation", "country", "https://www.fibrousdysplasia.org", None, [], ["fd"]),
    ("McCune Albright Syndrome (MAS) Foundation", "country", "https://www.masfoundation.org", None, ["patient registry"], ["mas"]),
    ("International Fibrodysplasia Ossificans Progressiva Association", "global", "https://www.ifopa.org", "United States", ["x"], ["fop"]),
    ("International FOP Association (IFOPA)", "global", "https://www.ifopa.org", None, [], ["fop"]),
    ("EURORDIS (Rare Diseases Europe)", "regional", "https://www.eurordis.org", None, [], ["fd", "noonan", "stargardt-disease"]),
    ("EURORDIS", "regional", "https://www.eurordis.org", None, [], ["osteogenesis-imperfecta", "stargardt-disease"]),
    ("European Eye Hyperplasia and Stargardt Network (via EURORDIS)", "regional", "https://www.eurordis.org", None, [], ["stargardt-disease"]),
    ("National Organization for Rare Disorders", "country", "https://rarediseases.org", "United States", [], ["fop"]),
    ("NORD (National Organization for Rare Disorders)", "country", "https://rarediseases.org", None, [], ["noonan"]),
    ("Osteogenesis Imperfecta Foundation", "country", "https://www.oi foundation.org", None, [], ["osteogenesis-imperfecta"]),
    ("FOP Italia", "country", "https://www.fopitalia.org", "Italy", [], ["fop"]),
    ("GeneQuest Foundation", "Poland", "genequest.org", "PL", [], ["fd", "mas", "noonan"]),
    ("International FD/MAS Consortium", "International (clinical)", "fdmas-consortium.org", "NL", [], ["fd", "mas"]),
)


def _author(name: str, *titles: str) -> dict:
    return {"display_name": name, "author_key": f"name:{name.lower().replace(' ', '_')}", "key_papers": [{"pmid": str(i), "title": t} for i, t in enumerate(titles, 1)]}


_FOP_REPORT = {
    "disease": "Fibrodysplasia Ossificans Progressiva",
    "top_authors": [
        _author("Mona Al Mukaddam", "Palovarotene for fibrodysplasia ossificans progressiva"),
        _author("Edward Hsiao", "ACVR1 R206H and heterotopic ossification"),
        _author("Anirban Maitra", "Mutant GNAS drives a pyloric metaplasia in IPMN"),
        _author("Alison Boyce", "Genotype-Phenotype Correlation in Fibrous Dysplasia/McCune-Albright Syndrome"),
        _author("Someone Else", "Outcomes after surgery in FOP: a registry study"),
    ],
}


@pytest.fixture
def engine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    from backend import config as app_config
    from backend.shared.persistence import engine as engine_mod

    monkeypatch.setattr(app_config, "DB_URL", f"sqlite:///{tmp_path / 'false_claims.db'}")
    engine_mod.reset_engine_for_tests()
    try:
        yield engine_mod.get_engine()
    finally:
        engine_mod.reset_engine_for_tests()


def _seed(engine) -> None:
    with engine.begin() as conn:
        for ddl in _DDL:
            conn.execute(text(ddl))
        for slug in ("fd", "mas", "fop", "noonan", "stargardt-disease", "osteogenesis-imperfecta", PUS3):
            conn.execute(text("INSERT INTO diseases (slug, listed) VALUES (:s, 1)"), {"s": slug})
        for nct, city, country in (
            ("NCT05509595", "Bethesda", "UN"),
            ("NCT00001727", "Bethesda", "UN"),
            ("NCT00001973", "Bethesda", "UN"),
            ("NCT04125862", "Boston", "UN"),
            ("NCT04829773", "Boston", "United States"),
            ("NCT04488315", "Beijing", "China"),
            ("NCT02565745", "Bogotá", "Colombia"),
            ("NCT09999999", "Paris", "FR"),
        ):
            conn.execute(text("INSERT INTO trials (nct, city, country) VALUES (:n, :c, :k)"), {"n": nct, "c": city, "k": country})
        for nct in ("NCT02565745", "NCT04488315"):
            conn.execute(text("INSERT INTO disease_trials (disease_slug, nct) VALUES (:s, :n)"), {"s": PUS3, "n": nct})
        conn.execute(text("INSERT INTO disease_trials (disease_slug, nct) VALUES ('fd', 'NCT05509595')"))
        for name, scope, url, country, services, diseases in _FOUNDATIONS:
            conn.execute(
                text("INSERT INTO foundations (name, scope, url, country, services_json, source) VALUES (:n, :s, :u, :c, :j, 'workflow')"),
                {"n": name, "s": scope, "u": url, "c": country, "j": json.dumps(services)},
            )
            fid = conn.execute(text("SELECT id FROM foundations WHERE name = :n"), {"n": name}).scalar()
            for slug in diseases:
                conn.execute(text("INSERT INTO disease_foundations (disease_slug, foundation_id) VALUES (:s, :id)"), {"s": slug, "id": fid})
            conn.execute(
                text(
                    "INSERT INTO content_translations (id, entity_type, entity_id, field, locale, text, source_hash, translated_at) "
                    "VALUES (:i, 'foundation', :e, 'name', 'pl', :t, 'h', '2026-12-01')"
                ),
                {"i": f"tr-{fid}", "e": str(fid), "t": f"PL {name}"},
            )
        conn.execute(
            text(
                "INSERT INTO doctor_finder_run_results (execution_id, disease_name, catalog_slug, doctor_report_json, done, started_at, finished_at) "
                "VALUES (:e, 'Fibrodysplasia Ossificans Progressiva', 'fop', :j, 1, '2026-11-21T10:00:00', '2026-11-21T10:30:00')"
            ),
            {"e": FOP_RUN, "j": json.dumps(_FOP_REPORT)},
        )


def _upgrade(target: str) -> None:
    from alembic.config import Config

    from alembic import command

    cfg = Config()
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    command.stamp(cfg, _PRIOR_HEAD)
    command.upgrade(cfg, target)


def _links(conn) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for name, slug in conn.execute(
        text("SELECT f.name, df.disease_slug FROM foundations f JOIN disease_foundations df ON df.foundation_id = f.id")
    ):
        out.setdefault(name, set()).add(slug)
    return out


def test_pus3_is_unlisted_and_loses_its_unrelated_trials(engine) -> None:
    _seed(engine)
    _upgrade(_FIRST)
    with engine.connect() as conn:
        listed = dict(conn.execute(text("SELECT slug, listed FROM diseases")).all())
        assert listed[PUS3] == 0
        assert all(v == 1 for k, v in listed.items() if k != PUS3)
        assert conn.execute(text("SELECT COUNT(*) FROM disease_trials WHERE disease_slug = :s"), {"s": PUS3}).scalar() == 0
        # Other links and the trials themselves stay.
        assert conn.execute(text("SELECT COUNT(*) FROM disease_trials WHERE disease_slug = 'fd'")).scalar() == 1
        assert conn.execute(text("SELECT COUNT(*) FROM trials")).scalar() == 8


def test_trial_countries_become_alpha2_codes(engine) -> None:
    _seed(engine)
    _upgrade(_FIRST)
    with engine.connect() as conn:
        countries = dict(conn.execute(text("SELECT nct, country FROM trials")).all())
    assert {countries[n] for n in ("NCT05509595", "NCT00001727", "NCT00001973", "NCT04125862", "NCT04829773")} == {"US"}
    assert countries["NCT04488315"] == "CN"
    assert countries["NCT02565745"] == "CO"
    assert countries["NCT09999999"] == "FR"


def test_foundations_are_folded_renamed_and_made_uniform(engine) -> None:
    _seed(engine)
    _upgrade(_FIRST)
    with engine.connect() as conn:
        links = _links(conn)
        rows = {r[0]: r for r in conn.execute(text("SELECT name, scope, url, country, services_json, id FROM foundations"))}
        translated_ids = {r[0] for r in conn.execute(text("SELECT entity_id FROM content_translations"))}

    # FD/MAS Alliance under its real name, on both FD and MAS; the invented names and the unrelated charity are gone.
    assert links["FD/MAS Alliance"] == {"fd", "mas"}
    alliance = rows["FD/MAS Alliance"]
    assert alliance[2] == "https://www.fibrousdysplasia.org" and alliance[3] == "US" and json.loads(alliance[4]) == []
    for gone in (
        "Fibrous Dysplasia Research Foundation",
        "Fibrous Dysplasia Patient Foundation",
        "McCune Albright Syndrome (MAS) Foundation",
        "International FOP Association (IFOPA)",
        "EURORDIS",
        "European Eye Hyperplasia and Stargardt Network (via EURORDIS)",
        "NORD (National Organization for Rare Disorders)",
    ):
        assert gone not in rows, gone
    # No disease lost an organisation it had.
    assert links["International Fibrodysplasia Ossificans Progressiva Association"] == {"fop"}
    assert links["EURORDIS (Rare Diseases Europe)"] == {"fd", "noonan", "stargardt-disease", "osteogenesis-imperfecta"}
    assert links["National Organization for Rare Disorders"] == {"fop", "noonan"}
    # URL, scope and country values.
    assert rows["Osteogenesis Imperfecta Foundation"][2] == "https://oif.org"
    assert rows["GeneQuest Foundation"][1] == "country"
    assert rows["International FD/MAS Consortium"][1] == "global"
    assert rows["FOP Italia"][3] == "IT"
    assert rows["International Fibrodysplasia Ossificans Progressiva Association"][3] == "US"
    # The renamed row's old Polish name cannot linger; untouched rows keep their translations.
    assert str(alliance[5]) not in translated_ids
    assert str(rows["FOP Italia"][5]) in translated_ids


def test_fop_report_keeps_only_authors_with_fop_papers(engine) -> None:
    _seed(engine)
    _upgrade(_SECOND)
    with engine.connect() as conn:
        raw, finished = conn.execute(
            text("SELECT doctor_report_json, finished_at FROM doctor_finder_run_results WHERE execution_id = :e"), {"e": FOP_RUN}
        ).one()
    report = json.loads(raw)
    assert [a["display_name"] for a in report["top_authors"]] == ["Mona Al Mukaddam", "Edward Hsiao", "Someone Else"]
    assert report["disease"] == "Fibrodysplasia Ossificans Progressiva"
    # Bumped, so every process's directory cache sees the change.
    assert finished > "2026-11-21T10:30:00"


def test_both_migrations_are_noops_on_an_empty_database(engine) -> None:
    _upgrade(_SECOND)
