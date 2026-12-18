import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Float, ForeignKey, JSON, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.discovery import Episode
    from app.models.user import User


class UserEpisodeRecommendation(TimestampMixin, Base):
    __tablename__ = "user_episode_recommendations"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "episode_id",
            name="uq_user_episode_recommendations_user_ep",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    episode_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("episodes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    relevance_score: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    matched_interests: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    matched_topics: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    recommendation_reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), default="recommended", index=True, nullable=False
    )

    user: Mapped["User"] = relationship("User")
    episode: Mapped["Episode"] = relationship("Episode")
