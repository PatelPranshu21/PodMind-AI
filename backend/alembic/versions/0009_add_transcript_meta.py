"""Add transcript_url to episodes and coverage metadata to episode_transcripts

Revision ID: 0009_add_transcript_meta
Revises: 0008_add_cross_podcast
Create Date: 2026-12-14 08:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0009_add_transcript_meta"
down_revision: Union[str, None] = "0008_add_cross_podcast"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("episodes", sa.Column("transcript_url", sa.String(length=1024), nullable=True))
    op.add_column(
        "episode_transcripts",
        sa.Column("transcript_duration_seconds", sa.Float(), nullable=True),
    )
    op.add_column(
        "episode_transcripts",
        sa.Column("coverage_percentage", sa.Float(), nullable=True),
    )
    op.add_column(
        "episode_transcripts",
        sa.Column("is_partial", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )


def downgrade() -> None:
    op.drop_column("episode_transcripts", "is_partial")
    op.drop_column("episode_transcripts", "coverage_percentage")
    op.drop_column("episode_transcripts", "transcript_duration_seconds")
    op.drop_column("episodes", "transcript_url")
