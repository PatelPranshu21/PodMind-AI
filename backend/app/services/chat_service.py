from datetime import datetime, timedelta, timezone
import json
import logging
import re
from uuid import UUID

from fastapi import status
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.models.chat import PodcastChatCitation, PodcastChatMessage, PodcastConversation
from app.models.discovery import Episode
from app.models.intelligence import EpisodeTranscript
from app.models.user import User
from app.schemas.chat import (
    AskQuestionResponseData,
    ChatCitationRead,
    ChatMessageRead,
    ConversationDetailRead,
    ConversationRead,
)
from app.services.llm_service import (
    LLMNotConfiguredError,
    LLMProviderError,
    llm_analysis_service,
)
from app.services.monitoring_service import monitoring_service
from app.services.retrieval_service import RetrievedSegment, retrieval_service

logger = logging.getLogger(__name__)

INSUFFICIENT_EVIDENCE_REPLY = (
    "I couldn't find enough information about this topic in the selected episode's transcript."
)

CHAT_SYSTEM_PROMPT = (
    "You are PodMind AI, an episode-grounded podcast Q&A assistant. "
    "Answer the user's question using ONLY the provided transcript segments from this episode. "
    "NEVER invent facts, quotes, or timestamps, and NEVER use outside knowledge to fill gaps. "
    "If the transcript segments do not contain enough information, say so clearly. "
    "Return ONLY a valid JSON object with keys: "
    '"answer" (string, concise and grounded) and '
    '"cited_segment_indices" (list of integer segment indices from the provided evidence).'
)


class _LLMChatOutput(BaseModel):
    answer: str = Field(min_length=1)
    cited_segment_indices: list[int] = Field(default_factory=list)


_CODE_FENCE_RE = re.compile(r"```(?:json)?\s*([\s\S]*?)\s*```", re.IGNORECASE)


def parse_chat_llm_response(raw_response: str | None) -> _LLMChatOutput:
    """Safely parse LLM chat output (strict JSON, fenced JSON, embedded JSON, or grounded prose).

    Rejects empty, null, or truncated/malformed JSON responses.
    """
    if not raw_response or not raw_response.strip():
        raise ValueError("Empty LLM response")

    text = raw_response.strip()
    if text.lower() in {"none", "null"}:
        raise ValueError("Null LLM response")

    # 1. Strip Markdown code fences if present
    fence_match = _CODE_FENCE_RE.search(text)
    candidate = fence_match.group(1).strip() if fence_match else text

    # 2. Direct JSON parse
    try:
        parsed_obj = json.loads(candidate)
        if isinstance(parsed_obj, dict):
            return _LLMChatOutput.model_validate(parsed_obj)
    except (json.JSONDecodeError, ValidationError):
        pass

    # 3. Extract embedded JSON object if model included preamble/postamble text
    first_brace = candidate.find("{")
    last_brace = candidate.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        try:
            parsed_obj = json.loads(candidate[first_brace : last_brace + 1])
            if isinstance(parsed_obj, dict):
                return _LLMChatOutput.model_validate(parsed_obj)
        except (json.JSONDecodeError, ValidationError):
            pass

    # 4. Reject truncated or malformed JSON fragments (e.g. starts with '{' or '[')
    if candidate.startswith("{") or candidate.startswith("["):
        raise ValueError("Malformed or truncated JSON response")

    # 5. Plain-text fallback when a routed free model ignores response_format
    if len(candidate) >= 5:
        return _LLMChatOutput(answer=candidate, cited_segment_indices=[])

    raise ValueError("Unusable LLM response")


class PodcastChatService:
    def __init__(self) -> None:
        self._user_last_question: dict[UUID, datetime] = {}

    @staticmethod
    def _to_message_read(msg: PodcastChatMessage) -> ChatMessageRead:
        citations = [
            ChatCitationRead(
                id=c.id,
                transcript_segment_id=c.transcript_segment_id,
                start_time=c.start_time,
                end_time=c.end_time,
                relevance_score=c.relevance_score,
                excerpt=(c.segment.text[:180] if c.segment else ""),
            )
            for c in (msg.citations or [])
        ]
        return ChatMessageRead(
            id=msg.id,
            conversation_id=msg.conversation_id,
            role=msg.role,
            content=msg.content,
            citations=citations,
            created_at=msg.created_at,
        )

    def _ensure_episode_access(self, db: Session, user: User, episode_id: UUID) -> Episode:
        monitoring_service.get_user_episode(db, user, episode_id)
        ep = db.get(Episode, episode_id)
        if ep is None:
            raise AppException(
                message="Episode not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="EPISODE_NOT_FOUND",
            )
        return ep

    def _get_owned_conversation(
        self, db: Session, user: User, conversation_id: UUID
    ) -> PodcastConversation:
        conv = db.scalar(
            select(PodcastConversation)
            .options(
                joinedload(PodcastConversation.messages)
                .joinedload(PodcastChatMessage.citations)
                .joinedload(PodcastChatCitation.segment)
            )
            .where(
                PodcastConversation.id == conversation_id,
                PodcastConversation.user_id == user.id,
            )
        )
        if conv is None:
            raise AppException(
                message="Conversation not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="CONVERSATION_NOT_FOUND",
            )
        return conv

    def create_conversation(
        self, db: Session, user: User, episode_id: UUID, title: str | None = None
    ) -> ConversationRead:
        ep = self._ensure_episode_access(db, user, episode_id)
        transcript = db.scalar(
            select(EpisodeTranscript).where(EpisodeTranscript.episode_id == ep.id)
        )
        if transcript is None:
            raise AppException(
                message="This episode does not have a transcript yet. Upload or process a transcript first.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="TRANSCRIPT_NOT_AVAILABLE",
            )

        conv = PodcastConversation(
            user_id=user.id,
            episode_id=ep.id,
            title=(title.strip()[:200] if title and title.strip() else f"Q&A: {ep.title[:160]}"),
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
        return ConversationRead.model_validate(conv)

    def list_episode_conversations(
        self, db: Session, user: User, episode_id: UUID
    ) -> list[ConversationRead]:
        self._ensure_episode_access(db, user, episode_id)
        rows = list(
            db.scalars(
                select(PodcastConversation)
                .where(
                    PodcastConversation.user_id == user.id,
                    PodcastConversation.episode_id == episode_id,
                )
                .order_by(PodcastConversation.updated_at.desc())
            ).all()
        )
        return [ConversationRead.model_validate(r) for r in rows]

    def get_conversation_detail(
        self, db: Session, user: User, conversation_id: UUID
    ) -> ConversationDetailRead:
        conv = self._get_owned_conversation(db, user, conversation_id)
        return ConversationDetailRead(
            id=conv.id,
            episode_id=conv.episode_id,
            title=conv.title,
            created_at=conv.created_at,
            updated_at=conv.updated_at,
            messages=[self._to_message_read(m) for m in conv.messages],
        )

    def delete_conversation(self, db: Session, user: User, conversation_id: UUID) -> None:
        conv = self._get_owned_conversation(db, user, conversation_id)
        db.delete(conv)
        db.commit()

    def list_messages(
        self, db: Session, user: User, conversation_id: UUID
    ) -> list[ChatMessageRead]:
        conv = self._get_owned_conversation(db, user, conversation_id)
        return [self._to_message_read(m) for m in conv.messages]

    def ask_question(
        self,
        db: Session,
        user: User,
        conversation_id: UUID,
        question: str,
        bypass_rate_limit: bool = False,
    ) -> AskQuestionResponseData:
        settings = get_settings()
        now = datetime.now(timezone.utc)
        last_q = self._user_last_question.get(user.id)
        if (
            not bypass_rate_limit
            and last_q is not None
            and (now - last_q) < timedelta(seconds=settings.CHAT_RATE_LIMIT_SECONDS)
        ):
            raise AppException(
                message="Please wait a few seconds before sending another question.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                code="CHAT_RATE_LIMITED",
            )

        conv = self._get_owned_conversation(db, user, conversation_id)
        episode = self._ensure_episode_access(db, user, conv.episode_id)

        transcript = db.scalar(
            select(EpisodeTranscript).where(EpisodeTranscript.episode_id == episode.id)
        )
        if transcript is None:
            raise AppException(
                message="Transcript is not available for this episode.",
                status_code=status.HTTP_400_BAD_REQUEST,
                code="TRANSCRIPT_NOT_AVAILABLE",
            )

        cleaned_question = question.strip()
        segments = retrieval_service.retrieve_segments(
            db=db,
            episode_id=episode.id,
            question=cleaned_question,
            top_k=8,
        )

        # Snapshot prior history BEFORE adding the new user message to avoid
        # duplicate consecutive 'user' turns in the LLM prompt.
        prior_history: list[dict[str, str]] = []
        for prev in conv.messages[-4:]:
            if prev.role not in {"user", "assistant"} or not prev.content:
                continue
            if prior_history and prior_history[-1]["role"] == prev.role:
                continue
            content = (
                json.dumps({"answer": prev.content[:500], "cited_segment_indices": []})
                if prev.role == "assistant"
                else prev.content[:500]
            )
            prior_history.append({"role": prev.role, "content": content})
        # Ensure history does not end with a 'user' message right before the new 'user' turn
        if prior_history and prior_history[-1]["role"] == "user":
            prior_history.pop()

        self._user_last_question[user.id] = now

        # Save user message
        user_msg = PodcastChatMessage(
            conversation_id=conv.id,
            role="user",
            content=cleaned_question,
        )
        db.add(user_msg)
        db.flush()

        # Insufficient evidence -> do NOT call LLM
        if not segments:
            assistant_msg = PodcastChatMessage(
                conversation_id=conv.id,
                role="assistant",
                content=INSUFFICIENT_EVIDENCE_REPLY,
            )
            db.add(assistant_msg)
            db.commit()
            db.refresh(user_msg)
            db.refresh(assistant_msg)
            return AskQuestionResponseData(
                user_message=self._to_message_read(user_msg),
                assistant_message=self._to_message_read(assistant_msg),
            )

        # Build bounded LLM context (prior alternating history + retrieved segments)
        evidence_lines = [f"Episode: {episode.title}", "", "Retrieved Transcript Evidence:"]
        seg_by_index: dict[int, RetrievedSegment] = {}
        for seg in segments:
            seg_by_index[seg.segment_index] = seg
            ts = f" [{seg.start_seconds:.1f}s - {seg.end_seconds:.1f}s]" if seg.start_seconds is not None and seg.end_seconds is not None else ""
            evidence_lines.append(f"[{seg.segment_index}]{ts} {seg.text}")

        llm_messages: list[dict[str, str]] = [{"role": "system", "content": CHAT_SYSTEM_PROMPT}]
        llm_messages.extend(prior_history)
        llm_messages.append(
            {
                "role": "user",
                "content": f"{chr(10).join(evidence_lines)}\n\nUser Question: {cleaned_question}",
            }
        )

        chat_model = settings.LLM_CHAT_MODEL.strip() or settings.LLM_MODEL
        try:
            raw_response = llm_analysis_service._provider.complete_chat_json(
                messages=llm_messages,
                model=chat_model,
                max_tokens=settings.LLM_CHAT_MAX_TOKENS,
                temperature=settings.LLM_CHAT_TEMPERATURE,
            )
        except LLMNotConfiguredError:
            db.rollback()
            raise AppException(
                message="AI chat is currently unavailable because LLM_API_KEY is not configured.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                code="LLM_NOT_CONFIGURED",
            )
        except TimeoutError:
            db.rollback()
            logger.warning("Ask the Podcast LLM request timed out (model=%s)", chat_model)
            raise AppException(
                message="The AI request took too long. Please retry.",
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                code="LLM_TIMEOUT",
            )
        except LLMProviderError as exc:
            db.rollback()
            logger.warning(
                "Ask the Podcast LLM provider error: http_status=%s model=%s",
                exc.status_code,
                chat_model,
            )
            if exc.status_code == 429:
                raise AppException(
                    message="The AI service is temporarily busy. Please try again shortly.",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    code="LLM_RATE_LIMITED",
                )
            if exc.status_code == 401:
                raise AppException(
                    message="AI provider authentication failed. Check the server configuration.",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    code="LLM_AUTH_FAILED",
                )
            if exc.status_code == 402:
                raise AppException(
                    message="AI provider credits or limits have been reached.",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    code="LLM_CREDITS_EXHAUSTED",
                )
            raise AppException(
                message="Unable to generate an answer right now. Please try again later.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                code="LLM_PROVIDER_ERROR",
            )
        except Exception as exc:
            db.rollback()
            logger.warning(
                "Ask the Podcast unexpected LLM error: type=%s model=%s",
                type(exc).__name__,
                chat_model,
            )
            raise AppException(
                message="Unable to generate an answer right now. Please try again later.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                code="LLM_PROVIDER_ERROR",
            )

        try:
            parsed = parse_chat_llm_response(raw_response)
        except ValueError as exc:
            db.rollback()
            logger.warning("Ask the Podcast invalid LLM response: %s", exc)
            raise AppException(
                message="The AI model returned an unusable response.",
                status_code=status.HTTP_502_BAD_GATEWAY,
                code="INVALID_LLM_RESPONSE",
            )

        assistant_msg = PodcastChatMessage(
            conversation_id=conv.id,
            role="assistant",
            content=parsed.answer.strip(),
        )
        db.add(assistant_msg)
        db.flush()

        # Ground citations strictly to retrieved segments (never invent timestamps)
        cited_indices = [idx for idx in parsed.cited_segment_indices if idx in seg_by_index]
        if not cited_indices:
            cited_indices = [seg.segment_index for seg in segments[:2]]

        seen_seg_ids: set[UUID] = set()
        for idx in cited_indices:
            seg = seg_by_index[idx]
            if seg.segment_id in seen_seg_ids:
                continue
            seen_seg_ids.add(seg.segment_id)
            db.add(
                PodcastChatCitation(
                    message_id=assistant_msg.id,
                    transcript_segment_id=seg.segment_id,
                    start_time=seg.start_seconds,
                    end_time=seg.end_seconds,
                    relevance_score=seg.relevance_score,
                )
            )

        db.commit()

        loaded_assistant = db.scalar(
            select(PodcastChatMessage)
            .options(
                joinedload(PodcastChatMessage.citations).joinedload(
                    PodcastChatCitation.segment
                )
            )
            .where(PodcastChatMessage.id == assistant_msg.id)
        )
        db.refresh(user_msg)
        return AskQuestionResponseData(
            user_message=self._to_message_read(user_msg),
            assistant_message=self._to_message_read(loaded_assistant or assistant_msg),
        )


podcast_chat_service = PodcastChatService()
