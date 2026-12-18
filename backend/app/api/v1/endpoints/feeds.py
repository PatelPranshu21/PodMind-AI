from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.discovery import AddFeedRequest, PodcastFeedRead, PodcastFeedsData
from app.services.monitoring_service import monitoring_service

router = APIRouter(prefix="/feeds", tags=["Podcast Feeds"])


@router.post(
    "",
    response_model=APIResponse[PodcastFeedRead],
    status_code=status.HTTP_201_CREATED,
)
def add_feed(
    payload: AddFeedRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[PodcastFeedRead]:
    feed = monitoring_service.add_feed_for_user(db, current_user, payload.feed_url)
    return APIResponse(message="Podcast feed added successfully.", data=feed)


@router.get("", response_model=APIResponse[PodcastFeedsData])
def list_feeds(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[PodcastFeedsData]:
    data = monitoring_service.list_user_feeds(db, current_user, page=page, page_size=page_size)
    return APIResponse(message="Followed podcast feeds retrieved.", data=data)


@router.delete("/{feed_id}", response_model=APIResponse[None])
def delete_feed(
    feed_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[None]:
    monitoring_service.remove_user_feed(db, current_user, feed_id)
    return APIResponse(message="Podcast feed removed.", data=None)
