from datetime import datetime, timedelta, timezone
import json
import re
from uuid import UUID

from fastapi import status
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.models.cross_podcast import (
    CrossPodcastCitation,
    CrossPodcastConversation,
    CrossPodcastMessage,
)
from app.models.discovery import Episode
from app.models.user import User
from app.schemas.cross_podcast import (
    CrossPodcastAskResponseData,
    CrossPodcastCitationRead,
    CrossPodcastConversationDetailRead,
    CrossPodcastConversationRead,
    CrossPodcastMessageRead,
    CrossPodcastSearchRequest,
    CrossPodcastSearchResponseData,
)
from app.services.llm_service import LLMNotConfiguredError, llm_analysis_service
from app.services.retrieval_service import (
    CrossPodcastEpisodeEvidence,
    RetrievedSegment,
    retrieval_service,
)

INSUFFICIENT_CROSS_EVIDENCE = (
    "I couldn't find enough relevant transcript evidence across your accessible podcast episodes to answer this question."
)

CROSS_PODCAST_SYSTEM_PROMPT = (
    "You are PodMind AI, a cross-podcast intelligence analyst. "
    "Synthesize and compare what different podcast episodes say using ONLY the provided transcript evidence. "
    "NEVER invent speaker statements, episode titles, or timestamps, and NEVER use outside knowledge. "
    "If only one episode contains evidence, clearly state that a multi-episode comparison is not possible. "
    "Return ONLY a valid JSON object with keys: "
    '"answer" (string), "common_ideas" (list of strings), "different_perspectives" (list of strings), '
    '"practical_takeaways" (list of strings), and "cited_evidence_ids" (list of integer IDs from the provided evidence).'
)


class _LLMCrossOutput(BaseModel):
    answer: str = Field(min_length=1)
    common_ideas: list[str] = Field(default_factory=list)
    different_perspectives: list[str] = Field(default_factory=list)
    practical_takeaways: list[str] = Field(default_factory=list)
    cited_evidence_ids: list[int] = Field(default_factory=list)


_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```", re.IGNORECASE)


def parse_cross_podcast_llm_response(raw_response: str | None) -> _LLMCrossOutput:
    """Safely parse Phase 8 cross-podcast LLM output (strict JSON, fenced JSON,
    embedded JSON, or grounded prose fallback). Rejects empty, null, or truncated JSON.
    """
    if not raw_response or not raw_response.strip():
        raise ValueError("Empty LLM response")

    text = raw_response.strip()
    if text.lower() in {"none", "null"}:
        raise ValueError("Null LLM response")

    fence_match = _CODE_FENCE_RE.search(text)
    candidate = fence_match.group(1).strip() if fence_match else text

    try:
        parsed_obj = json.loads(candidate)
        if isinstance(parsed_obj, dict):
            return _LLMCrossOutput.model_validate(parsed_obj)
    except (json.JSONDecodeError, ValidationError):
        pass

    first_brace = candidate.find("{")
    last_brace = candidate.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        try:
            parsed_obj = json.loads(candidate[first_brace : last_brace + 1])
            if isinstance(parsed_obj, dict):
                return _LLMCrossOutput.model_validate(parsed_obj)
        except (json.JSONDecodeError, ValidationError):
            pass

    if candidate.startswith("{") or candidate.startswith("["):
        raise ValueError("Malformed or truncated JSON response")

    if len(candidate) >= 5:
        return _LLMCrossOutput(answer=candidate)

    raise ValueError("Unusable LLM response")


class CrossPodcastService:
    def __init__(self) -> None:
        self._user_last_query: dict[UUID, datetime] = {}

    def _check_rate_limit(self, user_id: UUID, bypass: bool = False) -> None:
        if bypass:
            return
        settings = get_settings()
        now = datetime.now(timezone.utc)
        last = self._user_last_query.get(user_id)
        if last is not None and (now - last) < timedelta(seconds=settings.CHAT_RATE_LIMIT_SECONDS):
            raise AppException(
                message="Please wait a few seconds before submitting another search.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                code="CROSS_SEARCH_RATE_LIMITED",
            )
        self._user_last_query[user_id] = now

    def _run_synthesis(
        self,
        query: str,
        evidence_list: list[CrossPodcastEpisodeEvidence],
        history_messages: list[dict[str, str]] | None = None,
    ) -> tuple[str, list[str], list[str], list[str], bool, list[tuple[CrossPodcastEpisodeEvidence, RetrievedSegment]]]:
        if not evidence_list:
            return INSUFFICIENT_CROSS_EVIDENCE, [], [], [], False, []

        single_episode_only = len(evidence_list) == 1
        evidence_map: dict[int, tuple[CrossPodcastEpisodeEvidence, RetrievedSegment]] = {}
        lines = ["Retrieved Cross-Podcast Evidence:"]
        eid = 0
        for ep_ev in evidence_list:
            for seg in ep_ev.segments:
                evidence_map[eid] = (ep_ev, seg)
                ts = (
                    f" [{seg.start_seconds:.1f}s - {seg.end_seconds:.1f}s]"
                    if seg.start_seconds is not None and seg.end_seconds is not None
                    else ""
                )
                lines.append(
                    f"[E{eid}] Podcast: {ep_ev.source_name} | Episode: {ep_ev.episode_title}{ts}\n{seg.text}"
                )
                eid += 1

        messages: list[dict[str, str]] = [{"role": "system", "content": CROSS_PODCAST_SYSTEM_PROMPT}]
        if history_messages:
            messages.extend(history_messages[-4:])
        note = (
            "\nNote: Evidence was found in only 1 episode; state clearly that multi-episode comparison is not possible."
            if single_episode_only
            else ""
        )
        messages.append(
            {
                "role": "user",
                "content": f"{chr(10).join(lines)}{note}\n\nQuestion: {query}",
            }
        )

        settings = get_settings()
        chat_model = settings.LLM_CHAT_MODEL.strip() or settings.LLM_MODEL
        try:
            raw = llm_analysis_service._provider.complete_chat_json(
                messages=messages,
                model=chat_model,
                max_tokens=settings.LLM_CHAT_MAX_TOKENS,
                temperature=settings.LLM_CHAT_TEMPERATURE,
            )
        except LLMNotConfiguredError:
            raise AppException(
                message="Cross-podcast AI synthesis is unavailable because LLM_API_KEY is not configured.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                code="LLM_NOT_CONFIGURED",
            )
        except TimeoutError:
            raise AppException(
                message="The AI comparison request timed out. Please try again.",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                code="LLM_TIMEOUT",
            )
        except Exception:
            raise AppException(
                message="Unable to generate cross-podcast comparison right now.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                code="LLM_PROVIDER_ERROR",
            )

        try:
            parsed = parse_cross_podcast_llm_response(raw)
        except ValueError as exc:
            reason = str(exc)
            msg = (
                "The AI model returned an empty or truncated response. Please try again."
                if ("Empty" in reason or "Null" in reason or "truncated" in reason)
                else "Received an invalid response format from the AI model. Please try again."
            )
            raise AppException(
                message=msg,
                status_code=status.HTTP_502_BAD_GATEWAY,
                code="INVALID_LLM_RESPONSE",
            )

        cited_pairs: list[tuple[CrossPodcastEpisodeEvidence, RetrievedSegment]] = []
        seen_seg_ids: set[UUID] = set()
        valid_ids = [i for i in parsed.cited_evidence_ids if i in evidence_map]
        if not valid_ids:
            valid_ids = list(evidence_map.keys())[:4]

        for i in valid_ids:
            ep_ev, seg = evidence_map[i]
            if seg.segment_id not in seen_seg_ids:
                seen_seg_ids.add(seg.segment_id)
                cited_pairs.append((ep_ev, seg))

        return (
            parsed.answer.strip(),
            parsed.common_ideas,
            parsed.different_perspectives,
            parsed.practical_takeaways,
            single_episode_only,
            cited_pairs,
        )

    def search_cross_podcast(
        self,
        db: Session,
        user: User,
        payload: CrossPodcastSearchRequest,
        bypass_rate_limit: bool = False,
    ) -> CrossPodcastSearchResponseData:
        self._check_rate_limit(user.id, bypass=bypass_rate_limit)
        evidence = retrieval_service.retrieve_cross_podcast_segments(
            db=db,
            user=user,
            query=payload.query,
            source_type=payload.source_type,
            channel_ids=payload.channel_ids,
            feed_ids=payload.feed_ids,
            date_from=payload.date_from,
            date_to=payload.date_to,
            min_relevance=payload.min_relevance,
            max_episodes=payload.max_episodes,
        )
        answer, common, diff, takeaways, single_only, cited_pairs = self._run_synthesis(
            payload.query, evidence
        )
        citations = [
            CrossPodcastCitationRead(
                episode_id=ep_ev.episode_id,
                episode_title=ep_ev.episode_title,
                source_name=ep_ev.source_name,
                source_type=ep_ev.source_type,
                media_url=ep_ev.media_url,
                transcript_segment_id=seg.segment_id,
                start_time=seg.start_seconds,
                end_time=seg.end_seconds,
                relevance_score=seg.relevance_score,
                excerpt=seg.text[:220],
            )
            for ep_ev, seg in cited_pairs
        ]
        return CrossPodcastSearchResponseData(
            query=payload.query.strip(),
            answer=answer,
            common_ideas=common,
            different_perspectives=diff,
            practical_takeaways=takeaways,
            single_episode_only=single_only,
            episodes_matched=len(evidence),
            citations=citations,
        )

    @staticmethod
    def _to_message_read(msg: CrossPodcastMessage) -> CrossPodcastMessageRead:
        sd = msg.structured_data or {}
        citations: list[CrossPodcastCitationRead] = []
        for c in msg.citations or []:
            ep = c.episode
            source_name = (
                ep.channel.title
                if (ep and ep.channel)
                else (ep.feed.title if (ep and ep.feed) else "Podcast")
            )
            citations.append(
                CrossPodcastCitationRead(
                    id=c.id,
                    episode_id=c.episode_id,
                    episode_title=ep.title if ep else "Episode",
                    source_name=source_name,
                    source_type=ep.source_type if ep else "youtube",
                    media_url=ep.media_url if ep else None,
                    transcript_segment_id=c.transcript_segment_id,
                    start_time=c.start_time,
                    end_time=c.end_time,
                    relevance_score=c.relevance_score,
                    excerpt=(c.segment.text[:220] if c.segment else ""),
                )
            )
        return CrossPodcastMessageRead(
            id=msg.id,
            conversation_id=msg.conversation_id,
            role=msg.role,
            content=msg.content,
            common_ideas=list(sd.get("common_ideas", [])),
            different_perspectives=list(sd.get("different_perspectives", [])),
            practical_takeaways=list(sd.get("practical_takeaways", [])),
            single_episode_only=bool(sd.get("single_episode_only", False)),
            citations=citations,
            created_at=msg.created_at,
        )

    def _get_owned_conversation(
        self, db: Session, user: User, conversation_id: UUID
    ) -> CrossPodcastConversation:
        conv = db.scalar(
            select(CrossPodcastConversation)
            .options(
                joinedload(CrossPodcastConversation.messages)
                .joinedload(CrossPodcastMessage.citations)
                .joinedload(CrossPodcastCitation.segment),
                joinedload(CrossPodcastConversation.messages)
                .joinedload(CrossPodcastMessage.citations)
                .joinedload(CrossPodcastCitation.episode)
                .joinedload(Episode.channel),
                joinedload(CrossPodcastConversation.messages)
                .joinedload(CrossPodcastMessage.citations)
                .joinedload(CrossPodcastCitation.episode)
                .joinedload(Episode.feed),
            )
            .where(
                CrossPodcastConversation.id == conversation_id,
                CrossPodcastConversation.user_id == user.id,
            )
        )
        if conv is None:
            raise AppException(
                message="Cross-podcast conversation not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="CONVERSATION_NOT_FOUND",
            )
        return conv

    def create_conversation(
        self, db: Session, user: User, title: str | None = None
    ) -> CrossPodcastConversationRead:
        conv = CrossPodcastConversation(
            user_id=user.id,
            title=(title.strip()[:200] if title and title.strip() else "Cross-Podcast Search"),
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
        return CrossPodcastConversationRead.model_validate(conv)

    def list_conversations(
        self, db: Session, user: User
    ) -> list[CrossPodcastConversationRead]:
        rows = list(
            db.scalars(
                select(CrossPodcastConversation)
                .where(CrossPodcastConversation.user_id == user.id)
                .order_by(CrossPodcastConversation.updated_at.desc())
            ).all()
        )
        return [CrossPodcastConversationRead.model_validate(r) for r in rows]

    def get_conversation_detail(
        self, db: Session, user: User, conversation_id: UUID
    ) -> CrossPodcastConversationDetailRead:
        conv = self._get_owned_conversation(db, user, conversation_id)
        return CrossPodcastConversationDetailRead(
            id=conv.id,
            title=conv.title,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            messages=[self._to_message_read(m) for m in conv.messages],
        )

    def delete_conversation(self, db: Session, user: User, conversation_id: UUID) -> None:
        conv = self._get_owned_conversation(db, user, conversation_id)
        db.delete(conv)
        db.commit()

    def ask_in_conversation(
        self,
        db: Session,
        user: User,
        conversation_id: UUID,
        payload: CrossPodcastSearchRequest,
        bypass_rate_limit: bool = False,
    ) -> CrossPodcastAskResponseData:
        self._check_rate_limit(user.id, bypass=bypass_rate_limit)
        conv = self._get_owned_conversation(db, user, conversation_id)

        evidence = retrieval_service.retrieve_cross_podcast_segments(
            db=db,
            user=user,
            query=payload.query,
            source_type=payload.source_type,
            channel_ids=payload.channel_ids,
            feed_ids=payload.feed_ids,
            date_from=payload.date_from,
            date_to=payload.date_to,
            min_relevance=payload.min_relevance,
            max_episodes=payload.max_episodes,
        )

        history: list[dict[str, str]] = []
        for prev in conv.messages[-4:]:
            if prev.role not in {"user", "assistant"} or not prev.content:
                continue
            if history and history[-1]["role"] == prev.role:
                continue
            content = (
                json.dumps(
                    {
                        "answer": prev.content[:400],
                        "common_ideas": [],
                        "different_perspectives": [],
                        "practical_takeaways": [],
                        "cited_evidence_ids": [],
                    }
                )
                if prev.role == "assistant"
                else prev.content[:400]
            )
            history.append({"role": prev.role, "content": content})
        if history and history[-1]["role"] == "user":
            history.pop()
        answer, common, diff, takeaways, single_only, cited_pairs = self._run_synthesis(
            payload.query, evidence, history_messages=history
        )

        user_msg = CrossPodcastMessage(
            conversation_id=conv.id, role="user", content=payload.query.strip()
        )
        assistant_msg = CrossPodcastMessage(
            conversation_id=conv.id,
            role="assistant",
            content=answer,
            structured_data={
                "common_ideas": common,
                "different_perspectives": diff,
                "practical_takeaways": takeaways,
                "single_episode_only": single_only,
            },
        )
        db.add_all([user_msg, assistant_msg])
        db.flush()

        for ep_ev, seg in cited_pairs:
            db.add(
                CrossPodcastCitation(
                    message_id=assistant_msg.id,
                    transcript_segment_id=seg.segment_id,
                    episode_id=ep_ev.episode_id,
                    start_time=seg.start_seconds,
                    end_time=seg.end_seconds,
                    relevance_score=seg.relevance_score,
                )
            )
        db.commit()
        db.expire_all()

        reloaded = self._get_owned_conversation(db, user, conv.id)
        msgs = reloaded.messages
        return CrossPodcastAskResponseData(
            user_message=self._to_message_read(msgs[-2]),
            assistant_message=self._to_message_read(msgs[-1]),
        )


cross_podcast_service = CrossPodcastService()
