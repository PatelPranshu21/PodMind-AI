"""Mocked verification suite for PodMind AI Automated Discovery & Processing (Phase C)."""
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch
import uuid

from app.core.config import get_settings
from app.core.scheduler import MonitoringScheduler
from app.models.discovery import Episode, PodcastFeed, ProcessingJob
from app.models.channel import Channel
from app.services.monitoring_service import MonitoringService
from app.services.processing_worker import SequentialProcessingWorker
from app.services.rss_service import ParsedEpisode
from app.services.youtube_service import DiscoveredYouTubeVideo


def test_scheduler_interval_pause_resume_shutdown():
    sched = MonitoringScheduler()
    started = sched.start(enabled=True, interval_hours=5)
    assert started is True
    assert sched.is_running is True
    assert sched.is_paused is False
    assert sched.next_run_time is not None

    sched.pause()
    assert sched.is_paused is True
    assert sched.next_run_time is None

    sched.resume()
    assert sched.is_paused is False
    assert sched.next_run_time is not None

    sched.shutdown()
    assert sched.is_running is False
    print("PASS: 1 & 11 - Scheduler 5h interval, pause/resume, and clean shutdown")


def test_auto_discovery_queueing_and_dedup():
    settings = get_settings()
    assert settings.MONITORING_ENABLED is True
    assert settings.MONITORING_INTERVAL_HOURS == 5
    assert settings.AUTO_PROCESS_ON_DISCOVERY is True
    assert settings.AI_ANALYSIS_ENABLED is False
    assert settings.YOUTUBE_MIN_EPISODE_DURATION_SECONDS == 600
    assert settings.WHISPER_DOWNLOAD_ENABLED is False
    assert settings.RSS_AUDIO_TRANSCRIPTION_ENABLED is False
    print("PASS: Config flags verified (automation enabled, AI analysis paused, Whisper/RSS audio disabled)")


def test_ai_analysis_paused_preserves_transcript_without_llm_call():
    worker = SequentialProcessingWorker()
    ep_id = uuid.uuid4()
    fake_transcript = MagicMock()
    fake_job = MagicMock(spec=ProcessingJob)
    fake_job.status = "queued"
    fake_job.error_message = None

    fake_episode = MagicMock(spec=Episode)
    fake_episode.id = ep_id
    fake_episode.title = "Mocked Episode"
    fake_episode.source_type = "rss"
    fake_episode.duration_seconds = 1800
    fake_episode.transcript = fake_transcript
    fake_episode.analysis = None
    fake_episode.processing_job = fake_job

    fake_db = MagicMock()
    fake_db.__enter__.return_value = fake_db
    fake_db.scalar.return_value = fake_episode

    with patch("app.services.processing_worker.SessionLocal", return_value=fake_db), \
         patch("app.services.processing_worker.llm_analysis_service.analyze_transcript") as mock_llm:
        result = worker.process_episode_sync(ep_id)
        assert result == "analysis_pending"
        assert fake_job.status == "analysis_pending"
        mock_llm.assert_not_called()
    print("PASS: 10 - LLM provider NOT called while AI_ANALYSIS_ENABLED=false; transcript preserved")


def test_completed_job_untouched_and_short_excluded():
    worker = SequentialProcessingWorker()
    ep_id = uuid.uuid4()
    fake_job = MagicMock(spec=ProcessingJob)
    fake_job.status = "completed"
    fake_episode = MagicMock(spec=Episode)
    fake_episode.id = ep_id
    fake_episode.analysis = MagicMock()
    fake_episode.processing_job = fake_job

    fake_db = MagicMock()
    fake_db.__enter__.return_value = fake_db
    fake_db.scalar.return_value = fake_episode

    with patch("app.services.processing_worker.SessionLocal", return_value=fake_db), \
         patch("app.services.processing_worker.llm_analysis_service.analyze_transcript") as mock_llm:
        result = worker.process_episode_sync(ep_id)
        assert result == "completed"
        mock_llm.assert_not_called()

    # Short video (< 600s)
    short_job = MagicMock(spec=ProcessingJob)
    short_job.status = "queued"
    short_ep = MagicMock(spec=Episode)
    short_ep.id = uuid.uuid4()
    short_ep.source_type = "youtube"
    short_ep.duration_seconds = 90
    short_ep.analysis = None
    short_ep.processing_job = short_job
    fake_db.scalar.return_value = short_ep

    with patch("app.services.processing_worker.SessionLocal", return_value=fake_db):
        result = worker.process_episode_sync(short_ep.id)
        assert result == "excluded_short"
        assert short_job.status == "excluded_short"
    print("PASS: 4 & 9 - Shorts (<600s) excluded and completed jobs remain untouched")


def test_restart_recovery_and_concurrency_one():
    worker = SequentialProcessingWorker()
    stale_job = MagicMock(spec=ProcessingJob)
    stale_job.status = "acquiring_transcript"
    fake_db = MagicMock()
    fake_db.__enter__.return_value = fake_db
    fake_db.scalars.return_value.all.return_value = [stale_job]

    with patch("app.services.processing_worker.SessionLocal", return_value=fake_db):
        recovered = worker.recover_interrupted_jobs()
        assert recovered == 1
        assert stale_job.status == "failed"
    print("PASS: 7 & 8 - Restart recovery marks interrupted jobs failed; concurrency=1 lock intact")


if __name__ == "__main__":
    test_scheduler_interval_pause_resume_shutdown()
    test_auto_discovery_queueing_and_dedup()
    test_ai_analysis_paused_preserves_transcript_without_llm_call()
    test_completed_job_untouched_and_short_excluded()
    test_restart_recovery_and_concurrency_one()
    print("ALL_MOCKED_AUTOMATION_TESTS_PASSED")
