from datetime import datetime, timedelta, timezone
import threading
from uuid import UUID

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.db.session import SessionLocal
from app.models.channel import Channel, UserChannel
from app.models.discovery import Episode, PodcastFeed, ProcessingJob, UserPodcastFeed
from app.models.user import User
from app.schemas.discovery import (
    EpisodeRead,
    EpisodesData,
    MonitoringCheckSummaryData,
    PodcastFeedRead,
    PodcastFeedsData,
    ProcessingJobRead,
    ProcessingJobsData,
    YouTubeDurationBackfillSummaryData,
)
from app.services.rss_service import ParsedEpisode, fetch_and_parse_feed
from app.services.youtube_service import (
    YOUTUBE_VIDEOS_BATCH_SIZE,
    DiscoveredYouTubeVideo,
    parse_iso8601_duration,
    youtube_service,
)


class MonitoringService:
    def __init__(self) -> None:
        self._run_lock = threading.Lock()
        self._backfill_lock = threading.Lock()
        self._last_checked_at: datetime | None = None
        self._user_last_manual_check: dict[UUID, datetime] = {}

    @property
    def last_checked_at(self) -> datetime | None:
        return self._last_checked_at

    @staticmethod
    def _eligible_youtube_clause():
        min_dur = get_settings().YOUTUBE_MIN_EPISODE_DURATION_SECONDS
        return or_(
            Episode.source_type != "youtube",
            Episode.duration_seconds > min_dur,
        )

    def _upsert_episode_and_job(
        self,
        db: Session,
        *,
        source_type: str,
        external_id: str,
        title: str,
        description: str | None,
        thumbnail_url: str | None,
        published_at: datetime | None,
        media_url: str | None,
        duration_seconds: int | None,
        transcript_url: str | None = None,
        channel_id: UUID | None = None,
        feed_id: UUID | None = None,
    ) -> tuple[bool, bool]:
        """Store a unique episode globally and create one pending ProcessingJob.

        Returns (created_episode, created_job).
        """
        if source_type == "youtube":
            min_dur = get_settings().YOUTUBE_MIN_EPISODE_DURATION_SECONDS
            if duration_seconds is None or duration_seconds <= min_dur:
                return False, False

        existing = db.scalar(
            select(Episode).where(
                Episode.source_type == source_type,
                Episode.external_id == external_id,
            )
        )
        if existing is not None:
            if existing.transcript_url is None and transcript_url:
                existing.transcript_url = transcript_url[:1024]
            return False, False

        episode = Episode(
            source_type=source_type,
            external_id=external_id,
            channel_id=channel_id,
            feed_id=feed_id,
            title=title[:500],
            description=description,
            thumbnail_url=thumbnail_url[:1024] if thumbnail_url else None,
            published_at=published_at,
            media_url=media_url[:1024] if media_url else None,
            transcript_url=transcript_url[:1024] if transcript_url else None,
            duration_seconds=duration_seconds,
        )
        try:
            initial_status = (
                "queued" if get_settings().AUTO_PROCESS_ON_DISCOVERY else "discovered"
            )
            with db.begin_nested():
                db.add(episode)
                db.flush()
                job = ProcessingJob(
                    episode_id=episode.id, status=initial_status, retry_count=0
                )
                db.add(job)
                db.flush()
            return True, True
        except IntegrityError:
            return False, False

    def ingest_rss_episodes(
        self, db: Session, feed: PodcastFeed, episodes: list[ParsedEpisode]
    ) -> tuple[int, int]:
        new_eps = 0
        new_jobs = 0
        for ep in episodes:
            created_ep, created_job = self._upsert_episode_and_job(
                db,
                source_type="rss",
                external_id=ep.external_id,
                title=ep.title,
                description=ep.description,
                thumbnail_url=ep.thumbnail_url,
                published_at=ep.published_at,
                media_url=ep.media_url,
                transcript_url=ep.transcript_url,
                duration_seconds=ep.duration_seconds,
                feed_id=feed.id,
            )
            if created_ep:
                new_eps += 1
            if created_job:
                new_jobs += 1
        feed.last_checked_at = datetime.now(timezone.utc)
        feed.status = "active"
        db.commit()
        if new_jobs > 0 and get_settings().AUTO_PROCESS_ON_DISCOVERY:
            from app.services.processing_worker import processing_worker

            processing_worker.wake()
        return new_eps, new_jobs

    def ingest_youtube_videos(
        self, db: Session, channel: Channel, videos: list[DiscoveredYouTubeVideo]
    ) -> tuple[int, int]:
        new_eps = 0
        new_jobs = 0
        for video in videos:
            created_ep, created_job = self._upsert_episode_and_job(
                db,
                source_type="youtube",
                external_id=video.video_id,
                title=video.title,
                description=video.description,
                thumbnail_url=video.thumbnail_url,
                published_at=video.published_at,
                media_url=video.video_url,
                duration_seconds=video.duration_seconds,
                channel_id=channel.id,
            )
            if created_ep:
                new_eps += 1
            if created_job:
                new_jobs += 1
        db.commit()
        if new_jobs > 0 and get_settings().AUTO_PROCESS_ON_DISCOVERY:
            from app.services.processing_worker import processing_worker

            processing_worker.wake()
        return new_eps, new_jobs

    # --- RSS Feed management ---

    def add_feed_for_user(
        self, db: Session, user: User, feed_url: str
    ) -> PodcastFeedRead:
        cleaned_url = feed_url.strip()
        existing_feed = db.scalar(
            select(PodcastFeed).where(PodcastFeed.feed_url == cleaned_url)
        )

        parsed = None
        if existing_feed is None:
            parsed = fetch_and_parse_feed(cleaned_url)
            existing_feed = db.scalar(
                select(PodcastFeed).where(PodcastFeed.feed_url == parsed.feed_url)
            )
            if existing_feed is None:
                existing_feed = PodcastFeed(
                    feed_url=parsed.feed_url,
                    title=parsed.title,
                    description=parsed.description,
                    image_url=parsed.image_url,
                    last_checked_at=datetime.now(timezone.utc),
                    status="active",
                )
                db.add(existing_feed)
                db.flush()

        existing_follow = db.scalar(
            select(UserPodcastFeed).where(
                UserPodcastFeed.user_id == user.id,
                UserPodcastFeed.feed_id == existing_feed.id,
            )
        )
        if existing_follow is not None:
            raise AppException(
                message="You are already following this podcast feed.",
                status_code=status.HTTP_409_CONFLICT,
                code="FEED_ALREADY_FOLLOWED",
            )

        follow = UserPodcastFeed(user_id=user.id, feed_id=existing_feed.id)
        db.add(follow)
        db.commit()
        db.refresh(follow)

        if parsed is not None and parsed.episodes:
            self.ingest_rss_episodes(db, existing_feed, parsed.episodes[:25])
            db.refresh(existing_feed)

        from app.services.recommendation_service import recommendation_service

        recommendation_service.invalidate_clips_cache(user.id)

        return PodcastFeedRead(
            id=existing_feed.id,
            feed_url=existing_feed.feed_url,
            title=existing_feed.title,
            description=existing_feed.description,
            image_url=existing_feed.image_url,
            last_checked_at=existing_feed.last_checked_at,
            status=existing_feed.status,
            followed_at=follow.created_at,
        )

    def list_user_feeds(
        self, db: Session, user: User, page: int = 1, page_size: int = 20
    ) -> PodcastFeedsData:
        total = (
            db.scalar(
                select(func.count(UserPodcastFeed.id)).where(
                    UserPodcastFeed.user_id == user.id
                )
            )
            or 0
        )
        stmt = (
            select(UserPodcastFeed)
            .options(joinedload(UserPodcastFeed.feed))
            .where(UserPodcastFeed.user_id == user.id)
            .order_by(UserPodcastFeed.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = list(db.scalars(stmt).all())
        items = [
            PodcastFeedRead(
                id=row.feed.id,
                feed_url=row.feed.feed_url,
                title=row.feed.title,
                description=row.feed.description,
                image_url=row.feed.image_url,
                last_checked_at=row.feed.last_checked_at,
                status=row.feed.status,
                followed_at=row.created_at,
            )
            for row in rows
        ]
        return PodcastFeedsData(items=items, total=total, page=page, page_size=page_size)

    @staticmethod
    def cleanup_user_source_and_orphaned_episodes(
        db: Session,
        *,
        user_id: UUID,
        episode_ids: list[UUID],
        remaining_followers: int,
    ) -> int:
        """Remove user-scoped references for a removed source, and delete shared episode
        records only when no other user still follows the source."""
        from sqlalchemy import delete as sa_delete
        from app.models.chat import PodcastChatCitation, PodcastChatMessage, PodcastConversation
        from app.models.cross_podcast import CrossPodcastCitation
        from app.models.intelligence import (
            EpisodeAnalysis,
            EpisodeHighlight,
            EpisodeTranscript,
            TranscriptSegment,
        )
        from app.models.recommendation import UserEpisodeRecommendation

        if episode_ids:
            # Always remove the requesting user's own recommendations & episode chats
            db.execute(
                sa_delete(UserEpisodeRecommendation).where(
                    UserEpisodeRecommendation.user_id == user_id,
                    UserEpisodeRecommendation.episode_id.in_(episode_ids),
                )
            )
            user_conv_ids = list(
                db.scalars(
                    select(PodcastConversation.id).where(
                        PodcastConversation.user_id == user_id,
                        PodcastConversation.episode_id.in_(episode_ids),
                    )
                ).all()
            )
            if user_conv_ids:
                msg_ids = list(
                    db.scalars(
                        select(PodcastChatMessage.id).where(
                            PodcastChatMessage.conversation_id.in_(user_conv_ids)
                        )
                    ).all()
                )
                if msg_ids:
                    db.execute(
                        sa_delete(PodcastChatCitation).where(
                            PodcastChatCitation.message_id.in_(msg_ids)
                        )
                    )
                    db.execute(
                        sa_delete(PodcastChatMessage).where(PodcastChatMessage.id.in_(msg_ids))
                    )
                db.execute(
                    sa_delete(PodcastConversation).where(PodcastConversation.id.in_(user_conv_ids))
                )

        if remaining_followers > 0 or not episode_ids:
            return 0

        # No other user follows this source -> safely delete all episode-dependent records
        conv_ids = list(
            db.scalars(
                select(PodcastConversation.id).where(PodcastConversation.episode_id.in_(episode_ids))
            ).all()
        )
        if conv_ids:
            msg_ids = list(
                db.scalars(
                    select(PodcastChatMessage.id).where(
                        PodcastChatMessage.conversation_id.in_(conv_ids)
                    )
                ).all()
            )
            if msg_ids:
                db.execute(
                    sa_delete(PodcastChatCitation).where(PodcastChatCitation.message_id.in_(msg_ids))
                )
                db.execute(sa_delete(PodcastChatMessage).where(PodcastChatMessage.id.in_(msg_ids)))
            db.execute(sa_delete(PodcastConversation).where(PodcastConversation.id.in_(conv_ids)))

        db.execute(
            sa_delete(CrossPodcastCitation).where(CrossPodcastCitation.episode_id.in_(episode_ids))
        )
        db.execute(
            sa_delete(UserEpisodeRecommendation).where(
                UserEpisodeRecommendation.episode_id.in_(episode_ids)
            )
        )
        db.execute(
            sa_delete(EpisodeHighlight).where(EpisodeHighlight.episode_id.in_(episode_ids))
        )
        db.execute(
            sa_delete(EpisodeAnalysis).where(EpisodeAnalysis.episode_id.in_(episode_ids))
        )
        transcript_ids = list(
            db.scalars(
                select(EpisodeTranscript.id).where(EpisodeTranscript.episode_id.in_(episode_ids))
            ).all()
        )
        if transcript_ids:
            seg_ids = list(
                db.scalars(
                    select(TranscriptSegment.id).where(
                        TranscriptSegment.transcript_id.in_(transcript_ids)
                    )
                ).all()
            )
            if seg_ids:
                db.execute(
                    sa_delete(PodcastChatCitation).where(
                        PodcastChatCitation.transcript_segment_id.in_(seg_ids)
                    )
                )
                db.execute(
                    sa_delete(CrossPodcastCitation).where(
                        CrossPodcastCitation.transcript_segment_id.in_(seg_ids)
                    )
                )
            db.execute(
                sa_delete(TranscriptSegment).where(
                    TranscriptSegment.transcript_id.in_(transcript_ids)
                )
            )
            db.execute(
                sa_delete(EpisodeTranscript).where(EpisodeTranscript.id.in_(transcript_ids))
            )
        db.execute(sa_delete(ProcessingJob).where(ProcessingJob.episode_id.in_(episode_ids)))
        db.execute(sa_delete(Episode).where(Episode.id.in_(episode_ids)))
        return len(episode_ids)

    def remove_user_feed(self, db: Session, user: User, feed_id: UUID) -> None:
        follow = db.scalar(
            select(UserPodcastFeed).where(
                UserPodcastFeed.user_id == user.id,
                UserPodcastFeed.feed_id == feed_id,
            )
        )
        if follow is None:
            raise AppException(
                message="Podcast feed not found in your followed list.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="FEED_NOT_FOUND",
            )
        db.delete(follow)
        db.flush()

        remaining = (
            db.scalar(
                select(func.count(UserPodcastFeed.id)).where(UserPodcastFeed.feed_id == feed_id)
            )
            or 0
        )
        episode_ids = list(
            db.scalars(select(Episode.id).where(Episode.feed_id == feed_id)).all()
        )
        self.cleanup_user_source_and_orphaned_episodes(
            db,
            user_id=user.id,
            episode_ids=episode_ids,
            remaining_followers=int(remaining),
        )
        if remaining == 0:
            feed = db.scalar(select(PodcastFeed).where(PodcastFeed.id == feed_id))
            if feed is not None:
                db.delete(feed)
        db.commit()

        from app.services.recommendation_service import recommendation_service
        from app.services.tfidf_service import tfidf_similarity_service

        tfidf_similarity_service.invalidate_cache()
        recommendation_service.invalidate_clips_cache(user.id)

    # --- Episodes & Jobs (User-isolated) ---

    def _user_episode_filter(self, db: Session, user: User):
        channel_ids = list(
            db.scalars(
                select(UserChannel.channel_id).where(UserChannel.user_id == user.id)
            ).all()
        )
        feed_ids = list(
            db.scalars(
                select(UserPodcastFeed.feed_id).where(UserPodcastFeed.user_id == user.id)
            ).all()
        )
        conditions = []
        if channel_ids:
            conditions.append(Episode.channel_id.in_(channel_ids))
        if feed_ids:
            conditions.append(Episode.feed_id.in_(feed_ids))
        return conditions

    @staticmethod
    def _to_episode_read(ep: Episode) -> EpisodeRead:
        source_name = (
            ep.channel.title
            if ep.channel is not None
            else (ep.feed.title if ep.feed is not None else "Unknown Source")
        )
        return EpisodeRead(
            id=ep.id,
            source_type=ep.source_type,
            external_id=ep.external_id,
            source_name=source_name,
            channel_id=ep.channel_id,
            feed_id=ep.feed_id,
            title=ep.title,
            description=ep.description,
            thumbnail_url=ep.thumbnail_url,
            published_at=ep.published_at,
            media_url=ep.media_url,
            duration_seconds=ep.duration_seconds,
            processing_status=ep.processing_job.status if ep.processing_job else None,
            created_at=ep.created_at,
        )

    def list_user_episodes(
        self,
        db: Session,
        user: User,
        page: int = 1,
        page_size: int = 20,
        source_type: str | None = None,
    ) -> EpisodesData:
        conditions = self._user_episode_filter(db, user)
        if not conditions:
            return EpisodesData(items=[], total=0, page=page, page_size=page_size)

        where_clause = or_(*conditions)
        elig_clause = self._eligible_youtube_clause()
        count_stmt = select(func.count(Episode.id)).where(where_clause, elig_clause)
        list_stmt = (
            select(Episode)
            .options(
                joinedload(Episode.channel),
                joinedload(Episode.feed),
                joinedload(Episode.processing_job),
            )
            .where(where_clause, elig_clause)
        )
        if source_type in {"youtube", "rss"}:
            count_stmt = count_stmt.where(Episode.source_type == source_type)
            list_stmt = list_stmt.where(Episode.source_type == source_type)

        total = db.scalar(count_stmt) or 0
        rows = list(
            db.scalars(
                list_stmt.order_by(
                    Episode.published_at.desc().nullslast(), Episode.created_at.desc()
                )
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return EpisodesData(
            items=[self._to_episode_read(ep) for ep in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    def get_user_episode(self, db: Session, user: User, episode_id: UUID) -> EpisodeRead:
        conditions = self._user_episode_filter(db, user)
        if not conditions:
            raise AppException(
                message="Episode not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="EPISODE_NOT_FOUND",
            )
        ep = db.scalar(
            select(Episode)
            .options(
                joinedload(Episode.channel),
                joinedload(Episode.feed),
                joinedload(Episode.processing_job),
            )
            .where(Episode.id == episode_id, or_(*conditions))
        )
        if ep is None:
            raise AppException(
                message="Episode not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="EPISODE_NOT_FOUND",
            )
        return self._to_episode_read(ep)

    def list_user_jobs(
        self, db: Session, user: User, page: int = 1, page_size: int = 20
    ) -> ProcessingJobsData:
        conditions = self._user_episode_filter(db, user)
        if not conditions:
            return ProcessingJobsData(items=[], total=0, page=page, page_size=page_size)

        where_clause = or_(*conditions)
        total = (
            db.scalar(
                select(func.count(ProcessingJob.id))
                .join(Episode, ProcessingJob.episode_id == Episode.id)
                .where(where_clause)
            )
            or 0
        )
        rows = list(
            db.scalars(
                select(ProcessingJob)
                .join(Episode, ProcessingJob.episode_id == Episode.id)
                .options(joinedload(ProcessingJob.episode))
                .where(where_clause)
                .order_by(ProcessingJob.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        items = [
            ProcessingJobRead(
                id=job.id,
                episode_id=job.episode_id,
                episode_title=job.episode.title,
                source_type=job.episode.source_type,
                status=job.status,
                retry_count=job.retry_count,
                error_message=job.error_message,
                created_at=job.created_at,
                updated_at=job.updated_at,
            )
            for job in rows
        ]
        return ProcessingJobsData(items=items, total=total, page=page, page_size=page_size)

    def get_user_job(self, db: Session, user: User, job_id: UUID) -> ProcessingJobRead:
        conditions = self._user_episode_filter(db, user)
        if not conditions:
            raise AppException(
                message="Processing job not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="JOB_NOT_FOUND",
            )
        job = db.scalar(
            select(ProcessingJob)
            .join(Episode, ProcessingJob.episode_id == Episode.id)
            .options(joinedload(ProcessingJob.episode))
            .where(ProcessingJob.id == job_id, or_(*conditions))
        )
        if job is None:
            raise AppException(
                message="Processing job not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="JOB_NOT_FOUND",
            )
        return ProcessingJobRead(
            id=job.id,
            episode_id=job.episode_id,
            episode_title=job.episode.title,
            source_type=job.episode.source_type,
            status=job.status,
            retry_count=job.retry_count,
            error_message=job.error_message,
            created_at=job.created_at,
            updated_at=job.updated_at,
        )

    # --- Monitoring execution ---

    def _check_sources(
        self,
        db: Session,
        channels: list[Channel],
        feeds: list[PodcastFeed],
    ) -> MonitoringCheckSummaryData:
        checked_channels = 0
        checked_feeds = 0
        new_episodes = 0
        new_jobs = 0
        skipped_short_videos = 0
        skipped_unavailable_videos = 0
        skipped_sources: list[str] = []
        errors: list[str] = []

        if channels:
            if not youtube_service.is_configured():
                skipped_sources.append(
                    f"YouTube ({len(channels)} channel(s)): YOUTUBE_API_KEY is not configured."
                )
            else:
                for channel in channels:
                    try:
                        existing_ids = set(
                            db.scalars(
                                select(Episode.external_id).where(
                                    Episode.source_type == "youtube",
                                    Episode.channel_id == channel.id,
                                )
                            ).all()
                        )
                        discovery = youtube_service.discover_channel_episodes(
                            channel.youtube_channel_id,
                            max_results=30,
                            existing_video_ids=existing_ids,
                        )
                        ep_count, job_count = self.ingest_youtube_videos(
                            db, channel, discovery.eligible_videos
                        )
                        checked_channels += 1
                        new_episodes += ep_count
                        new_jobs += job_count
                        skipped_short_videos += discovery.skipped_short_videos
                        skipped_unavailable_videos += discovery.skipped_unavailable_videos
                    except AppException as exc:
                        errors.append(f"YouTube channel '{channel.title}': {exc.message}")
                    except Exception:
                        errors.append(f"YouTube channel '{channel.title}': Unexpected error.")

        for feed in feeds:
            try:
                parsed = fetch_and_parse_feed(feed.feed_url)
                ep_count, job_count = self.ingest_rss_episodes(db, feed, parsed.episodes[:25])
                checked_feeds += 1
                new_episodes += ep_count
                new_jobs += job_count
            except AppException as exc:
                feed.status = "error"
                db.commit()
                errors.append(f"RSS feed '{feed.title}': {exc.message}")
            except Exception:
                feed.status = "error"
                db.commit()
                errors.append(f"RSS feed '{feed.title}': Unexpected error.")

        now = datetime.now(timezone.utc)
        self._last_checked_at = now
        return MonitoringCheckSummaryData(
            checked_channels=checked_channels,
            checked_feeds=checked_feeds,
            new_episodes=new_episodes,
            new_jobs=new_jobs,
            skipped_short_videos=skipped_short_videos,
            skipped_unavailable_videos=skipped_unavailable_videos,
            skipped_sources=skipped_sources,
            errors=errors,
            checked_at=now,
        )

    def run_manual_check_for_user(
        self, db: Session, user: User, bypass_cooldown: bool = False
    ) -> MonitoringCheckSummaryData:
        settings = get_settings()
        now = datetime.now(timezone.utc)
        last_manual = self._user_last_manual_check.get(user.id)
        if (
            not bypass_cooldown
            and last_manual is not None
            and (now - last_manual) < timedelta(seconds=settings.MANUAL_MONITORING_COOLDOWN_SECONDS)
        ):
            remaining = int(
                settings.MANUAL_MONITORING_COOLDOWN_SECONDS - (now - last_manual).total_seconds()
            )
            raise AppException(
                message=f"Manual monitoring cooldown active. Please wait {max(1, remaining)} seconds.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                code="MONITORING_COOLDOWN",
            )

        if not self._run_lock.acquire(blocking=False):
            raise AppException(
                message="A monitoring check is already in progress. Please try again shortly.",
                status_code=status.HTTP_409_CONFLICT,
                code="MONITORING_ALREADY_RUNNING",
            )

        try:
            self._user_last_manual_check[user.id] = now
            channels = list(
                db.scalars(
                    select(Channel)
                    .join(UserChannel, UserChannel.channel_id == Channel.id)
                    .where(UserChannel.user_id == user.id)
                ).all()
            )
            feeds = list(
                db.scalars(
                    select(PodcastFeed)
                    .join(UserPodcastFeed, UserPodcastFeed.feed_id == PodcastFeed.id)
                    .where(UserPodcastFeed.user_id == user.id)
                ).all()
            )
            return self._check_sources(db, channels, feeds)
        finally:
            self._run_lock.release()

    def run_scheduled_check(self) -> MonitoringCheckSummaryData | None:
        if not self._run_lock.acquire(blocking=False):
            return None
        try:
            with SessionLocal() as db:
                channels = list(
                    db.scalars(
                        select(Channel)
                        .join(UserChannel, UserChannel.channel_id == Channel.id)
                        .distinct()
                    ).all()
                )
                feeds = list(
                    db.scalars(
                        select(PodcastFeed)
                        .join(UserPodcastFeed, UserPodcastFeed.feed_id == PodcastFeed.id)
                        .distinct()
                    ).all()
                )
                return self._check_sources(db, channels, feeds)
        finally:
            self._run_lock.release()

    def backfill_youtube_durations_for_user(
        self, db: Session, user: User
    ) -> YouTubeDurationBackfillSummaryData:
        """Safely and idempotently backfill duration_seconds for existing YouTube episodes."""
        if not youtube_service.is_configured():
            raise AppException(
                message="YouTube Data API key is not configured on the server.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                code="YOUTUBE_API_NOT_CONFIGURED",
            )

        if not self._backfill_lock.acquire(blocking=False):
            raise AppException(
                message="A YouTube duration backfill is already in progress.",
                status_code=status.HTTP_409_CONFLICT,
                code="BACKFILL_ALREADY_RUNNING",
            )

        try:
            settings = get_settings()
            threshold = settings.YOUTUBE_MIN_EPISODE_DURATION_SECONDS

            channel_ids = list(
                db.scalars(
                    select(UserChannel.channel_id).where(UserChannel.user_id == user.id)
                ).all()
            )
            if not channel_ids:
                return YouTubeDurationBackfillSummaryData(
                    scanned_episodes=0,
                    updated_durations=0,
                    eligible_long_videos=0,
                    excluded_short_videos=0,
                    unavailable_videos=0,
                    failed_lookups=0,
                    errors=[],
                )

            episodes = list(
                db.scalars(
                    select(Episode)
                    .options(joinedload(Episode.processing_job))
                    .where(
                        Episode.source_type == "youtube",
                        Episode.channel_id.in_(channel_ids),
                        Episode.duration_seconds.is_(None),
                    )
                    .order_by(Episode.created_at.asc())
                )
                .unique()
                .all()
            )

            scanned = len(episodes)
            updated = 0
            eligible = 0
            excluded_short = 0
            unavailable = 0
            failed_lookups = 0
            errors: list[str] = []

            for i in range(0, len(episodes), YOUTUBE_VIDEOS_BATCH_SIZE):
                batch = episodes[i : i + YOUTUBE_VIDEOS_BATCH_SIZE]
                video_ids = [ep.external_id for ep in batch]
                try:
                    details_by_id = youtube_service.fetch_video_details_batch(video_ids)
                except AppException as exc:
                    failed_lookups += len(batch)
                    errors.append(f"Batch {i // YOUTUBE_VIDEOS_BATCH_SIZE + 1}: {exc.message}")
                    continue
                except Exception:
                    failed_lookups += len(batch)
                    errors.append(f"Batch {i // YOUTUBE_VIDEOS_BATCH_SIZE + 1}: Unexpected API error.")
                    continue

                for ep in batch:
                    detail = details_by_id.get(ep.external_id)
                    job = ep.processing_job

                    if detail is None:
                        unavailable += 1
                        if job is not None and job.status == "pending":
                            job.status = "skipped_unavailable"
                            job.error_message = "YouTube video is unavailable or deleted."
                        continue

                    status_info = detail.get("status", {})
                    privacy = str(status_info.get("privacyStatus", "")).lower()
                    upload_status = str(status_info.get("uploadStatus", "")).lower()
                    if privacy == "private" or upload_status in {"deleted", "rejected", "failed"}:
                        unavailable += 1
                        if job is not None and job.status == "pending":
                            job.status = "skipped_unavailable"
                            job.error_message = f"YouTube video is unavailable (privacy={privacy}, uploadStatus={upload_status})."
                        continue

                    raw_duration = detail.get("contentDetails", {}).get("duration")
                    duration_seconds = parse_iso8601_duration(raw_duration)
                    if duration_seconds is None:
                        unavailable += 1
                        if job is not None and job.status == "pending":
                            job.status = "skipped_unavailable"
                            job.error_message = "YouTube video has missing or invalid duration metadata."
                        continue

                    ep.duration_seconds = duration_seconds
                    updated += 1

                    if duration_seconds < threshold:
                        excluded_short += 1
                        if job is not None and job.status == "pending":
                            job.status = "excluded_short"
                            job.error_message = (
                                f"Excluded from processing: duration {duration_seconds}s is below "
                                f"minimum {threshold}s."
                            )
                    else:
                        eligible += 1

                db.commit()

            return YouTubeDurationBackfillSummaryData(
                scanned_episodes=scanned,
                updated_durations=updated,
                eligible_long_videos=eligible,
                excluded_short_videos=excluded_short,
                unavailable_videos=unavailable,
                failed_lookups=failed_lookups,
                errors=errors,
            )
        finally:
            self._backfill_lock.release()


monitoring_service = MonitoringService()
