from dataclasses import dataclass, field
from datetime import datetime, timezone
import logging
import re
from typing import Any

import httpx
from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.schemas.channel import YouTubeChannelSearchItem

YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
YOUTUBE_VIDEOS_BATCH_SIZE = 50

logger = logging.getLogger(__name__)

_ISO8601_DURATION_RE = re.compile(
    r"^P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?$"
)


def parse_iso8601_duration(duration: str | None) -> int | None:
    """Parse a YouTube ISO 8601 duration string (e.g. PT1H20M, PT45S) into integer seconds.

    Returns None if the value is missing, empty, or invalid.
    """
    if not duration or not isinstance(duration, str):
        return None
    cleaned = duration.strip().upper()
    if cleaned in {"P", "PT"}:
        return None
    match = _ISO8601_DURATION_RE.match(cleaned)
    if not match:
        return None
    if not any(match.group(k) for k in ("days", "hours", "minutes", "seconds")):
        return None
    days = int(match.group("days") or 0)
    hours = int(match.group("hours") or 0)
    minutes = int(match.group("minutes") or 0)
    seconds = int(match.group("seconds") or 0)
    total = days * 86400 + hours * 3600 + minutes * 60 + seconds
    return total if total > 0 else None


@dataclass
class DiscoveredYouTubeVideo:
    video_id: str
    channel_id: str
    title: str
    description: str | None
    thumbnail_url: str | None
    published_at: datetime | None
    video_url: str
    duration_seconds: int | None = None


@dataclass
class YouTubeDiscoveryResult:
    eligible_videos: list[DiscoveredYouTubeVideo] = field(default_factory=list)
    skipped_short_videos: int = 0
    skipped_unavailable_videos: int = 0


class YouTubeService:
    def is_configured(self) -> bool:
        return bool(get_settings().YOUTUBE_API_KEY.strip())

    def _get_api_key(self) -> str:
        settings = get_settings()
        api_key = settings.YOUTUBE_API_KEY.strip()
        if not api_key:
            raise AppException(
                message="YouTube Data API key is not configured on the server. Set YOUTUBE_API_KEY in the backend environment.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                code="YOUTUBE_API_NOT_CONFIGURED",
            )
        return api_key

    def _handle_youtube_error(self, response: httpx.Response) -> None:
        reason = ""
        message = "YouTube Data API request failed."
        try:
            body = response.json()
            err = body.get("error", {})
            message = err.get("message", message)
            errors = err.get("errors", [])
            if errors and isinstance(errors, list):
                reason = str(errors[0].get("reason", ""))
        except Exception:
            pass

        if response.status_code == 403 and reason in {"quotaExceeded", "dailyLimitExceeded"}:
            raise AppException(
                message="YouTube Data API daily quota has been exhausted. Please try again later.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                code="YOUTUBE_QUOTA_EXCEEDED",
            )

        if response.status_code in {400, 403}:
            raise AppException(
                message=f"YouTube API error: {message}",
                status_code=status.HTTP_502_BAD_GATEWAY,
                code="YOUTUBE_API_ERROR",
            )

        raise AppException(
            message="Unable to fetch channel data from YouTube right now.",
            status_code=status.HTTP_502_BAD_GATEWAY,
            code="YOUTUBE_API_ERROR",
        )

    def _request(self, endpoint: str, params: dict[str, Any]) -> dict[str, Any]:
        api_key = self._get_api_key()
        query_params = {**params, "key": api_key}
        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.get(f"{YOUTUBE_API_BASE}/{endpoint}", params=query_params)
        except httpx.TimeoutException:
            raise AppException(
                message="YouTube Data API request timed out. Please try again.",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                code="YOUTUBE_API_TIMEOUT",
            )
        except httpx.HTTPError:
            raise AppException(
                message="Network error while contacting YouTube Data API.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                code="YOUTUBE_NETWORK_ERROR",
            )

        if response.status_code != 200:
            self._handle_youtube_error(response)

        return response.json()

    @staticmethod
    def _extract_thumbnail(snippet: dict[str, Any]) -> str | None:
        thumbnails = snippet.get("thumbnails", {})
        for size in ("medium", "high", "default"):
            url = thumbnails.get(size, {}).get("url")
            if url:
                return str(url)
        return None

    @staticmethod
    def _parse_subscriber_count(statistics: dict[str, Any]) -> int | None:
        if statistics.get("hiddenSubscriberCount"):
            return None
        raw = statistics.get("subscriberCount")
        if raw is None:
            return None
        try:
            return int(raw)
        except (TypeError, ValueError):
            return None

    def search_channels(
        self,
        query: str,
        max_results: int = 10,
        page_token: str | None = None,
    ) -> tuple[list[YouTubeChannelSearchItem], str | None, str | None, int]:
        params: dict[str, Any] = {
            "part": "snippet",
            "type": "channel",
            "q": query.strip(),
            "maxResults": max_results,
        }
        if page_token:
            params["pageToken"] = page_token

        search_data = self._request("search", params)
        raw_items = search_data.get("items", [])
        channel_ids: list[str] = []
        for item in raw_items:
            cid = item.get("id", {}).get("channelId")
            if cid:
                channel_ids.append(str(cid))

        details_by_id: dict[str, dict[str, Any]] = {}
        if channel_ids:
            details_data = self._request(
                "channels",
                {
                    "part": "snippet,statistics",
                    "id": ",".join(channel_ids),
                },
            )
            for detail in details_data.get("items", []):
                did = detail.get("id")
                if did:
                    details_by_id[str(did)] = detail

        results: list[YouTubeChannelSearchItem] = []
        for cid in channel_ids:
            detail = details_by_id.get(cid)
            if not detail:
                continue
            snippet = detail.get("snippet", {})
            statistics = detail.get("statistics", {})
            results.append(
                YouTubeChannelSearchItem(
                    youtube_channel_id=cid,
                    title=str(snippet.get("title", "Untitled Channel")),
                    description=snippet.get("description") or None,
                    thumbnail_url=self._extract_thumbnail(snippet),
                    subscriber_count=self._parse_subscriber_count(statistics),
                )
            )

        page_info = search_data.get("pageInfo", {})
        return (
            results,
            search_data.get("nextPageToken"),
            search_data.get("prevPageToken"),
            int(page_info.get("totalResults", len(results))),
        )

    def fetch_channel_metadata(self, youtube_channel_id: str) -> YouTubeChannelSearchItem:
        data = self._request(
            "channels",
            {
                "part": "snippet,statistics",
                "id": youtube_channel_id.strip(),
            },
        )
        items = data.get("items", [])
        if not items:
            raise AppException(
                message="YouTube channel not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="CHANNEL_NOT_FOUND",
            )
        detail = items[0]
        snippet = detail.get("snippet", {})
        statistics = detail.get("statistics", {})
        return YouTubeChannelSearchItem(
            youtube_channel_id=str(detail["id"]),
            title=str(snippet.get("title", "Untitled Channel")),
            description=snippet.get("description") or None,
            thumbnail_url=self._extract_thumbnail(snippet),
            subscriber_count=self._parse_subscriber_count(statistics),
        )

    def fetch_channel_uploads_playlist_id(self, youtube_channel_id: str) -> str | None:
        data = self._request(
            "channels",
            {
                "part": "contentDetails",
                "id": youtube_channel_id.strip(),
            },
        )
        items = data.get("items", [])
        if not items:
            return None
        return (
            items[0]
            .get("contentDetails", {})
            .get("relatedPlaylists", {})
            .get("uploads")
        )

    def fetch_playlist_videos(
        self,
        playlist_id: str,
        max_results: int = 10,
        page_token: str | None = None,
    ) -> tuple[list[DiscoveredYouTubeVideo], str | None]:
        params: dict[str, Any] = {
            "part": "snippet,contentDetails",
            "playlistId": playlist_id,
            "maxResults": max_results,
        }
        if page_token:
            params["pageToken"] = page_token

        data = self._request("playlistItems", params)
        videos: list[DiscoveredYouTubeVideo] = []
        for item in data.get("items", []):
            snippet = item.get("snippet", {})
            content = item.get("contentDetails", {})
            video_id = content.get("videoId") or snippet.get("resourceId", {}).get("videoId")
            if not video_id:
                continue

            published_raw = content.get("videoPublishedAt") or snippet.get("publishedAt")
            published_at: datetime | None = None
            if published_raw:
                try:
                    dt = datetime.fromisoformat(str(published_raw).replace("Z", "+00:00"))
                    published_at = dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
                except ValueError:
                    published_at = None

            videos.append(
                DiscoveredYouTubeVideo(
                    video_id=str(video_id),
                    channel_id=str(snippet.get("channelId", "")),
                    title=str(snippet.get("title", "Untitled Video"))[:500],
                    description=snippet.get("description") or None,
                    thumbnail_url=self._extract_thumbnail(snippet),
                    published_at=published_at,
                    video_url=f"https://www.youtube.com/watch?v={video_id}",
                )
            )

        return videos, data.get("nextPageToken")

    def fetch_video_details_batch(
        self, video_ids: list[str]
    ) -> dict[str, dict[str, Any]]:
        """Batch-fetch YouTube video metadata (contentDetails, snippet, status) in chunks of 50."""
        details_by_id: dict[str, dict[str, Any]] = {}
        unique_ids = list(dict.fromkeys(vid.strip() for vid in video_ids if vid and vid.strip()))
        for i in range(0, len(unique_ids), YOUTUBE_VIDEOS_BATCH_SIZE):
            batch = unique_ids[i : i + YOUTUBE_VIDEOS_BATCH_SIZE]
            data = self._request(
                "videos",
                {
                    "part": "contentDetails,snippet,status",
                    "id": ",".join(batch),
                },
            )
            for item in data.get("items", []):
                vid = item.get("id")
                if vid:
                    details_by_id[str(vid)] = item
        return details_by_id

    def discover_channel_episodes(
        self,
        youtube_channel_id: str,
        max_results: int = 10,
        existing_video_ids: set[str] | None = None,
        min_duration_seconds: int | None = None,
    ) -> YouTubeDiscoveryResult:
        """Discover eligible full-length YouTube episodes, excluding Shorts/short clips and unavailable videos."""
        settings = get_settings()
        threshold = (
            settings.YOUTUBE_MIN_EPISODE_DURATION_SECONDS
            if min_duration_seconds is None
            else min_duration_seconds
        )
        known_ids = existing_video_ids or set()

        uploads_playlist_id = self.fetch_channel_uploads_playlist_id(youtube_channel_id)
        if not uploads_playlist_id:
            return YouTubeDiscoveryResult()

        playlist_videos, _ = self.fetch_playlist_videos(
            uploads_playlist_id, max_results=max_results
        )
        if not playlist_videos:
            return YouTubeDiscoveryResult()

        # Skip videos.list lookup for videos already stored in PostgreSQL
        new_candidates = [v for v in playlist_videos if v.video_id not in known_ids]
        if not new_candidates:
            return YouTubeDiscoveryResult()

        details_by_id = self.fetch_video_details_batch([v.video_id for v in new_candidates])

        result = YouTubeDiscoveryResult()
        for video in new_candidates:
            detail = details_by_id.get(video.video_id)
            if detail is None:
                logger.info(
                    "Skipping unavailable YouTube video %s (%s): not returned by videos.list",
                    video.video_id,
                    video.title,
                )
                result.skipped_unavailable_videos += 1
                continue

            status_info = detail.get("status", {})
            privacy = str(status_info.get("privacyStatus", "")).lower()
            upload_status = str(status_info.get("uploadStatus", "")).lower()
            if privacy == "private" or upload_status in {"deleted", "rejected", "failed"}:
                logger.info(
                    "Skipping unavailable YouTube video %s (%s): privacy=%s uploadStatus=%s",
                    video.video_id,
                    video.title,
                    privacy,
                    upload_status,
                )
                result.skipped_unavailable_videos += 1
                continue

            raw_duration = detail.get("contentDetails", {}).get("duration")
            duration_seconds = parse_iso8601_duration(raw_duration)
            if duration_seconds is None:
                logger.info(
                    "Skipping YouTube video %s (%s): missing or invalid duration (%r)",
                    video.video_id,
                    video.title,
                    raw_duration,
                )
                result.skipped_unavailable_videos += 1
                continue

            if duration_seconds <= threshold:
                logger.info(
                    "Skipping short YouTube video %s (%s): duration=%ds <= min=%ds",
                    video.video_id,
                    video.title,
                    duration_seconds,
                    threshold,
                )
                result.skipped_short_videos += 1
                continue

            video.duration_seconds = duration_seconds
            result.eligible_videos.append(video)

        return result

    def discover_channel_videos(
        self, youtube_channel_id: str, max_results: int = 10
    ) -> list[DiscoveredYouTubeVideo]:
        uploads_playlist_id = self.fetch_channel_uploads_playlist_id(youtube_channel_id)
        if not uploads_playlist_id:
            return []
        videos, _ = self.fetch_playlist_videos(uploads_playlist_id, max_results=max_results)
        return videos


youtube_service = YouTubeService()
