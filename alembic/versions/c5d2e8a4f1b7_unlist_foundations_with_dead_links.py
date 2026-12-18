"""remove foundations whose links do not resolve, fix the one whose organisation is real

Revision ID: c5d2e8a4f1b7
Revises: e8b3f5a1c7d4
Create Date: 2026-12-18 05:00:00.000000

The live audit (scripts/audit_live.py, first run 2026-12-18) found five foundations on production whose link does not answer; DNS does not resolve fopfriends.org.uk, fop-france.org, fopitalia.org or fdmas-consortium.org, and the German row has no URL at all. A sixth row, "European FOP Network", links to the generic orpha.net home page; no source names an organisation by that title (checked 2026-12-18), so it is treated as invented.

- "FOP Friends" is a real UK charity: its site is https://fopfriends.com (answers 200, title "FOP Friends"). Only the URL is corrected.
- Every other row is deleted with its disease links and translations. The rule is the one in docs/produkty/geneguidelines/eksperymenty/analiza-przyczyn-bledow-2026-12-18.md: an invented or unverifiable entry is removed, never swapped for a plausible substitute. The foundations finder now refuses a URL that does not answer, so rows like these are not written again.

Rows are matched on name and stored URL together, so a later row with the same name and a working link is never touched. Not reversible on purpose: downgrade is a no-op.

Deploy note: ``export DB_URL`` before ``alembic upgrade head``.
"""
from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c5d2e8a4f1b7"
down_revision: Union[str, None] = "e8b3f5a1c7d4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# (name, url as stored on production 2026-12-18)
DEAD_OR_INVENTED: tuple[tuple[str, str], ...] = (
    ("European FOP Network", "https://www.orpha.net"),
    ("FOP France", "https://www.fop-france.org"),
    ("FOP Italia", "https://www.fopitalia.org"),
    ("Fibrodysplasia Ossificans Progressiva Association Germany", ""),
    ("International FD/MAS Consortium", "fdmas-consortium.org"),
)
URL_FIXES: tuple[tuple[str, str, str], ...] = (
    ("FOP Friends", "https://www.fopfriends.org.uk", "https://fopfriends.com"),
)


def _has(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def upgrade() -> None:
    if not _has("foundations"):
        return
    bind = op.get_bind()
    for name, url in DEAD_OR_INVENTED:
        row = bind.execute(
            sa.text("SELECT id FROM foundations WHERE name = :n AND COALESCE(url, '') = :u"), {"n": name, "u": url}
        ).first()
        if row is None:
            continue
        fid = int(row[0])
        if _has("disease_foundations"):
            bind.execute(sa.text("DELETE FROM disease_foundations WHERE foundation_id = :id"), {"id": fid})
        if _has("content_translations"):
            bind.execute(
                sa.text("DELETE FROM content_translations WHERE entity_type = 'foundation' AND entity_id = :id"),
                {"id": str(fid)},
            )
        bind.execute(sa.text("DELETE FROM foundations WHERE id = :id"), {"id": fid})
    for name, old_url, new_url in URL_FIXES:
        bind.execute(
            sa.text("UPDATE foundations SET url = :new WHERE name = :n AND url = :old"),
            {"new": new_url, "n": name, "old": old_url},
        )


def downgrade() -> None:
    """Nothing to restore: the removed rows linked nowhere or to an organisation no source names."""
