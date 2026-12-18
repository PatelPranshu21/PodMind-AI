from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.discovery import EpisodeRead, EpisodesData
from app.services.monitoring_service import monitoring_service

router = APIRouter(prefix="/episodes", tags=["Episodes"])


@router.get("", response_model=APIResponse[EpisodesData])
def list_episodes(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    source_type: str | None = Query(default=None, pattern="^(youtube|rss)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[EpisodesData]:
    data = monitoring_service.list_user_episodes(
        db=db,
        user=current_user,
        page=page,
        page_size=page_size,
        source_type=source_type,
    )
    return APIResponse(message="Episodes retrieved.", data=data)


@router.get("/{episode_id}", response_model=APIResponse[EpisodeRead])
def get_episode(
    episode_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[EpisodeRead]:
    data = monitoring_service.get_user_episode(db, current_user, episode_id)
    return APIResponse(message="Episode retrieved.", data=data)
