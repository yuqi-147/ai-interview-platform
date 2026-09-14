"""添加题库及面试题库来源字段。"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7f2d6a41c90"
down_revision: str | None = "e4a9c3d7f2b6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "question_bank_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("interviewer_profile_code", sa.String(length=50), nullable=False),
        sa.Column("target_role", sa.String(length=100), nullable=False),
        sa.Column("difficulty", sa.String(length=20), nullable=False),
        sa.Column("question_type", sa.String(length=32), nullable=False),
        sa.Column("competency", sa.String(length=100), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("answer_outline", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index(
        op.f("ix_question_bank_items_interviewer_profile_code"),
        "question_bank_items",
        ["interviewer_profile_code"],
        unique=False,
    )
    op.create_index(
        op.f("ix_question_bank_items_difficulty"),
        "question_bank_items",
        ["difficulty"],
        unique=False,
    )
    op.create_index(
        op.f("ix_question_bank_items_question_type"),
        "question_bank_items",
        ["question_type"],
        unique=False,
    )
    op.create_index(
        op.f("ix_question_bank_items_is_active"),
        "question_bank_items",
        ["is_active"],
        unique=False,
    )
    with op.batch_alter_table("interviews") as batch_op:
        batch_op.add_column(sa.Column("question_bank_item_id", sa.Integer(), nullable=True))
        batch_op.create_index(
            op.f("ix_interviews_question_bank_item_id"),
            ["question_bank_item_id"],
            unique=False,
        )
        batch_op.create_foreign_key(
            "fk_interviews_question_bank_item_id",
            "question_bank_items",
            ["question_bank_item_id"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("interviews") as batch_op:
        batch_op.drop_constraint("fk_interviews_question_bank_item_id", type_="foreignkey")
        batch_op.drop_index(op.f("ix_interviews_question_bank_item_id"))
        batch_op.drop_column("question_bank_item_id")
    op.drop_index(op.f("ix_question_bank_items_is_active"), table_name="question_bank_items")
    op.drop_index(op.f("ix_question_bank_items_question_type"), table_name="question_bank_items")
    op.drop_index(op.f("ix_question_bank_items_difficulty"), table_name="question_bank_items")
    op.drop_index(
        op.f("ix_question_bank_items_interviewer_profile_code"),
        table_name="question_bank_items",
    )
    op.drop_table("question_bank_items")
