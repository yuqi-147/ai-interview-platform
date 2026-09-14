"""add secure report shares

Revision ID: a2d83f4c91b7
Revises: f3c8a91d2e74
"""

import sqlalchemy as sa
from alembic import op

revision: str = "a2d83f4c91b7"
down_revision: str | None = "f3c8a91d2e74"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    if "report_shares" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "report_shares",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("interview_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("token_prefix", sa.String(length=10), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("show_competency_scores", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("show_strengths", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("show_improvement_plan", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("view_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_viewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["interview_id"], ["interviews.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index("ix_report_shares_interview_id", "report_shares", ["interview_id"])
    op.create_index("ix_report_shares_user_id", "report_shares", ["user_id"])
    op.create_index("ix_report_shares_token_hash", "report_shares", ["token_hash"], unique=True)
    op.create_index("ix_report_shares_expires_at", "report_shares", ["expires_at"])
    op.create_index("ix_report_shares_is_active", "report_shares", ["is_active"])


def downgrade() -> None:
    op.drop_table("report_shares")
