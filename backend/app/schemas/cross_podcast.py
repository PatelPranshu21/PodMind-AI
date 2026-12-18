from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CrossPodcastSearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    source_type: str | None = Field(default=None, pattern="^(youtube|rss)$")
    channel_ids: list[UUID] | None = None
    feed_ids: list[UUID] | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
    min_relevance: float = Field(default=0.0, ge=0.0, le=1.0)
    max_episodes: int = Field(default=6, ge=1, le=10)


class CrossPodcastCitationRead(BaseModel):
    id: UUID | None = None
    episode_id: UUID
    episode_title: str
    source_name: str
    source_type: str
    media_url: str | None = None
    transcript_segment_id: UUID
    start_time: float | None = None
    end_time: float | None = None
    relevance_score: float
    excerpt: str


class CrossPodcastSearchResponseData(BaseModel):
    query: str
    answer: str
    common_ideas: list[str] = []
    different_perspectives: list[str] = []
    practical_takeaways: list[str] = []
    single_episode_only: bool = False
    episodes_matched: int = 0
    citations: list[CrossPodcastCitationRead] = []


class CreateCrossConversationRequest(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class CrossPodcastMessageRead(BaseModel):
    id: UUID
    conversation_id: UUID
    role: str
    content: str
    common_ideas: list[str] = []
    different_perspectives: list[str] = []
    practical_takeaways: list[str] = []
    single_episode_only: bool = False
    citations: list[CrossPodcastCitationRead] = []
    created_at: datetime


class CrossPodcastConversationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class CrossPodcastConversationDetailRead(CrossPodcastConversationRead):
    messages: list[CrossPodcastMessageRead] = []


class CrossPodcastAskResponseData(BaseModel):
    user_message: CrossPodcastMessageRead
    assistant_message: CrossPodcastMessageRead
