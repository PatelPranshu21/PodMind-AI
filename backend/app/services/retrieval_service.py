from dataclasses import dataclass, field
from datetime import datetime
import re
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.channel import UserChannel
from app.models.discovery import Episode, ProcessingJob, UserPodcastFeed
from app.models.intelligence import EpisodeTranscript, TranscriptSegment
from app.models.user import User

_STOPWORDS = {
    "what", "did", "the", "speaker", "say", "about", "explain", "how", "why",
    "are", "is", "was", "were", "in", "this", "episode", "of", "to", "a", "an",
    "and", "or", "for", "on", "with", "that", "it", "they", "their", "from",
    "does", "do", "can", "could", "would", "should", "tell", "me", "give",
}


@dataclass
class RetrievedSegment:
    segment_id: UUID
    segment_index: int
    start_seconds: float | None
    end_seconds: float | None
    text: str
    relevance_score: float


@dataclass
class CrossPodcastEpisodeEvidence:
    episode_id: UUID
    episode_title: str
    source_type: str
    source_name: str
    media_url: str | None
    published_at: datetime | None
    segments: list[RetrievedSegment] = field(default_factory=list)


class TranscriptRetrievalService:
    """Modular PostgreSQL-based transcript retrieval service for a single episode.

    Uses PostgreSQL full-text search (tsvector/plainto_tsquery/ts_rank) with a
    keyword overlap fallback so semantic vector retrieval can be plugged in later
    without changing callers.
    """

    def retrieve_segments(
        self,
        db: Session,
        episode_id: UUID,
        question: str,
        top_k: int = 8,
    ) -> list[RetrievedSegment]:
        transcript = db.scalar(
            select(EpisodeTranscript).where(EpisodeTranscript.episode_id == episode_id)
        )
        if transcript is None:
            return []

        cleaned_q = question.strip()
        if not cleaned_q:
            return []

        # 1. PostgreSQL Full-Text Search with ts_rank
        ts_vector = func.to_tsvector("english", TranscriptSegment.text)
        ts_query = func.plainto_tsquery("english", cleaned_q)
        rank_expr = func.ts_rank(ts_vector, ts_query)

        fts_rows = db.execute(
            select(TranscriptSegment, rank_expr.label("rank"))
            .where(
                TranscriptSegment.transcript_id == transcript.id,
                ts_vector.op("@@")(ts_query),
            )
            .order_by(rank_expr.desc(), TranscriptSegment.segment_index.asc())
            .limit(top_k)
        ).all()

        results: list[RetrievedSegment] = []
        seen_ids: set[UUID] = set()
        for seg, rank in fts_rows:
            if seg.id not in seen_ids:
                seen_ids.add(seg.id)
                results.append(
                    RetrievedSegment(
                        segment_id=seg.id,
                        segment_index=seg.segment_index,
                        start_seconds=seg.start_seconds,
                        end_seconds=seg.end_seconds,
                        text=seg.text,
                        relevance_score=round(float(rank or 0.1), 4),
                    )
                )

        if results:
            return results

        # 2. Keyword overlap fallback (handles short/technical terms or general summary questions)
        tokens = [
            t for t in re.findall(r"[a-zA-Z0-9]{2,}", cleaned_q.lower())
            if t not in _STOPWORDS
        ]
        all_segments = list(
            db.scalars(
                select(TranscriptSegment)
                .where(TranscriptSegment.transcript_id == transcript.id)
                .order_by(TranscriptSegment.segment_index.asc())
                .limit(300)
            ).all()
        )
        if not all_segments:
            return []

        # If user asks a broad summary/takeaway question ("summarize the main ideas"),
        # return representative segments across the episode.
        broad_terms = {"summarize", "summary", "takeaways", "main", "ideas", "overview", "recommendations"}
        if any(w in cleaned_q.lower().split() for w in broad_terms) and not (set(tokens) - broad_terms):
            step = max(1, len(all_segments) // top_k)
            sampled = all_segments[::step][:top_k]
            return [
                RetrievedSegment(
                    segment_id=seg.id,
                    segment_index=seg.segment_index,
                    start_seconds=seg.start_seconds,
                    end_seconds=seg.end_seconds,
                    text=seg.text,
                    relevance_score=0.5,
                )
                for seg in sampled
            ]

        if not tokens:
            return []

        scored: list[tuple[float, TranscriptSegment]] = []
        for seg in all_segments:
            text_low = seg.text.lower()
            hits = sum(1 for tok in tokens if tok in text_low)
            if hits > 0:
                scored.append((hits / len(tokens), seg))

        scored.sort(key=lambda pair: (-pair[0], pair[1].segment_index))
        return [
            RetrievedSegment(
                segment_id=seg.id,
                segment_index=seg.segment_index,
                start_seconds=seg.start_seconds,
                end_seconds=seg.end_seconds,
                text=seg.text,
                relevance_score=round(score, 4),
            )
            for score, seg in scored[:top_k]
        ]

    def retrieve_cross_podcast_segments(
        self,
        db: Session,
        user: User,
        query: str,
        *,
        source_type: str | None = None,
        channel_ids: list[UUID] | None = None,
        feed_ids: list[UUID] | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        min_relevance: float = 0.0,
        max_episodes: int = 6,
        max_segments_per_episode: int = 3,
        max_total_segments: int = 15,
    ) -> list[CrossPodcastEpisodeEvidence]:
        """Search across all eligible processed episodes accessible to the user."""
        cleaned_q = query.strip()
        if not cleaned_q:
            return []

        user_channel_ids = set(
            db.scalars(
                select(UserChannel.channel_id).where(UserChannel.user_id == user.id)
            ).all()
        )
        user_feed_ids = set(
            db.scalars(
                select(UserPodcastFeed.feed_id).where(UserPodcastFeed.user_id == user.id)
            ).all()
        )

        # Apply optional channel/feed filters strictly intersected with user ownership
        if channel_ids is not None:
            user_channel_ids = user_channel_ids.intersection(set(channel_ids))
        if feed_ids is not None:
            user_feed_ids = user_feed_ids.intersection(set(feed_ids))

        access_conditions = []
        if user_channel_ids:
            access_conditions.append(Episode.channel_id.in_(user_channel_ids))
        if user_feed_ids:
            access_conditions.append(Episode.feed_id.in_(user_feed_ids))
        if not access_conditions:
            return []

        ep_stmt = (
            select(Episode)
            .join(EpisodeTranscript, EpisodeTranscript.episode_id == Episode.id)
            .join(ProcessingJob, ProcessingJob.episode_id == Episode.id)
            .options(joinedload(Episode.channel), joinedload(Episode.feed))
            .where(or_(*access_conditions), ProcessingJob.status == "completed")
        )
        if source_type in {"youtube", "rss"}:
            ep_stmt = ep_stmt.where(Episode.source_type == source_type)
        if date_from is not None:
            ep_stmt = ep_stmt.where(Episode.published_at >= date_from)
        if date_to is not None:
            ep_stmt = ep_stmt.where(Episode.published_at <= date_to)

        eligible_episodes = list(
            db.scalars(ep_stmt.order_by(Episode.published_at.desc().nullslast()).limit(50))
            .unique()
            .all()
        )
        if not eligible_episodes:
            return []

        ep_by_id = {ep.id: ep for ep in eligible_episodes}
        tx_rows = list(
            db.scalars(
                select(EpisodeTranscript).where(
                    EpisodeTranscript.episode_id.in_(list(ep_by_id.keys()))
                )
            ).all()
        )
        tx_to_ep = {tx.id: tx.episode_id for tx in tx_rows}
        if not tx_to_ep:
            return []

        ts_vector = func.to_tsvector("english", TranscriptSegment.text)
        ts_query = func.plainto_tsquery("english", cleaned_q)
        rank_expr = func.ts_rank(ts_vector, ts_query)

        fts_rows = db.execute(
            select(TranscriptSegment, rank_expr.label("rank"))
            .where(
                TranscriptSegment.transcript_id.in_(list(tx_to_ep.keys())),
                ts_vector.op("@@")(ts_query),
            )
            .order_by(rank_expr.desc(), TranscriptSegment.segment_index.asc())
            .limit(max_total_segments * 3)
        ).all()

        grouped: dict[UUID, list[RetrievedSegment]] = {}
        total_collected = 0

        def _add_candidate(seg: TranscriptSegment, score: float) -> None:
            nonlocal total_collected
            if score < min_relevance or total_collected >= max_total_segments:
                return
            ep_id = tx_to_ep.get(seg.transcript_id)
            if ep_id is None:
                return
            bucket = grouped.setdefault(ep_id, [])
            if len(bucket) >= max_segments_per_episode:
                return
            if len(grouped) > max_episodes and len(bucket) == 0:
                return
            if any(existing.segment_id == seg.id for existing in bucket):
                return
            bucket.append(
                RetrievedSegment(
                    segment_id=seg.id,
                    segment_index=seg.segment_index,
                    start_seconds=seg.start_seconds,
                    end_seconds=seg.end_seconds,
                    text=seg.text,
                    relevance_score=round(score, 4),
                )
            )
            total_collected += 1

        for seg, rank in fts_rows:
            _add_candidate(seg, float(rank or 0.1))

        if total_collected == 0:
            tokens = [
                t for t in re.findall(r"[a-zA-Z0-9]{2,}", cleaned_q.lower())
                if t not in _STOPWORDS
            ]
            if tokens:
                all_segs = list(
                    db.scalars(
                        select(TranscriptSegment)
                        .where(TranscriptSegment.transcript_id.in_(list(tx_to_ep.keys())))
                        .limit(500)
                    ).all()
                )
                scored_fb: list[tuple[float, TranscriptSegment]] = []
                for seg in all_segs:
                    t_low = seg.text.lower()
                    hits = sum(1 for tok in tokens if tok in t_low)
                    if hits > 0:
                        scored_fb.append((hits / len(tokens), seg))
                scored_fb.sort(key=lambda p: (-p[0], p[1].segment_index))
                for sc, seg in scored_fb:
                    _add_candidate(seg, sc)

        evidence_list: list[CrossPodcastEpisodeEvidence] = []
        for ep_id, segs in grouped.items():
            if not segs:
                continue
            ep = ep_by_id[ep_id]
            source_name = (
                ep.channel.title
                if ep.channel is not None
                else (ep.feed.title if ep.feed is not None else "Podcast")
            )
            evidence_list.append(
                CrossPodcastEpisodeEvidence(
                    episode_id=ep.id,
                    episode_title=ep.title,
                    source_type=ep.source_type,
                    source_name=source_name,
                    media_url=ep.media_url,
                    published_at=ep.published_at,
                    segments=segs,
                )
            )
            if len(evidence_list) >= max_episodes:
                break

        evidence_list.sort(
            key=lambda item: max((s.relevance_score for s in item.segments), default=0.0),
            reverse=True,
        )
        return evidence_list


retrieval_service = TranscriptRetrievalService()
