import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.discovery import Episode


class EpisodeTranscript(TimestampMixin, Base):
    __tablename__ = "episode_transcripts"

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
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    language: Mapped[str | None] = mapped_column(String(16), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    has_timestamps: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    transcript_duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    coverage_percentage: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_partial: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    episode: Mapped["Episode"] = relationship("Episode", back_populates="transcript")
    segments: Mapped[list["TranscriptSegment"]] = relationship(
        "TranscriptSegment",
        back_populates="transcript",
        cascade="all, delete-orphan",
        order_by="TranscriptSegment.segment_index",
    )


class TranscriptSegment(TimestampMixin, Base):
    __tablename__ = "transcript_segments"
    __table_args__ = (
        UniqueConstraint("transcript_id", "segment_index", name="uq_transcript_segments_idx"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    transcript_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("episode_transcripts.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    segment_index: Mapped[int] = mapped_column(Integer, nullable=False)
    start_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    transcript: Mapped["EpisodeTranscript"] = relationship(
        "EpisodeTranscript", back_populates="segments"
    )


class EpisodeAnalysis(TimestampMixin, Base):
    __tablename__ = "episode_analyses"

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
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    main_topics: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    key_takeaways: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    useful_facts: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    entities: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    topic_tags: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)

    episode: Mapped["Episode"] = relationship("Episode", back_populates="analysis")
    highlights: Mapped[list["EpisodeHighlight"]] = relationship(
        "EpisodeHighlight",
        back_populates="analysis",
        cascade="all, delete-orphan",
    )


class EpisodeHighlight(TimestampMixin, Base):
    __tablename__ = "episode_highlights"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    episode_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("episodes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    analysis_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("episode_analyses.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    start_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    key_takeaway: Mapped[str] = mapped_column(Text, nullable=False)
    topic: Mapped[str] = mapped_column(String(120), nullable=False)
    supporting_text: Mapped[str] = mapped_column(Text, nullable=False)

    episode: Mapped["Episode"] = relationship("Episode", back_populates="highlights")
    analysis: Mapped["EpisodeAnalysis"] = relationship(
        "EpisodeAnalysis", back_populates="highlights"
    )
