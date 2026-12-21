from datetime import datetime, timedelta, timezone
import threading
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import status
from sqlalchemy import and_, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.db.session import SessionLocal
from app.models.channel import UserChannel
from app.models.discovery import Episode, ProcessingJob, UserPodcastFeed
from app.models.email_digest import (
    EmailDigestDeliveryItem,
    EmailDigestHistory,
    EmailDigestPreference,
    EmailOutbox,
)
from app.models.intelligence import EpisodeAnalysis, EpisodeTranscript
from app.models.recommendation import UserEpisodeRecommendation
from app.models.user import User
from app.schemas.email_digest import (
    DigestPreviewData,
    EmailDigestHistoryRead,
    EmailDigestPreferenceRead,
    EmailDigestPreferenceUpdate,
    EmailHistoryData,
)
from app.services.clip_watch_service import clip_watch_service
from app.services.email_provider import EmailDeliveryError, email_provider
from app.services.email_templates import render_digest_email
from app.services.recommendation_service import recommendation_service

WEEKDAY_TO_INT = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


class EmailDigestService:
    def __init__(self) -> None:
        self._schedule_lock = threading.Lock()
        self._test_cooldowns: dict[UUID, datetime] = {}

    def get_or_create_preference(self, db: Session, user: User) -> EmailDigestPreference:
        pref = db.scalar(
            select(EmailDigestPreference).where(EmailDigestPreference.user_id == user.id)
        )
        if pref is None:
            pref = EmailDigestPreference(user_id=user.id)
            db.add(pref)
            db.commit()
            db.refresh(pref)
        return pref

    def to_preference_read(self, pref: EmailDigestPreference) -> EmailDigestPreferenceRead:
        settings = get_settings()
        return EmailDigestPreferenceRead(
            id=pref.id,
            enabled=pref.enabled,
            frequency=pref.frequency,
            delivery_time=pref.delivery_time,
            timezone=pref.timezone,
            weekly_day=pref.weekly_day,
            max_recommendations=pref.max_recommendations,
            minimum_relevance_score=pref.minimum_relevance_score,
            email_delivery_configured=email_provider.is_configured(),
            email_enabled_globally=settings.EMAIL_ENABLED,
            updated_at=pref.updated_at,
        )

    def update_preference(
        self, db: Session, user: User, payload: EmailDigestPreferenceUpdate
    ) -> EmailDigestPreferenceRead:
        pref = self.get_or_create_preference(db, user)
        pref.enabled = payload.enabled
        pref.frequency = payload.frequency
        pref.delivery_time = payload.delivery_time
        pref.timezone = payload.timezone
        pref.weekly_day = payload.weekly_day
        pref.max_recommendations = payload.max_recommendations
        pref.minimum_relevance_score = payload.minimum_relevance_score
        db.commit()
        db.refresh(pref)
        return self.to_preference_read(pref)

    def unsubscribe_by_token(self, db: Session, token: str) -> None:
        pref = db.scalar(
            select(EmailDigestPreference).where(
                EmailDigestPreference.unsubscribe_token == token.strip()
            )
        )
        if pref is None:
            raise AppException(
                message="Invalid or expired unsubscribe token.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="INVALID_UNSUBSCRIBE_TOKEN",
            )
        pref.enabled = False
        db.commit()

    @staticmethod
    def _clip_dedup_key(episode_id: UUID, start_seconds: float, end_seconds: float) -> str:
        return f"clip:{episode_id}:{int(start_seconds)}:{int(end_seconds)}"

    @staticmethod
    def _get_active_subscription_maps(
        db: Session, user_id: UUID
    ) -> tuple[dict[UUID, datetime], dict[UUID, datetime]]:
        """Return ({channel_id: followed_at}, {feed_id: followed_at}) for the user's active subscriptions."""
        ch_rows = db.execute(
            select(UserChannel.channel_id, UserChannel.created_at).where(
                UserChannel.user_id == user_id
            )
        ).all()
        feed_rows = db.execute(
            select(UserPodcastFeed.feed_id, UserPodcastFeed.created_at).where(
                UserPodcastFeed.user_id == user_id
            )
        ).all()
        return (
            {cid: ts for cid, ts in ch_rows},
            {fid: ts for fid, ts in feed_rows},
        )

    def get_eligible_recommendations(
        self, db: Session, user: User, pref: EmailDigestPreference
    ):
        # 1. Restrict strictly to episodes from the user's currently followed sources,
        #    prospectively from each subscription's created_at timestamp.
        channel_map, feed_map = self._get_active_subscription_maps(db, user.id)
        source_conditions = []
        for cid, followed_at in channel_map.items():
            source_conditions.append(
                and_(
                    Episode.channel_id == cid,
                    or_(
                        Episode.created_at >= followed_at,
                        Episode.published_at >= followed_at,
                    ),
                )
            )
        for fid, followed_at in feed_map.items():
            source_conditions.append(
                and_(
                    Episode.feed_id == fid,
                    or_(
                        Episode.created_at >= followed_at,
                        Episode.published_at >= followed_at,
                    ),
                )
            )
        if not source_conditions:
            return []

        # 2. Exclude episodes already reserved or successfully delivered to this user
        already_sent_ep_ids = list(
            db.scalars(
                select(EmailDigestDeliveryItem.episode_id).where(
                    EmailDigestDeliveryItem.user_id == user.id,
                    EmailDigestDeliveryItem.content_type == "episode",
                    EmailDigestDeliveryItem.status.in_(["reserved", "delivered"]),
                )
            ).all()
        )

        where_clauses = [
            UserEpisodeRecommendation.user_id == user.id,
            UserEpisodeRecommendation.status != "dismissed",
            ProcessingJob.status.in_(["completed", "analysis_pending"]),
            or_(EpisodeAnalysis.id.is_not(None), EpisodeTranscript.id.is_not(None)),
            or_(*source_conditions),
        ]
        if already_sent_ep_ids:
            where_clauses.append(Episode.id.notin_(already_sent_ep_ids))

        stmt = (
            select(UserEpisodeRecommendation)
            .join(Episode, UserEpisodeRecommendation.episode_id == Episode.id)
            .join(ProcessingJob, ProcessingJob.episode_id == Episode.id)
            .outerjoin(EpisodeAnalysis, EpisodeAnalysis.episode_id == Episode.id)
            .outerjoin(EpisodeTranscript, EpisodeTranscript.episode_id == Episode.id)
            .options(
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.channel),
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.feed),
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.analysis),
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.highlights),
            )
            .where(*where_clauses)
            .order_by(
                UserEpisodeRecommendation.relevance_score.desc(),
                Episode.published_at.desc().nullslast(),
            )
            .limit(pref.max_recommendations)
        )
        rows = list(db.scalars(stmt).unique().all())
        return [recommendation_service._to_read(r) for r in rows]

    @classmethod
    def _get_clips_by_episode(cls, db: Session, user: User, recs):
        """Fetch recommendation-first clips grouped by episode_id, excluding already delivered clips."""
        rec_ep_ids = {r.episode_id for r in recs}
        if not rec_ep_ids:
            return {}
        delivered_clip_keys = set(
            db.scalars(
                select(EmailDigestDeliveryItem.dedup_key).where(
                    EmailDigestDeliveryItem.user_id == user.id,
                    EmailDigestDeliveryItem.content_type == "clip",
                    EmailDigestDeliveryItem.status.in_(["reserved", "delivered"]),
                )
            ).all()
        )
        watched_clip_keys = clip_watch_service.get_watched_clip_keys(db, user.id)
        excluded_clip_keys = delivered_clip_keys | watched_clip_keys
        clips_data = recommendation_service.get_personalized_clips(db, user, limit=30)
        grouped = {}
        for clip in clips_data.items:
            if clip.episode_id in rec_ep_ids:
                clip_key = cls._clip_dedup_key(
                    clip.episode_id, clip.start_seconds, clip.end_seconds
                )
                if clip_key in excluded_clip_keys:
                    continue
                bucket = grouped.setdefault(clip.episode_id, [])
                if len(bucket) < 3:
                    bucket.append(clip)
        return grouped

    def preview_digest(self, db: Session, user: User) -> DigestPreviewData:
        pref = self.get_or_create_preference(db, user)
        recs = self.get_eligible_recommendations(db, user, pref)
        clips_by_ep = self._get_clips_by_episode(db, user, recs)
        subject, html_body, text_body = render_digest_email(
            recipient_name=user.full_name,
            frequency=pref.frequency,
            recommendations=recs,
            unsubscribe_token=pref.unsubscribe_token,
            clips_by_episode=clips_by_ep,
        )
        return DigestPreviewData(
            subject=subject,
            recommendation_count=len(recs),
            html_body=html_body,
            text_body=text_body,
        )

    @staticmethod
    def is_due_for_delivery(
        pref: EmailDigestPreference, now_utc: datetime | None = None
    ) -> tuple[bool, str]:
        """Timezone- and DST-aware schedule check. Returns (is_due, period_key)."""
        if not pref.enabled:
            return False, ""
        now = now_utc or datetime.now(timezone.utc)
        tz = ZoneInfo(pref.timezone)
        local_now = now.astimezone(tz)

        hour_str, min_str = pref.delivery_time.split(":")
        target_hour, target_min = int(hour_str), int(min_str)
        past_time = (local_now.hour, local_now.minute) >= (target_hour, target_min)

        if pref.frequency == "daily":
            period_key = f"daily:{local_now.strftime('%Y-%m-%d')}"
            return past_time, period_key

        target_weekday = WEEKDAY_TO_INT.get(pref.weekly_day.lower(), 0)
        iso_year, iso_week, _ = local_now.isocalendar()
        period_key = f"weekly:{iso_year}-W{iso_week:02d}"
        is_due = local_now.weekday() == target_weekday and past_time
        return is_due, period_key

    def enqueue_digest_for_user(
        self,
        db: Session,
        user: User,
        pref: EmailDigestPreference,
        period_key: str,
        scheduled_at: datetime | None = None,
    ) -> EmailOutbox | None:
        """Create EmailDigestHistory + EmailOutbox atomically, preventing duplicate period sends."""
        recs = self.get_eligible_recommendations(db, user, pref)
        if not recs:
            return None

        clips_by_ep = self._get_clips_by_episode(db, user, recs)
        subject, html_body, text_body = render_digest_email(
            recipient_name=user.full_name,
            frequency=pref.frequency,
            recommendations=recs,
            unsubscribe_token=pref.unsubscribe_token,
            clips_by_episode=clips_by_ep,
        )

        now = scheduled_at or datetime.now(timezone.utc)
        history = EmailDigestHistory(
            user_id=user.id,
            period_key=period_key,
            scheduled_at=now,
            frequency=pref.frequency,
            status="pending",
            recipient_email=user.email,
            recommendation_count=len(recs),
        )
        try:
            with db.begin_nested():
                db.add(history)
                db.flush()
                outbox = EmailOutbox(
                    user_id=user.id,
                    digest_history_id=history.id,
                    recipient_email=user.email,
                    subject=subject,
                    html_body=html_body,
                    text_body=text_body,
                    status="pending",
                    retry_count=0,
                    next_retry_at=now,
                )
                db.add(outbox)
                db.flush()
                # Reserve each episode and clip atomically per user (clear any prior failed reservation first)
                for rec in recs:
                    dedup_key = f"episode:{rec.episode_id}"
                    db.execute(
                        delete(EmailDigestDeliveryItem).where(
                            EmailDigestDeliveryItem.user_id == user.id,
                            EmailDigestDeliveryItem.dedup_key == dedup_key,
                            EmailDigestDeliveryItem.status == "failed",
                        )
                    )
                    db.add(
                        EmailDigestDeliveryItem(
                            user_id=user.id,
                            episode_id=rec.episode_id,
                            outbox_id=outbox.id,
                            content_type="episode",
                            dedup_key=dedup_key,
                            status="reserved",
                        )
                    )
                    for clip in clips_by_ep.get(rec.episode_id, []):
                        clip_key = self._clip_dedup_key(
                            clip.episode_id, clip.start_seconds, clip.end_seconds
                        )
                        db.execute(
                            delete(EmailDigestDeliveryItem).where(
                                EmailDigestDeliveryItem.user_id == user.id,
                                EmailDigestDeliveryItem.dedup_key == clip_key,
                                EmailDigestDeliveryItem.status == "failed",
                            )
                        )
                        db.add(
                            EmailDigestDeliveryItem(
                                user_id=user.id,
                                episode_id=rec.episode_id,
                                outbox_id=outbox.id,
                                content_type="clip",
                                dedup_key=clip_key,
                                status="reserved",
                            )
                        )
                db.flush()
            db.commit()
            db.refresh(outbox)
            return outbox
        except IntegrityError:
            # Duplicate period_key for this user -> idempotently skip
            return None

    def _revalidate_outbox_subscriptions(
        self, db: Session, outbox: EmailOutbox, history: EmailDigestHistory | None
    ) -> bool:
        """Revalidate active subscriptions immediately before SMTP delivery.

        Returns True if the outbox still has valid content to send, or False if it
        was skipped because all reserved sources were unfollowed/removed.
        """
        # Test digests (period_key starting with 'test:') skip subscription pruning
        if history is not None and history.period_key.startswith("test:"):
            return True

        reserved_items = list(
            db.scalars(
                select(EmailDigestDeliveryItem).where(
                    EmailDigestDeliveryItem.outbox_id == outbox.id,
                    EmailDigestDeliveryItem.status == "reserved",
                )
            ).all()
        )
        if not reserved_items:
            return True

        channel_map, feed_map = self._get_active_subscription_maps(db, outbox.user_id)
        reserved_ep_ids = {item.episode_id for item in reserved_items}
        episodes = {
            ep.id: ep
            for ep in db.scalars(select(Episode).where(Episode.id.in_(reserved_ep_ids))).all()
        }

        invalid_ep_ids: set[UUID] = set()
        for ep_id in reserved_ep_ids:
            ep = episodes.get(ep_id)
            if ep is None:
                invalid_ep_ids.add(ep_id)
                continue
            still_followed = (
                (ep.channel_id is not None and ep.channel_id in channel_map)
                or (ep.feed_id is not None and ep.feed_id in feed_map)
            )
            if not still_followed:
                invalid_ep_ids.add(ep_id)

        # Also check if any reserved clips were watched by the user after digest prep
        watched_clip_keys = clip_watch_service.get_watched_clip_keys(db, outbox.user_id)
        watched_reserved_clip_keys = {
            item.dedup_key
            for item in reserved_items
            if item.content_type == "clip" and item.dedup_key in watched_clip_keys
        }

        if not invalid_ep_ids and not watched_reserved_clip_keys:
            return True

        # Remove reserved items for unfollowed/removed sources
        if invalid_ep_ids:
            db.execute(
                delete(EmailDigestDeliveryItem).where(
                    EmailDigestDeliveryItem.outbox_id == outbox.id,
                    EmailDigestDeliveryItem.episode_id.in_(invalid_ep_ids),
                )
            )
        # Remove reserved items for clips watched since prep (do NOT mark them delivered)
        if watched_reserved_clip_keys:
            db.execute(
                delete(EmailDigestDeliveryItem).where(
                    EmailDigestDeliveryItem.outbox_id == outbox.id,
                    EmailDigestDeliveryItem.dedup_key.in_(watched_reserved_clip_keys),
                )
            )
        remaining_ep_ids = reserved_ep_ids - invalid_ep_ids
        if not remaining_ep_ids:
            outbox.status = "skipped"
            outbox.next_retry_at = None
            outbox.error_message = "Skipped: all subscribed sources were removed before delivery."
            if history is not None:
                history.status = "skipped"
                history.recommendation_count = 0
                history.error_message = outbox.error_message
            db.commit()
            return False

        # Re-render email body with only the remaining valid active-subscription episodes
        user = db.get(User, outbox.user_id)
        pref = db.scalar(
            select(EmailDigestPreference).where(EmailDigestPreference.user_id == outbox.user_id)
        )
        if user is not None and pref is not None:
            rec_rows = list(
                db.scalars(
                    select(UserEpisodeRecommendation)
                    .options(
                        joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.channel),
                        joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.feed),
                        joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.analysis),
                        joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.highlights),
                    )
                    .where(
                        UserEpisodeRecommendation.user_id == outbox.user_id,
                        UserEpisodeRecommendation.episode_id.in_(remaining_ep_ids),
                    )
                )
                .unique()
                .all()
            )
            valid_recs = [recommendation_service._to_read(r) for r in rec_rows]
            clips_by_ep = self._get_clips_by_episode(db, user, valid_recs)
            subject, html_body, text_body = render_digest_email(
                recipient_name=user.full_name,
                frequency=pref.frequency,
                recommendations=valid_recs,
                unsubscribe_token=pref.unsubscribe_token,
                clips_by_episode=clips_by_ep,
            )
            outbox.subject = subject
            outbox.html_body = html_body
            outbox.text_body = text_body
            if history is not None:
                history.recommendation_count = len(valid_recs)
        db.commit()
        return True

    def deliver_outbox_item(self, db: Session, outbox: EmailOutbox) -> str:
        """Deliver a single outbox item with idempotency, pre-SMTP subscription check, and retry backoff."""
        if outbox.status == "sent":
            return "sent"

        settings = get_settings()
        history = db.get(EmailDigestHistory, outbox.digest_history_id)
        if not self._revalidate_outbox_subscriptions(db, outbox, history):
            return "skipped"

        now = datetime.now(timezone.utc)

        try:
            message_id = email_provider.send_email(
                to_email=outbox.recipient_email,
                subject=outbox.subject,
                html_body=outbox.html_body,
                text_body=outbox.text_body,
            )
            outbox.status = "sent"
            outbox.sent_at = now
            outbox.error_message = None
            outbox.next_retry_at = None
            if history is not None:
                history.status = "sent"
                history.sent_at = now
                history.provider_message_id = message_id
                history.error_message = None
            db.execute(
                update(EmailDigestDeliveryItem)
                .where(EmailDigestDeliveryItem.outbox_id == outbox.id)
                .values(status="delivered", delivered_at=now)
            )
            db.commit()
            return "sent"
        except EmailDeliveryError as exc:
            outbox.error_message = str(exc)
            if exc.permanent or (outbox.retry_count + 1) >= settings.EMAIL_MAX_RETRIES:
                outbox.retry_count += 1
                outbox.status = "permanent_failure" if exc.permanent else "failed"
                outbox.next_retry_at = None
                if history is not None:
                    history.status = "failed"
                    history.error_message = str(exc)
                db.execute(
                    update(EmailDigestDeliveryItem)
                    .where(EmailDigestDeliveryItem.outbox_id == outbox.id)
                    .values(status="failed")
                )
            else:
                outbox.retry_count += 1
                outbox.status = "pending"
                backoff_minutes = 2**outbox.retry_count
                outbox.next_retry_at = now + timedelta(minutes=backoff_minutes)
                if history is not None:
                    history.status = "pending"
                    history.error_message = str(exc)
            db.commit()
            return outbox.status

    def send_test_digest(self, db: Session, user: User) -> EmailDigestHistoryRead:
        settings = get_settings()
        if not settings.EMAIL_ENABLED:
            raise AppException(
                message="Email delivery is disabled (EMAIL_ENABLED=false).",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                code="EMAIL_DISABLED",
            )
        if not email_provider.is_configured():
            raise AppException(
                message="SMTP is not configured on the backend.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                code="SMTP_NOT_CONFIGURED",
            )

        now = datetime.now(timezone.utc)
        last_test = self._test_cooldowns.get(user.id)
        if last_test is not None and (now - last_test) < timedelta(
            seconds=settings.EMAIL_TEST_COOLDOWN_SECONDS
        ):
            raise AppException(
                message="Test email rate limit active. Please wait before sending another test email.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                code="EMAIL_TEST_COOLDOWN",
            )

        pref = self.get_or_create_preference(db, user)
        period_key = f"test:{now.strftime('%Y%m%d%H%M%S%f')}"
        recs = self.get_eligible_recommendations(db, user, pref)
        subject, html_body, text_body = render_digest_email(
            recipient_name=user.full_name,
            frequency=pref.frequency,
            recommendations=recs,
            unsubscribe_token=pref.unsubscribe_token,
        )

        history = EmailDigestHistory(
            user_id=user.id,
            period_key=period_key,
            scheduled_at=now,
            frequency=pref.frequency,
            status="pending",
            recipient_email=user.email,
            recommendation_count=len(recs),
        )
        db.add(history)
        db.flush()
        outbox = EmailOutbox(
            user_id=user.id,
            digest_history_id=history.id,
            recipient_email=user.email,
            subject=f"[Test] {subject}",
            html_body=html_body,
            text_body=text_body,
            status="pending",
            retry_count=0,
            next_retry_at=now,
        )
        db.add(outbox)
        db.commit()
        db.refresh(outbox)

        self._test_cooldowns[user.id] = now
        self.deliver_outbox_item(db, outbox)
        db.refresh(history)
        return EmailDigestHistoryRead.model_validate(history)

    def list_history(
        self, db: Session, user: User, page: int = 1, page_size: int = 20
    ) -> EmailHistoryData:
        total = (
            db.scalar(
                select(func.count(EmailDigestHistory.id)).where(
                    EmailDigestHistory.user_id == user.id
                )
            )
            or 0
        )
        rows = list(
            db.scalars(
                select(EmailDigestHistory)
                .where(EmailDigestHistory.user_id == user.id)
                .order_by(EmailDigestHistory.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return EmailHistoryData(
            items=[EmailDigestHistoryRead.model_validate(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    def run_scheduled_batch(self) -> None:
        settings = get_settings()
        if not settings.EMAIL_SCHEDULER_ENABLED or not settings.EMAIL_ENABLED:
            return
        if not self._schedule_lock.acquire(blocking=False):
            return
        try:
            with SessionLocal() as db:
                now = datetime.now(timezone.utc)
                prefs = list(
                    db.scalars(
                        select(EmailDigestPreference).where(
                            EmailDigestPreference.enabled.is_(True)
                        )
                    ).all()
                )
                for pref in prefs:
                    is_due, period_key = self.is_due_for_delivery(pref, now)
                    if is_due:
                        user = db.get(User, pref.user_id)
                        if user is not None and user.is_active:
                            self.enqueue_digest_for_user(db, user, pref, period_key, now)

                due_outbox = list(
                    db.scalars(
                        select(EmailOutbox)
                        .where(
                            EmailOutbox.status == "pending",
                            (EmailOutbox.next_retry_at.is_(None))
                            | (EmailOutbox.next_retry_at <= now),
                        )
                        .order_by(EmailOutbox.created_at.asc())
                        .limit(20)
                    ).all()
                )
                for item in due_outbox:
                    self.deliver_outbox_item(db, item)
        finally:
            self._schedule_lock.release()


email_digest_service = EmailDigestService()
