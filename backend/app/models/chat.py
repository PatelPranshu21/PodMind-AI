import uuid
from typing import TYPE_CHECKING

from sqlalchemy import Float, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.discovery import Episode
    from app.models.intelligence import TranscriptSegment


class PodcastConversation(TimestampMixin, Base):
    __tablename__ = "podcast_conversations"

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
    title: Mapped[str] = mapped_column(String(200), default="New Conversation", nullable=False)

    episode: Mapped["Episode"] = relationship("Episode")
    messages: Mapped[list["PodcastChatMessage"]] = relationship(
        "PodcastChatMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="PodcastChatMessage.created_at",
    )


class PodcastChatMessage(TimestampMixin, Base):
    __tablename__ = "podcast_chat_messages"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    conversation_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("podcast_conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)

    conversation: Mapped["PodcastConversation"] = relationship(
        "PodcastConversation", back_populates="messages"
    )
    citations: Mapped[list["PodcastChatCitation"]] = relationship(
        "PodcastChatCitation",
        back_populates="message",
        cascade="all, delete-orphan",
    )


class PodcastChatCitation(TimestampMixin, Base):
    __tablename__ = "podcast_chat_citations"
    __table_args__ = (
        UniqueConstraint(
            "message_id",
            "transcript_segment_id",
            name="uq_chat_citations_msg_seg",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    message_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("podcast_chat_messages.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    transcript_segment_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("transcript_segments.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    start_time: Mapped[float | None] = mapped_column(Float, nullable=True)
    end_time: Mapped[float | None] = mapped_column(Float, nullable=True)
    relevance_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)

    message: Mapped["PodcastChatMessage"] = relationship(
        "PodcastChatMessage", back_populates="citations"
    )
    segment: Mapped["TranscriptSegment"] = relationship("TranscriptSegment")
