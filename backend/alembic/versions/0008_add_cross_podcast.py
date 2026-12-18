"""Add cross_podcast_conversations, cross_podcast_messages, and cross_podcast_citations tables

Revision ID: 0008_add_cross_podcast
Revises: 0007_add_podcast_chat
Create Date: 2026-12-09 14:15:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0008_add_cross_podcast"
down_revision: Union[str, None] = "0007_add_podcast_chat"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "cross_podcast_conversations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=200), nullable=False, server_default="Cross-Podcast Search"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_cross_podcast_conversations_user_id", "cross_podcast_conversations", ["user_id"], unique=False)

    op.create_table(
        "cross_podcast_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("cross_podcast_conversations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("structured_data", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_cross_podcast_messages_conversation_id", "cross_podcast_messages", ["conversation_id"], unique=False)

    op.create_table(
        "cross_podcast_citations",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "message_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("cross_podcast_messages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "transcript_segment_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("transcript_segments.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "episode_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("episodes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("start_time", sa.Float(), nullable=True),
        sa.Column("end_time", sa.Float(), nullable=True),
        sa.Column("relevance_score", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("message_id", "transcript_segment_id", name="uq_cross_citations_msg_seg"),
    )
    op.create_index("ix_cross_podcast_citations_message_id", "cross_podcast_citations", ["message_id"], unique=False)
    op.create_index("ix_cross_podcast_citations_transcript_segment_id", "cross_podcast_citations", ["transcript_segment_id"], unique=False)
    op.create_index("ix_cross_podcast_citations_episode_id", "cross_podcast_citations", ["episode_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_cross_podcast_citations_episode_id", table_name="cross_podcast_citations")
    op.drop_index("ix_cross_podcast_citations_transcript_segment_id", table_name="cross_podcast_citations")
    op.drop_index("ix_cross_podcast_citations_message_id", table_name="cross_podcast_citations")
    op.drop_table("cross_podcast_citations")

    op.drop_index("ix_cross_podcast_messages_conversation_id", table_name="cross_podcast_messages")
    op.drop_table("cross_podcast_messages")

    op.drop_index("ix_cross_podcast_conversations_user_id", table_name="cross_podcast_conversations")
    op.drop_table("cross_podcast_conversations")
