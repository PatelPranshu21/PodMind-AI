"""Add user_episode_recommendations table

Revision ID: 0005_add_recommendations
Revises: 0004_add_intelligence
Create Date: 2026-12-09 13:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0005_add_recommendations"
down_revision: Union[str, None] = "0004_add_intelligence"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_episode_recommendations",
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
        sa.Column("relevance_score", sa.Float(), nullable=False),
        sa.Column("matched_interests", sa.JSON(), nullable=False),
        sa.Column("matched_topics", sa.JSON(), nullable=False),
        sa.Column("recommendation_reason", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="recommended"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint(
            "user_id",
            "episode_id",
            name="uq_user_episode_recommendations_user_ep",
        ),
    )
    op.create_index(
        "ix_user_episode_recommendations_user_id",
        "user_episode_recommendations",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_user_episode_recommendations_episode_id",
        "user_episode_recommendations",
        ["episode_id"],
        unique=False,
    )
    op.create_index(
        "ix_user_episode_recommendations_relevance_score",
        "user_episode_recommendations",
        ["relevance_score"],
        unique=False,
    )
    op.create_index(
        "ix_user_episode_recommendations_status",
        "user_episode_recommendations",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_user_episode_recommendations_status", table_name="user_episode_recommendations")
    op.drop_index("ix_user_episode_recommendations_relevance_score", table_name="user_episode_recommendations")
    op.drop_index("ix_user_episode_recommendations_episode_id", table_name="user_episode_recommendations")
    op.drop_index("ix_user_episode_recommendations_user_id", table_name="user_episode_recommendations")
    op.drop_table("user_episode_recommendations")
