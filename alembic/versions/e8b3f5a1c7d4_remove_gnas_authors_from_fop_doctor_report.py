"""remove FD/MAS and GNAS-oncology authors from the FOP doctor list

Revision ID: e8b3f5a1c7d4
Revises: a3f7c2e9d5b8
Create Date: 2026-12-18 02:30:00.000000

The FOP (fibrodysplasia ossificans progressiva) doctor search ran on the wrong gene. The disease-name resolver matched the substring "dysplasia" in "Fibrodysplasia Ossificans Progressiva" to fibrous dysplasia, so the run (execution 5c3f886f-32cc-4e8b-b93c-edf770ecb5f5) searched PubMed for GNAS, the FD/MAS gene, instead of ACVR1. The FOP directory then listed FD/MAS experts (Alison Boyce) and GNAS researchers in pancreatic and other cancers (Anirban Maitra among them): 16 of its 24 doctors, none of whose listed papers mention FOP or ACVR1 (checked against PubMed on 2026-12-18). The resolver is fixed on the same branch; this removes the wrong people from the stored report.

An author stays when at least one of their key papers has "fibrodysplasia", "ossificans", "ACVR1" or "FOP" in its title. The report is otherwise unchanged. ``finished_at`` is bumped in the same update because the directory caches on ``(COUNT, MAX(finished_at))``; without the bump every process would keep serving the old list.

Dry run on production before upgrading (read-only), to see who stays (true) and who goes (false):

    SELECT a->>'display_name',
           EXISTS (SELECT 1 FROM jsonb_array_elements(a->'key_papers') k
                   WHERE k->>'title' ~* '(fibrodysplasia|ossificans|\\macvr1\\M|\\mfop\\M)')
    FROM doctor_finder_run_results r, jsonb_array_elements(r.doctor_report_json::jsonb->'top_authors') a
    WHERE r.execution_id = '5c3f886f-32cc-4e8b-b93c-edf770ecb5f5';

The cleaner fix is a new FOP doctor-finder run with the resolver fixed (it replaces this report; it is a paid pipeline run, so it is Darek's call). This migration is what makes the live list honest until then. Not reversible on purpose: downgrade is a no-op.

Deploy order: deploy the code first (otherwise a re-run before the deploy would search GNAS again), then run this migration. Deploy note: ``export DB_URL`` before ``alembic upgrade head``.
"""
import json
import re
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e8b3f5a1c7d4"
down_revision: Union[str, None] = "a3f7c2e9d5b8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FOP_RUN_EXECUTION_ID = "5c3f886f-32cc-4e8b-b93c-edf770ecb5f5"
_FOP_TITLE = re.compile(r"fibrodysplasia|ossificans|(?<![A-Za-z0-9])(ACVR1|FOP)(?![A-Za-z0-9])", re.I)


def _about_fop(author: object) -> bool:
    if not isinstance(author, dict):
        return False
    return any(
        _FOP_TITLE.search(str(paper.get("title") or ""))
        for paper in (author.get("key_papers") or [])
        if isinstance(paper, dict)
    )


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table("doctor_finder_run_results"):
        return
    row = bind.execute(
        sa.text("SELECT doctor_report_json FROM doctor_finder_run_results WHERE execution_id = :e AND catalog_slug = 'fop'"),
        {"e": FOP_RUN_EXECUTION_ID},
    ).first()
    if row is None or not row[0]:
        return
    report = json.loads(row[0])
    if not isinstance(report, dict):
        return
    authors = report.get("top_authors") or []
    kept = [a for a in authors if _about_fop(a)]
    if len(kept) == len(authors):
        return
    bind.execute(
        sa.text("UPDATE doctor_finder_run_results SET doctor_report_json = :j, finished_at = :f WHERE execution_id = :e"),
        {
            "j": json.dumps({**report, "top_authors": kept}, ensure_ascii=False),
            "f": datetime.now(UTC).isoformat(),
            "e": FOP_RUN_EXECUTION_ID,
        },
    )


def downgrade() -> None:
    """Nothing to restore: the removed authors were found by searching the wrong gene."""
