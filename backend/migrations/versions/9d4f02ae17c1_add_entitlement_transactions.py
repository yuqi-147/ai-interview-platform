"""添加权益变动审计流水。"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9d4f02ae17c1"
down_revision: str | None = "8c2b4f6d1e90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """建立权益余额变动的不可变流水表。"""

    op.create_table(
        "entitlement_transactions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("benefit_code", sa.String(length=64), nullable=False),
        sa.Column("delta_credits", sa.Integer(), nullable=False),
        sa.Column("balance_after", sa.Integer(), nullable=False),
        sa.Column("source_type", sa.String(length=32), nullable=False),
        sa.Column("source_ref", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_entitlement_transactions_user_id"),
        "entitlement_transactions",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_entitlement_transactions_source_ref"),
        "entitlement_transactions",
        ["source_ref"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_entitlement_transactions_source_ref"), table_name="entitlement_transactions")
    op.drop_index(op.f("ix_entitlement_transactions_user_id"), table_name="entitlement_transactions")
    op.drop_table("entitlement_transactions")
