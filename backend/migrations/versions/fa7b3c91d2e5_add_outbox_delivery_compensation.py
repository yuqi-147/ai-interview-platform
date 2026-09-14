"""add outbox delivery state and idempotent fulfillment

Revision ID: fa7b3c91d2e5
Revises: e7b4a92d1c60
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "fa7b3c91d2e5"
down_revision: str | None = "e7b4a92d1c60"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # SQLite 不能给已有表直接增加 CURRENT_TIMESTAMP 默认值列，也不能 ALTER
    # ADD CONSTRAINT；batch 模式会安全地复制数据后重建表，PostgreSQL 则保持常规变更。
    with op.batch_alter_table("outbox_events") as batch_op:
        batch_op.add_column(
            sa.Column(
                "available_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.text("CURRENT_TIMESTAMP"),
            )
        )
        batch_op.add_column(
            sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.create_index("ix_outbox_events_available_at", ["available_at"])
        batch_op.create_index(
            "ix_outbox_events_processing_started_at", ["processing_started_at"]
        )
    with op.batch_alter_table("entitlement_transactions") as batch_op:
        batch_op.create_unique_constraint(
            "uq_entitlement_transaction_source",
            ["user_id", "benefit_code", "source_type", "source_ref"],
        )


def downgrade() -> None:
    with op.batch_alter_table("entitlement_transactions") as batch_op:
        batch_op.drop_constraint("uq_entitlement_transaction_source", type_="unique")
    with op.batch_alter_table("outbox_events") as batch_op:
        batch_op.drop_index("ix_outbox_events_processing_started_at")
        batch_op.drop_index("ix_outbox_events_available_at")
        batch_op.drop_column("processing_started_at")
        batch_op.drop_column("available_at")
