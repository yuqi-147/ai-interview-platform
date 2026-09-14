"""add outbox request correlation id

Revision ID: 6e8b2f4c9a31
Revises: 1c9d7a4e6b20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "6e8b2f4c9a31"
down_revision: str | None = "1c9d7a4e6b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("outbox_events") as batch_op:
        batch_op.add_column(sa.Column("correlation_id", sa.String(length=128), nullable=True))
        batch_op.create_index("ix_outbox_events_correlation_id", ["correlation_id"])


def downgrade() -> None:
    with op.batch_alter_table("outbox_events") as batch_op:
        batch_op.drop_index("ix_outbox_events_correlation_id")
        batch_op.drop_column("correlation_id")
