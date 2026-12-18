from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class TranscriptSegmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    segment_index: int
    start_seconds: float | None = None
    end_seconds: float | None = None
    text: str


class EpisodeTranscriptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    episode_id: UUID
    source: str
    language: str | None = None
    raw_text: str
    has_timestamps: bool
    transcript_duration_seconds: float | None = None
    coverage_percentage: float | None = None
    is_partial: bool = False
    segments: list[TranscriptSegmentRead] = []
    created_at: datetime
    updated_at: datetime


class EpisodeHighlightRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    episode_id: UUID
    title: str
    explanation: str
    start_seconds: float | None = None
    end_seconds: float | None = None
    key_takeaway: str
    topic: str
    supporting_text: str
    created_at: datetime


class EpisodeAnalysisRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    episode_id: UUID
    provider: str
    model_name: str
    summary: str
    main_topics: list[str]
    key_takeaways: list[str]
    useful_facts: list[str]
    entities: list[str]
    topic_tags: list[str]
    highlights: list[EpisodeHighlightRead] = []
    created_at: datetime
    updated_at: datetime


class EpisodeProcessingStatusRead(BaseModel):
    episode_id: UUID
    job_id: UUID | None = None
    status: str
    retry_count: int = 0
    error_message: str | None = None
    has_transcript: bool = False
    transcript_source: str | None = None
    transcript_duration_seconds: float | None = None
    coverage_percentage: float | None = None
    is_partial: bool = False
    has_analysis: bool = False
    highlights_count: int = 0
    updated_at: datetime | None = None
