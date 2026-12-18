from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

VALID_WEEKDAYS = {
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
}


class EmailDigestPreferenceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    enabled: bool
    frequency: str
    delivery_time: str
    timezone: str
    weekly_day: str
    max_recommendations: int
    minimum_relevance_score: float
    email_delivery_configured: bool = False
    email_enabled_globally: bool = False
    updated_at: datetime


class EmailDigestPreferenceUpdate(BaseModel):
    enabled: bool = False
    frequency: str = Field(default="daily", pattern="^(daily|weekly)$")
    delivery_time: str = Field(default="08:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    weekly_day: str = Field(default="monday")
    max_recommendations: int = Field(default=5, ge=1, le=20)
    minimum_relevance_score: float = Field(default=50.0, ge=0.0, le=100.0)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: str) -> str:
        cleaned = v.strip()
        try:
            ZoneInfo(cleaned)
        except ZoneInfoNotFoundError:
            raise ValueError(f"Invalid IANA timezone: {cleaned}")
        return cleaned

    @field_validator("weekly_day")
    @classmethod
    def validate_weekly_day(cls, v: str) -> str:
        low = v.strip().lower()
        if low not in VALID_WEEKDAYS:
            raise ValueError(f"weekly_day must be one of: {', '.join(sorted(VALID_WEEKDAYS))}")
        return low


class EmailDigestHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    period_key: str
    scheduled_at: datetime
    sent_at: datetime | None = None
    frequency: str
    status: str
    recipient_email: str
    recommendation_count: int
    provider_message_id: str | None = None
    error_message: str | None = None
    created_at: datetime


class EmailHistoryData(BaseModel):
    items: list[EmailDigestHistoryRead]
    total: int
    page: int
    page_size: int


class DigestPreviewData(BaseModel):
    subject: str
    recommendation_count: int
    html_body: str
    text_body: str


class UnsubscribeRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
