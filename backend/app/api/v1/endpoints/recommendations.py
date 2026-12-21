from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.recommendation import (
    PersonalizedClipsData,
    RecommendationGenerateSummary,
    RecommendationRead,
    RecommendationsData,
)
from app.services.clip_watch_service import clip_watch_service
from app.services.recommendation_service import recommendation_service


class ClipProgressPayload(BaseModel):
    episode_id: UUID
    start_seconds: int = Field(ge=0)
    end_seconds: int = Field(gt=0)
    played_seconds: float = Field(ge=0.0)


class ClipWatchRead(BaseModel):
    episode_id: UUID
    start_seconds: int
    end_seconds: int
    clip_key: str
    played_seconds: float
    progress_ratio: float
    is_watched: bool
    watched_at: datetime | None = None

    model_config = {"from_attributes": True}

router = APIRouter(prefix="/recommendations", tags=["Recommendations"])


@router.get("", response_model=APIResponse[RecommendationsData])
def list_recommendations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    interest: str | None = Query(default=None, max_length=100),
    sort_by: str = Query(default="relevance", pattern="^(relevance|newest|score)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[RecommendationsData]:
    normalized_sort = "newest" if sort_by == "newest" else "relevance"
    data = recommendation_service.list_recommendations(
        db=db,
        user=current_user,
        page=page,
        page_size=page_size,
        interest=interest,
        sort_by=normalized_sort,
        saved_only=False,
    )
    return APIResponse(message="Personalized recommendations retrieved.", data=data)


@router.get("/clips", response_model=APIResponse[PersonalizedClipsData])
def list_personalized_clips(
    limit: int = Query(default=12, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[PersonalizedClipsData]:
    data = recommendation_service.get_personalized_clips(db=db, user=current_user, limit=limit)
    return APIResponse(message="Personalized clips retrieved.", data=data)


@router.get("/saved", response_model=APIResponse[RecommendationsData])
def list_saved_recommendations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[RecommendationsData]:
    data = recommendation_service.list_recommendations(
        db=db,
        user=current_user,
        page=page,
        page_size=page_size,
        saved_only=True,
    )
    return APIResponse(message="Saved recommendations retrieved.", data=data)


@router.post("/generate", response_model=APIResponse[RecommendationGenerateSummary])
def generate_recommendations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[RecommendationGenerateSummary]:
    summary = recommendation_service.generate_for_user(db, current_user)
    return APIResponse(message="Recommendations generated.", data=summary)


@router.post("/clips/progress", response_model=APIResponse[ClipWatchRead])
def record_clip_watch_progress(
    payload: ClipProgressPayload,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[ClipWatchRead]:
    record = clip_watch_service.record_progress(
        db,
        user_id=current_user.id,
        episode_id=payload.episode_id,
        start_seconds=payload.start_seconds,
        end_seconds=payload.end_seconds,
        played_seconds=payload.played_seconds,
    )
    return APIResponse(
        message="Clip playback progress recorded.",
        data=ClipWatchRead.model_validate(record),
    )


@router.get("/{recommendation_id}", response_model=APIResponse[RecommendationRead])
def get_recommendation(
    recommendation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[RecommendationRead]:
    data = recommendation_service.get_recommendation(db, current_user, recommendation_id)
    return APIResponse(message="Recommendation retrieved.", data=data)


@router.post("/{recommendation_id}/save", response_model=APIResponse[RecommendationRead])
def save_recommendation(
    recommendation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[RecommendationRead]:
    data = recommendation_service.update_status(db, current_user, recommendation_id, "saved")
    return APIResponse(message="Recommendation saved.", data=data)


@router.post("/{recommendation_id}/dismiss", response_model=APIResponse[RecommendationRead])
def dismiss_recommendation(
    recommendation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[RecommendationRead]:
    data = recommendation_service.update_status(db, current_user, recommendation_id, "dismissed")
    return APIResponse(message="Recommendation dismissed.", data=data)


@router.post("/{recommendation_id}/view", response_model=APIResponse[RecommendationRead])
def mark_recommendation_viewed(
    recommendation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[RecommendationRead]:
    data = recommendation_service.update_status(db, current_user, recommendation_id, "viewed")
    return APIResponse(message="Recommendation marked as viewed.", data=data)
