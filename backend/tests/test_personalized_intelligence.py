"""Mocked verification for Personalized Podcast Intelligence & Clip Identification."""
from unittest.mock import MagicMock
import uuid

from app.core.config import get_settings
from app.services.interest_service import interest_service
from app.services.recommendation_service import RecommendationService


def test_interest_categories():
    cats = set(interest_service.get_categories())
    for required in [
        "Artificial Intelligence",
        "Machine Learning",
        "Deep Learning",
        "Data Science",
        "Programming",
        "Software Development",
        "Cybersecurity",
        "Startups",
        "Entrepreneurship",
        "Business",
        "Finance",
        "Investing",
        "Marketing",
        "Productivity",
        "Technology",
    ]:
        assert required in cats, f"Missing category: {required}"
    print("PASS: All 15+ interest categories present")


def _make_mock_episode():
    ep = MagicMock()
    ep.id = uuid.uuid4()
    ep.title = "AI Startups and Modern Investing"
    ep.source_type = "youtube"
    ep.media_url = "https://www.youtube.com/watch?v=abc123xyz"
    ep.channel = MagicMock()
    ep.channel.title = "Tech Founders Pod"
    ep.feed = None

    seg0 = MagicMock(
        segment_index=0,
        start_seconds=750.0,
        end_seconds=765.0,
        text="Artificial intelligence and AI agents are creating massive startup opportunities right now.",
    )
    seg1 = MagicMock(
        segment_index=1,
        start_seconds=766.0,
        end_seconds=785.0,
        text="Founders building with LLMs and generative AI can scale faster than ever.",
    )
    seg2 = MagicMock(
        segment_index=2,
        start_seconds=2100.0,
        end_seconds=2125.0,
        text="In finance and investing, compounding your portfolio with index funds beats market timing.",
    )
    ep.transcript = MagicMock()
    ep.transcript.segments = [seg0, seg1, seg2]
    return ep


def _run_clips_for_user(interests: list[str], ep):
    svc = RecommendationService()
    user = MagicMock()
    user.id = uuid.uuid4()

    db = MagicMock()
    call_idx = {"n": 0}

    def fake_scalars(_stmt):
        idx = call_idx["n"]
        call_idx["n"] += 1
        res = MagicMock()
        if idx == 0:
            res.all.return_value = interests
        elif idx == 1:
            res.all.return_value = [uuid.uuid4()]
        elif idx == 2:
            res.all.return_value = []
        else:
            res.unique.return_value.all.return_value = [ep]
        return res

    db.scalars.side_effect = fake_scalars
    return svc.get_personalized_clips(db, user, limit=10)


def test_multi_user_personalized_clips():
    ep = _make_mock_episode()

    # User A: Artificial Intelligence
    res_a = _run_clips_for_user(["Artificial Intelligence"], ep)
    assert res_a.has_interests is True
    assert len(res_a.items) == 1
    clip_a = res_a.items[0]
    assert clip_a.matched_interest == "Artificial Intelligence"
    assert clip_a.start_seconds == 750.0
    assert clip_a.end_seconds == 785.0
    assert clip_a.start_seconds < clip_a.end_seconds
    assert clip_a.watch_url == "https://www.youtube.com/watch?v=abc123xyz&t=750s"
    assert clip_a.relevance_score > 60

    # User B: Finance
    res_b = _run_clips_for_user(["Finance"], ep)
    assert res_b.has_interests is True
    assert len(res_b.items) == 1
    clip_b = res_b.items[0]
    assert clip_b.matched_interest == "Finance"
    assert clip_b.start_seconds == 2100.0
    assert clip_b.end_seconds == 2125.0
    assert clip_b.watch_url == "https://www.youtube.com/watch?v=abc123xyz&t=2100s"

    # User C: No interests
    res_c = _run_clips_for_user([], ep)
    assert res_c.has_interests is False
    assert res_c.items == []
    print("PASS: Multi-user personalized clips grounded in real timestamps + YouTube URLs")


def test_runtime_safety_flags():
    s = get_settings()
    assert s.AI_ANALYSIS_ENABLED is False
    assert s.WHISPER_DOWNLOAD_ENABLED is False
    assert s.RSS_AUDIO_TRANSCRIPTION_ENABLED is False
    assert s.MONITORING_ENABLED is True
    assert s.AUTO_PROCESS_ON_DISCOVERY is True
    print("PASS: AI_ANALYSIS_ENABLED=False, Whisper/RSS audio disabled, automation enabled")


if __name__ == "__main__":
    test_interest_categories()
    test_multi_user_personalized_clips()
    test_runtime_safety_flags()
    print("ALL_PERSONALIZED_INTELLIGENCE_TESTS_PASSED")
