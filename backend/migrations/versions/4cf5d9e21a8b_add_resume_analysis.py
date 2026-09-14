"""为简历增加智能分析状态与结果字段。

功能：持久化用户主动触发的简历画像、建议和失败状态，兼容 SQLite 与 PostgreSQL。

Revision ID: 4cf5d9e21a8b
Revises: 8876ff0155dc
Create Date: 2026-08-24 09:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4cf5d9e21a8b"
down_revision: str | None = "8876ff0155dc"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """为已存在的简历记录添加默认的未分析状态和结果字段。"""

    with op.batch_alter_table("resumes") as batch_op:
        batch_op.add_column(
            sa.Column(
                "analysis_status",
                sa.String(length=32),
                nullable=False,
                server_default="not_requested",
            )
        )
        batch_op.add_column(sa.Column("analysis_json", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("analysis_error_message", sa.String(length=500), nullable=True)
        )


def downgrade() -> None:
    """移除简历智能分析字段；会删除已保存的分析结果。"""

    with op.batch_alter_table("resumes") as batch_op:
        batch_op.drop_column("analysis_error_message")
        batch_op.drop_column("analysis_json")
        batch_op.drop_column("analysis_status")
