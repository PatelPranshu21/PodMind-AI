"""Add email_digest_delivery_items table for per-user new-content-only digest deduplication.

Revision ID: 0012_add_email_digest_delivery_items
Revises: 0011_add_refresh_tokens
Create Date: 2026-12-16
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0012_digest_delivery_items"
down_revision = "0011_add_refresh_tokens"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "email_digest_delivery_items",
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
        sa.Column(
            "outbox_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("email_outbox.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("content_type", sa.String(length=16), nullable=False, server_default="episode"),
        sa.Column("dedup_key", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="reserved"),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.UniqueConstraint("user_id", "dedup_key", name="uq_email_digest_delivery_user_dedup"),
    )
    op.create_index("ix_email_digest_delivery_items_user_id", "email_digest_delivery_items", ["user_id"])
    op.create_index("ix_email_digest_delivery_items_episode_id", "email_digest_delivery_items", ["episode_id"])
    op.create_index("ix_email_digest_delivery_items_outbox_id", "email_digest_delivery_items", ["outbox_id"])
    op.create_index("ix_email_digest_delivery_items_status", "email_digest_delivery_items", ["status"])


def downgrade() -> None:
    op.drop_table("email_digest_delivery_items")
