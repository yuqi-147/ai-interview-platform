"""add persistent interview tasks

Revision ID: d8e31f6a2b40
Revises: c4f19e72a6d8
"""

import sqlalchemy as sa
from alembic import op

revision: str = "d8e31f6a2b40"
down_revision: str | None = "c4f19e72a6d8"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "interview_tasks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("interview_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("task_type", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="queued"),
        sa.Column("idempotency_key", sa.String(length=100), nullable=False),
        sa.Column("celery_task_id", sa.String(length=50), nullable=True),
        sa.Column("input_payload", sa.JSON(), nullable=False),
        sa.Column("result_payload", sa.JSON(), nullable=True),
        sa.Column(
            "progress_message", sa.String(length=200), nullable=False, server_default="任务已进入队列"
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("attempt", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("max_attempts", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["interview_id"], ["interviews.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key"),
    )
    op.create_index("ix_interview_tasks_interview_id", "interview_tasks", ["interview_id"])
    op.create_index("ix_interview_tasks_user_id", "interview_tasks", ["user_id"])
    op.create_index("ix_interview_tasks_task_type", "interview_tasks", ["task_type"])
    op.create_index("ix_interview_tasks_status", "interview_tasks", ["status"])


def downgrade() -> None:
    op.drop_index("ix_interview_tasks_status", table_name="interview_tasks")
    op.drop_index("ix_interview_tasks_task_type", table_name="interview_tasks")
    op.drop_index("ix_interview_tasks_user_id", table_name="interview_tasks")
    op.drop_index("ix_interview_tasks_interview_id", table_name="interview_tasks")
    op.drop_table("interview_tasks")
