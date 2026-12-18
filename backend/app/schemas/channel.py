from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class YouTubeChannelSearchItem(BaseModel):
    youtube_channel_id: str
    title: str
    description: str | None = None
    thumbnail_url: str | None = None
    subscriber_count: int | None = None
    is_followed: bool = False


class ChannelSearchData(BaseModel):
    items: list[YouTubeChannelSearchItem]
    next_page_token: str | None = None
    prev_page_token: str | None = None
    total_results: int = 0


class FollowedChannelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    youtube_channel_id: str
    title: str
    description: str | None = None
    thumbnail_url: str | None = None
    subscriber_count: int | None = None
    followed_at: datetime


class FollowedChannelsData(BaseModel):
    items: list[FollowedChannelRead]
    total: int
    page: int
    page_size: int
