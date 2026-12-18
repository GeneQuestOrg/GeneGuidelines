"""hide the PUS3 disease, fix trial countries, fold duplicate and misnamed foundations

Revision ID: a3f7c2e9d5b8
Revises: d7e1a4c9b2f6
Create Date: 2026-12-18 02:00:00.000000

Production rows that the code fixes on the same branch cannot reach (seeders insert missing rows only, and the finders never revisit what they wrote). Checked against the live API on 2026-12-18.

1. The disease with gene PUS3 (slug ``severe-growth-deficiency-strabismus-extensive-dermal-melanocytos``) was listed on the home page with a "Source-backed" badge while its page had no source documents, no official guideline and no synthesis. It is hidden from listing (``listed = 0``), not deleted: its page still resolves and says it is not listed. Its two trial links are removed: NCT02565745 (pressure-ulcer dressings) and NCT04488315 (scalp infiltration for craniotomy) have nothing to do with the disease; the trials finder's failure fallback scored every study 0.75 and kept them.

2. Four US trials in the FD trials seed carried ``country = 'UN'`` (a truncation of "United States"), shown as "Bethesda, UN". Countries the trials finder stored as full names become ISO 3166-1 alpha-2 codes, the format the seed and the fixed finder use.

3. Foundations:
   - "FD/MAS Alliance" (https://www.fibrousdysplasia.org, which redirects to fdmasalliance.org) was on the FD page twice under two invented names, "Fibrous Dysplasia Research Foundation" and "Fibrous Dysplasia Patient Foundation". One row is renamed to the organisation's real name, its model-written services list is cleared, and the other row is folded into it.
   - "McCune Albright Syndrome (MAS) Foundation" pointed at masfoundation.org, an unrelated charity ("Empowering Humanity Through Selfless Acts"); its MAS link moves to FD/MAS Alliance and the row is deleted.
   - Duplicates of one organisation under several spellings are folded into one row: IFOPA (both https://www.ifopa.org), EURORDIS (three rows on https://www.eurordis.org, one of them an invented "European Eye Hyperplasia and Stargardt Network (via EURORDIS)") and NORD (both https://rarediseases.org). Links move to the kept row before the duplicate is deleted, so no disease loses the organisation.
   - The Osteogenesis Imperfecta Foundation URL had a space in it ("https://www.oi foundation.org"); it is https://oif.org.
   - Scope and country values become uniform so the page can label them: the seed's "International" / "International (clinical)" become ``global``, "Poland" becomes ``country``, and full country names become alpha-2 codes.
   Translations of renamed or deleted foundations are removed so the Polish page cannot keep showing an old name.

Deploy order: ship the code first (the fixed finders and the seed edits stop new rows like these), then run this migration. Not reversible on purpose: downgrade is a no-op.

Deploy note: ``export DB_URL`` before ``alembic upgrade head``.
"""
from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a3f7c2e9d5b8"
down_revision: Union[str, None] = "d7e1a4c9b2f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

PUS3_SLUG = "severe-growth-deficiency-strabismus-extensive-dermal-melanocytos"
UNRELATED_PUS3_TRIALS = ("NCT02565745", "NCT04488315")
US_TRIALS_STORED_AS_UN = ("NCT05509595", "NCT00001727", "NCT00001973", "NCT04125862")

# Full names found in production rows (trials and foundations), and their alpha-2 codes.
COUNTRY_NAME_TO_ISO2 = {
    "United States": "US",
    "United Kingdom": "GB",
    "Germany": "DE",
    "Italy": "IT",
    "France": "FR",
    "China": "CN",
    "Colombia": "CO",
    "Japan": "JP",
}

FDMAS_ALLIANCE = "FD/MAS Alliance"
# Invented names the foundations finder gave FD/MAS Alliance; the first one present is renamed, the rest folded into it.
FDMAS_ALLIANCE_INVENTED_NAMES = ("Fibrous Dysplasia Research Foundation", "Fibrous Dysplasia Patient Foundation")
# Duplicate name -> the row that stays.
DUPLICATE_FOUNDATIONS = {
    "McCune Albright Syndrome (MAS) Foundation": FDMAS_ALLIANCE,
    "International FOP Association (IFOPA)": "International Fibrodysplasia Ossificans Progressiva Association",
    "EURORDIS": "EURORDIS (Rare Diseases Europe)",
    "European Eye Hyperplasia and Stargardt Network (via EURORDIS)": "EURORDIS (Rare Diseases Europe)",
    "NORD (National Organization for Rare Disorders)": "National Organization for Rare Disorders",
}


def _has(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def _foundation_id(bind: sa.engine.Connection, name: str) -> int | None:
    row = bind.execute(sa.text("SELECT id FROM foundations WHERE name = :n"), {"n": name}).first()
    return int(row[0]) if row is not None else None


def _drop_translations(bind: sa.engine.Connection, foundation_id: int) -> None:
    if _has("content_translations"):
        bind.execute(
            sa.text("DELETE FROM content_translations WHERE entity_type = 'foundation' AND entity_id = :id"),
            {"id": str(foundation_id)},
        )


def _fold_foundation(bind: sa.engine.Connection, dup_name: str, keep_name: str) -> None:
    """Move every disease link from ``dup_name`` to ``keep_name``, then delete the duplicate row."""
    dup_id = _foundation_id(bind, dup_name)
    keep_id = _foundation_id(bind, keep_name)
    if dup_id is None or keep_id is None or dup_id == keep_id:
        return
    dup_slugs = [r[0] for r in bind.execute(sa.text("SELECT disease_slug FROM disease_foundations WHERE foundation_id = :id"), {"id": dup_id})]
    keep_slugs = {r[0] for r in bind.execute(sa.text("SELECT disease_slug FROM disease_foundations WHERE foundation_id = :id"), {"id": keep_id})}
    for slug in dup_slugs:
        if slug not in keep_slugs:
            bind.execute(
                sa.text("INSERT INTO disease_foundations (disease_slug, foundation_id) VALUES (:s, :id)"),
                {"s": slug, "id": keep_id},
            )
    bind.execute(sa.text("DELETE FROM disease_foundations WHERE foundation_id = :id"), {"id": dup_id})
    _drop_translations(bind, dup_id)
    bind.execute(sa.text("DELETE FROM foundations WHERE id = :id"), {"id": dup_id})


def _fix_pus3(bind: sa.engine.Connection) -> None:
    if _has("diseases"):
        bind.execute(sa.text("UPDATE diseases SET listed = 0 WHERE slug = :s"), {"s": PUS3_SLUG})
    if _has("disease_trials"):
        bind.execute(
            sa.text("DELETE FROM disease_trials WHERE disease_slug = :s AND nct IN :ncts").bindparams(sa.bindparam("ncts", expanding=True)),
            {"s": PUS3_SLUG, "ncts": list(UNRELATED_PUS3_TRIALS)},
        )


def _fix_trial_countries(bind: sa.engine.Connection) -> None:
    if not _has("trials"):
        return
    bind.execute(
        sa.text("UPDATE trials SET country = 'US' WHERE country = 'UN' AND nct IN :ncts").bindparams(sa.bindparam("ncts", expanding=True)),
        {"ncts": list(US_TRIALS_STORED_AS_UN)},
    )
    for name, code in COUNTRY_NAME_TO_ISO2.items():
        bind.execute(sa.text("UPDATE trials SET country = :code WHERE country = :name"), {"code": code, "name": name})


def _fix_foundations(bind: sa.engine.Connection) -> None:
    if not _has("foundations") or not _has("disease_foundations"):
        return
    if _foundation_id(bind, FDMAS_ALLIANCE) is None:
        for invented in FDMAS_ALLIANCE_INVENTED_NAMES:
            fid = _foundation_id(bind, invented)
            if fid is not None:
                bind.execute(
                    sa.text(
                        "UPDATE foundations SET name = :n, scope = 'country', country = 'US', city = NULL, services_json = '[]' WHERE id = :id"
                    ),
                    {"n": FDMAS_ALLIANCE, "id": fid},
                )
                _drop_translations(bind, fid)
                break
    for invented in FDMAS_ALLIANCE_INVENTED_NAMES:
        _fold_foundation(bind, invented, FDMAS_ALLIANCE)
    for dup_name, keep_name in DUPLICATE_FOUNDATIONS.items():
        _fold_foundation(bind, dup_name, keep_name)

    bind.execute(sa.text("UPDATE foundations SET url = 'https://oif.org' WHERE url = 'https://www.oi foundation.org'"))
    bind.execute(sa.text("UPDATE foundations SET scope = 'global' WHERE scope IN ('International', 'International (clinical)')"))
    bind.execute(sa.text("UPDATE foundations SET scope = 'country' WHERE scope = 'Poland'"))
    for name, code in COUNTRY_NAME_TO_ISO2.items():
        bind.execute(sa.text("UPDATE foundations SET country = :code WHERE country = :name"), {"code": code, "name": name})


def upgrade() -> None:
    bind = op.get_bind()
    _fix_pus3(bind)
    _fix_trial_countries(bind)
    _fix_foundations(bind)


def downgrade() -> None:
    """Nothing to restore: the rows described a disease page without sources, a country that does not exist and organisations under names they do not have."""
