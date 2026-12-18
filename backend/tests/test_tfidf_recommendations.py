"""Mocked tests for TF-IDF + Cosine Similarity Recommendations & Clips."""
from unittest.mock import MagicMock
import uuid

from app.core.config import get_settings
from app.services.recommendation_service import RecommendationService
from app.services.tfidf_service import TfidfSimilarityService


def test_tfidf_similarity_edge_cases():
    svc = TfidfSimilarityService()

    # Empty interests & empty docs
    assert svc.score_documents([], ["AI agents and startups"]) == [0.0]
    assert svc.score_documents(["Artificial Intelligence"], []) == []
    assert svc.score_documents(["Artificial Intelligence"], ["", "   "]) == [0.0, 0.0]

    # Synonym matching & relevance ordering
    scores = svc.score_documents(
        ["Artificial Intelligence", "Startups"],
        [
            "Building generative AI agents and LLMs for venture-backed founders.",
            "Baking sourdough bread and gardening tips for beginners.",
        ],
    )
    assert len(scores) == 2
    assert scores[0] > scores[1]
    assert 0.0 <= scores[0] <= 1.0
    assert 0.0 <= scores[1] <= 1.0
    print("PASS: TF-IDF vectorization, synonym matching, and edge cases")


def test_hybrid_episode_scoring_bounds():
    svc = RecommendationService()
    ep = MagicMock()
    ep.published_at = None
    ep.highlights = []

    analysis = MagicMock()
    analysis.main_topics = ["Artificial Intelligence", "Startups"]
    analysis.topic_tags = ["LLM", "Founders"]
    analysis.entities = ["OpenAI"]
    analysis.summary = "AI agents are transforming startup software development."
    analysis.key_takeaways = ["Use generative AI for product velocity."]
    analysis.useful_facts = []

    score_ai, matched_ai, _, reason_ai = svc.score_episode(
        user_interests=["Artificial Intelligence", "Startups"],
        episode=ep,
        analysis=analysis,
        is_followed_source=True,
        saved_topic_affinity=set(),
        tfidf_similarity=0.85,
    )
    assert 0.0 <= score_ai <= 100.0
    assert "Artificial Intelligence" in matched_ai
    assert "Recommended because" in reason_ai

    score_fin, matched_fin, _, _ = svc.score_episode(
        user_interests=["Finance"],
        episode=ep,
        analysis=analysis,
        is_followed_source=True,
        saved_topic_affinity=set(),
        tfidf_similarity=0.0,
    )
    assert score_fin == 0.0
    assert matched_fin == []
    print("PASS: Hybrid deterministic + TF-IDF scoring bounded [0, 100] and user-isolated")


def test_tfidf_clip_ranking_and_constraints():
    svc = RecommendationService()
    ep = MagicMock()
    ep.id = uuid.uuid4()
    ep.title = "AI Agents & Portfolio Strategy"
    ep.source_type = "youtube"
    ep.media_url = "https://www.youtube.com/watch?v=xyz123"
    ep.channel = MagicMock(title="PodMind Test")
    ep.feed = None
    ep.transcript = MagicMock(
        segments=[
            MagicMock(
                segment_index=0,
                start_seconds=120.0,
                end_seconds=140.0,
                text="Artificial intelligence and large language models are reshaping startups.",
            ),
            MagicMock(
                segment_index=1,
                start_seconds=145.0,
                end_seconds=170.0,
                text="Founders use AI agents to automate workflows.",
            ),
            MagicMock(
                segment_index=2,
                start_seconds=900.0,
                end_seconds=930.0,
                text="Stock market asset allocation and portfolio compounding.",
            ),
        ]
    )

    user = MagicMock(id=uuid.uuid4())
    db = MagicMock()
    call_idx = {"n": 0}

    def fake_scalars(_stmt):
        idx = call_idx["n"]
        call_idx["n"] += 1
        res = MagicMock()
        if idx == 0:
            res.all.return_value = ["Artificial Intelligence"]
        elif idx == 1:
            res.all.return_value = [uuid.uuid4()]
        elif idx == 2:
            res.all.return_value = []
        else:
            res.unique.return_value.all.return_value = [ep]
        return res

    db.scalars.side_effect = fake_scalars
    clips = svc.get_personalized_clips(db, user, limit=10)
    assert len(clips.items) == 1
    c = clips.items[0]
    assert c.start_seconds == 120.0
    assert c.end_seconds == 170.0
    assert c.end_seconds - c.start_seconds <= 420.0
    assert c.watch_url == "https://www.youtube.com/watch?v=xyz123&t=120s"

    s = get_settings()
    assert s.AI_ANALYSIS_ENABLED is False
    print("PASS: TF-IDF clip ranking, 7-min cap, YouTube URL, and AI_ANALYSIS_ENABLED=False")


if __name__ == "__main__":
    test_tfidf_similarity_edge_cases()
    test_hybrid_episode_scoring_bounds()
    test_tfidf_clip_ranking_and_constraints()
    print("ALL_TFIDF_RECOMMENDATION_TESTS_PASSED")
