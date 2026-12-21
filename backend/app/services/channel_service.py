from fastapi import status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import AppException
from app.models.channel import Channel, UserChannel
from app.models.user import User
from app.schemas.channel import (
    ChannelSearchData,
    FollowedChannelRead,
    FollowedChannelsData,
)
from app.services.youtube_service import youtube_service


class ChannelService:
    def search_channels(
        self,
        db: Session,
        user: User,
        query: str,
        max_results: int = 10,
        page_token: str | None = None,
    ) -> ChannelSearchData:
        items, next_token, prev_token, total_results = youtube_service.search_channels(
            query=query,
            max_results=max_results,
            page_token=page_token,
        )

        if items:
            yt_ids = [item.youtube_channel_id for item in items]
            followed_ids = set(
                db.scalars(
                    select(Channel.youtube_channel_id)
                    .join(UserChannel, UserChannel.channel_id == Channel.id)
                    .where(
                        UserChannel.user_id == user.id,
                        Channel.youtube_channel_id.in_(yt_ids),
                    )
                ).all()
            )
            for item in items:
                item.is_followed = item.youtube_channel_id in followed_ids

        return ChannelSearchData(
            items=items,
            next_page_token=next_token,
            prev_page_token=prev_token,
            total_results=total_results,
        )

    def follow_channel(
        self, db: Session, user: User, youtube_channel_id: str
    ) -> FollowedChannelRead:
        cleaned_id = youtube_channel_id.strip()
        if not cleaned_id:
            raise AppException(
                message="Channel ID is required.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="INVALID_CHANNEL_ID",
            )

        channel = db.scalar(
            select(Channel).where(Channel.youtube_channel_id == cleaned_id)
        )
        if channel is None:
            metadata = youtube_service.fetch_channel_metadata(cleaned_id)
            channel = Channel(
                youtube_channel_id=metadata.youtube_channel_id,
                title=metadata.title,
                description=metadata.description,
                thumbnail_url=metadata.thumbnail_url,
                subscriber_count=metadata.subscriber_count,
            )
            db.add(channel)
            db.flush()

        existing_follow = db.scalar(
            select(UserChannel).where(
                UserChannel.user_id == user.id,
                UserChannel.channel_id == channel.id,
            )
        )
        if existing_follow is not None:
            raise AppException(
                message="You are already following this channel.",
                status_code=status.HTTP_409_CONFLICT,
                code="CHANNEL_ALREADY_FOLLOWED",
            )

        user_channel = UserChannel(user_id=user.id, channel_id=channel.id)
        db.add(user_channel)
        db.flush()

        queued_count = self._queue_existing_discovered_episodes(db, channel.id)
        db.commit()
        db.refresh(user_channel)

        if queued_count > 0:
            from app.services.processing_worker import processing_worker

            processing_worker.wake()

        from app.services.recommendation_service import recommendation_service

        recommendation_service.invalidate_clips_cache(user.id)

        return FollowedChannelRead(
            id=channel.id,
            youtube_channel_id=channel.youtube_channel_id,
            title=channel.title,
            description=channel.description,
            thumbnail_url=channel.thumbnail_url,
            subscriber_count=channel.subscriber_count,
            followed_at=user_channel.created_at,
        )

    @staticmethod
    def _queue_existing_discovered_episodes(db: Session, channel_id) -> int:
        """Transition existing 'discovered' jobs for a channel to 'queued' when
        AUTO_PROCESS_ON_DISCOVERY=True, leaving all other job states untouched."""
        from sqlalchemy.exc import IntegrityError
        from app.core.config import get_settings
        from app.models.discovery import Episode, ProcessingJob

        settings = get_settings()
        if not settings.AUTO_PROCESS_ON_DISCOVERY:
            return 0

        episodes = list(
            db.scalars(select(Episode).where(Episode.channel_id == channel_id)).all()
        )
        if not episodes:
            return 0

        ep_ids = [ep.id for ep in episodes]
        existing_jobs = {
            job.episode_id: job
            for job in db.scalars(
                select(ProcessingJob)
                .where(ProcessingJob.episode_id.in_(ep_ids))
                .with_for_update(skip_locked=True)
            ).all()
        }
        # Also detect locked jobs so we don't try to create duplicates for them
        all_job_ep_ids = set(
            db.scalars(
                select(ProcessingJob.episode_id).where(ProcessingJob.episode_id.in_(ep_ids))
            ).all()
        )

        queued_count = 0
        for ep in episodes:
            is_short = (
                ep.source_type == "youtube"
                and ep.duration_seconds is not None
                and ep.duration_seconds <= settings.YOUTUBE_MIN_EPISODE_DURATION_SECONDS
            )
            job = existing_jobs.get(ep.id)
            if job is None:
                if ep.id in all_job_ep_ids:
                    # Job exists and is locked by another transaction/worker -> leave untouched
                    continue
                target_status = "excluded_short" if is_short else "queued"
                try:
                    with db.begin_nested():
                        db.add(ProcessingJob(episode_id=ep.id, status=target_status, retry_count=0))
                        db.flush()
                    if target_status == "queued":
                        queued_count += 1
                except IntegrityError:
                    # Concurrent transaction created the shared job first -> idempotent
                    pass
                continue

            if job.status == "discovered":
                if is_short:
                    job.status = "excluded_short"
                else:
                    job.status = "queued"
                    queued_count += 1

        return queued_count

    @staticmethod
    def discover_channel_in_background(channel_id) -> None:
        """Immediately discover eligible YouTube videos (> YOUTUBE_MIN_EPISODE_DURATION_SECONDS)
        for a newly followed channel without blocking the follow HTTP response."""
        import logging
        from app.db.session import SessionLocal
        from app.models.discovery import Episode
        from app.services.monitoring_service import monitoring_service

        logger = logging.getLogger(__name__)
        if not youtube_service.is_configured():
            return

        try:
            with SessionLocal() as db:
                ch = db.scalar(select(Channel).where(Channel.id == channel_id))
                if ch is None:
                    return
                existing_ids = set(
                    db.scalars(
                        select(Episode.external_id).where(
                            Episode.source_type == "youtube",
                            Episode.channel_id == ch.id,
                        )
                    ).all()
                )
                discovery = youtube_service.discover_channel_episodes(
                    ch.youtube_channel_id,
                    max_results=30,
                    existing_video_ids=existing_ids,
                )
                ep_count, job_count = monitoring_service.ingest_youtube_videos(
                    db, ch, discovery.eligible_videos
                )
                logger.info(
                    "Immediate YouTube discovery for %r: new_episodes=%d new_jobs=%d skipped_short=%d",
                    ch.title,
                    ep_count,
                    job_count,
                    discovery.skipped_short_videos,
                )
        except Exception as exc:
            logger.warning(
                "Immediate YouTube discovery failed for channel %s: %s",
                channel_id,
                exc,
            )

    def unfollow_channel(
        self, db: Session, user: User, youtube_channel_id: str
    ) -> None:
        cleaned_id = youtube_channel_id.strip()
        user_channel = db.scalar(
            select(UserChannel)
            .join(Channel, UserChannel.channel_id == Channel.id)
            .where(
                UserChannel.user_id == user.id,
                Channel.youtube_channel_id == cleaned_id,
            )
        )
        if user_channel is None:
            raise AppException(
                message="You are not following this channel.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="FOLLOW_NOT_FOUND",
            )

        channel_id = user_channel.channel_id
        db.delete(user_channel)
        db.flush()

        remaining = (
            db.scalar(
                select(func.count(UserChannel.id)).where(UserChannel.channel_id == channel_id)
            )
            or 0
        )
        from app.models.discovery import Episode
        from app.services.monitoring_service import monitoring_service

        episode_ids = list(
            db.scalars(select(Episode.id).where(Episode.channel_id == channel_id)).all()
        )
        monitoring_service.cleanup_user_source_and_orphaned_episodes(
            db,
            user_id=user.id,
            episode_ids=episode_ids,
            remaining_followers=int(remaining),
        )
        if remaining == 0:
            ch = db.scalar(select(Channel).where(Channel.id == channel_id))
            if ch is not None:
                db.delete(ch)
        db.commit()

        from app.services.recommendation_service import recommendation_service
        from app.services.tfidf_service import tfidf_similarity_service

        tfidf_similarity_service.invalidate_cache()
        recommendation_service.invalidate_clips_cache(user.id)

    def list_user_channels(
        self, db: Session, user: User, page: int = 1, page_size: int = 20
    ) -> FollowedChannelsData:
        total = db.scalar(
            select(func.count(UserChannel.id)).where(UserChannel.user_id == user.id)
        ) or 0

        stmt = (
            select(UserChannel)
            .options(joinedload(UserChannel.channel))
            .where(UserChannel.user_id == user.id)
            .order_by(UserChannel.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        rows = list(db.scalars(stmt).all())

        items = [
            FollowedChannelRead(
                id=row.channel.id,
                youtube_channel_id=row.channel.youtube_channel_id,
                title=row.channel.title,
                description=row.channel.description,
                thumbnail_url=row.channel.thumbnail_url,
                subscriber_count=row.channel.subscriber_count,
                followed_at=row.created_at,
            )
            for row in rows
        ]

        return FollowedChannelsData(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
        )


channel_service = ChannelService()
