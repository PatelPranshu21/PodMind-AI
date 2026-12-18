from uuid import UUID

from fastapi import APIRouter, Depends, File, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.discovery import Episode, ProcessingJob
from app.models.intelligence import EpisodeAnalysis, EpisodeHighlight, EpisodeTranscript
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.intelligence import (
    EpisodeAnalysisRead,
    EpisodeHighlightRead,
    EpisodeProcessingStatusRead,
    EpisodeTranscriptRead,
)
from app.services.monitoring_service import monitoring_service
from app.services.processing_worker import processing_worker
from app.services.transcript_parser import parse_transcript_file

router = APIRouter(prefix="/episodes", tags=["Episode Intelligence"])


def _ensure_user_episode(db: Session, user: User, episode_id: UUID) -> Episode:
    # Reuses Phase 3 user-isolation check
    monitoring_service.get_user_episode(db, user, episode_id)
    episode = db.get(Episode, episode_id)
    if episode is None:
        raise AppException(
            message="Episode not found.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="EPISODE_NOT_FOUND",
        )
    return episode


@router.get(
    "/{episode_id}/processing",
    response_model=APIResponse[EpisodeProcessingStatusRead],
)
def get_episode_processing_status(
    episode_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[EpisodeProcessingStatusRead]:
    _ensure_user_episode(db, current_user, episode_id)

    job = db.scalar(select(ProcessingJob).where(ProcessingJob.episode_id == episode_id))
    transcript = db.scalar(
        select(EpisodeTranscript).where(EpisodeTranscript.episode_id == episode_id)
    )
    analysis = db.scalar(
        select(EpisodeAnalysis).where(EpisodeAnalysis.episode_id == episode_id)
    )
    highlights_count = (
        db.scalar(
            select(func.count(EpisodeHighlight.id)).where(
                EpisodeHighlight.episode_id == episode_id
            )
        )
        or 0
    )

    return APIResponse(
        message="Episode processing status retrieved.",
        data=EpisodeProcessingStatusRead(
            episode_id=episode_id,
            job_id=job.id if job else None,
            status=job.status if job else "pending",
            retry_count=job.retry_count if job else 0,
            error_message=job.error_message if job else None,
            has_transcript=transcript is not None,
            transcript_source=transcript.source if transcript else None,
            transcript_duration_seconds=(
                transcript.transcript_duration_seconds if transcript else None
            ),
            coverage_percentage=transcript.coverage_percentage if transcript else None,
            is_partial=transcript.is_partial if transcript else False,
            has_analysis=analysis is not None,
            highlights_count=highlights_count,
            updated_at=job.updated_at if job else None,
        ),
    )


@router.post(
    "/{episode_id}/process",
    response_model=APIResponse[EpisodeProcessingStatusRead],
    status_code=status.HTTP_202_ACCEPTED,
)
def trigger_episode_processing(
    episode_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[EpisodeProcessingStatusRead]:
    _ensure_user_episode(db, current_user, episode_id)
    job = processing_worker.enqueue_episode(db, current_user.id, episode_id)
    transcript = db.scalar(
        select(EpisodeTranscript).where(EpisodeTranscript.episode_id == episode_id)
    )
    analysis = db.scalar(
        select(EpisodeAnalysis).where(EpisodeAnalysis.episode_id == episode_id)
    )
    highlights_count = (
        db.scalar(
            select(func.count(EpisodeHighlight.id)).where(
                EpisodeHighlight.episode_id == episode_id
            )
        )
        or 0
    )
    return APIResponse(
        message="Episode queued for sequential processing.",
        data=EpisodeProcessingStatusRead(
            episode_id=episode_id,
            job_id=job.id,
            status=job.status,
            retry_count=job.retry_count,
            error_message=job.error_message,
            has_transcript=transcript is not None,
            transcript_source=transcript.source if transcript else None,
            transcript_duration_seconds=(
                transcript.transcript_duration_seconds if transcript else None
            ),
            coverage_percentage=transcript.coverage_percentage if transcript else None,
            is_partial=transcript.is_partial if transcript else False,
            has_analysis=analysis is not None,
            highlights_count=highlights_count,
            updated_at=job.updated_at,
        ),
    )


@router.post(
    "/{episode_id}/transcript/upload",
    response_model=APIResponse[EpisodeTranscriptRead],
    status_code=status.HTTP_201_CREATED,
)
async def upload_episode_transcript(
    episode_id: UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[EpisodeTranscriptRead]:
    episode = _ensure_user_episode(db, current_user, episode_id)
    settings = get_settings()
    max_bytes = settings.MAX_TRANSCRIPT_FILE_SIZE_MB * 1024 * 1024
    raw_bytes = await file.read()
    parsed = parse_transcript_file(file.filename or "transcript.txt", raw_bytes, max_bytes)
    saved = processing_worker.save_uploaded_transcript(db, episode, parsed, source="user_upload")
    loaded = db.scalar(
        select(EpisodeTranscript)
        .options(joinedload(EpisodeTranscript.segments))
        .where(EpisodeTranscript.id == saved.id)
    )
    return APIResponse(
        message="Transcript uploaded successfully.",
        data=EpisodeTranscriptRead.model_validate(loaded),
    )


@router.get(
    "/{episode_id}/transcript",
    response_model=APIResponse[EpisodeTranscriptRead],
)
def get_episode_transcript(
    episode_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[EpisodeTranscriptRead]:
    _ensure_user_episode(db, current_user, episode_id)
    transcript = db.scalar(
        select(EpisodeTranscript)
        .options(joinedload(EpisodeTranscript.segments))
        .where(EpisodeTranscript.episode_id == episode_id)
    )
    if transcript is None:
        raise AppException(
            message="Transcript is not available for this episode.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="TRANSCRIPT_NOT_FOUND",
        )
    return APIResponse(
        message="Episode transcript retrieved.",
        data=EpisodeTranscriptRead.model_validate(transcript),
    )


@router.get(
    "/{episode_id}/analysis",
    response_model=APIResponse[EpisodeAnalysisRead],
)
def get_episode_analysis(
    episode_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[EpisodeAnalysisRead]:
    _ensure_user_episode(db, current_user, episode_id)
    analysis = db.scalar(
        select(EpisodeAnalysis)
        .options(joinedload(EpisodeAnalysis.highlights))
        .where(EpisodeAnalysis.episode_id == episode_id)
    )
    if analysis is None:
        raise AppException(
            message="AI analysis is not available for this episode yet.",
            status_code=status.HTTP_404_NOT_FOUND,
            code="ANALYSIS_NOT_FOUND",
        )
    return APIResponse(
        message="Episode analysis retrieved.",
        data=EpisodeAnalysisRead.model_validate(analysis),
    )


@router.get(
    "/{episode_id}/highlights",
    response_model=APIResponse[list[EpisodeHighlightRead]],
)
def get_episode_highlights(
    episode_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[list[EpisodeHighlightRead]]:
    _ensure_user_episode(db, current_user, episode_id)
    highlights = list(
        db.scalars(
            select(EpisodeHighlight)
            .where(EpisodeHighlight.episode_id == episode_id)
            .order_by(EpisodeHighlight.start_seconds.asc().nullslast())
        ).all()
    )
    return APIResponse(
        message="Episode highlights retrieved.",
        data=[EpisodeHighlightRead.model_validate(h) for h in highlights],
    )
