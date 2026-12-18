from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.common import APIResponse
from app.schemas.cross_podcast import (
    CreateCrossConversationRequest,
    CrossPodcastAskResponseData,
    CrossPodcastConversationDetailRead,
    CrossPodcastConversationRead,
    CrossPodcastMessageRead,
    CrossPodcastSearchRequest,
    CrossPodcastSearchResponseData,
)
from app.services.cross_podcast_service import cross_podcast_service

router = APIRouter(tags=["Cross-Podcast Search & Comparison"])


@router.post(
    "/search/cross-podcast",
    response_model=APIResponse[CrossPodcastSearchResponseData],
)
def search_cross_podcast(
    payload: CrossPodcastSearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[CrossPodcastSearchResponseData]:
    data = cross_podcast_service.search_cross_podcast(db, current_user, payload)
    return APIResponse(message="Cross-podcast search completed.", data=data)


@router.post(
    "/cross-podcast/conversations",
    response_model=APIResponse[CrossPodcastConversationRead],
    status_code=status.HTTP_201_CREATED,
)
def create_cross_conversation(
    payload: CreateCrossConversationRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[CrossPodcastConversationRead]:
    title = payload.title if payload else None
    conv = cross_podcast_service.create_conversation(db, current_user, title=title)
    return APIResponse(message="Cross-podcast conversation created.", data=conv)


@router.get(
    "/cross-podcast/conversations",
    response_model=APIResponse[list[CrossPodcastConversationRead]],
)
def list_cross_conversations(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[list[CrossPodcastConversationRead]]:
    convs = cross_podcast_service.list_conversations(db, current_user)
    return APIResponse(message="Cross-podcast conversations retrieved.", data=convs)


@router.get(
    "/cross-podcast/conversations/{conversation_id}",
    response_model=APIResponse[CrossPodcastConversationDetailRead],
)
def get_cross_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[CrossPodcastConversationDetailRead]:
    detail = cross_podcast_service.get_conversation_detail(db, current_user, conversation_id)
    return APIResponse(message="Cross-podcast conversation retrieved.", data=detail)


@router.delete(
    "/cross-podcast/conversations/{conversation_id}",
    response_model=APIResponse[None],
)
def delete_cross_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[None]:
    cross_podcast_service.delete_conversation(db, current_user, conversation_id)
    return APIResponse(message="Cross-podcast conversation deleted.", data=None)


@router.post(
    "/cross-podcast/conversations/{conversation_id}/messages",
    response_model=APIResponse[CrossPodcastAskResponseData],
    status_code=status.HTTP_201_CREATED,
)
def send_cross_message(
    conversation_id: UUID,
    payload: CrossPodcastSearchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[CrossPodcastAskResponseData]:
    data = cross_podcast_service.ask_in_conversation(db, current_user, conversation_id, payload)
    return APIResponse(message="Cross-podcast answer generated.", data=data)


@router.get(
    "/cross-podcast/conversations/{conversation_id}/messages",
    response_model=APIResponse[list[CrossPodcastMessageRead]],
)
def list_cross_messages(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[list[CrossPodcastMessageRead]]:
    detail = cross_podcast_service.get_conversation_detail(db, current_user, conversation_id)
    return APIResponse(message="Cross-podcast messages retrieved.", data=detail.messages)
