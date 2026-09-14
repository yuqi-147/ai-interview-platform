"""add question bank management fields

Revision ID: c4f19e72a6d8
Revises: a2d83f4c91b7
"""

import sqlalchemy as sa
from alembic import op

revision: str = "c4f19e72a6d8"
down_revision: str | None = "a2d83f4c91b7"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    columns = {
        column["name"]
        for column in sa.inspect(op.get_bind()).get_columns("question_bank_items")
    }
    with op.batch_alter_table("question_bank_items") as batch_op:
        if "source" not in columns:
            batch_op.add_column(
                sa.Column("source", sa.String(length=20), nullable=False, server_default="manual")
            )
        if "review_status" not in columns:
            batch_op.add_column(
                sa.Column(
                    "review_status",
                    sa.String(length=20),
                    nullable=False,
                    server_default="approved",
                )
            )
        if "updated_at" not in columns:
            batch_op.add_column(
                sa.Column(
                    "updated_at",
                    sa.DateTime(timezone=True),
                    nullable=False,
                    server_default=sa.func.now(),
                )
            )
    indexes = {
        index["name"]
        for index in sa.inspect(op.get_bind()).get_indexes("question_bank_items")
    }
    if "ix_question_bank_items_source" not in indexes:
        op.create_index("ix_question_bank_items_source", "question_bank_items", ["source"])
    if "ix_question_bank_items_review_status" not in indexes:
        op.create_index(
            "ix_question_bank_items_review_status", "question_bank_items", ["review_status"]
        )


def downgrade() -> None:
    op.drop_index("ix_question_bank_items_review_status", table_name="question_bank_items")
    op.drop_index("ix_question_bank_items_source", table_name="question_bank_items")
    with op.batch_alter_table("question_bank_items") as batch_op:
        batch_op.drop_column("updated_at")
        batch_op.drop_column("review_status")
        batch_op.drop_column("source")
