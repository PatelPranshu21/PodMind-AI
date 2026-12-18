from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.chat import (
    AskQuestionRequest,
    AskQuestionResponseData,
    ChatMessageRead,
    ConversationDetailRead,
    ConversationRead,
    CreateConversationRequest,
)
from app.schemas.common import APIResponse
from app.services.chat_service import podcast_chat_service

router = APIRouter(tags=["Ask the Podcast"])


@router.post(
    "/episodes/{episode_id}/chat/conversations",
    response_model=APIResponse[ConversationRead],
    status_code=status.HTTP_201_CREATED,
)
def create_conversation(
    episode_id: UUID,
    payload: CreateConversationRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[ConversationRead]:
    title = payload.title if payload else None
    conv = podcast_chat_service.create_conversation(db, current_user, episode_id, title=title)
    return APIResponse(message="Conversation created.", data=conv)


@router.get(
    "/episodes/{episode_id}/chat/conversations",
    response_model=APIResponse[list[ConversationRead]],
)
def list_episode_conversations(
    episode_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[list[ConversationRead]]:
    convs = podcast_chat_service.list_episode_conversations(db, current_user, episode_id)
    return APIResponse(message="Conversations retrieved.", data=convs)


@router.get(
    "/chat/conversations/{conversation_id}",
    response_model=APIResponse[ConversationDetailRead],
)
def get_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[ConversationDetailRead]:
    detail = podcast_chat_service.get_conversation_detail(db, current_user, conversation_id)
    return APIResponse(message="Conversation retrieved.", data=detail)


@router.delete(
    "/chat/conversations/{conversation_id}",
    response_model=APIResponse[None],
)
def delete_conversation(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[None]:
    podcast_chat_service.delete_conversation(db, current_user, conversation_id)
    return APIResponse(message="Conversation deleted.", data=None)


@router.post(
    "/chat/conversations/{conversation_id}/messages",
    response_model=APIResponse[AskQuestionResponseData],
    status_code=status.HTTP_201_CREATED,
)
def send_chat_message(
    conversation_id: UUID,
    payload: AskQuestionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[AskQuestionResponseData]:
    data = podcast_chat_service.ask_question(db, current_user, conversation_id, payload.question)
    return APIResponse(message="Answer generated.", data=data)


@router.get(
    "/chat/conversations/{conversation_id}/messages",
    response_model=APIResponse[list[ChatMessageRead]],
)
def list_chat_messages(
    conversation_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> APIResponse[list[ChatMessageRead]]:
    msgs = podcast_chat_service.list_messages(db, current_user, conversation_id)
    return APIResponse(message="Messages retrieved.", data=msgs)
