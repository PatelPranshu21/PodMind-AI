from fastapi import APIRouter, Depends
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.scheduler import monitoring_scheduler
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.channel import UserChannel
from app.models.discovery import Episode, ProcessingJob, UserPodcastFeed
from app.models.intelligence import EpisodeTranscript
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.discovery import (
    MonitoringCheckSummaryData,
    MonitoringStatusData,
    YouTubeDurationBackfillSummaryData,
)
from app.services.llm_service import llm_analysis_service
from app.services.monitoring_service import monitoring_service
from app.services.processing_worker import processing_worker
from app.services.youtube_service import youtube_service

router = APIRouter(prefix="/monitoring", tags=["Monitoring"])


@router.get("/status", response_model=APIResponse[MonitoringStatusData])
def get_monitoring_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[MonitoringStatusData]:
    settings = get_settings()
    channel_ids = list(
        db.scalars(
            select(UserChannel.channel_id).where(UserChannel.user_id == current_user.id)
        ).all()
    )
    feed_ids = list(
        db.scalars(
            select(UserPodcastFeed.feed_id).where(UserPodcastFeed.user_id == current_user.id)
        ).all()
    )

    discovered_jobs = 0
    queued_jobs = 0
    processing_jobs = 0
    completed_jobs = 0
    failed_jobs = 0
    transcript_unavailable_count = 0
    ai_analysis_pending_count = 0
    completed_transcripts_count = 0
    currently_processing_episode_title: str | None = None

    conditions = []
    if channel_ids:
        conditions.append(Episode.channel_id.in_(channel_ids))
    if feed_ids:
        conditions.append(Episode.feed_id.in_(feed_ids))
    if conditions:
        where_clause = or_(*conditions)
        rows = db.execute(
            select(ProcessingJob.status, func.count(ProcessingJob.id))
            .join(Episode, ProcessingJob.episode_id == Episode.id)
            .where(where_clause)
            .group_by(ProcessingJob.status)
        ).all()
        counts_by_status = {str(st): int(cnt) for st, cnt in rows}
        discovered_jobs = counts_by_status.get("discovered", 0) + counts_by_status.get("pending", 0)
        queued_jobs = counts_by_status.get("queued", 0)
        processing_jobs = (
            counts_by_status.get("acquiring_transcript", 0)
            + counts_by_status.get("downloading_audio", 0)
            + counts_by_status.get("transcribing", 0)
            + counts_by_status.get("analyzing", 0)
        )
        completed_jobs = counts_by_status.get("completed", 0)
        failed_jobs = counts_by_status.get("failed", 0)
        transcript_unavailable_count = counts_by_status.get("transcript_unavailable", 0)
        ai_analysis_pending_count = (
            counts_by_status.get("analysis_pending", 0)
            + counts_by_status.get("analysis_unavailable", 0)
        )
        completed_transcripts_count = (
            db.scalar(
                select(func.count(EpisodeTranscript.id))
                .join(Episode, EpisodeTranscript.episode_id == Episode.id)
                .where(where_clause)
            )
            or 0
        )
        active_ep_id = processing_worker.active_episode_id
        if active_ep_id is not None:
            currently_processing_episode_title = db.scalar(
                select(Episode.title).where(Episode.id == active_ep_id, where_clause)
            )

    ai_runtime = llm_analysis_service.get_runtime_status()
    monitoring_runtime = monitoring_scheduler.get_runtime_status()

    return APIResponse(
        message="Monitoring status retrieved.",
        data=MonitoringStatusData(
            monitoring_enabled=bool(monitoring_runtime["enabled"]),
            monitoring_interval_hours=settings.MONITORING_INTERVAL_HOURS,
            scheduler_running=monitoring_scheduler.is_running,
            automation_paused=monitoring_scheduler.is_paused,
            auto_process_on_discovery=settings.AUTO_PROCESS_ON_DISCOVERY,
            ai_analysis_enabled=bool(ai_runtime["enabled"]),
            ai_analysis_status=str(ai_runtime["status"]),
            ai_analysis_error=ai_runtime["error"],
            monitoring_status=str(monitoring_runtime["status"]),
            monitoring_error=(
                str(monitoring_runtime["error"]) if monitoring_runtime["error"] else None
            ),
            youtube_api_configured=youtube_service.is_configured(),
            last_checked_at=monitoring_service.last_checked_at,
            next_scheduled_check_at=monitoring_scheduler.next_run_time,
            followed_channels_count=len(channel_ids),
            followed_feeds_count=len(feed_ids),
            pending_jobs_count=queued_jobs,
            discovered_jobs_count=discovered_jobs,
            queued_jobs_count=queued_jobs,
            processing_jobs_count=processing_jobs,
            currently_processing_episode_title=currently_processing_episode_title,
            completed_transcripts_count=int(completed_transcripts_count),
            completed_jobs_count=completed_jobs,
            failed_jobs_count=failed_jobs,
            transcript_unavailable_count=transcript_unavailable_count,
            ai_analysis_pending_count=ai_analysis_pending_count,
        ),
    )


@router.post("/pause", response_model=APIResponse[MonitoringStatusData])
def pause_monitoring_automation(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[MonitoringStatusData]:
    monitoring_scheduler.pause()
    status_resp = get_monitoring_status(current_user=current_user, db=db)
    status_resp.message = "Scheduled monitoring automation paused."
    return status_resp


@router.post("/resume", response_model=APIResponse[MonitoringStatusData])
def resume_monitoring_automation(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[MonitoringStatusData]:
    monitoring_scheduler.resume()
    status_resp = get_monitoring_status(current_user=current_user, db=db)
    status_resp.message = "Scheduled monitoring automation resumed."
    return status_resp


@router.post("/check", response_model=APIResponse[MonitoringCheckSummaryData])
def trigger_manual_check(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[MonitoringCheckSummaryData]:
    summary = monitoring_service.run_manual_check_for_user(db, current_user)
    return APIResponse(message="Manual monitoring check completed.", data=summary)


@router.post(
    "/backfill-youtube-durations",
    response_model=APIResponse[YouTubeDurationBackfillSummaryData],
)
def backfill_youtube_durations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[YouTubeDurationBackfillSummaryData]:
    summary = monitoring_service.backfill_youtube_durations_for_user(db, current_user)
    return APIResponse(
        message="YouTube duration backfill completed.",
        data=summary,
    )
