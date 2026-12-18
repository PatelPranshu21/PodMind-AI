"""Add podcast_conversations, podcast_chat_messages, and podcast_chat_citations tables

Revision ID: 0007_add_podcast_chat
Revises: 0006_add_email_digest
Create Date: 2026-12-09 13:45:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0007_add_podcast_chat"
down_revision: Union[str, None] = "0006_add_email_digest"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "podcast_conversations",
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
        sa.Column("title", sa.String(length=200), nullable=False, server_default="New Conversation"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_podcast_conversations_user_id", "podcast_conversations", ["user_id"], unique=False)
    op.create_index("ix_podcast_conversations_episode_id", "podcast_conversations", ["episode_id"], unique=False)

    op.create_table(
        "podcast_chat_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("podcast_conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_podcast_chat_messages_conversation_id", "podcast_chat_messages", ["conversation_id"], unique=False)

    op.create_table(
        "podcast_chat_citations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("podcast_chat_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "transcript_segment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("transcript_segments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("start_time", sa.Float(), nullable=True),
        sa.Column("end_time", sa.Float(), nullable=True),
        sa.Column("relevance_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("message_id", "transcript_segment_id", name="uq_chat_citations_msg_seg"),
    )
    op.create_index("ix_podcast_chat_citations_message_id", "podcast_chat_citations", ["message_id"], unique=False)
    op.create_index("ix_podcast_chat_citations_transcript_segment_id", "podcast_chat_citations", ["transcript_segment_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_podcast_chat_citations_transcript_segment_id", table_name="podcast_chat_citations")
    op.drop_index("ix_podcast_chat_citations_message_id", table_name="podcast_chat_citations")
    op.drop_table("podcast_chat_citations")

    op.drop_index("ix_podcast_chat_messages_conversation_id", table_name="podcast_chat_messages")
    op.drop_table("podcast_chat_messages")

    op.drop_index("ix_podcast_conversations_episode_id", table_name="podcast_conversations")
    op.drop_index("ix_podcast_conversations_user_id", table_name="podcast_conversations")
    op.drop_table("podcast_conversations")
