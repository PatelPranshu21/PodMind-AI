from abc import ABC, abstractmethod
from dataclasses import dataclass
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlparse

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.core.url_safety import fetch_url_safely
from app.models.discovery import Episode
from app.services.transcript_parser import ParsedTranscript, parse_transcript_file
from app.services.whisper_service import ALLOWED_AUDIO_EXTENSIONS, whisper_service


@dataclass
class AcquiredTranscript:
    source: str  # "rss_transcript" | "youtube_captions" | "publisher_transcript" | "whisper"
    transcript: ParsedTranscript


_URL_RE = re.compile(r"https?://[^\s<>\"')\]}]+", re.IGNORECASE)
_HTML_MARKERS = ("<!doctype", "<html", "<head", "<body", "<script", "404 not found", "access denied")


def _validate_and_parse_transcript_bytes(
    final_url: str, raw_bytes: bytes, max_bytes: int
) -> ParsedTranscript:
    if not raw_bytes or not raw_bytes.strip():
        raise AppException(message="Transcript payload is empty.", status_code=400, code="EMPTY_TRANSCRIPT")

    head_lower = raw_bytes[:512].decode("utf-8", errors="ignore").lstrip("\ufeff").strip().lower()
    if any(marker in head_lower for marker in _HTML_MARKERS):
        raise AppException(
            message="URL returned an HTML page instead of a valid transcript.",
            status_code=400,
            code="INVALID_TRANSCRIPT_HTML",
        )

    parsed_path = urlparse(final_url).path
    filename = Path(parsed_path).name or "transcript.txt"
    if not any(filename.lower().endswith(ext) for ext in (".txt", ".srt", ".vtt")):
        head_upper = raw_bytes[:32].decode("utf-8", errors="ignore").lstrip("\ufeff").upper()
        if head_upper.startswith("WEBVTT"):
            filename = "transcript.vtt"
        elif "-->" in raw_bytes[:200].decode("utf-8", errors="ignore"):
            filename = "transcript.srt"
        else:
            filename = "transcript.txt"

    parsed = parse_transcript_file(filename, raw_bytes, max_bytes=max_bytes)
    if len((parsed.raw_text or "").strip()) < 60:
        raise AppException(
            message="Transcript content is too short to be a valid episode transcript.",
            status_code=400,
            code="TRANSCRIPT_TOO_SHORT",
        )
    return parsed


@dataclass
class AcquisitionOutcome:
    acquired: AcquiredTranscript | None = None
    reason: str = ""


class TranscriptProvider(ABC):
    """Modular base class for permitted transcript acquisition providers."""

    @abstractmethod
    def can_handle(self, episode: Episode) -> bool:
        raise NotImplementedError

    @abstractmethod
    def acquire(self, episode: Episode) -> AcquisitionOutcome:
        raise NotImplementedError


class YouTubeAuthorizedCaptionProvider(TranscriptProvider):
    """Priority 1: Authorized YouTube captions integration.

    Respects YouTube API permissions: does NOT scrape YouTube or use
    undocumented endpoints. Returns unavailable unless an authorized caption
    integration is configured and permitted for the video.
    """

    def can_handle(self, episode: Episode) -> bool:
        return episode.source_type == "youtube"

    def acquire(self, episode: Episode) -> AcquisitionOutcome:
        return AcquisitionOutcome(
            acquired=None,
            reason=(
                "Authorized YouTube captions are unavailable for this video "
                "(YouTube Data API caption downloads require channel-owner OAuth permission)."
            ),
        )


class RSSTranscriptProvider(TranscriptProvider):
    """Priority 2: Fetch and parse permitted RSS/Atom <podcast:transcript> links safely."""

    def can_handle(self, episode: Episode) -> bool:
        return episode.source_type == "rss" and bool(episode.transcript_url)

    def acquire(self, episode: Episode) -> AcquisitionOutcome:
        if not episode.transcript_url:
            return AcquisitionOutcome(acquired=None, reason="No RSS transcript URL in feed.")

        settings = get_settings()
        max_bytes = settings.MAX_TRANSCRIPT_FILE_SIZE_MB * 1024 * 1024
        try:
            final_url, raw_bytes = fetch_url_safely(
                episode.transcript_url, max_bytes=max_bytes, timeout=15.0
            )
            parsed = _validate_and_parse_transcript_bytes(final_url, raw_bytes, max_bytes)
            return AcquisitionOutcome(
                acquired=AcquiredTranscript(source="rss_transcript", transcript=parsed),
                reason="",
            )
        except AppException as exc:
            return AcquisitionOutcome(
                acquired=None,
                reason=f"RSS transcript fetch/parse failed: {exc.message}",
            )
        except Exception:
            return AcquisitionOutcome(
                acquired=None,
                reason="RSS transcript could not be retrieved or parsed.",
            )


class PublisherTranscriptProvider(TranscriptProvider):
    """Priority 3: Fetch explicit publisher-provided public transcript links from episode descriptions.

    - Only inspects explicit HTTP/HTTPS links in `episode.description` that reference
      transcripts (e.g., `.vtt`, `.srt`, `.txt` or `transcript` in URL path/query).
    - Reuses `fetch_url_safely` (full SSRF protection, timeouts, size limits).
    - Never crawls websites, never downloads audio, and rejects HTML error pages.
    """

    @staticmethod
    def extract_candidate_urls(description: str | None) -> list[str]:
        if not description:
            return []
        candidates: list[str] = []
        seen: set[str] = set()
        for match in _URL_RE.finditer(description):
            url = match.group(0).rstrip(".,;:!?")
            low = url.lower()
            parsed = urlparse(url)
            path_q = f"{parsed.path}?{parsed.query}".lower()
            is_transcript_link = (
                path_q.endswith((".vtt", ".srt", ".txt"))
                or "transcript" in path_q
                or "captions" in path_q
            )
            if is_transcript_link and low not in seen:
                seen.add(low)
                candidates.append(url)
        return candidates[:3]

    def can_handle(self, episode: Episode) -> bool:
        return bool(self.extract_candidate_urls(episode.description))

    def acquire(self, episode: Episode) -> AcquisitionOutcome:
        urls = self.extract_candidate_urls(episode.description)
        if not urls:
            return AcquisitionOutcome(
                acquired=None,
                reason="No publisher transcript link found in episode description.",
            )

        settings = get_settings()
        max_bytes = settings.MAX_TRANSCRIPT_FILE_SIZE_MB * 1024 * 1024
        last_reason = "Publisher transcript link did not return a valid transcript."

        for url in urls:
            try:
                final_url, raw_bytes = fetch_url_safely(url, max_bytes=max_bytes, timeout=15.0)
                parsed = _validate_and_parse_transcript_bytes(final_url, raw_bytes, max_bytes)
                return AcquisitionOutcome(
                    acquired=AcquiredTranscript(source="publisher_transcript", transcript=parsed),
                    reason="",
                )
            except AppException as exc:
                last_reason = f"Publisher transcript fetch/parse failed: {exc.message}"
            except Exception:
                last_reason = "Publisher transcript could not be retrieved or parsed."

        return AcquisitionOutcome(acquired=None, reason=last_reason)


class AuthorizedAudioWhisperProvider(TranscriptProvider):
    """Priority 3: Local CPU Whisper fallback for authorized RSS audio enclosures.

    Never downloads YouTube videos just because their URL is public.
    Requires both RSS_AUDIO_TRANSCRIPTION_ENABLED=true and WHISPER_DOWNLOAD_ENABLED=true.
    """

    def can_handle(self, episode: Episode) -> bool:
        return episode.source_type == "rss" and bool(episode.media_url)

    def acquire(self, episode: Episode) -> AcquisitionOutcome:
        settings = get_settings()
        if not settings.RSS_AUDIO_TRANSCRIPTION_ENABLED:
            return AcquisitionOutcome(
                acquired=None,
                reason="Authorized RSS audio transcription is disabled (RSS_AUDIO_TRANSCRIPTION_ENABLED=false).",
            )
        if not settings.WHISPER_DOWNLOAD_ENABLED:
            return AcquisitionOutcome(
                acquired=None,
                reason="Local Whisper model download is disabled (WHISPER_DOWNLOAD_ENABLED=false).",
            )
        if not episode.media_url:
            return AcquisitionOutcome(acquired=None, reason="No audio enclosure URL available.")

        parsed_path = urlparse(episode.media_url).path
        suffix = Path(parsed_path).suffix.lower()
        if suffix not in ALLOWED_AUDIO_EXTENSIONS:
            return AcquisitionOutcome(
                acquired=None,
                reason=f"Audio enclosure format '{suffix or 'unknown'}' is not supported for Whisper transcription.",
            )

        max_bytes = settings.MAX_AUDIO_FILE_SIZE_MB * 1024 * 1024
        temp_path: str | None = None
        try:
            _, audio_bytes = fetch_url_safely(
                episode.media_url, max_bytes=max_bytes, timeout=60.0
            )
            fd, temp_path = tempfile.mkstemp(prefix="podmind_audio_", suffix=suffix)
            with os.fdopen(fd, "wb") as tmp_file:
                tmp_file.write(audio_bytes)

            parsed = whisper_service.transcribe_audio_file(temp_path, cleanup_after=True)
            temp_path = None
            return AcquisitionOutcome(
                acquired=AcquiredTranscript(source="whisper", transcript=parsed),
                reason="",
            )
        except AppException as exc:
            return AcquisitionOutcome(
                acquired=None,
                reason=f"Whisper audio transcription unavailable: {exc.message}",
            )
        except Exception:
            return AcquisitionOutcome(
                acquired=None,
                reason="Whisper audio transcription failed unexpectedly.",
            )
        finally:
            if temp_path and os.path.exists(temp_path):
                try:
                    os.remove(temp_path)
                except OSError:
                    pass


class TranscriptAcquisitionService:
    def __init__(self, providers: list[TranscriptProvider] | None = None) -> None:
        self._providers: list[TranscriptProvider] = (
            providers
            if providers is not None
            else [
                RSSTranscriptProvider(),
                YouTubeAuthorizedCaptionProvider(),
                PublisherTranscriptProvider(),
                AuthorizedAudioWhisperProvider(),
            ]
        )

    def acquire_with_reason(self, episode: Episode) -> AcquisitionOutcome:
        reasons: list[str] = []
        for provider in self._providers:
            if provider.can_handle(episode):
                outcome = provider.acquire(episode)
                if outcome.acquired is not None:
                    return outcome
                if outcome.reason:
                    reasons.append(outcome.reason)
        if not reasons:
            reasons.append(
                "No permitted transcript or authorized audio source is available for this episode."
            )
        return AcquisitionOutcome(acquired=None, reason=" ".join(reasons))

    def acquire_for_episode(self, episode: Episode) -> AcquiredTranscript | None:
        return self.acquire_with_reason(episode).acquired


transcript_acquisition_service = TranscriptAcquisitionService()
