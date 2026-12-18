import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Float, ForeignKey, JSON, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.discovery import Episode
    from app.models.intelligence import TranscriptSegment


class CrossPodcastConversation(TimestampMixin, Base):
    __tablename__ = "cross_podcast_conversations"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), default="Cross-Podcast Search", nullable=False)

    messages: Mapped[list["CrossPodcastMessage"]] = relationship(
        "CrossPodcastMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="CrossPodcastMessage.created_at",
    )


class CrossPodcastMessage(TimestampMixin, Base):
    __tablename__ = "cross_podcast_messages"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cross_podcast_conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    structured_data: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    conversation: Mapped["CrossPodcastConversation"] = relationship(
        "CrossPodcastConversation", back_populates="messages"
    )
    citations: Mapped[list["CrossPodcastCitation"]] = relationship(
        "CrossPodcastCitation",
        back_populates="message",
        cascade="all, delete-orphan",
    )


class CrossPodcastCitation(TimestampMixin, Base):
    __tablename__ = "cross_podcast_citations"
    __table_args__ = (
        UniqueConstraint(
            "message_id",
            "transcript_segment_id",
            name="uq_cross_citations_msg_seg",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("cross_podcast_messages.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    transcript_segment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transcript_segments.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    episode_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("episodes.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    start_time: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_time: Mapped[float | None] = mapped_column(Float, nullable=True)
    relevance_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    message: Mapped["CrossPodcastMessage"] = relationship(
        "CrossPodcastMessage", back_populates="citations"
    )
    segment: Mapped["TranscriptSegment"] = relationship("TranscriptSegment")
    episode: Mapped["Episode"] = relationship("Episode")
