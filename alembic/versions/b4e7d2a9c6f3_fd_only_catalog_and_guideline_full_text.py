"""list only FD in the public catalog; link the FD/MAS guideline to its full text on PMC

Revision ID: b4e7d2a9c6f3
Revises: c5d2e8a4f1b7
Create Date: 2026-12-20 09:00:00.000000

Decided 2026-12-20: FD/MAS is the only disease the public site shows until its content for other diseases can be stood behind.

1. Every disease except ``fd`` gets ``listed = 0``. Nothing is deleted: an unlisted disease drops out of the home page, the disease index, the counts and the sitemap, and its page still resolves by direct link with the "not listed" badge. The FD record is the FD/MAS page ("Fibrous dysplasia (FD/MAS)"), so ``mas`` is unlisted too. Nothing in the code lists a disease again on its own except a finished research run (``finalize`` in backend/content_db.py), and starting one now needs a superadmin. To list one again: ``UPDATE diseases SET listed = 1 WHERE slug = '<slug>';``.
2. The official-guideline pointer of ``fd`` and ``mas`` (Javaid et al. 2019, PMID 31196103) links to the full text on PubMed Central, PMC6567644 (the PMID→PMCID mapping was checked against the NCBI ID converter on 2026-12-20). The seed file carries the same link; the seeder only inserts missing rows, so production needs this update. Only a row still holding the old Springer link is changed.

Not reversible on purpose: the migration cannot know which diseases were listed before, so downgrade is a no-op. Record the state first: ``SELECT slug, listed FROM diseases ORDER BY slug;``.

Deploy note: ``export DB_URL`` before ``alembic upgrade head``.
"""
from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b4e7d2a9c6f3"
down_revision: Union[str, None] = "c5d2e8a4f1b7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LISTED_SLUGS: tuple[str, ...] = ("fd",)
GUIDELINE_PMID = "31196103"
OLD_URL = "https://link.springer.com/article/10.1186/s13023-019-1102-9"
FULL_TEXT_URL = "https://pmc.ncbi.nlm.nih.gov/articles/PMC6567644/"


def _has(table: str) -> bool:
    return sa.inspect(op.get_bind()).has_table(table)


def upgrade() -> None:
    bind = op.get_bind()
    if _has("diseases"):
        bind.execute(
            sa.text("UPDATE diseases SET listed = 0 WHERE listed <> 0 AND slug NOT IN :keep").bindparams(
                sa.bindparam("keep", expanding=True)
            ),
            {"keep": list(LISTED_SLUGS)},
        )
    if _has("official_guideline_pointers"):
        bind.execute(
            sa.text(
                "UPDATE official_guideline_pointers SET url = :new "
                "WHERE disease_slug IN ('fd', 'mas') AND pmid = :pmid AND url = :old"
            ),
            {"new": FULL_TEXT_URL, "pmid": GUIDELINE_PMID, "old": OLD_URL},
        )


def downgrade() -> None:
    pass
