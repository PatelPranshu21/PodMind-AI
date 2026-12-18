"""Mocked tests for Free Transcript Acquisition Priority (RSS -> YouTube -> Publisher)."""
from types import SimpleNamespace
from unittest.mock import patch

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.services.transcript_service import (
    PublisherTranscriptProvider,
    RSSTranscriptProvider,
    TranscriptAcquisitionService,
    YouTubeAuthorizedCaptionProvider,
)

SAMPLE_VTT = b"""WEBVTT

00:01:00.000 --> 00:01:25.000
Artificial intelligence and startup engineering are evolving rapidly across modern podcasts.

00:01:26.000 --> 00:01:55.000
Local TF-IDF similarity ranks relevant segments accurately without calling external LLMs.
"""


def test_priority_order_and_rss_success():
    ep = SimpleNamespace(
        source_type="rss",
        transcript_url="https://publisher.example.com/ep1.vtt",
        description="Transcript: https://publisher.example.com/alt.txt",
        media_url="https://publisher.example.com/ep1.mp3",
    )
    svc = TranscriptAcquisitionService()
    with patch(
        "app.services.transcript_service.fetch_url_safely",
        return_value=("https://publisher.example.com/ep1.vtt", SAMPLE_VTT),
    ):
        outcome = svc.acquire_with_reason(ep)
        assert outcome.acquired is not None
        assert outcome.acquired.source == "rss_transcript"
        assert outcome.acquired.transcript.has_timestamps is True
        assert len(outcome.acquired.transcript.segments) == 2
        assert outcome.acquired.transcript.segments[0].start_seconds == 60.0
    print("PASS: Priority 1 RSS transcript success + timestamp preservation")


def test_youtube_authorized_caption_and_publisher_fallback():
    ep = SimpleNamespace(
        source_type="youtube",
        transcript_url=None,
        description="Read the full official transcript at https://officialpod.example.com/episodes/42/transcript.vtt",
        media_url="https://www.youtube.com/watch?v=abc123",
    )
    svc = TranscriptAcquisitionService()
    with patch(
        "app.services.transcript_service.fetch_url_safely",
        return_value=("https://officialpod.example.com/episodes/42/transcript.vtt", SAMPLE_VTT),
    ):
        outcome = svc.acquire_with_reason(ep)
        assert outcome.acquired is not None
        assert outcome.acquired.source == "publisher_transcript"
        assert outcome.acquired.transcript.has_timestamps is True
    print("PASS: Priority 2 YouTube (no scraping) -> Priority 3 Publisher transcript fallback")


def test_html_error_page_and_empty_rejected():
    ep_html = SimpleNamespace(
        source_type="rss",
        transcript_url=None,
        description="Transcript: https://officialpod.example.com/transcript/404",
        media_url=None,
    )
    svc = TranscriptAcquisitionService()
    with patch(
        "app.services.transcript_service.fetch_url_safely",
        return_value=("https://officialpod.example.com/transcript/404", b"<!DOCTYPE html><html><body>404 Not Found</body></html>"),
    ):
        outcome = svc.acquire_with_reason(ep_html)
        assert outcome.acquired is None
        assert "HTML page" in outcome.reason

    with patch(
        "app.services.transcript_service.fetch_url_safely",
        return_value=("https://officialpod.example.com/transcript/empty.txt", b"   "),
    ):
        outcome = svc.acquire_with_reason(ep_html)
        assert outcome.acquired is None
        assert "empty" in outcome.reason.lower()
    print("PASS: HTML error page and empty transcript rejected cleanly")


def test_ssrf_protection_and_no_transcript_unavailable():
    ep_ssrf = SimpleNamespace(
        source_type="rss",
        transcript_url=None,
        description="Transcript: http://127.0.0.1:8000/transcript.txt",
        media_url=None,
    )
    svc = TranscriptAcquisitionService()
    outcome = svc.acquire_with_reason(ep_ssrf)
    assert outcome.acquired is None
    assert outcome.reason != ""

    ep_none = SimpleNamespace(
        source_type="rss",
        transcript_url=None,
        description="Just regular show notes with https://example.com/sponsor link.",
        media_url="https://example.com/audio.mp3",
    )
    assert PublisherTranscriptProvider.extract_candidate_urls(ep_none.description) == []
    outcome_none = svc.acquire_with_reason(ep_none)
    assert outcome_none.acquired is None
    assert "disabled" in outcome_none.reason.lower()
    print("PASS: SSRF blocked, non-transcript links ignored, Whisper remains disabled")


def test_safety_flags():
    s = get_settings()
    assert s.MONITORING_ENABLED is True
    assert s.MONITORING_INTERVAL_HOURS == 5
    assert s.AUTO_PROCESS_ON_DISCOVERY is True
    assert s.AI_ANALYSIS_ENABLED is False
    assert s.RSS_AUDIO_TRANSCRIPTION_ENABLED is False
    assert s.WHISPER_DOWNLOAD_ENABLED is False
    assert s.EMAIL_ENABLED is False
    print("PASS: All resource and cost safety flags preserved")


if __name__ == "__main__":
    test_priority_order_and_rss_success()
    test_youtube_authorized_caption_and_publisher_fallback()
    test_html_error_page_and_empty_rejected()
    test_ssrf_protection_and_no_transcript_unavailable()
    test_safety_flags()
    print("ALL_FREE_TRANSCRIPT_PROVIDER_TESTS_PASSED")
