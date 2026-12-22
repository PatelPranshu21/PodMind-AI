from contextlib import contextmanager
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import httpx


@contextmanager
def _assert_raises(exc_type):
    holder = SimpleNamespace(value=None)
    try:
        yield holder
    except exc_type as exc:
        holder.value = exc
        return
    raise AssertionError(f"Expected {exc_type.__name__} to be raised")

from app.services.llm_service import (
    GroundedAnalysisResult,
    GroundedHighlight,
    LLMAnalysisService,
    LLMOutputValidationError,
    LLMProviderError,
    OpenAICompatibleProvider,
)
from app.services.processing_worker import SequentialProcessingWorker


def _make_segments(count: int, text_len: int = 80):
    segs = []
    for i in range(count):
        segs.append(
            SimpleNamespace(
                segment_index=i,
                start_seconds=float(i * 10),
                end_seconds=float(i * 10 + 9),
                text=f"Segment {i} content " + ("x" * text_len),
            )
        )
    return segs


def _make_transcript(segments=None, raw_text: str = "sample transcript", has_timestamps: bool = True):
    return SimpleNamespace(
        id=uuid4(),
        segments=segments if segments is not None else _make_segments(5, text_len=20),
        raw_text=raw_text,
        has_timestamps=has_timestamps,
    )


def _make_grounded_result() -> GroundedAnalysisResult:
    return GroundedAnalysisResult(
        provider="openai_compatible",
        model_name="openai/gpt-oss-20b",
        summary="A concise grounded summary.",
        main_topics=["Artificial Intelligence", "Startups"],
        key_takeaways=["Key takeaway 1"],
        useful_facts=["Fact 1"],
        entities=["Groq"],
        topic_tags=["ai", "startups"],
        highlights=[
            GroundedHighlight(
                title="AI Highlight",
                explanation="Explains reasoning models.",
                start_seconds=10.0,
                end_seconds=19.0,
                key_takeaway="Reasoning tokens count toward max_tokens.",
                topic="Artificial Intelligence",
                supporting_text="Segment 1 content",
            )
        ],
    )


# ---------------------------------------------------------------------------
# 1. Long transcript & token management tests
# ---------------------------------------------------------------------------
def test_long_transcript_bounded_prompt_preserves_early_middle_late_segments():
    from app.services.llm_service import SYSTEM_PROMPT

    segments = _make_segments(1200, text_len=60)
    transcript = _make_transcript(segments=segments)

    prompt = LLMAnalysisService._build_user_prompt(
        "Long Episode", transcript, max_output_tokens=1536
    )

    total_est_tokens = (
        LLMAnalysisService.estimate_tokens(SYSTEM_PROMPT)
        + LLMAnalysisService.estimate_tokens(prompt)
        + 1536
    )
    assert total_est_tokens <= 4500
    assert "sampled" in prompt
    # Early, middle, and late segments must all be represented
    assert "[0] [0.0s-9.0s]" in prompt
    assert any(f"[{i}]" in prompt for i in range(400, 800))
    assert any(f"[{i}]" in prompt for i in range(800, 1200))


def test_short_transcript_retains_full_content():
    segments = _make_segments(12, text_len=40)
    transcript = _make_transcript(segments=segments)

    prompt = LLMAnalysisService._build_user_prompt(
        "Short Episode", transcript, max_output_tokens=1536
    )
    assert "sampled" not in prompt
    for i in range(12):
        assert f"[{i}]" in prompt


def test_validate_and_ground_handles_markdown_fenced_json_and_real_timestamps():
    segments = _make_segments(30, text_len=20)
    transcript = _make_transcript(segments=segments)
    fenced = (
        "```json\n"
        + json.dumps(
            {
                "summary": "Grounded summary",
                "main_topics": ["AI"],
                "key_takeaways": ["Takeaway"],
                "useful_facts": ["Fact"],
                "entities": ["PodMind"],
                "topic_tags": ["ai"],
                "highlights": [
                    {
                        "title": "Late Highlight",
                        "explanation": "Late section insight",
                        "start_segment_index": 25,
                        "end_segment_index": 27,
                        "key_takeaway": "Late takeaway",
                        "topic": "AI",
                        "supporting_text": "Segment 25 content",
                    }
                ],
            }
        )
        + "\n```"
    )

    result = LLMAnalysisService.validate_and_ground(
        raw_json=fenced,
        transcript=transcript,
        provider_name="openai_compatible",
        model_name="openai/gpt-oss-20b",
    )
    assert result.summary == "Grounded summary"
    assert len(result.highlights) == 1
    assert result.highlights[0].start_seconds == 250.0
    assert result.highlights[0].end_seconds == 279.0


def test_validate_and_ground_rejects_empty_response():
    transcript = _make_transcript()
    with _assert_raises(LLMOutputValidationError):
        LLMAnalysisService.validate_and_ground(
            raw_json="   ",
            transcript=transcript,
            provider_name="openai_compatible",
            model_name="openai/gpt-oss-20b",
        )


def test_validate_and_ground_normalizes_missing_highlight_topic_and_optional_fields():
    segments = _make_segments(10, text_len=20)
    transcript = _make_transcript(segments=segments)
    payload = json.dumps(
        {
            "summary": "Episode summary",
            "main_topics": ["AI Agents"],
            "highlights": [
                {
                    "title": "Why AI Agents Matter",
                    "start_segment_index": 2,
                    "end_segment_index": 4,
                    # topic, explanation, key_takeaway, supporting_text intentionally omitted
                }
            ],
        }
    )
    res = LLMAnalysisService.validate_and_ground(
        raw_json=payload,
        transcript=transcript,
        provider_name="openai_compatible",
        model_name="openai/gpt-oss-20b",
    )
    assert len(res.highlights) == 1
    h = res.highlights[0]
    assert h.title == "Why AI Agents Matter"
    assert h.topic == "AI Agents"
    assert h.start_seconds == 20.0
    assert h.end_seconds == 49.0
    assert "Segment 2 content" in h.supporting_text


def test_validate_and_ground_rejects_invalid_json_and_missing_required_title():
    transcript = _make_transcript()
    with _assert_raises(LLMOutputValidationError):
        LLMAnalysisService.validate_and_ground(
            raw_json="{not valid json",
            transcript=transcript,
            provider_name="openai_compatible",
            model_name="openai/gpt-oss-20b",
        )

    missing_title = json.dumps(
        {
            "summary": "Episode summary",
            "highlights": [{"topic": "AI", "explanation": "Missing title"}],
        }
    )
    with _assert_raises(LLMOutputValidationError):
        LLMAnalysisService.validate_and_ground(
            raw_json=missing_title,
            transcript=transcript,
            provider_name="openai_compatible",
            model_name="openai/gpt-oss-20b",
        )


def test_validate_and_ground_handles_surrounding_explanatory_text():
    transcript = _make_transcript(segments=_make_segments(5, text_len=20))
    wrapped = 'Here is the analysis:\n{"summary": "Clean summary", "main_topics": ["AI"], "highlights": []}\nHope this helps!'
    res = LLMAnalysisService.validate_and_ground(
        raw_json=wrapped,
        transcript=transcript,
        provider_name="openai_compatible",
        model_name="openai/gpt-oss-20b",
    )
    assert res.summary == "Clean summary"
    assert res.main_topics == ["AI"]


def test_analyze_transcript_recovers_from_groq_json_validate_failed_without_resending_transcript():
    transcript = _make_transcript(segments=_make_segments(5, text_len=20))
    mock_provider = MagicMock()
    # First call fails with Groq json_validate_failed containing a truncated JSON draft
    mock_provider.complete_json.side_effect = LLMProviderError(
        "LLM API returned HTTP 400: Failed to validate JSON.",
        status_code=400,
        error_code="json_validate_failed",
        failed_generation='{"summary": "Draft summary", "highlights": [',
    )
    # Bounded repair call returns valid JSON (must NOT contain the full transcript)
    mock_provider.complete_chat_json.return_value = json.dumps(
        {
            "summary": "Draft summary",
            "main_topics": ["AI"],
            "highlights": [
                {
                    "title": "Recovered Highlight",
                    "topic": "AI",
                    "explanation": "Explained clearly",
                    "key_takeaway": "Takeaway",
                    "supporting_text": "Segment 1 content",
                    "start_segment_index": 1,
                    "end_segment_index": 2,
                }
            ],
        }
    )
    svc = LLMAnalysisService(provider=mock_provider)
    with patch("app.services.llm_service.get_settings", return_value=_fake_settings()):
        res = svc.analyze_transcript("Test Ep", transcript)

    assert res.summary == "Draft summary"
    assert len(res.highlights) == 1
    assert res.highlights[0].start_seconds == 10.0
    assert mock_provider.complete_chat_json.call_count == 1
    repair_user_msg = mock_provider.complete_chat_json.call_args.kwargs["messages"][1]["content"]
    assert "Transcript Segments:" not in repair_user_msg


# ---------------------------------------------------------------------------
# 2. Groq 429, 400/401/413, and timeout handling tests (mocked httpx)
# ---------------------------------------------------------------------------
def _fake_settings(max_retries: int = 2):
    return SimpleNamespace(
        LLM_PROVIDER="openai_compatible",
        LLM_API_KEY="test-key-never-logged",
        LLM_BASE_URL="https://api.groq.com/openai/v1",
        LLM_MODEL="openai/gpt-oss-20b",
        LLM_CHAT_TEMPERATURE=0.2,
        LLM_ANALYSIS_MAX_TOKENS=2048,
        LLM_TIMEOUT_SECONDS=30,
        LLM_MAX_RETRIES=max_retries,
        FRONTEND_BASE_URL="http://localhost:5173",
    )


def test_groq_429_uses_bounded_backoff_and_succeeds_on_retry():
    provider = OpenAICompatibleProvider()
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp_429 = httpx.Response(
        429,
        request=req,
        headers={"Retry-After": "1"},
        json={"error": {"message": "Rate limit reached", "code": "rate_limit_exceeded"}},
    )
    resp_200 = httpx.Response(
        200,
        request=req,
        json={"choices": [{"message": {"content": '{"status":"ok"}'}}]},
    )

    with (
        patch("app.services.llm_service.get_settings", return_value=_fake_settings(max_retries=2)),
        patch("app.services.llm_service.httpx.Client.post", side_effect=[resp_429, resp_200]) as mock_post,
        patch("app.services.llm_service.time.sleep") as mock_sleep,
    ):
        out = provider.complete_json("sys", "user")

    assert out == '{"status":"ok"}'
    assert mock_post.call_count == 2
    mock_sleep.assert_called_once_with(1.5)


def test_groq_tpm_429_parses_retry_after_from_body_and_recovers():
    provider = OpenAICompatibleProvider()
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    resp_429 = httpx.Response(
        429,
        request=req,
        json={
            "error": {
                "message": "Rate limit reached for model openai/gpt-oss-20b on TPM. Please try again in 9.17s.",
                "code": "rate_limit_exceeded",
            }
        },
    )
    resp_200 = httpx.Response(
        200,
        request=req,
        json={"choices": [{"message": {"content": '{"status":"ok"}'}}]},
    )

    with (
        patch("app.services.llm_service.get_settings", return_value=_fake_settings(max_retries=2)),
        patch("app.services.llm_service.httpx.Client.post", side_effect=[resp_429, resp_200]) as mock_post,
        patch("app.services.llm_service.time.sleep") as mock_sleep,
    ):
        out = provider.complete_json("sys", "user")

    assert out == '{"status":"ok"}'
    assert mock_post.call_count == 2
    mock_sleep.assert_called_once_with(9.67)


def test_groq_400_and_401_and_413_fail_fast_without_retrying():
    provider = OpenAICompatibleProvider()
    req = httpx.Request("POST", "https://api.groq.com/openai/v1/chat/completions")
    for code in (400, 401, 413):
        resp = httpx.Response(
            code,
            request=req,
            json={"error": {"message": f"Error {code}", "code": f"err_{code}"}},
        )
        with (
            patch("app.services.llm_service.get_settings", return_value=_fake_settings(max_retries=2)),
            patch("app.services.llm_service.httpx.Client.post", return_value=resp) as mock_post,
            patch("app.services.llm_service.time.sleep") as mock_sleep,
        ):
            with _assert_raises(LLMProviderError) as exc_info:
                provider.complete_json("sys", "user")
        assert exc_info.value.status_code == code
        assert f"Error {code}" in str(exc_info.value)
        assert mock_post.call_count == 1
        mock_sleep.assert_not_called()


def test_groq_timeout_retries_bounded_then_raises_timeout():
    provider = OpenAICompatibleProvider()
    with (
        patch("app.services.llm_service.get_settings", return_value=_fake_settings(max_retries=1)),
        patch(
            "app.services.llm_service.httpx.Client.post",
            side_effect=httpx.ReadTimeout("timed out"),
        ) as mock_post,
        patch("app.services.llm_service.time.sleep") as mock_sleep,
    ):
        with _assert_raises(TimeoutError):
            provider.complete_json("sys", "user")

    assert mock_post.call_count == 2
    assert mock_sleep.call_count == 1


# ---------------------------------------------------------------------------
# 3. Worker workflow tests (mocked DB & services, zero real Groq calls)
# ---------------------------------------------------------------------------
def _mock_db_context(episode):
    db = MagicMock()
    db.scalar.side_effect = [episode, episode.transcript] if episode.transcript is not None else [episode]
    cm = MagicMock()
    cm.__enter__.return_value = db
    cm.__exit__.return_value = False
    return cm, db


def test_worker_skips_groq_when_transcript_acquisition_fails():
    worker = SequentialProcessingWorker()
    ep_id = uuid4()
    job = SimpleNamespace(episode_id=ep_id, status="queued", retry_count=0, error_message=None)
    episode = SimpleNamespace(
        id=ep_id,
        title="No Transcript Ep",
        source_type="rss",
        duration_seconds=3600,
        transcript=None,
        analysis=None,
        processing_job=job,
    )
    cm, db = _mock_db_context(episode)
    settings = SimpleNamespace(
        YOUTUBE_MIN_EPISODE_DURATION_SECONDS=1800,
        AI_ANALYSIS_ENABLED=True,
        PROCESSING_MAX_RETRIES=3,
    )

    with (
        patch("app.services.processing_worker.SessionLocal", return_value=cm),
        patch("app.services.processing_worker.get_settings", return_value=settings),
        patch(
            "app.services.processing_worker.transcript_acquisition_service.acquire_with_reason",
            return_value=SimpleNamespace(acquired=None, reason="No transcript available"),
        ),
        patch("app.services.processing_worker.llm_analysis_service.analyze_transcript") as mock_llm,
    ):
        status = worker.process_episode_sync(ep_id)

    assert status == "transcript_unavailable"
    assert job.status == "transcript_unavailable"
    mock_llm.assert_not_called()


def test_worker_prevents_duplicate_analysis_when_analysis_already_exists():
    worker = SequentialProcessingWorker()
    ep_id = uuid4()
    job = SimpleNamespace(episode_id=ep_id, status="queued", retry_count=0, error_message=None)
    episode = SimpleNamespace(
        id=ep_id,
        title="Already Analyzed Ep",
        source_type="rss",
        duration_seconds=3600,
        transcript=_make_transcript(),
        analysis=SimpleNamespace(id=uuid4(), summary="Existing analysis"),
        processing_job=job,
    )
    cm, db = _mock_db_context(episode)
    settings = SimpleNamespace(
        YOUTUBE_MIN_EPISODE_DURATION_SECONDS=1800,
        AI_ANALYSIS_ENABLED=True,
        PROCESSING_MAX_RETRIES=3,
    )

    with (
        patch("app.services.processing_worker.SessionLocal", return_value=cm),
        patch("app.services.processing_worker.get_settings", return_value=settings),
        patch("app.services.processing_worker.llm_analysis_service.analyze_transcript") as mock_llm,
    ):
        status = worker.process_episode_sync(ep_id)

    assert status == "completed"
    assert job.status == "completed"
    mock_llm.assert_not_called()


def test_worker_resumes_failed_analysis_reusing_existing_transcript_and_refreshes_recommendations():
    worker = SequentialProcessingWorker()
    ep_id = uuid4()
    job = SimpleNamespace(episode_id=ep_id, status="failed", retry_count=1, error_message="prev error")
    transcript = _make_transcript()
    episode = SimpleNamespace(
        id=ep_id,
        title="Resume Analysis Ep",
        source_type="youtube",
        duration_seconds=2400,
        transcript=transcript,
        analysis=None,
        processing_job=job,
    )
    cm, db = _mock_db_context(episode)
    settings = SimpleNamespace(
        YOUTUBE_MIN_EPISODE_DURATION_SECONDS=1800,
        AI_ANALYSIS_ENABLED=True,
        PROCESSING_MAX_RETRIES=3,
    )
    grounded = _make_grounded_result()

    with (
        patch("app.services.processing_worker.SessionLocal", return_value=cm),
        patch("app.services.processing_worker.get_settings", return_value=settings),
        patch(
            "app.services.processing_worker.transcript_acquisition_service.acquire_with_reason"
        ) as mock_acquire,
        patch(
            "app.services.processing_worker.llm_analysis_service.analyze_transcript",
            return_value=grounded,
        ) as mock_llm,
        patch("app.services.tfidf_service.tfidf_similarity_service.invalidate_cache") as mock_inv_tfidf,
        patch(
            "app.services.recommendation_service.recommendation_service.invalidate_clips_cache"
        ) as mock_inv_clips,
        patch(
            "app.services.recommendation_service.recommendation_service.refresh_for_episode_followers"
        ) as mock_refresh,
    ):
        status = worker.process_episode_sync(ep_id)

    assert status == "completed"
    assert job.status == "completed"
    assert job.error_message is None
    # Existing transcript was reused — no re-acquisition!
    mock_acquire.assert_not_called()
    # Groq analysis ran once
    mock_llm.assert_called_once_with("Resume Analysis Ep", transcript)
    # Caches invalidated and recommendations refreshed for followers
    mock_inv_tfidf.assert_called_once()
    mock_inv_clips.assert_called_once()
    mock_refresh.assert_called_once_with(db, episode)


def test_worker_keeps_backlog_paused_when_ai_analysis_disabled():
    worker = SequentialProcessingWorker()
    ep_id = uuid4()
    job = SimpleNamespace(episode_id=ep_id, status="queued", retry_count=0, error_message=None)
    episode = SimpleNamespace(
        id=ep_id,
        title="Backlog Protected Ep",
        source_type="rss",
        duration_seconds=3600,
        transcript=_make_transcript(),
        analysis=None,
        processing_job=job,
    )
    cm, db = _mock_db_context(episode)
    settings = SimpleNamespace(
        YOUTUBE_MIN_EPISODE_DURATION_SECONDS=1800,
        AI_ANALYSIS_ENABLED=False,
        PROCESSING_MAX_RETRIES=3,
    )

    with (
        patch("app.services.processing_worker.SessionLocal", return_value=cm),
        patch("app.services.processing_worker.get_settings", return_value=settings),
        patch("app.services.processing_worker.llm_analysis_service.analyze_transcript") as mock_llm,
    ):
        status = worker.process_episode_sync(ep_id)

    assert status == "analysis_pending"
    assert job.status == "analysis_pending"
    mock_llm.assert_not_called()


# ---------------------------------------------------------------------------
# 4. Runtime AI Analysis & Monitoring Service Status tests (zero Groq calls)
# ---------------------------------------------------------------------------
def test_ai_analysis_runtime_status_missing_credentials_and_recovery():
    from app.services.llm_service import llm_health_state

    llm_health_state.reset()
    # Missing API key -> not_enabled
    s_missing = SimpleNamespace(
        AI_ANALYSIS_ENABLED=True,
        LLM_API_KEY="",
        LLM_BASE_URL="https://api.groq.com/openai/v1",
        LLM_MODEL="openai/gpt-oss-20b",
    )
    with patch("app.services.llm_service.get_settings", return_value=s_missing):
        st = LLMAnalysisService.get_runtime_status()
    assert st["enabled"] is False
    assert st["status"] == "not_enabled"
    assert st["error"] is not None

    # Valid config -> enabled (no Groq API call)
    s_ok = SimpleNamespace(
        AI_ANALYSIS_ENABLED=True,
        LLM_API_KEY="configured-key",
        LLM_BASE_URL="https://api.groq.com/openai/v1",
        LLM_MODEL="openai/gpt-oss-20b",
    )
    with patch("app.services.llm_service.get_settings", return_value=s_ok):
        assert LLMAnalysisService.get_runtime_status()["status"] == "enabled"

        # Persistent 401 error -> not_enabled
        llm_health_state.record_failure("Invalid API key", status_code=401, error_code="invalid_api_key")
        st_err = LLMAnalysisService.get_runtime_status()
        assert st_err["enabled"] is False
        assert st_err["status"] == "not_enabled"
        assert "Invalid API key" in str(st_err["error"])

        # Recovery on next success -> enabled
        llm_health_state.record_success()
        st_rec = LLMAnalysisService.get_runtime_status()
        assert st_rec["enabled"] is True
        assert st_rec["status"] == "enabled"
        assert st_rec["error"] is None


def test_monitoring_scheduler_runtime_status_failure_and_recovery():
    from app.core.scheduler import MonitoringScheduler

    sched = MonitoringScheduler()
    # Not started -> not_enabled
    st0 = sched.get_runtime_status()
    assert st0["enabled"] is False
    assert st0["status"] == "not_enabled"

    # Simulated start failure -> not_enabled with error
    with patch("app.core.scheduler.BackgroundScheduler.start", side_effect=RuntimeError("boom")):
        started = sched.start(enabled=True, interval_hours=5)
    assert started is False
    st_fail = sched.get_runtime_status()
    assert st_fail["enabled"] is False
    assert "boom" in str(st_fail["error"])

    # Clean start -> enabled, then shutdown cleanly
    started_ok = sched.start(enabled=True, interval_hours=5)
    assert started_ok is True
    st_ok = sched.get_runtime_status()
    assert st_ok["enabled"] is True
    assert st_ok["status"] == "enabled"
    assert st_ok["error"] is None
    sched.shutdown()

