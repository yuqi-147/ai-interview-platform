"""为面试会话增加累计有效时长字段。"""
from collections.abc import Sequence
import sqlalchemy as sa
from alembic import op
revision: str = "6a1e7c2d9f30"
down_revision: str | None = "4cf5d9e21a8b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
def upgrade() -> None:
    """增加累计有效秒数与当前运行起点。"""
    with op.batch_alter_table("interviews") as batch_op:
        batch_op.add_column(sa.Column("active_seconds", sa.Integer(), nullable=False, server_default="0"))
        batch_op.add_column(sa.Column("active_started_at", sa.DateTime(timezone=True), nullable=True))
def downgrade() -> None:
    """移除计时字段。"""
    with op.batch_alter_table("interviews") as batch_op:
        batch_op.drop_column("active_started_at")
        batch_op.drop_column("active_seconds")
