from datetime import datetime, timezone
from uuid import UUID

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppException
from app.models.clip_watch import UserClipWatch
from app.models.discovery import Episode

WATCHED_THRESHOLD_RATIO = 0.80


class ClipWatchService:
    @staticmethod
    def build_clip_key(episode_id: UUID, start_seconds: float, end_seconds: float) -> str:
        return f"clip:{episode_id}:{int(start_seconds)}:{int(end_seconds)}"

    def record_progress(
        self,
        db: Session,
        *,
        user_id: UUID,
        episode_id: UUID,
        start_seconds: int,
        end_seconds: int,
        played_seconds: float,
    ) -> UserClipWatch:
        if start_seconds < 0 or end_seconds <= start_seconds:
            raise AppException(
                message="Invalid clip timestamps: end_seconds must be greater than start_seconds.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="INVALID_CLIP_TIMESTAMPS",
            )
        if played_seconds < 0:
            raise AppException(
                message="Invalid playback progress: played_seconds cannot be negative.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="INVALID_PLAYBACK_PROGRESS",
            )

        episode = db.get(Episode, episode_id)
        if episode is None:
            raise AppException(
                message="Episode not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="EPISODE_NOT_FOUND",
            )

        clip_duration = float(end_seconds - start_seconds)
        bounded_played = min(clip_duration, float(played_seconds))
        ratio = round(min(1.0, max(0.0, bounded_played / clip_duration)), 4)
        clip_key = self.build_clip_key(episode_id, start_seconds, end_seconds)
        now = datetime.now(timezone.utc)

        record = db.scalar(
            select(UserClipWatch).where(
                UserClipWatch.user_id == user_id,
                UserClipWatch.clip_key == clip_key,
            )
        )
        if record is None:
            is_watched = ratio >= WATCHED_THRESHOLD_RATIO
            record = UserClipWatch(
                user_id=user_id,
                episode_id=episode_id,
                start_seconds=start_seconds,
                end_seconds=end_seconds,
                clip_key=clip_key,
                played_seconds=bounded_played,
                progress_ratio=ratio,
                is_watched=is_watched,
                watched_at=now if is_watched else None,
            )
            db.add(record)
        else:
            record.played_seconds = max(record.played_seconds, bounded_played)
            record.progress_ratio = max(record.progress_ratio, ratio)
            if not record.is_watched and record.progress_ratio >= WATCHED_THRESHOLD_RATIO:
                record.is_watched = True
                record.watched_at = now

        db.commit()
        db.refresh(record)
        return record

    @staticmethod
    def get_watched_clip_keys(db: Session, user_id: UUID) -> set[str]:
        return set(
            db.scalars(
                select(UserClipWatch.clip_key).where(
                    UserClipWatch.user_id == user_id,
                    UserClipWatch.is_watched.is_(True),
                )
            ).all()
        )


clip_watch_service = ClipWatchService()
