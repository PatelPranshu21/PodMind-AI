from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.schemas.intelligence import EpisodeHighlightRead


class RecommendationRead(BaseModel):
    id: UUID
    episode_id: UUID
    episode_title: str
    source_type: str
    source_name: str
    thumbnail_url: str | None = None
    published_at: datetime | None = None
    media_url: str | None = None
    episode_summary: str
    relevance_score: float
    matched_interests: list[str]
    matched_topics: list[str]
    recommendation_reason: str
    status: str
    highlights: list[EpisodeHighlightRead] = []
    created_at: datetime
    updated_at: datetime


class RecommendationsData(BaseModel):
    items: list[RecommendationRead]
    total: int
    page: int
    page_size: int
    has_interests: bool


class RecommendationGenerateSummary(BaseModel):
    evaluated_episodes: int
    recommendations_created: int
    recommendations_updated: int
    recommendations_removed: int
    has_interests: bool


class PersonalizedClipRead(BaseModel):
    episode_id: UUID
    episode_title: str
    source_name: str
    source_type: str
    clip_title: str
    what_you_will_learn: str
    matched_interest: str
    relevance_score: float
    start_seconds: float
    end_seconds: float
    media_url: str | None = None
    watch_url: str | None = None


class PersonalizedClipsData(BaseModel):
    items: list[PersonalizedClipRead]
    total: int
    has_interests: bool
    has_recommendations: bool = False
