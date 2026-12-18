from abc import ABC, abstractmethod
import json
import logging
import time
from typing import Any

import httpx
from pydantic import BaseModel, Field, ValidationError

from app.core.config import get_settings
from app.models.intelligence import EpisodeTranscript

logger = logging.getLogger(__name__)


class LLMNotConfiguredError(Exception):
    pass


class LLMOutputValidationError(Exception):
    pass


class LLMProviderError(Exception):
    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class LLMHighlightOutput(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    explanation: str = Field(min_length=1)
    start_segment_index: int | None = Field(default=None, ge=0)
    end_segment_index: int | None = Field(default=None, ge=0)
    key_takeaway: str = Field(min_length=1)
    topic: str = Field(min_length=1, max_length=120)
    supporting_text: str = Field(min_length=1)


class LLMAnalysisOutput(BaseModel):
    summary: str = Field(min_length=1)
    main_topics: list[str] = Field(default_factory=list)
    key_takeaways: list[str] = Field(default_factory=list)
    useful_facts: list[str] = Field(default_factory=list)
    entities: list[str] = Field(default_factory=list)
    topic_tags: list[str] = Field(default_factory=list)
    highlights: list[LLMHighlightOutput] = Field(default_factory=list)


class GroundedHighlight(BaseModel):
    title: str
    explanation: str
    start_seconds: float | None
    end_seconds: float | None
    key_takeaway: str
    topic: str
    supporting_text: str


class GroundedAnalysisResult(BaseModel):
    provider: str
    model_name: str
    summary: str
    main_topics: list[str]
    key_takeaways: list[str]
    useful_facts: list[str]
    entities: list[str]
    topic_tags: list[str]
    highlights: list[GroundedHighlight]


class LLMProvider(ABC):
    @abstractmethod
    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        raise NotImplementedError

    @abstractmethod
    def complete_chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> str:
        raise NotImplementedError


class OpenAICompatibleProvider(LLMProvider):
    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        return self.complete_chat_json(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ]
        )

    def complete_chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> str:
        settings = get_settings()
        api_key = settings.LLM_API_KEY.strip()
        if not api_key:
            raise LLMNotConfiguredError(
                "LLM_API_KEY is not configured in backend environment variables."
            )

        url = f"{settings.LLM_BASE_URL.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        if "openrouter.ai" in settings.LLM_BASE_URL.lower():
            headers["HTTP-Referer"] = settings.FRONTEND_BASE_URL
            headers["X-Title"] = "PodMind AI"
        payload: dict[str, Any] = {
            "model": (model or settings.LLM_MODEL).strip(),
            "temperature": settings.LLM_CHAT_TEMPERATURE if temperature is None else temperature,
            "response_format": {"type": "json_object"},
            "messages": messages,
        }
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        last_err: Exception | None = None
        for attempt in range(settings.LLM_MAX_RETRIES + 1):
            try:
                with httpx.Client(timeout=float(settings.LLM_TIMEOUT_SECONDS)) as client:
                    response = client.post(url, headers=headers, json=payload)
                if response.status_code == 200:
                    data = response.json()
                    choices = data.get("choices") or []
                    if not choices:
                        return ""
                    content = choices[0].get("message", {}).get("content")
                    return str(content) if content is not None else ""
                status_code = response.status_code
                logger.warning(
                    "LLM provider returned HTTP %s for model=%s",
                    status_code,
                    payload["model"],
                )
                err = LLMProviderError(
                    f"LLM API returned HTTP {status_code}",
                    status_code=status_code,
                )
                # Do not retry 4xx errors (including 429 rate limits, 401 auth, 402 credits)
                if 400 <= status_code < 500:
                    raise err
                last_err = err
            except LLMProviderError:
                raise
            except httpx.TimeoutException:
                logger.warning("LLM provider request timed out for model=%s", payload["model"])
                last_err = TimeoutError("LLM request timed out")
            except Exception as exc:
                logger.warning("LLM provider request error (%s) for model=%s", type(exc).__name__, payload["model"])
                last_err = exc
            if attempt < settings.LLM_MAX_RETRIES:
                time.sleep(2**attempt)

        if isinstance(last_err, (TimeoutError, LLMProviderError)):
            raise last_err
        raise LLMProviderError(f"LLM request failed after retries: {last_err}")


SYSTEM_PROMPT = (
    "You are an expert podcast intelligence analyst. Analyze the provided numbered transcript "
    "segments and return ONLY a valid JSON object with keys: "
    "summary (string), main_topics (list of strings), key_takeaways (list of strings), "
    "useful_facts (list of strings), entities (list of strings), topic_tags (list of strings), "
    "and highlights (list of objects with title, explanation, start_segment_index, "
    "end_segment_index, key_takeaway, topic, supporting_text). "
    "NEVER invent timestamps; reference only valid segment indices from the transcript."
)


class LLMAnalysisService:
    def __init__(self, provider: LLMProvider | None = None) -> None:
        self._provider = provider or OpenAICompatibleProvider()

    @staticmethod
    def is_configured() -> bool:
        return bool(get_settings().LLM_API_KEY.strip())

    @staticmethod
    def _build_user_prompt(episode_title: str, transcript: EpisodeTranscript) -> str:
        lines = [f"Episode Title: {episode_title}", "", "Transcript Segments:"]
        for seg in transcript.segments[:400]:
            ts = ""
            if seg.start_seconds is not None and seg.end_seconds is not None:
                ts = f" [{seg.start_seconds:.1f}s - {seg.end_seconds:.1f}s]"
            lines.append(f"[{seg.segment_index}]{ts} {seg.text}")
        return "\n".join(lines)

    @staticmethod
    def validate_and_ground(
        raw_json: str, transcript: EpisodeTranscript, provider_name: str, model_name: str
    ) -> GroundedAnalysisResult:
        try:
            parsed_dict = json.loads(raw_json)
            validated = LLMAnalysisOutput.model_validate(parsed_dict)
        except (json.JSONDecodeError, ValidationError) as exc:
            raise LLMOutputValidationError(f"Invalid LLM structured output: {exc}")

        seg_map = {seg.segment_index: seg for seg in transcript.segments}
        grounded_highlights: list[GroundedHighlight] = []

        for h in validated.highlights:
            start_s: float | None = None
            end_s: float | None = None

            if transcript.has_timestamps and h.start_segment_index is not None:
                start_seg = seg_map.get(h.start_segment_index)
                end_seg = (
                    seg_map.get(h.end_segment_index)
                    if h.end_segment_index is not None
                    else start_seg
                )
                if start_seg is not None and start_seg.start_seconds is not None:
                    start_s = start_seg.start_seconds
                    end_s = (
                        end_seg.end_seconds
                        if (end_seg is not None and end_seg.end_seconds is not None)
                        else start_seg.end_seconds
                    )

            grounded_highlights.append(
                GroundedHighlight(
                    title=h.title,
                    explanation=h.explanation,
                    start_seconds=start_s,
                    end_seconds=end_s,
                    key_takeaway=h.key_takeaway,
                    topic=h.topic,
                    supporting_text=h.supporting_text,
                )
            )

        return GroundedAnalysisResult(
            provider=provider_name,
            model_name=model_name,
            summary=validated.summary,
            main_topics=validated.main_topics,
            key_takeaways=validated.key_takeaways,
            useful_facts=validated.useful_facts,
            entities=validated.entities,
            topic_tags=validated.topic_tags,
            highlights=grounded_highlights,
        )

    def analyze_transcript(
        self, episode_title: str, transcript: EpisodeTranscript
    ) -> GroundedAnalysisResult:
        settings = get_settings()
        if not self.is_configured():
            raise LLMNotConfiguredError(
                "LLM_API_KEY is not configured in backend environment variables."
            )
        user_prompt = self._build_user_prompt(episode_title, transcript)
        raw_json = self._provider.complete_json(SYSTEM_PROMPT, user_prompt)
        return self.validate_and_ground(
            raw_json=raw_json,
            transcript=transcript,
            provider_name=settings.LLM_PROVIDER,
            model_name=settings.LLM_MODEL,
        )


llm_analysis_service = LLMAnalysisService()
