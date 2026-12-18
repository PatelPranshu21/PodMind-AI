"""Add email_digest_preferences, email_digest_history, and email_outbox tables

Revision ID: 0006_add_email_digest
Revises: 0005_add_recommendations
Create Date: 2026-12-09 13:20:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0006_add_email_digest"
down_revision: Union[str, None] = "0005_add_recommendations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "email_digest_preferences",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("frequency", sa.String(length=16), nullable=False, server_default="daily"),
        sa.Column("delivery_time", sa.String(length=5), nullable=False, server_default="08:00"),
        sa.Column("timezone", sa.String(length=64), nullable=False, server_default="UTC"),
        sa.Column("weekly_day", sa.String(length=16), nullable=False, server_default="monday"),
        sa.Column("max_recommendations", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("minimum_relevance_score", sa.Float(), nullable=False, server_default="50.0"),
        sa.Column("unsubscribe_token", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_email_digest_preferences_user_id", "email_digest_preferences", ["user_id"], unique=True)
    op.create_index("ix_email_digest_preferences_unsubscribe_token", "email_digest_preferences", ["unsubscribe_token"], unique=True)

    op.create_table(
        "email_digest_history",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("period_key", sa.String(length=64), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("frequency", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("recipient_email", sa.String(length=255), nullable=False),
        sa.Column("recommendation_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("provider_message_id", sa.String(length=255), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("user_id", "period_key", name="uq_email_digest_history_user_period"),
    )
    op.create_index("ix_email_digest_history_user_id", "email_digest_history", ["user_id"], unique=False)
    op.create_index("ix_email_digest_history_status", "email_digest_history", ["status"], unique=False)

    op.create_table(
        "email_outbox",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "digest_history_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("email_digest_history.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("recipient_email", sa.String(length=255), nullable=False),
        sa.Column("subject", sa.String(length=300), nullable=False),
        sa.Column("html_body", sa.Text(), nullable=False),
        sa.Column("text_body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_email_outbox_user_id", "email_outbox", ["user_id"], unique=False)
    op.create_index("ix_email_outbox_digest_history_id", "email_outbox", ["digest_history_id"], unique=True)
    op.create_index("ix_email_outbox_status", "email_outbox", ["status"], unique=False)
    op.create_index("ix_email_outbox_next_retry_at", "email_outbox", ["next_retry_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_email_outbox_next_retry_at", table_name="email_outbox")
    op.drop_index("ix_email_outbox_status", table_name="email_outbox")
    op.drop_index("ix_email_outbox_digest_history_id", table_name="email_outbox")
    op.drop_index("ix_email_outbox_user_id", table_name="email_outbox")
    op.drop_table("email_outbox")

    op.drop_index("ix_email_digest_history_status", table_name="email_digest_history")
    op.drop_index("ix_email_digest_history_user_id", table_name="email_digest_history")
    op.drop_table("email_digest_history")

    op.drop_index("ix_email_digest_preferences_unsubscribe_token", table_name="email_digest_preferences")
    op.drop_index("ix_email_digest_preferences_user_id", table_name="email_digest_preferences")
    op.drop_table("email_digest_preferences")
