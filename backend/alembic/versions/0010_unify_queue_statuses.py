"""Migrate existing pending processing_jobs to discovered and update default

Revision ID: 0010_unify_queue_statuses
Revises: 0009_add_transcript_meta
Create Date: 2026-12-14 09:45:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0010_unify_queue_statuses"
down_revision: Union[str, None] = "0009_add_transcript_meta"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        "UPDATE processing_jobs SET status = 'discovered' WHERE status = 'pending'"
    )
    op.alter_column(
        "processing_jobs",
        "status",
        existing_type=sa.String(length=32),
        server_default="discovered",
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "processing_jobs",
        "status",
        existing_type=sa.String(length=32),
        server_default="pending",
        existing_nullable=False,
    )
    op.execute(
        "UPDATE processing_jobs SET status = 'pending' WHERE status IN ('discovered', 'queued')"
    )
