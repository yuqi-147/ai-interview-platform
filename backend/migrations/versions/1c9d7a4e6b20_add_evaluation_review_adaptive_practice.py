"""add evaluation review, adaptive difficulty and wrong-question practice

Revision ID: 1c9d7a4e6b20
Revises: fa7b3c91d2e5
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "1c9d7a4e6b20"
down_revision: str | None = "fa7b3c91d2e5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("interview_questions") as batch_op:
        batch_op.add_column(
            sa.Column(
                "difficulty", sa.String(length=20), nullable=False, server_default="middle"
            )
        )
        batch_op.add_column(sa.Column("source_question_id", sa.Integer(), nullable=True))
        batch_op.create_index("ix_interview_questions_source_question_id", ["source_question_id"])
        batch_op.create_foreign_key(
            "fk_interview_questions_source_question_id",
            "interview_questions",
            ["source_question_id"],
            ["id"],
            ondelete="SET NULL",
        )
    op.execute(
        "UPDATE interview_questions SET difficulty = "
        "(SELECT interviews.difficulty FROM interviews "
        "WHERE interviews.id = interview_questions.interview_id)"
    )

    with op.batch_alter_table("interview_answers") as batch_op:
        batch_op.add_column(sa.Column("initial_score", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("initial_feedback", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "review_status",
                sa.String(length=32),
                nullable=False,
                server_default="not_required",
            )
        )
        batch_op.add_column(sa.Column("review_score", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("review_feedback", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("review_reason", sa.String(length=64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("interview_answers") as batch_op:
        batch_op.drop_column("review_reason")
        batch_op.drop_column("review_feedback")
        batch_op.drop_column("review_score")
        batch_op.drop_column("review_status")
        batch_op.drop_column("initial_feedback")
        batch_op.drop_column("initial_score")
    with op.batch_alter_table("interview_questions") as batch_op:
        batch_op.drop_constraint(
            "fk_interview_questions_source_question_id", type_="foreignkey"
        )
        batch_op.drop_index("ix_interview_questions_source_question_id")
        batch_op.drop_column("source_question_id")
        batch_op.drop_column("difficulty")
