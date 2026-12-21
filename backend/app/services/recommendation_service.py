from datetime import datetime, timezone
import re
import threading
import time
from uuid import UUID

from fastapi import status
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.models.channel import UserChannel
from app.models.discovery import Episode, ProcessingJob, UserPodcastFeed
from app.models.intelligence import EpisodeAnalysis, EpisodeTranscript, TranscriptSegment
from app.models.recommendation import UserEpisodeRecommendation
from app.models.user import User, UserInterest
from app.schemas.intelligence import EpisodeHighlightRead
from app.schemas.recommendation import (
    PersonalizedClipRead,
    PersonalizedClipsData,
    RecommendationGenerateSummary,
    RecommendationRead,
    RecommendationsData,
)

from app.services.recommendation_constants import INTEREST_SYNONYMS
from app.services.tfidf_service import tfidf_similarity_service
INTEREST_SYNONYMS: dict[str, set[str]] = {
    "artificial intelligence": {
        "artificial intelligence",
        "ai",
        "ai agents",
        "llm",
        "llms",
        "generative ai",
        "deep learning",
        "neural networks",
        "foundation models",
    },
    "machine learning": {
        "machine learning",
        "ml",
        "deep learning",
        "model training",
        "fine-tuning",
        "reinforcement learning",
        "data science",
    },
    "deep learning": {
        "deep learning",
        "neural networks",
        "transformers",
        "backpropagation",
        "pytorch",
        "diffusion",
        "llm",
    },
    "data science": {
        "data science",
        "analytics",
        "statistics",
        "machine learning",
        "datasets",
        "data engineering",
        "visualization",
    },
    "programming": {
        "programming",
        "coding",
        "python",
        "typescript",
        "javascript",
        "rust",
        "algorithms",
        "software development",
    },
    "investing": {
        "investing",
        "stocks",
        "equities",
        "portfolio",
        "venture capital",
        "index funds",
        "valuation",
        "compounding",
    },
    "finance": {
        "finance",
        "investing",
        "markets",
        "fintech",
        "economics",
        "valuation",
        "venture capital",
        "wealth",
    },
    "business": {
        "business",
        "strategy",
        "management",
        "leadership",
        "operations",
        "revenue",
        "enterprise",
    },
    "entrepreneurship": {
        "entrepreneurship",
        "founder",
        "founders",
        "bootstrapping",
        "indie hacker",
        "company building",
    },
    "technology": {
        "technology",
        "tech",
        "cloud",
        "infrastructure",
        "hardware",
        "computing",
        "innovation",
    },
    "cybersecurity": {
        "cybersecurity",
        "security",
        "infosec",
        "zero trust",
        "encryption",
        "vulnerability",
        "threat",
        "hacking",
        "appsec",
    },
    "software development": {
        "software development",
        "software engineering",
        "full stack",
        "backend",
        "frontend",
        "architecture",
        "apis",
        "programming",
        "devops",
        "databases",
    },
    "startups": {
        "startups",
        "startup",
        "seed round",
        "product market fit",
        "yc",
        "venture",
        "scaling",
    },
    "marketing": {
        "marketing",
        "growth",
        "seo",
        "branding",
        "content marketing",
        "acquisition",
        "distribution",
    },
    "productivity": {
        "productivity",
        "time management",
        "workflows",
        "focus",
        "habits",
        "deep work",
    },
    "science": {
        "science",
        "physics",
        "biology",
        "neuroscience",
        "research",
        "space",
        "biotech",
    },
    "personal development": {
        "personal development",
        "self improvement",
        "mindset",
        "career growth",
        "learning",
        "communication",
    },
}

MIN_RECOMMENDATION_SCORE = 15.0


def _contains_term(text_lower: str, term: str) -> bool:
    if len(term) <= 3:
        return bool(re.search(rf"\b{re.escape(term)}\b", text_lower))
    return term in text_lower


def _terms_for_interest(interest: str) -> set[str]:
    key = interest.strip().lower()
    return INTEREST_SYNONYMS.get(key, {key})


class RecommendationService:
    def __init__(self) -> None:
        self._clips_cache_lock = threading.Lock()
        self._clips_cache: dict[tuple[UUID, tuple[str, ...], int], tuple[float, PersonalizedClipsData]] = {}
        self._clips_cache_ttl_seconds = 120.0

    def invalidate_clips_cache(self, user_id: UUID | None = None) -> None:
        with self._clips_cache_lock:
            if user_id is None:
                self._clips_cache.clear()
            else:
                for k in [k for k in self._clips_cache if k[0] == user_id]:
                    self._clips_cache.pop(k, None)

    @staticmethod
    def _recency_score(published_at: datetime | None) -> float:
        if published_at is None:
            return 1.0
        now = datetime.now(timezone.utc)
        pub = published_at if published_at.tzinfo else published_at.replace(tzinfo=timezone.utc)
        age_days = max(0.0, (now - pub).total_seconds() / 86400.0)
        if age_days <= 7:
            return 5.0
        if age_days <= 30:
            return 3.5
        if age_days <= 90:
            return 2.0
        return 0.5

    @staticmethod
    def _build_reason(matched_interests: list[str], matched_topics: list[str]) -> str:
        interests_str = ", ".join(matched_interests[:2])
        if matched_topics:
            topics_str = ", ".join(matched_topics[:3])
            return (
                f"Recommended because you are interested in {interests_str} "
                f"and this episode discusses {topics_str}."
            )
        return (
            f"Recommended because this episode aligns with your {interests_str} "
            f"interest based on its summary and key takeaways."
        )

    def score_episode(
        self,
        *,
        user_interests: list[str],
        episode: Episode,
        analysis: EpisodeAnalysis,
        is_followed_source: bool,
        saved_topic_affinity: set[str],
        tfidf_similarity: float = 0.0,
    ) -> tuple[float, list[str], list[str], str]:
        """Hybrid deterministic + TF-IDF weighted scoring (0-100):
        - Topic & interest matching: 40%
        - Tag & entity matching:     25%
        - Summary & takeaway match:  20%
        - Followed source:           10%
        - Recency:                    5%
        - Saved-feedback boost:      +3%
        - TF-IDF cosine similarity:  +15% (clamped to 100)
        """
        if not user_interests:
            return 0.0, [], [], ""

        topics_pool = list(analysis.main_topics or [])
        for h in episode.highlights or []:
            if h.topic and h.topic not in topics_pool:
                topics_pool.append(h.topic)

        tags_pool = list(analysis.topic_tags or []) + list(analysis.entities or [])
        summary_text = " ".join(
            [analysis.summary or ""]
            + list(analysis.key_takeaways or [])
            + list(analysis.useful_facts or [])
        ).lower()

        matched_interests: list[str] = []
        matched_topics: list[str] = []

        topic_hits = 0
        tag_hits = 0
        summary_hits = 0

        for interest in user_interests:
            terms = _terms_for_interest(interest)
            interest_matched = False

            for topic in topics_pool:
                t_low = topic.lower()
                if any(_contains_term(t_low, term) for term in terms):
                    topic_hits += 1
                    interest_matched = True
                    if topic not in matched_topics:
                        matched_topics.append(topic)

            for tag in tags_pool:
                tag_low = tag.lower()
                if any(_contains_term(tag_low, term) for term in terms):
                    tag_hits += 1
                    interest_matched = True
                    if tag not in matched_topics:
                        matched_topics.append(tag)

            term_matches_in_summary = sum(1 for term in terms if _contains_term(summary_text, term))
            if term_matches_in_summary > 0:
                summary_hits += min(term_matches_in_summary, 2)
                interest_matched = True

            if interest_matched and interest not in matched_interests:
                matched_interests.append(interest)

        if not matched_interests:
            return 0.0, [], [], ""

        # Normalize each component cleanly
        topic_score = min(40.0, (topic_hits / max(1, len(user_interests))) * 40.0)
        tag_score = min(25.0, (tag_hits / max(1, len(user_interests))) * 25.0)
        summary_score = min(20.0, (summary_hits / max(1, len(user_interests) * 2)) * 20.0)
        source_score = 10.0 if is_followed_source else 0.0
        recency_score = self._recency_score(episode.published_at)

        feedback_bonus = 0.0
        if saved_topic_affinity and any(
            t.lower() in saved_topic_affinity for t in matched_topics
        ):
            feedback_bonus = 3.0

        tfidf_bonus = max(0.0, min(1.0, tfidf_similarity)) * 15.0
        total = round(
            min(
                100.0,
                max(
                    0.0,
                    topic_score
                    + tag_score
                    + summary_score
                    + source_score
                    + recency_score
                    + feedback_bonus
                    + tfidf_bonus,
                ),
            ),
            1,
        )
        reason = self._build_reason(matched_interests, matched_topics)
        return total, matched_interests, matched_topics[:5], reason

    def score_episode_from_transcript(
        self,
        *,
        user_interests: list[str],
        episode: Episode,
        transcript: EpisodeTranscript,
        is_followed_source: bool,
        saved_topic_affinity: set[str],
        tfidf_similarity: float = 0.0,
    ) -> tuple[float, list[str], list[str], str]:
        """Deterministic + TF-IDF scoring (0-100) for transcript-ready episodes
        when AI analysis is paused (no EpisodeAnalysis exists yet)."""
        if not user_interests:
            return 0.0, [], [], ""

        title_desc = f"{episode.title or ''} {episode.description or ''}".lower()
        transcript_text = (transcript.raw_text or "")[:10000].lower()
        if not title_desc.strip() and not transcript_text.strip():
            return 0.0, [], [], ""

        matched_interests: list[str] = []
        matched_terms: list[str] = []
        title_hits = 0
        transcript_hits = 0

        for interest in user_interests:
            terms = _terms_for_interest(interest)
            interest_matched = False

            t_matches = [term for term in terms if _contains_term(title_desc, term)]
            if t_matches:
                title_hits += min(len(t_matches), 2)
                interest_matched = True
                for tm in t_matches:
                    if tm not in matched_terms:
                        matched_terms.append(tm)

            tr_matches = [term for term in terms if _contains_term(transcript_text, term)]
            if tr_matches:
                transcript_hits += min(len(tr_matches), 3)
                interest_matched = True
                for tm in tr_matches:
                    if tm not in matched_terms:
                        matched_terms.append(tm)

            if interest_matched and interest not in matched_interests:
                matched_interests.append(interest)

        if not matched_interests:
            return 0.0, [], [], ""

        # Deterministic transcript-only weights (0-100) aligned with Phase 5 formula
        title_score = min(30.0, (title_hits / max(1, len(user_interests))) * 30.0)
        content_score = min(45.0, (transcript_hits / max(1, len(user_interests) * 2)) * 45.0)
        source_score = 10.0 if is_followed_source else 0.0
        recency_score = self._recency_score(episode.published_at)
        tfidf_bonus = max(0.0, min(1.0, tfidf_similarity)) * 15.0
        feedback_bonus = (
            3.0
            if saved_topic_affinity
            and any(t.lower() in saved_topic_affinity for t in matched_terms)
            else 0.0
        )

        total = round(
            min(
                100.0,
                max(
                    0.0,
                    title_score
                    + content_score
                    + source_score
                    + recency_score
                    + tfidf_bonus
                    + feedback_bonus,
                ),
            ),
            1,
        )
        interests_str = ", ".join(matched_interests[:2])
        topics_str = ", ".join(matched_terms[:3])
        reason = (
            f"Recommended from transcript because you are interested in {interests_str} "
            f"and this episode discusses {topics_str}."
            if topics_str
            else f"Recommended from transcript because it aligns with your {interests_str} interest."
        )
        return total, matched_interests, matched_terms[:5], reason

    def refresh_for_episode_followers(self, db: Session, episode: Episode) -> int:
        """Refresh recommendations for users following this episode's channel or feed."""
        user_ids: set[UUID] = set()
        if episode.channel_id is not None:
            user_ids.update(
                db.scalars(
                    select(UserChannel.user_id).where(UserChannel.channel_id == episode.channel_id)
                ).all()
            )
        if episode.feed_id is not None:
            user_ids.update(
                db.scalars(
                    select(UserPodcastFeed.user_id).where(
                        UserPodcastFeed.feed_id == episode.feed_id
                    )
                ).all()
            )
        refreshed = 0
        for uid in user_ids:
            u = db.get(User, uid)
            if u is not None:
                self.generate_for_user(db, u)
                refreshed += 1
        return refreshed

    def generate_for_user(self, db: Session, user: User) -> RecommendationGenerateSummary:
        interests = [
            row.topic
            for row in db.scalars(
                select(UserInterest).where(UserInterest.user_id == user.id)
            ).all()
        ]

        if not interests:
            # Remove non-saved/non-dismissed recommendations if user cleared interests
            res = db.execute(
                delete(UserEpisodeRecommendation).where(
                    UserEpisodeRecommendation.user_id == user.id,
                    UserEpisodeRecommendation.status.notin_(["saved", "dismissed"]),
                )
            )
            db.commit()
            return RecommendationGenerateSummary(
                evaluated_episodes=0,
                recommendations_created=0,
                recommendations_updated=0,
                recommendations_removed=res.rowcount or 0,
                has_interests=False,
            )

        followed_channel_ids = set(
            db.scalars(
                select(UserChannel.channel_id).where(UserChannel.user_id == user.id)
            ).all()
        )
        followed_feed_ids = set(
            db.scalars(
                select(UserPodcastFeed.feed_id).where(UserPodcastFeed.user_id == user.id)
            ).all()
        )

        existing_recs = {
            rec.episode_id: rec
            for rec in db.scalars(
                select(UserEpisodeRecommendation).where(
                    UserEpisodeRecommendation.user_id == user.id
                )
            ).all()
        }

        saved_topic_affinity: set[str] = set()
        for rec in existing_recs.values():
            if rec.status == "saved":
                for t in rec.matched_topics or []:
                    saved_topic_affinity.add(t.lower())

        eligible_episodes = list(
            db.scalars(
                select(Episode)
                .join(ProcessingJob, ProcessingJob.episode_id == Episode.id)
                .outerjoin(EpisodeAnalysis, EpisodeAnalysis.episode_id == Episode.id)
                .outerjoin(EpisodeTranscript, EpisodeTranscript.episode_id == Episode.id)
                .options(
                    joinedload(Episode.analysis),
                    joinedload(Episode.transcript),
                    joinedload(Episode.highlights),
                )
                .where(
                    ProcessingJob.status.in_(["completed", "analysis_pending"]),
                    or_(EpisodeAnalysis.id.is_not(None), EpisodeTranscript.id.is_not(None)),
                    or_(
                        Episode.source_type != "youtube",
                        Episode.duration_seconds > get_settings().YOUTUBE_MIN_EPISODE_DURATION_SECONDS,
                    ),
                )
                .order_by(Episode.published_at.desc().nullslast())
                .limit(200)
            )
            .unique()
            .all()
        )

        created = 0
        updated = 0
        removed = 0
        eligible_ids_kept: set[UUID] = set()

        # Batch-compute TF-IDF cosine similarity for all eligible episodes once
        ep_docs = [
            " ".join(
                [
                    ep.title or "",
                    ep.analysis.summary or "",
                    " ".join(ep.analysis.main_topics or []),
                    " ".join(ep.analysis.topic_tags or []),
                    " ".join(ep.analysis.key_takeaways or []),
                ]
            )
            if ep.analysis is not None
            else " ".join(
                [
                    ep.title or "",
                    ep.description or "",
                    (ep.transcript.raw_text or "")[:10000] if ep.transcript is not None else "",
                ]
            )
            for ep in eligible_episodes
        ]
        tfidf_scores = tfidf_similarity_service.score_documents(interests, ep_docs)

        for idx, ep in enumerate(eligible_episodes):
            has_valid_analysis = ep.analysis is not None and bool(ep.analysis.summary.strip())
            has_valid_transcript = ep.transcript is not None and bool(
                (ep.transcript.raw_text or "").strip()
            )
            if not has_valid_analysis and not has_valid_transcript:
                continue

            existing = existing_recs.get(ep.id)
            if existing is not None and existing.status == "dismissed":
                continue

            is_followed = (
                (ep.channel_id in followed_channel_ids)
                or (ep.feed_id in followed_feed_ids)
            )
            if has_valid_analysis:
                score, matched_interests, matched_topics, reason = self.score_episode(
                    user_interests=interests,
                    episode=ep,
                    analysis=ep.analysis,
                    is_followed_source=is_followed,
                    saved_topic_affinity=saved_topic_affinity,
                    tfidf_similarity=tfidf_scores[idx],
                )
            else:
                assert ep.transcript is not None
                score, matched_interests, matched_topics, reason = (
                    self.score_episode_from_transcript(
                        user_interests=interests,
                        episode=ep,
                        transcript=ep.transcript,
                        is_followed_source=is_followed,
                        saved_topic_affinity=saved_topic_affinity,
                        tfidf_similarity=tfidf_scores[idx],
                    )
                )

            if score < MIN_RECOMMENDATION_SCORE or not matched_interests:
                if existing is not None and existing.status not in {"saved", "dismissed"}:
                    db.delete(existing)
                    removed += 1
                continue

            eligible_ids_kept.add(ep.id)
            if existing is None:
                db.add(
                    UserEpisodeRecommendation(
                        user_id=user.id,
                        episode_id=ep.id,
                        relevance_score=score,
                        matched_interests=matched_interests,
                        matched_topics=matched_topics,
                        recommendation_reason=reason,
                        status="recommended",
                    )
                )
                created += 1
            else:
                existing.relevance_score = score
                existing.matched_interests = matched_interests
                existing.matched_topics = matched_topics
                existing.recommendation_reason = reason
                updated += 1

        db.commit()
        self.invalidate_clips_cache(user.id)
        return RecommendationGenerateSummary(
            evaluated_episodes=len(eligible_episodes),
            recommendations_created=created,
            recommendations_updated=updated,
            recommendations_removed=removed,
            has_interests=True,
        )

    @staticmethod
    def _to_read(rec: UserEpisodeRecommendation) -> RecommendationRead:
        ep = rec.episode
        source_name = (
            ep.channel.title
            if ep.channel is not None
            else (ep.feed.title if ep.feed is not None else "Podcast")
        )
        return RecommendationRead(
            id=rec.id,
            episode_id=ep.id,
            episode_title=ep.title,
            source_type=ep.source_type,
            source_name=source_name,
            thumbnail_url=ep.thumbnail_url,
            published_at=ep.published_at,
            media_url=ep.media_url,
            episode_summary=(
                ep.analysis.summary
                if ep.analysis is not None and ep.analysis.summary
                else "AI summary pending — matched from episode transcript."
            ),
            relevance_score=rec.relevance_score,
            matched_interests=list(rec.matched_interests or []),
            matched_topics=list(rec.matched_topics or []),
            recommendation_reason=rec.recommendation_reason,
            status=rec.status,
            highlights=[
                EpisodeHighlightRead.model_validate(h) for h in (ep.highlights or [])[:4]
            ],
            created_at=rec.created_at,
            updated_at=rec.updated_at,
        )

    def list_recommendations(
        self,
        db: Session,
        user: User,
        *,
        page: int = 1,
        page_size: int = 20,
        interest: str | None = None,
        sort_by: str = "relevance",
        saved_only: bool = False,
    ) -> RecommendationsData:
        has_interests = (
            db.scalar(
                select(func.count(UserInterest.id)).where(UserInterest.user_id == user.id)
            )
            or 0
        ) > 0

        stmt = (
            select(UserEpisodeRecommendation)
            .join(Episode, UserEpisodeRecommendation.episode_id == Episode.id)
            .options(
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.channel),
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.feed),
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.analysis),
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.highlights),
            )
            .where(UserEpisodeRecommendation.user_id == user.id)
        )

        if saved_only:
            stmt = stmt.where(UserEpisodeRecommendation.status == "saved")
        else:
            stmt = stmt.where(UserEpisodeRecommendation.status != "dismissed")

        if sort_by == "newest":
            stmt = stmt.order_by(
                Episode.published_at.desc().nullslast(),
                UserEpisodeRecommendation.relevance_score.desc(),
            )
        else:
            stmt = stmt.order_by(
                UserEpisodeRecommendation.relevance_score.desc(),
                Episode.published_at.desc().nullslast(),
            )

        rows = list(db.scalars(stmt).unique().all())

        if interest:
            target = interest.strip().lower()
            rows = [
                r
                for r in rows
                if any(i.lower() == target for i in (r.matched_interests or []))
            ]

        total = len(rows)
        start = (page - 1) * page_size
        paged = rows[start : start + page_size]

        return RecommendationsData(
            items=[self._to_read(r) for r in paged],
            total=total,
            page=page,
            page_size=page_size,
            has_interests=has_interests,
        )

    def get_recommendation(
        self, db: Session, user: User, recommendation_id: UUID
    ) -> RecommendationRead:
        rec = db.scalar(
            select(UserEpisodeRecommendation)
            .options(
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.channel),
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.feed),
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.analysis),
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.highlights),
            )
            .where(
                UserEpisodeRecommendation.id == recommendation_id,
                UserEpisodeRecommendation.user_id == user.id,
            )
        )
        if rec is None:
            raise AppException(
                message="Recommendation not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="RECOMMENDATION_NOT_FOUND",
            )
        return self._to_read(rec)

    def update_status(
        self, db: Session, user: User, recommendation_id: UUID, new_status: str
    ) -> RecommendationRead:
        rec = db.scalar(
            select(UserEpisodeRecommendation)
            .options(
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.channel),
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.feed),
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.analysis),
                joinedload(UserEpisodeRecommendation.episode).joinedload(Episode.highlights),
            )
            .where(
                UserEpisodeRecommendation.id == recommendation_id,
                UserEpisodeRecommendation.user_id == user.id,
            )
        )
        if rec is None:
            raise AppException(
                message="Recommendation not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="RECOMMENDATION_NOT_FOUND",
            )
        rec.status = new_status
        db.commit()
        db.refresh(rec)
        self.invalidate_clips_cache(user.id)
        return self._to_read(rec)

    @staticmethod
    def _build_youtube_timestamp_url(media_url: str | None, start_seconds: float) -> str | None:
        if not media_url:
            return None
        lowered = media_url.lower()
        if "youtube.com" not in lowered and "youtu.be" not in lowered:
            return None
        sep = "&" if "?" in media_url else "?"
        return f"{media_url}{sep}t={max(0, int(start_seconds))}s"

    def get_personalized_clips(
        self, db: Session, user: User, limit: int = 12
    ) -> PersonalizedClipsData:
        """Identify interest-matched timestamped clips strictly from real TranscriptSegments (no LLM calls)."""
        user_interests = list(
            db.scalars(
                select(UserInterest.topic)
                .where(UserInterest.user_id == user.id)
                .order_by(UserInterest.topic.asc())
            ).all()
        )
        if not user_interests:
            return PersonalizedClipsData(
                items=[], total=0, has_interests=False, has_recommendations=False
            )

        cache_key = (user.id, tuple(user_interests), limit)
        now_mono = time.monotonic()
        with self._clips_cache_lock:
            cached = self._clips_cache.get(cache_key)
            if cached is not None and (now_mono - cached[0]) < self._clips_cache_ttl_seconds:
                return cached[1]

        # Recommendation-first rule: ONLY episodes in this user's active Recommended for You
        # (non-dismissed UserEpisodeRecommendation rows) are eligible for clip generation.
        rec_episode_ids = list(
            db.scalars(
                select(UserEpisodeRecommendation.episode_id)
                .where(
                    UserEpisodeRecommendation.user_id == user.id,
                    UserEpisodeRecommendation.status != "dismissed",
                )
                .order_by(UserEpisodeRecommendation.relevance_score.desc())
                .limit(20)
            ).all()
        )
        if not rec_episode_ids:
            result = PersonalizedClipsData(
                items=[], total=0, has_interests=True, has_recommendations=False
            )
            with self._clips_cache_lock:
                self._clips_cache[cache_key] = (time.monotonic(), result)
            return result

        channel_ids = list(
            db.scalars(select(UserChannel.channel_id).where(UserChannel.user_id == user.id)).all()
        )
        feed_ids = list(
            db.scalars(
                select(UserPodcastFeed.feed_id).where(UserPodcastFeed.user_id == user.id)
            ).all()
        )
        conditions = []
        if channel_ids:
            conditions.append(Episode.channel_id.in_(channel_ids))
        if feed_ids:
            conditions.append(Episode.feed_id.in_(feed_ids))
        if not conditions:
            return PersonalizedClipsData(
                items=[], total=0, has_interests=True, has_recommendations=False
            )

        episodes = list(
            db.scalars(
                select(Episode)
                .join(EpisodeTranscript, EpisodeTranscript.episode_id == Episode.id)
                .options(
                    joinedload(Episode.channel),
                    joinedload(Episode.feed),
                )
                .where(
                    Episode.id.in_(rec_episode_ids),
                    or_(*conditions),
                    or_(
                        Episode.source_type != "youtube",
                        Episode.duration_seconds > get_settings().YOUTUBE_MIN_EPISODE_DURATION_SECONDS,
                    ),
                )
                .order_by(Episode.published_at.desc().nullslast())
                .limit(20)
            )
            .unique()
            .all()
        )
        if not episodes:
            result = PersonalizedClipsData(
                items=[], total=0, has_interests=True, has_recommendations=True
            )
            with self._clips_cache_lock:
                self._clips_cache[cache_key] = (time.monotonic(), result)
            return result

        # Fetch lightweight segment tuples (avoids hydrating thousands of heavy ORM objects)
        ep_ids = [ep.id for ep in episodes]
        seg_rows = db.execute(
            select(
                EpisodeTranscript.episode_id,
                TranscriptSegment.segment_index,
                TranscriptSegment.start_seconds,
                TranscriptSegment.end_seconds,
                TranscriptSegment.text,
            )
            .join(EpisodeTranscript, TranscriptSegment.transcript_id == EpisodeTranscript.id)
            .where(
                EpisodeTranscript.episode_id.in_(ep_ids),
                TranscriptSegment.start_seconds.is_not(None),
                TranscriptSegment.end_seconds.is_not(None),
            )
            .order_by(EpisodeTranscript.episode_id, TranscriptSegment.segment_index)
        ).all()
        segs_by_ep: dict[UUID, list[tuple[float, float, str]]] = {}
        for ep_id, _idx, st_s, en_s, txt in seg_rows:
            if en_s is not None and st_s is not None and en_s > st_s:
                cleaned = (txt or "").strip()
                if len(cleaned) >= 20:
                    segs_by_ep.setdefault(ep_id, []).append((float(st_s), float(en_s), cleaned))

        # Compile word-boundary patterns per user interest
        interest_patterns: dict[str, list[re.Pattern[str]]] = {}
        for interest in user_interests:
            terms = set(INTEREST_SYNONYMS.get(interest.lower(), {interest.lower()}))
            terms.add(interest.lower())
            interest_patterns[interest] = [
                re.compile(rf"\b{re.escape(term)}\b", re.IGNORECASE)
                for term in terms
                if term.strip()
            ]

        clips: list[PersonalizedClipRead] = []

        for ep in episodes:
            valid_segs = segs_by_ep.get(ep.id)
            if not valid_segs:
                continue

            source_name = (
                ep.channel.title
                if ep.channel is not None
                else (ep.feed.title if ep.feed is not None else "Podcast")
            )

            # Pre-filter to segments matching at least one interest/synonym before
            # running TF-IDF so we vectorize ~20-100 candidate segments instead of 1,500+.
            candidate_rows: list[tuple[float, float, str, str, int]] = []
            for st_s, en_s, text in valid_segs:
                best_interest: str | None = None
                best_hits = 0
                for interest, patterns in interest_patterns.items():
                    hits = sum(1 for pat in patterns if pat.search(text))
                    if hits > best_hits:
                        best_hits = hits
                        best_interest = interest
                if best_interest is not None and best_hits > 0:
                    candidate_rows.append((st_s, en_s, text, best_interest, best_hits))

            if not candidate_rows:
                continue

            seg_sims = tfidf_similarity_service.score_segments(
                user_interests, [row[2] for row in candidate_rows]
            )

            # Find timestamped segments matching at least one user interest
            matched_segs: list[tuple[float, float, str, str, int, float]] = [
                (st_s, en_s, text, best_interest, best_hits, float(sim))
                for (st_s, en_s, text, best_interest, best_hits), sim in zip(
                    candidate_rows, seg_sims
                )
            ]

            if not matched_segs:
                continue

            # Group consecutive/nearby segments (gap <= 20s, max clip length <= 420s)
            groups: list[list[tuple[float, float, str, str, int, float]]] = []
            for item in matched_segs:
                if not groups:
                    groups.append([item])
                    continue
                prev_group = groups[-1]
                prev_end = prev_group[-1][1]
                group_start = prev_group[0][0]
                if (item[0] - prev_end) <= 20.0 and (item[1] - group_start) <= 420.0:
                    prev_group.append(item)
                else:
                    groups.append([item])

            ep_candidates: list[PersonalizedClipRead] = []
            for group in groups:
                start_s = group[0][0]
                end_s = group[-1][1]
                if end_s <= start_s:
                    continue
                interest_counts: dict[str, int] = {}
                total_hits = 0
                max_sim = 0.0
                for _, _, _, intr, hits, sim in group:
                    interest_counts[intr] = interest_counts.get(intr, 0) + max(1, hits)
                    total_hits += hits
                    if sim > max_sim:
                        max_sim = sim
                primary_interest = max(interest_counts.items(), key=lambda kv: kv[1])[0]

                combined_text = " ".join(g[2] for g in group).strip()
                snippet = (
                    combined_text[:217].rstrip() + "..."
                    if len(combined_text) > 220
                    else combined_text
                )
                # Penalize isolated single-segment generic matches with low TF-IDF similarity
                isolation_penalty = 12.0 if (len(group) == 1 and max_sim < 0.15) else 0.0
                score = round(
                    max(
                        10.0,
                        min(
                            99.0,
                            50.0 + total_hits * 7.0 + len(group) * 3.0 + max_sim * 25.0 - isolation_penalty,
                        ),
                    ),
                    1,
                )
                clip_title = f"{primary_interest}: {ep.title[:70]}"

                ep_candidates.append(
                    PersonalizedClipRead(
                        episode_id=ep.id,
                        episode_title=ep.title,
                        source_name=source_name,
                        source_type=ep.source_type,
                        clip_title=clip_title,
                        what_you_will_learn=snippet,
                        matched_interest=primary_interest,
                        relevance_score=score,
                        start_seconds=round(start_s, 1),
                        end_seconds=round(end_s, 1),
                        media_url=ep.media_url,
                        watch_url=self._build_youtube_timestamp_url(ep.media_url, start_s),
                    )
                )

            if not ep_candidates:
                continue

            # Select up to 5 high-scoring, non-overlapping clips across early/middle/late thirds
            ep_min_s = valid_segs[0][0]
            ep_max_s = max(s[1] for s in valid_segs)
            span = max(1.0, ep_max_s - ep_min_s)
            buckets: list[list[PersonalizedClipRead]] = [[], [], []]
            for cand in ep_candidates:
                rel_pos = (cand.start_seconds - ep_min_s) / span
                b_idx = 0 if rel_pos < (1.0 / 3.0) else (1 if rel_pos < (2.0 / 3.0) else 2)
                buckets[b_idx].append(cand)

            selected_for_ep: list[PersonalizedClipRead] = []

            def _overlaps(c: PersonalizedClipRead) -> bool:
                return any(
                    not (c.end_seconds <= ex.start_seconds or c.start_seconds >= ex.end_seconds)
                    for ex in selected_for_ep
                )

            # Pick the best clip from each third (beginning, middle, ending) first
            for bucket in buckets:
                bucket.sort(key=lambda c: c.relevance_score, reverse=True)
                for cand in bucket:
                    if not _overlaps(cand):
                        selected_for_ep.append(cand)
                        break

            # Fill remaining slots (up to 5 max per episode) with highest-scoring non-overlapping clips
            for cand in sorted(ep_candidates, key=lambda c: c.relevance_score, reverse=True):
                if len(selected_for_ep) >= 5:
                    break
                if not _overlaps(cand):
                    selected_for_ep.append(cand)

            clips.extend(selected_for_ep)

        clips.sort(key=lambda c: c.relevance_score, reverse=True)
        top_clips = clips[:limit]
        result = PersonalizedClipsData(
            items=top_clips,
            total=len(top_clips),
            has_interests=True,
            has_recommendations=True,
        )
        with self._clips_cache_lock:
            if len(self._clips_cache) >= 32:
                self._clips_cache.clear()
            self._clips_cache[cache_key] = (time.monotonic(), result)
        return result


recommendation_service = RecommendationService()
