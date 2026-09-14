"""add resume storage backend and OCR metadata

Revision ID: e7b4a92d1c60
Revises: d8e31f6a2b40
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e7b4a92d1c60"
down_revision: str | None = "d8e31f6a2b40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "resumes",
        sa.Column("storage_backend", sa.String(length=32), nullable=False, server_default="local"),
    )
    op.add_column(
        "resumes",
        sa.Column("parse_method", sa.String(length=32), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("resumes", "parse_method")
    op.drop_column("resumes", "storage_backend")
