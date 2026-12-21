from fastapi import APIRouter, BackgroundTasks, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.channel import (
    ChannelSearchData,
    FollowedChannelRead,
    FollowedChannelsData,
)
from app.schemas.common import APIResponse
from app.services.channel_service import channel_service

router = APIRouter(tags=["Channels"])


@router.get("/channels/search", response_model=APIResponse[ChannelSearchData])
def search_channels(
    q: str = Query(..., min_length=1, max_length=100, description="YouTube channel search query"),
    max_results: int = Query(default=10, ge=1, le=25),
    page_token: str | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[ChannelSearchData]:
    data = channel_service.search_channels(
        db=db,
        user=current_user,
        query=q,
        max_results=max_results,
        page_token=page_token,
    )
    return APIResponse(
        message="YouTube channels retrieved.",
        data=data,
    )


@router.post(
    "/channels/{channel_id}/follow",
    response_model=APIResponse[FollowedChannelRead],
    status_code=status.HTTP_201_CREATED,
)
def follow_channel(
    channel_id: str,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[FollowedChannelRead]:
    followed = channel_service.follow_channel(db, current_user, channel_id)
    background_tasks.add_task(channel_service.discover_channel_in_background, followed.id)
    return APIResponse(
        message="Channel followed successfully.",
        data=followed,
    )


@router.delete("/channels/{channel_id}/follow", response_model=APIResponse[None])
def unfollow_channel(
    channel_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[None]:
    channel_service.unfollow_channel(db, current_user, channel_id)
    return APIResponse(
        message="Channel unfollowed successfully.",
        data=None,
    )


@router.get("/users/me/channels", response_model=APIResponse[FollowedChannelsData])
def list_my_channels(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[FollowedChannelsData]:
    data = channel_service.list_user_channels(
        db=db,
        user=current_user,
        page=page,
        page_size=page_size,
    )
    return APIResponse(
        message="Followed channels retrieved.",
        data=data,
    )
