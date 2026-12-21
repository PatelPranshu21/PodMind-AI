from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AddFeedRequest(BaseModel):
    feed_url: str = Field(min_length=8, max_length=1024)


class PodcastFeedRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    feed_url: str
    title: str
    description: str | None = None
    image_url: str | None = None
    last_checked_at: datetime | None = None
    status: str
    followed_at: datetime


class PodcastFeedsData(BaseModel):
    items: list[PodcastFeedRead]
    total: int
    page: int
    page_size: int


class EpisodeRead(BaseModel):
    id: UUID
    source_type: str
    external_id: str
    source_name: str
    channel_id: UUID | None = None
    feed_id: UUID | None = None
    title: str
    description: str | None = None
    thumbnail_url: str | None = None
    published_at: datetime | None = None
    media_url: str | None = None
    duration_seconds: int | None = None
    processing_status: str | None = None
    created_at: datetime


class EpisodesData(BaseModel):
    items: list[EpisodeRead]
    total: int
    page: int
    page_size: int


class ProcessingJobRead(BaseModel):
    id: UUID
    episode_id: UUID
    episode_title: str
    source_type: str
    status: str
    retry_count: int
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class ProcessingJobsData(BaseModel):
    items: list[ProcessingJobRead]
    total: int
    page: int
    page_size: int


class MonitoringStatusData(BaseModel):
    monitoring_enabled: bool
    monitoring_interval_hours: int
    scheduler_running: bool
    automation_paused: bool = False
    auto_process_on_discovery: bool = False
    ai_analysis_enabled: bool = False
    ai_analysis_status: str = "not_enabled"
    ai_analysis_error: str | None = None
    monitoring_status: str = "not_enabled"
    monitoring_error: str | None = None
    youtube_api_configured: bool
    last_checked_at: datetime | None = None
    next_scheduled_check_at: datetime | None = None
    followed_channels_count: int
    followed_feeds_count: int
    pending_jobs_count: int
    discovered_jobs_count: int = 0
    queued_jobs_count: int = 0
    processing_jobs_count: int = 0
    currently_processing_episode_title: str | None = None
    completed_transcripts_count: int = 0
    completed_jobs_count: int = 0
    failed_jobs_count: int = 0
    transcript_unavailable_count: int = 0
    ai_analysis_pending_count: int = 0


class MonitoringCheckSummaryData(BaseModel):
    checked_channels: int
    checked_feeds: int
    new_episodes: int
    new_jobs: int
    skipped_short_videos: int = 0
    skipped_unavailable_videos: int = 0
    skipped_sources: list[str]
    errors: list[str]
    checked_at: datetime


class YouTubeDurationBackfillSummaryData(BaseModel):
    scanned_episodes: int
    updated_durations: int
    eligible_long_videos: int
    excluded_short_videos: int
    unavailable_videos: int
    failed_lookups: int
    errors: list[str] = []
