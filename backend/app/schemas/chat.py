from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CreateConversationRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class AskQuestionRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)


class ChatCitationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    transcript_segment_id: UUID
    start_time: float | None = None
    end_time: float | None = None
    relevance_score: float
    excerpt: str = ""


class ChatMessageRead(BaseModel):
    id: UUID
    conversation_id: UUID
    role: str
    content: str
    citations: list[ChatCitationRead] = []
    created_at: datetime


class ConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    episode_id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ConversationDetailRead(ConversationRead):
    messages: list[ChatMessageRead] = []


class AskQuestionResponseData(BaseModel):
    user_message: ChatMessageRead
    assistant_message: ChatMessageRead
