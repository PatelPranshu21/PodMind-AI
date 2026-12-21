from datetime import datetime
import uuid

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class UserClipWatch(TimestampMixin, Base):
    """Per-user watched-clip progress and completion record."""

    __tablename__ = "user_clip_watches"
    __table_args__ = (
        UniqueConstraint("user_id", "clip_key", name="uq_user_clip_watch_user_clip"),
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
    start_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    end_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    clip_key: Mapped[str] = mapped_column(String(128), nullable=False)
    played_seconds: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    progress_ratio: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    is_watched: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    watched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
