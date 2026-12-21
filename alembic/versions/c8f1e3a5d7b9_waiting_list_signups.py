"""let a subscription without a disease hold a waiting-list sign-up

Revision ID: c8f1e3a5d7b9
Revises: b4e7d2a9c6f3
Create Date: 2026-12-21 10:00:00.000000

The public site's waiting list (frontend-public/src/config/waitingList.json) keeps a sign-up in ``disease_alert_subscriptions`` with no disease: the same double opt-in, the same confirm and unsubscribe links, and no disease alert can reach it, because alerts are sent per disease. Two changes, nothing removed and no row touched: ``disease_slug`` may be NULL, and an address can be on the waiting list only once (the unique pair with the disease does not cover a NULL).

The confirmed addresses: ``SELECT email, confirmed_at FROM disease_alert_subscriptions WHERE disease_slug IS NULL AND status = 'confirmed' ORDER BY confirmed_at;``

Downgrade deletes the waiting-list rows, since the column cannot be NOT NULL while they exist.

Deploy note: ``export DB_URL`` before ``alembic upgrade head``.
"""
from collections.abc import Sequence
from typing import Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c8f1e3a5d7b9"
down_revision: Union[str, None] = "b4e7d2a9c6f3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "disease_alert_subscriptions"
INDEX = "uq_disease_alert_sub_waiting_list_email"


def upgrade() -> None:
    op.alter_column(TABLE, "disease_slug", existing_type=sa.Text(), nullable=True)
    op.create_index(INDEX, TABLE, ["email"], unique=True, postgresql_where=sa.text("disease_slug IS NULL"))


def downgrade() -> None:
    op.drop_index(INDEX, table_name=TABLE)
    op.execute(f"DELETE FROM {TABLE} WHERE disease_slug IS NULL")
    op.alter_column(TABLE, "disease_slug", existing_type=sa.Text(), nullable=False)
