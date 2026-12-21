from datetime import datetime, timedelta, timezone
import logging
import threading
import time
from uuid import UUID

from fastapi import status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.db.session import SessionLocal
from app.models.discovery import Episode, ProcessingJob
from app.models.intelligence import (
    EpisodeAnalysis,
    EpisodeHighlight,
    EpisodeTranscript,
    TranscriptSegment,
)
from app.services.llm_service import (
    LLMNotConfiguredError,
    LLMOutputValidationError,
    LLMProviderError,
    llm_analysis_service,
)
from app.services.transcript_parser import ParsedTranscript
from app.services.transcript_service import transcript_acquisition_service

logger = logging.getLogger(__name__)

ACTIVE_PROCESSING_STATUSES = {
    "acquiring_transcript",
    "downloading_audio",
    "transcribing",
    "analyzing",
}

EXCLUDED_STATUSES = {"excluded_short", "skipped_unavailable"}


class SequentialProcessingWorker:
    """PostgreSQL-backed single-worker sequential episode processor (concurrency = 1).

    PostgreSQL `processing_jobs` is the single source of truth:
    - Discovery creates jobs with status = 'discovered'.
    - Manual submission (`enqueue_episode`) transitions jobs to status = 'queued'
      and signals `_wake_event`.
    - A single daemon thread claims the next 'queued' row via
      `SELECT ... FOR UPDATE SKIP LOCKED` and processes one episode at a time.
    - On startup, `recover_interrupted_jobs()` safely marks any stale active jobs
      from a previous process as 'failed' so jobs never remain permanently stuck.
    """

    def __init__(self, poll_interval_seconds: float = 5.0) -> None:
        self._poll_interval_seconds = poll_interval_seconds
        self._state_lock = threading.Lock()
        self._process_lock = threading.Lock()
        self._wake_event = threading.Event()
        self._stop_event = threading.Event()
        self._active_episode_id: UUID | None = None
        self._episode_cooldowns: dict[tuple[UUID, UUID], datetime] = {}
        self._thread: threading.Thread | None = None

    @property
    def active_episode_id(self) -> UUID | None:
        with self._state_lock:
            return self._active_episode_id

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def recover_interrupted_jobs(self) -> int:
        """Mark stale active jobs from a previous server process as failed so they can be retried."""
        if self.active_episode_id is not None:
            return 0
        try:
            with SessionLocal() as db:
                stale_jobs = list(
                    db.scalars(
                        select(ProcessingJob).where(
                            ProcessingJob.status.in_(ACTIVE_PROCESSING_STATUSES)
                        )
                    ).all()
                )
                for job in stale_jobs:
                    job.status = "failed"
                    job.error_message = (
                        "Interrupted by server restart. Click Process Episode to retry."
                    )
                if stale_jobs:
                    db.commit()
                    logger.warning(
                        "Recovered %d interrupted processing job(s) on startup.",
                        len(stale_jobs),
                    )
                return len(stale_jobs)
        except Exception as exc:
            logger.warning("Startup job recovery skipped: %s", exc)
            return 0

    def wake(self) -> None:
        self._wake_event.set()

    def start(self) -> None:
        if self.is_running:
            return
        self.recover_interrupted_jobs()
        self._stop_event.clear()
        self._wake_event.clear()
        self._thread = threading.Thread(
            target=self._worker_loop,
            name="podmind-sequential-worker",
            daemon=True,
        )
        self._thread.start()

    def shutdown(self) -> None:
        self._stop_event.set()
        self._wake_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=5.0)
        self._thread = None

    def _claim_next_queued_episode_id(self) -> UUID | None:
        """Atomically claim the oldest 'queued' job from PostgreSQL using FOR UPDATE SKIP LOCKED."""
        with SessionLocal() as db:
            job = db.scalar(
                select(ProcessingJob)
                .where(ProcessingJob.status == "queued")
                .order_by(ProcessingJob.updated_at.asc(), ProcessingJob.created_at.asc())
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if job is None:
                return None
            # Mark active inside the same transaction so no other worker can claim it
            job.status = "acquiring_transcript"
            job.error_message = None
            db.commit()
            return job.episode_id

    def _worker_loop(self) -> None:
        while not self._stop_event.is_set():
            episode_id = self._claim_next_queued_episode_id()
            if episode_id is not None:
                self.process_episode_sync(episode_id)
                continue
            self._wake_event.wait(timeout=self._poll_interval_seconds)
            self._wake_event.clear()

    def enqueue_episode(
        self, db: Session, user_id: UUID, episode_id: UUID, bypass_cooldown: bool = False
    ) -> ProcessingJob:
        settings = get_settings()
        now = datetime.now(timezone.utc)

        job = db.scalar(select(ProcessingJob).where(ProcessingJob.episode_id == episode_id))
        if job is None:
            job = ProcessingJob(episode_id=episode_id, status="discovered", retry_count=0)
            db.add(job)
            db.commit()
            db.refresh(job)

        if job.status in ACTIVE_PROCESSING_STATUSES or job.status == "queued":
            return job

        if job.status in EXCLUDED_STATUSES:
            raise AppException(
                message="This episode is excluded from processing (short or unavailable YouTube video).",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="EPISODE_EXCLUDED",
            )

        existing_analysis = db.scalar(
            select(EpisodeAnalysis).where(EpisodeAnalysis.episode_id == episode_id)
        )
        if job.status == "completed" and existing_analysis is not None:
            return job

        cooldown_key = (user_id, episode_id)
        last_req = self._episode_cooldowns.get(cooldown_key)
        if (
            not bypass_cooldown
            and last_req is not None
            and (now - last_req) < timedelta(seconds=settings.MANUAL_PROCESSING_COOLDOWN_SECONDS)
        ):
            remaining = int(
                settings.MANUAL_PROCESSING_COOLDOWN_SECONDS - (now - last_req).total_seconds()
            )
            raise AppException(
                message=f"Retry cooldown active for this episode. Please wait {max(1, remaining)} seconds.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                code="PROCESSING_COOLDOWN",
            )

        job.status = "queued"
        job.error_message = None
        db.commit()
        db.refresh(job)

        with self._state_lock:
            self._episode_cooldowns[cooldown_key] = now
        self._wake_event.set()
        return job

    @staticmethod
    def _compute_coverage(
        episode: Episode, parsed: ParsedTranscript
    ) -> tuple[float | None, float | None, bool]:
        """Compute (transcript_duration_seconds, coverage_percentage, is_partial)."""
        last_ts: float | None = None
        for seg in parsed.segments:
            candidate = seg.end_seconds if seg.end_seconds is not None else seg.start_seconds
            if candidate is not None and (last_ts is None or candidate > last_ts):
                last_ts = candidate

        if last_ts is None:
            return None, None, False

        transcript_dur = round(float(last_ts), 2)
        if episode.duration_seconds and episode.duration_seconds > 0:
            pct = min(100.0, round((transcript_dur / float(episode.duration_seconds)) * 100.0, 1))
            return transcript_dur, pct, pct < 85.0
        return transcript_dur, None, False

    def save_uploaded_transcript(
        self,
        db: Session,
        episode: Episode,
        parsed: ParsedTranscript,
        source: str = "user_upload",
    ) -> EpisodeTranscript:
        existing = db.scalar(
            select(EpisodeTranscript).where(EpisodeTranscript.episode_id == episode.id)
        )
        if existing is not None:
            db.delete(existing)
            db.flush()

        transcript_dur, coverage_pct, is_partial = self._compute_coverage(episode, parsed)

        transcript = EpisodeTranscript(
            episode_id=episode.id,
            source=source,
            language=parsed.language,
            raw_text=parsed.raw_text,
            has_timestamps=parsed.has_timestamps,
            transcript_duration_seconds=transcript_dur,
            coverage_percentage=coverage_pct,
            is_partial=is_partial,
        )
        db.add(transcript)
        db.flush()

        for seg in parsed.segments:
            db.add(
                TranscriptSegment(
                    transcript_id=transcript.id,
                    segment_index=seg.segment_index,
                    start_seconds=seg.start_seconds,
                    end_seconds=seg.end_seconds,
                    text=seg.text,
                )
            )

        job = db.scalar(select(ProcessingJob).where(ProcessingJob.episode_id == episode.id))
        if job is None:
            job = ProcessingJob(episode_id=episode.id, status="discovered", retry_count=0)
            db.add(job)
        elif job.status not in ACTIVE_PROCESSING_STATUSES:
            job.status = "discovered"
            job.error_message = None

        db.commit()
        db.refresh(transcript)
        return transcript

    def process_episode_sync(self, episode_id: UUID) -> str:
        """Process a single episode sequentially under an exclusive lock (concurrency = 1)."""
        settings = get_settings()
        with self._process_lock:
            with self._state_lock:
                self._active_episode_id = episode_id
            try:
                with SessionLocal() as db:
                    episode = db.scalar(
                        select(Episode)
                        .options(
                            joinedload(Episode.transcript).joinedload(EpisodeTranscript.segments),
                            joinedload(Episode.analysis),
                            joinedload(Episode.processing_job),
                        )
                        .where(Episode.id == episode_id)
                    )
                    if episode is None:
                        return "not_found"

                    job = episode.processing_job
                    if job is None:
                        job = ProcessingJob(episode_id=episode.id, status="discovered", retry_count=0)
                        db.add(job)
                        db.commit()
                        db.refresh(job)

                    if job.status == "completed" and episode.analysis is not None:
                        return "completed"

                    if job.status in EXCLUDED_STATUSES:
                        return job.status

                    if (
                        episode.source_type == "youtube"
                        and episode.duration_seconds is not None
                        and episode.duration_seconds <= settings.YOUTUBE_MIN_EPISODE_DURATION_SECONDS
                    ):
                        job.status = "excluded_short"
                        job.error_message = (
                            f"Excluded from processing: duration {episode.duration_seconds}s is below "
                            f"minimum {settings.YOUTUBE_MIN_EPISODE_DURATION_SECONDS}s."
                        )
                        db.commit()
                        return job.status

                    # Step 1: Acquire transcript if not already stored (reuses existing transcript!)
                    transcript = episode.transcript
                    if transcript is None:
                        job.status = "acquiring_transcript"
                        job.error_message = None
                        db.commit()

                        outcome = transcript_acquisition_service.acquire_with_reason(episode)
                        if outcome.acquired is None:
                            job.status = "transcript_unavailable"
                            job.error_message = (
                                outcome.reason
                                or "No permitted transcript or authorized audio source is available."
                            )
                            db.commit()
                            return job.status

                        acquired = outcome.acquired
                        transcript = self.save_uploaded_transcript(
                            db, episode, acquired.transcript, source=acquired.source
                        )
                        from app.services.recommendation_service import recommendation_service
                        from app.services.tfidf_service import tfidf_similarity_service

                        tfidf_similarity_service.invalidate_cache()
                        recommendation_service.invalidate_clips_cache()
                        try:
                            recommendation_service.refresh_for_episode_followers(db, episode)
                        except Exception as rec_exc:
                            logger.warning(
                                "Post-transcript recommendation refresh skipped for episode %s: %s",
                                episode.id,
                                rec_exc,
                            )
                        transcript = db.scalar(
                            select(EpisodeTranscript)
                            .options(joinedload(EpisodeTranscript.segments))
                            .where(EpisodeTranscript.id == transcript.id)
                        )

                    # Step 2: Analyze transcript with provider-independent LLM service
                    # Prevent duplicate LLM calls if valid analysis already exists
                    if episode.analysis is not None:
                        job.status = "completed"
                        job.error_message = None
                        db.commit()
                        return "completed"

                    if not settings.AI_ANALYSIS_ENABLED:
                        job.status = "analysis_pending"
                        job.error_message = (
                            "AI analysis is paused. Transcript is saved and ready for later analysis."
                        )
                        db.commit()
                        return "analysis_pending"

                    job.status = "analyzing"
                    job.error_message = None
                    db.commit()

                    try:
                        assert transcript is not None
                        result = llm_analysis_service.analyze_transcript(episode.title, transcript)
                    except LLMNotConfiguredError as exc:
                        job.status = "analysis_unavailable"
                        job.error_message = str(exc)
                        db.commit()
                        return job.status
                    except LLMOutputValidationError as exc:
                        job.retry_count += 1
                        job.status = "failed"
                        job.error_message = str(exc)
                        db.commit()
                        return job.status
                    except LLMProviderError as exc:
                        job.retry_count += 1
                        job.status = "failed"
                        job.error_message = str(exc)
                        db.commit()
                        return job.status
                    except Exception as exc:
                        job.retry_count += 1
                        job.status = "failed"
                        job.error_message = f"Processing failed: {exc}"
                        db.commit()
                        return job.status

                    # Step 3: Persist grounded analysis & highlights atomically
                    db.execute(delete(EpisodeHighlight).where(EpisodeHighlight.episode_id == episode.id))
                    db.execute(delete(EpisodeAnalysis).where(EpisodeAnalysis.episode_id == episode.id))
                    db.flush()

                    analysis = EpisodeAnalysis(
                        episode_id=episode.id,
                        provider=result.provider,
                        model_name=result.model_name,
                        summary=result.summary,
                        main_topics=result.main_topics,
                        key_takeaways=result.key_takeaways,
                        useful_facts=result.useful_facts,
                        entities=result.entities,
                        topic_tags=result.topic_tags,
                    )
                    db.add(analysis)
                    db.flush()

                    for h in result.highlights:
                        db.add(
                            EpisodeHighlight(
                                episode_id=episode.id,
                                analysis_id=analysis.id,
                                title=h.title[:300],
                                explanation=h.explanation,
                                start_seconds=h.start_seconds,
                                end_seconds=h.end_seconds,
                                key_takeaway=h.key_takeaway,
                                topic=h.topic[:120],
                                supporting_text=h.supporting_text,
                            )
                        )

                    job.status = "completed"
                    job.error_message = None
                    db.commit()

                    # Step 4: Refresh personalized recommendations & invalidate clip caches
                    from app.services.recommendation_service import recommendation_service
                    from app.services.tfidf_service import tfidf_similarity_service

                    tfidf_similarity_service.invalidate_cache()
                    recommendation_service.invalidate_clips_cache()
                    try:
                        recommendation_service.refresh_for_episode_followers(db, episode)
                    except Exception as rec_exc:
                        logger.warning(
                            "Post-analysis recommendation refresh skipped for episode %s: %s",
                            episode.id,
                            rec_exc,
                        )
                    return "completed"
            finally:
                with self._state_lock:
                    self._active_episode_id = None


processing_worker = SequentialProcessingWorker()
