"""Add user_clip_watches table for persistent per-user watched-clip tracking.

Revision ID: 0013_add_user_clip_watches
Revises: 0012_digest_delivery_items
Create Date: 2026-12-21
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0013_add_user_clip_watches"
down_revision = "0012_digest_delivery_items"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_clip_watches",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "episode_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("episodes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("start_seconds", sa.Integer(), nullable=False),
        sa.Column("end_seconds", sa.Integer(), nullable=False),
        sa.Column("clip_key", sa.String(length=128), nullable=False),
        sa.Column("played_seconds", sa.Float(), nullable=False, server_default="0"),
        sa.Column("progress_ratio", sa.Float(), nullable=False, server_default="0"),
        sa.Column("is_watched", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("watched_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("user_id", "clip_key", name="uq_user_clip_watch_user_clip"),
    )
    op.create_index("ix_user_clip_watches_user_id", "user_clip_watches", ["user_id"])
    op.create_index("ix_user_clip_watches_episode_id", "user_clip_watches", ["episode_id"])
    op.create_index("ix_user_clip_watches_is_watched", "user_clip_watches", ["is_watched"])


def downgrade() -> None:
    op.drop_index("ix_user_clip_watches_is_watched", table_name="user_clip_watches")
    op.drop_index("ix_user_clip_watches_episode_id", table_name="user_clip_watches")
    op.drop_index("ix_user_clip_watches_user_id", table_name="user_clip_watches")
    op.drop_table("user_clip_watches")
