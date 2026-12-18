import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.channel import Channel
    from app.models.user import User


class PodcastFeed(TimestampMixin, Base):
    __tablename__ = "podcast_feeds"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    feed_url: Mapped[str] = mapped_column(
        String(1024), unique=True, index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False)

    followers: Mapped[list["UserPodcastFeed"]] = relationship(
        "UserPodcastFeed",
        back_populates="feed",
        cascade="all, delete-orphan",
    )
    episodes: Mapped[list["Episode"]] = relationship(
        "Episode",
        back_populates="feed",
        cascade="all, delete-orphan",
    )


class UserPodcastFeed(TimestampMixin, Base):
    __tablename__ = "user_podcast_feeds"
    __table_args__ = (
        UniqueConstraint("user_id", "feed_id", name="uq_user_podcast_feeds_user_feed"),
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
    feed_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("podcast_feeds.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )

    user: Mapped["User"] = relationship("User", back_populates="followed_feeds")
    feed: Mapped["PodcastFeed"] = relationship("PodcastFeed", back_populates="followers")


class Episode(TimestampMixin, Base):
    __tablename__ = "episodes"
    __table_args__ = (
        UniqueConstraint(
            "source_type", "external_id", name="uq_episodes_source_external_id"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source_type: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    external_id: Mapped[str] = mapped_column(String(512), nullable=False)
    channel_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("channels.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    feed_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("podcast_feeds.id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    thumbnail_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True, nullable=True
    )
    media_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    transcript_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)

    channel: Mapped["Channel | None"] = relationship("Channel")
    feed: Mapped["PodcastFeed | None"] = relationship(
        "PodcastFeed", back_populates="episodes"
    )
    processing_job: Mapped["ProcessingJob | None"] = relationship(
        "ProcessingJob",
        back_populates="episode",
        uselist=False,
        cascade="all, delete-orphan",
    )
    transcript: Mapped["EpisodeTranscript | None"] = relationship(
        "EpisodeTranscript",
        back_populates="episode",
        uselist=False,
        cascade="all, delete-orphan",
    )
    analysis: Mapped["EpisodeAnalysis | None"] = relationship(
        "EpisodeAnalysis",
        back_populates="episode",
        uselist=False,
        cascade="all, delete-orphan",
    )
    highlights: Mapped[list["EpisodeHighlight"]] = relationship(
        "EpisodeHighlight",
        back_populates="episode",
        cascade="all, delete-orphan",
    )


class ProcessingJob(TimestampMixin, Base):
    __tablename__ = "processing_jobs"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    episode_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("episodes.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(32), default="discovered", index=True, nullable=False
    )
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    episode: Mapped["Episode"] = relationship(
        "Episode", back_populates="processing_job"
    )
