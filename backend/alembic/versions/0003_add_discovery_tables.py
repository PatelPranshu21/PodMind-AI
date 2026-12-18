"""Add podcast_feeds, user_podcast_feeds, episodes, and processing_jobs tables

Revision ID: 0003_add_discovery
Revises: 0002_add_channels
Create Date: 2026-12-09 06:30:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_add_discovery"
down_revision: Union[str, None] = "0002_add_channels"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "podcast_feeds",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("feed_url", sa.String(length=1024), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("image_url", sa.String(length=1024), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_podcast_feeds_feed_url", "podcast_feeds", ["feed_url"], unique=True)

    op.create_table(
        "user_podcast_feeds",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "feed_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("podcast_feeds.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "feed_id", name="uq_user_podcast_feeds_user_feed"),
    )
    op.create_index("ix_user_podcast_feeds_user_id", "user_podcast_feeds", ["user_id"], unique=False)
    op.create_index("ix_user_podcast_feeds_feed_id", "user_podcast_feeds", ["feed_id"], unique=False)

    op.create_table(
        "episodes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("source_type", sa.String(length=16), nullable=False),
        sa.Column("external_id", sa.String(length=512), nullable=False),
        sa.Column(
            "channel_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("channels.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column(
            "feed_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("podcast_feeds.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("thumbnail_url", sa.String(length=1024), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("media_url", sa.String(length=1024), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("source_type", "external_id", name="uq_episodes_source_external_id"),
    )
    op.create_index("ix_episodes_source_type", "episodes", ["source_type"], unique=False)
    op.create_index("ix_episodes_channel_id", "episodes", ["channel_id"], unique=False)
    op.create_index("ix_episodes_feed_id", "episodes", ["feed_id"], unique=False)
    op.create_index("ix_episodes_published_at", "episodes", ["published_at"], unique=False)

    op.create_table(
        "processing_jobs",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "episode_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("episodes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_processing_jobs_episode_id", "processing_jobs", ["episode_id"], unique=True)
    op.create_index("ix_processing_jobs_status", "processing_jobs", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_processing_jobs_status", table_name="processing_jobs")
    op.drop_index("ix_processing_jobs_episode_id", table_name="processing_jobs")
    op.drop_table("processing_jobs")

    op.drop_index("ix_episodes_published_at", table_name="episodes")
    op.drop_index("ix_episodes_feed_id", table_name="episodes")
    op.drop_index("ix_episodes_channel_id", table_name="episodes")
    op.drop_index("ix_episodes_source_type", table_name="episodes")
    op.drop_table("episodes")

    op.drop_index("ix_user_podcast_feeds_feed_id", table_name="user_podcast_feeds")
    op.drop_index("ix_user_podcast_feeds_user_id", table_name="user_podcast_feeds")
    op.drop_table("user_podcast_feeds")

    op.drop_index("ix_podcast_feeds_feed_url", table_name="podcast_feeds")
    op.drop_table("podcast_feeds")
