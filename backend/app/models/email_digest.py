from datetime import datetime
import secrets
import uuid

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


def _generate_unsubscribe_token() -> str:
    return secrets.token_urlsafe(32)


class EmailDigestPreference(TimestampMixin, Base):
    __tablename__ = "email_digest_preferences"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    frequency: Mapped[str] = mapped_column(String(16), default="daily", nullable=False)
    delivery_time: Mapped[str] = mapped_column(String(5), default="08:00", nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", nullable=False)
    weekly_day: Mapped[str] = mapped_column(String(16), default="monday", nullable=False)
    max_recommendations: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    minimum_relevance_score: Mapped[float] = mapped_column(Float, default=50.0, nullable=False)
    unsubscribe_token: Mapped[str] = mapped_column(
        String(128),
        unique=True,
        index=True,
        default=_generate_unsubscribe_token,
        nullable=False,
    )


class EmailDigestHistory(TimestampMixin, Base):
    __tablename__ = "email_digest_history"
    __table_args__ = (
        UniqueConstraint("user_id", "period_key", name="uq_email_digest_history_user_period"),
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
    period_key: Mapped[str] = mapped_column(String(64), nullable=False)
    scheduled_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    frequency: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True, nullable=False)
    recipient_email: Mapped[str] = mapped_column(String(255), nullable=False)
    recommendation_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    provider_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    outbox_entry: Mapped["EmailOutbox | None"] = relationship(
        "EmailOutbox",
        back_populates="digest_history",
        uselist=False,
        cascade="all, delete-orphan",
    )


class EmailOutbox(TimestampMixin, Base):
    __tablename__ = "email_outbox"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    digest_history_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("email_digest_history.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    recipient_email: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    html_body: Mapped[str] = mapped_column(Text, nullable=False)
    text_body: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", index=True, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    next_retry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True, nullable=True
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    digest_history: Mapped["EmailDigestHistory"] = relationship(
        "EmailDigestHistory", back_populates="outbox_entry"
    )
    delivery_items: Mapped[list["EmailDigestDeliveryItem"]] = relationship(
        "EmailDigestDeliveryItem",
        back_populates="outbox",
        cascade="all, delete-orphan",
    )


class EmailDigestDeliveryItem(TimestampMixin, Base):
    """Per-user delivery ledger preventing duplicate episode/clip digest emails."""

    __tablename__ = "email_digest_delivery_items"
    __table_args__ = (
        UniqueConstraint("user_id", "dedup_key", name="uq_email_digest_delivery_user_dedup"),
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
    outbox_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("email_outbox.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    content_type: Mapped[str] = mapped_column(String(16), default="episode", nullable=False)
    dedup_key: Mapped[str] = mapped_column(String(128), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="reserved", index=True, nullable=False)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    outbox: Mapped["EmailOutbox"] = relationship(
        "EmailOutbox", back_populates="delivery_items"
    )
