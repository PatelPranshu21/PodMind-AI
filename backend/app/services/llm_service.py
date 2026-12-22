from abc import ABC, abstractmethod
from datetime import datetime, timezone
import json
import logging
import re
import threading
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
    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        error_code: str | None = None,
        failed_generation: str | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error_code = error_code
        self.failed_generation = failed_generation


def _extract_provider_error(response: httpx.Response) -> tuple[str, str | None, str | None]:
    """Extract a sanitized error message, optional error code, and optional failed_generation."""
    try:
        body = response.json()
        if isinstance(body, dict):
            err_obj = body.get("error")
            if isinstance(err_obj, dict):
                msg = str(err_obj.get("message") or "").strip()
                code = err_obj.get("code") or err_obj.get("type")
                code_str = str(code).strip() if code is not None else None
                failed_gen = err_obj.get("failed_generation")
                failed_gen_str = str(failed_gen) if isinstance(failed_gen, str) and failed_gen.strip() else None
                if msg:
                    return msg[:300], code_str, failed_gen_str
            if isinstance(body.get("message"), str) and body["message"].strip():
                return body["message"].strip()[:300], None, None
    except Exception:
        pass
    raw_text = (response.text or "").strip()
    if raw_text:
        return raw_text[:200], None, None
    return f"HTTP {response.status_code}", None, None


def _parse_retry_after(
    response: httpx.Response,
    default_seconds: float,
    max_seconds: float = 20.0,
    err_detail: str = "",
) -> float:
    raw = response.headers.get("Retry-After")
    if raw:
        try:
            val = float(raw.strip())
            if val > 0:
                return min(val + 0.5, max_seconds)
        except ValueError:
            pass
    # Groq often includes "Please try again in 9.17s" in the 429 error body
    match = re.search(r"try again in\s+([0-9]+(?:\.[0-9]+)?)\s*s", err_detail, re.IGNORECASE)
    if match:
        try:
            val = float(match.group(1))
            if val > 0:
                return min(val + 0.5, max_seconds)
        except ValueError:
            pass
    return min(default_seconds, max_seconds)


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


class LLMHealthState:
    """Thread-safe runtime health tracker for the configured LLM provider.

    Avoids making live API requests on login or dashboard loads while still
    reflecting real provider errors and automatic recovery.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.last_error: str | None = None
        self.last_error_code: str | None = None
        self.last_error_status_code: int | None = None
        self.last_error_at: datetime | None = None
        self.last_success_at: datetime | None = None
        self.consecutive_failures: int = 0

    def record_success(self) -> None:
        with self._lock:
            self.last_error = None
            self.last_error_code = None
            self.last_error_status_code = None
            self.last_success_at = datetime.now(timezone.utc)
            self.consecutive_failures = 0

    def record_failure(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_code: str | None = None,
    ) -> None:
        with self._lock:
            self.last_error = message[:300]
            self.last_error_code = error_code
            self.last_error_status_code = status_code
            self.last_error_at = datetime.now(timezone.utc)
            self.consecutive_failures += 1

    def reset(self) -> None:
        with self._lock:
            self.last_error = None
            self.last_error_code = None
            self.last_error_status_code = None
            self.last_error_at = None
            self.last_success_at = None
            self.consecutive_failures = 0

    def has_persistent_failure(self) -> bool:
        with self._lock:
            if self.consecutive_failures == 0:
                return False
            # Auth / billing / permission errors are immediately persistent
            if self.last_error_status_code in (401, 402, 403):
                return True
            # Transient errors (429, 5xx, timeout) mark unavailable after 2 consecutive failures
            return self.consecutive_failures >= 2

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "last_error": self.last_error,
                "last_error_code": self.last_error_code,
                "last_error_status_code": self.last_error_status_code,
                "last_error_at": self.last_error_at,
                "last_success_at": self.last_success_at,
                "consecutive_failures": self.consecutive_failures,
            }


llm_health_state = LLMHealthState()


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


_llm_request_lock = threading.Lock()


class OpenAICompatibleProvider(LLMProvider):
    def complete_json(self, system_prompt: str, user_prompt: str) -> str:
        settings = get_settings()
        return self.complete_chat_json(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            model=settings.LLM_MODEL,
            max_tokens=settings.LLM_ANALYSIS_MAX_TOKENS,
            temperature=0.0,
        )

    def complete_chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        model: str | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
        use_json_mode: bool = True,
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
            "messages": messages,
        }
        if use_json_mode:
            payload["response_format"] = {"type": "json_object"}
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens

        last_err: Exception | None = None
        for attempt in range(settings.LLM_MAX_RETRIES + 1):
            try:
                with httpx.Client(timeout=float(settings.LLM_TIMEOUT_SECONDS)) as client:
                    response = client.post(url, headers=headers, json=payload)
                if response.status_code == 200:
                    llm_health_state.record_success()
                    data = response.json()
                    choices = data.get("choices") or []
                    if not choices:
                        return ""
                    content = choices[0].get("message", {}).get("content")
                    return str(content) if content is not None else ""
                status_code = response.status_code
                err_detail, err_code, failed_gen = _extract_provider_error(response)
                logger.warning(
                    "LLM provider returned HTTP %s (code=%s) for model=%s: %s",
                    status_code,
                    err_code or "none",
                    payload["model"],
                    err_detail,
                )
                err = LLMProviderError(
                    f"LLM API returned HTTP {status_code}: {err_detail}",
                    status_code=status_code,
                    error_code=err_code,
                    failed_generation=failed_gen,
                )
                # Rate limit (429): bounded backoff and retry up to LLM_MAX_RETRIES
                if status_code == 429:
                    last_err = err
                    if attempt < settings.LLM_MAX_RETRIES:
                        wait_s = _parse_retry_after(
                            response,
                            default_seconds=float(2 ** (attempt + 1)),
                            err_detail=err_detail,
                        )
                        time.sleep(wait_s)
                        continue
                    llm_health_state.record_failure(err_detail, status_code=status_code, error_code=err_code)
                    raise err
                # Payload too large (413): fail fast, do not retry identical oversized request
                if status_code == 413:
                    sanitized_413 = (
                        f"LLM request exceeded provider token limit (HTTP 413): {err_detail}"
                    )
                    llm_health_state.record_failure(
                        sanitized_413, status_code=413, error_code=err_code
                    )
                    raise LLMProviderError(
                        sanitized_413,
                        status_code=413,
                        error_code=err_code,
                    )
                # Other 4xx errors (400, 401, 402, 403, 404): fail fast, do not retry
                if 400 <= status_code < 500:
                    llm_health_state.record_failure(err_detail, status_code=status_code, error_code=err_code)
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
                time.sleep(min(2**attempt, 8))

        if isinstance(last_err, LLMProviderError):
            llm_health_state.record_failure(
                str(last_err),
                status_code=last_err.status_code,
                error_code=last_err.error_code,
            )
            raise last_err
        if isinstance(last_err, TimeoutError):
            llm_health_state.record_failure("LLM request timed out")
            raise last_err
        llm_health_state.record_failure(f"LLM request failed after retries: {last_err}")
        raise LLMProviderError(f"LLM request failed after retries: {last_err}")


SYSTEM_PROMPT = (
    "You are an expert podcast intelligence analyst. Analyze the provided numbered transcript "
    "segments and return ONLY a single raw JSON object (no markdown fences, no commentary, no "
    "trailing text) matching this exact structure: "
    '{"summary": "...", "main_topics": ["..."], "key_takeaways": ["..."], '
    '"useful_facts": ["..."], "entities": ["..."], "topic_tags": ["..."], '
    '"highlights": [{"title": "...", "topic": "short 1-4 word topic", "explanation": "...", '
    '"key_takeaway": "...", "supporting_text": "...", "start_segment_index": 0, "end_segment_index": 1}]}. '
    "NEVER invent timestamps; reference only valid integer segment indices from the transcript."
)


class LLMAnalysisService:
    def __init__(self, provider: LLMProvider | None = None) -> None:
        self._provider = provider or OpenAICompatibleProvider()

    @staticmethod
    def is_configured() -> bool:
        settings = get_settings()
        return bool(
            settings.LLM_API_KEY.strip()
            and settings.LLM_BASE_URL.strip()
            and settings.LLM_MODEL.strip()
        )

    @classmethod
    def get_runtime_status(cls) -> dict[str, Any]:
        """Compute live AI Analysis service status from config + recorded provider health."""
        settings = get_settings()
        if not settings.AI_ANALYSIS_ENABLED:
            return {
                "enabled": False,
                "status": "not_enabled",
                "error": "AI analysis is disabled in server configuration.",
            }
        if not cls.is_configured():
            return {
                "enabled": False,
                "status": "not_enabled",
                "error": "Groq API key, base URL, or model is missing in server configuration.",
            }
        if llm_health_state.has_persistent_failure():
            snap = llm_health_state.snapshot()
            return {
                "enabled": False,
                "status": "not_enabled",
                "error": snap["last_error"] or "Groq provider encountered repeated errors.",
            }
        return {
            "enabled": True,
            "status": "enabled",
            "error": None,
        }

    # Conservative per-request budget (system + user + max_output_tokens) leaving ~3,800 TPM
    # headroom below Groq's 8,000 TPM rolling window for organization-level usage.
    MAX_TOTAL_REQUEST_TOKENS = 4_200
    MESSAGE_FRAMING_OVERHEAD_TOKENS = 80

    @staticmethod
    def estimate_tokens(text: str) -> int:
        """Conservative token estimate (~3 chars/token) safe for timestamped transcripts."""
        if not text:
            return 0
        return max(1, (len(text) + 2) // 3)

    @classmethod
    def get_user_prompt_token_budget(cls, max_output_tokens: int | None = None) -> int:
        settings = get_settings()
        out_tokens = (
            settings.LLM_ANALYSIS_MAX_TOKENS if max_output_tokens is None else max_output_tokens
        )
        system_tokens = cls.estimate_tokens(SYSTEM_PROMPT) + cls.MESSAGE_FRAMING_OVERHEAD_TOKENS
        return max(1_000, cls.MAX_TOTAL_REQUEST_TOKENS - system_tokens - out_tokens)

    @staticmethod
    def _format_segment_line(seg: Any) -> str:
        ts = ""
        if seg.start_seconds is not None and seg.end_seconds is not None:
            ts = f" [{seg.start_seconds:.1f}s-{seg.end_seconds:.1f}s]"
        return f"[{seg.segment_index}]{ts} {seg.text}"

    @classmethod
    def _select_bounded_segments(
        cls, segments: list[Any], token_budget: int
    ) -> tuple[list[Any], bool]:
        """Return segments fitting within token_budget while preserving early, middle, and late coverage."""
        if not segments:
            return [], False

        formatted = [cls._format_segment_line(seg) for seg in segments]
        line_tokens = [cls.estimate_tokens(line) + 1 for line in formatted]
        if sum(line_tokens) <= token_budget:
            return segments, False

        # Partition into 3 equal thirds (beginning, middle, ending) so long episodes
        # never lose middle/end content or timestamps.
        n = len(segments)
        t1 = max(1, n // 3)
        t2 = max(t1 + 1, (2 * n) // 3) if n >= 3 else n
        sections = [
            (segments[:t1], line_tokens[:t1]),
            (segments[t1:t2], line_tokens[t1:t2]),
            (segments[t2:], line_tokens[t2:]),
        ]
        non_empty = [(s, lt) for s, lt in sections if s]
        per_section_budget = max(250, token_budget // max(1, len(non_empty)))

        selected: list[Any] = []
        for sec_segs, sec_toks in non_empty:
            sec_total = sum(sec_toks)
            if sec_total <= per_section_budget:
                selected.extend(sec_segs)
                continue
            avg_tok = max(6, sec_total // max(1, len(sec_segs)))
            target_count = max(1, per_section_budget // avg_tok)
            step = max(1.0, len(sec_segs) / target_count)
            used = 0
            idx_f = 0.0
            seen_idx: set[int] = set()
            while int(idx_f) < len(sec_segs):
                i = int(idx_f)
                if i not in seen_idx:
                    tok = sec_toks[i]
                    if used + tok > per_section_budget and selected:
                        break
                    selected.append(sec_segs[i])
                    seen_idx.add(i)
                    used += tok
                idx_f += step

        return selected, True

    @classmethod
    def _build_user_prompt(
        cls,
        episode_title: str,
        transcript: EpisodeTranscript,
        *,
        max_output_tokens: int | None = None,
    ) -> str:
        header = [f"Episode Title: {episode_title}", ""]
        header_tokens = cls.estimate_tokens("\n".join(header)) + 40
        budget = max(800, cls.get_user_prompt_token_budget(max_output_tokens) - header_tokens)

        ordered_segments = sorted(
            list(transcript.segments or []), key=lambda s: s.segment_index
        )
        if ordered_segments:
            chosen, was_sampled = cls._select_bounded_segments(ordered_segments, budget)
            if was_sampled:
                header.append(
                    f"Transcript Segments (sampled {len(chosen)}/{len(ordered_segments)} "
                    "across start, middle, end; indices & timestamps are exact):"
                )
            else:
                header.append("Transcript Segments:")
            lines = header + [cls._format_segment_line(seg) for seg in chosen]
            return "\n".join(lines)

        # Fallback when raw_text exists without segments
        raw = (transcript.raw_text or "").strip()
        char_limit = budget * 3
        if len(raw) > char_limit:
            third = max(200, char_limit // 3)
            mid_start = max(third, (len(raw) // 2) - (third // 2))
            raw = (
                raw[:third]
                + "\n[... middle excerpt ...]\n"
                + raw[mid_start : mid_start + third]
                + "\n[... ending excerpt ...]\n"
                + raw[-third:]
            )
        header.append("Transcript Text:")
        header.append(raw)
        return "\n".join(header)

    @staticmethod
    def _extract_json_text(raw_json: str) -> str:
        text = (raw_json or "").strip()
        if not text:
            raise LLMOutputValidationError("LLM returned an empty response.")
        if text.startswith("```"):
            lines = text.splitlines()
            if lines and lines[0].startswith("```"):
                lines = lines[1:]
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            text = "\n".join(lines).strip()
        if not text.startswith("{"):
            start = text.find("{")
            end = text.rfind("}")
            if start != -1 and end != -1 and end > start:
                text = text[start : end + 1]
        return text

    @staticmethod
    def _normalize_analysis_payload(
        parsed_dict: Any, seg_map: dict[int, Any]
    ) -> Any:
        """Safely normalize missing defaultable highlight fields before strict Pydantic validation.

        Preserves strict validation for genuinely required fields like summary and highlight.title.
        """
        if not isinstance(parsed_dict, dict):
            return parsed_dict

        normalized = dict(parsed_dict)
        raw_highlights = normalized.get("highlights")
        if not isinstance(raw_highlights, list):
            return normalized

        main_topics = [
            str(t).strip()
            for t in (normalized.get("main_topics") or [])
            if isinstance(t, str) and t.strip()
        ]
        topic_tags = [
            str(t).strip()
            for t in (normalized.get("topic_tags") or [])
            if isinstance(t, str) and t.strip()
        ]
        candidate_topics = main_topics + topic_tags

        norm_highlights: list[Any] = []
        for item in raw_highlights:
            if not isinstance(item, dict):
                norm_highlights.append(item)
                continue
            h = dict(item)
            title = str(h.get("title") or "").strip()
            # Keep title strictly required: only normalize secondary fields when title is present
            if title:
                h["title"] = title[:300]
                topic = str(h.get("topic") or "").strip()
                if not topic:
                    title_lower = title.lower()
                    matched_topic = next(
                        (t for t in candidate_topics if t.lower() in title_lower),
                        None,
                    )
                    topic = (matched_topic or title)[:120]
                h["topic"] = topic[:120]

                explanation = str(h.get("explanation") or "").strip()
                key_takeaway = str(h.get("key_takeaway") or "").strip()
                supporting_text = str(h.get("supporting_text") or "").strip()

                if not supporting_text:
                    start_idx = h.get("start_segment_index")
                    seg = seg_map.get(start_idx) if isinstance(start_idx, int) else None
                    seg_text = str(getattr(seg, "text", "") or "").strip()
                    supporting_text = seg_text or explanation or title
                if not explanation:
                    explanation = key_takeaway or title
                if not key_takeaway:
                    key_takeaway = explanation or title

                h["explanation"] = explanation
                h["key_takeaway"] = key_takeaway
                h["supporting_text"] = supporting_text
            norm_highlights.append(h)

        normalized["highlights"] = norm_highlights
        return normalized

    @classmethod
    def validate_and_ground(
        cls,
        raw_json: str, transcript: EpisodeTranscript, provider_name: str, model_name: str
    ) -> GroundedAnalysisResult:
        seg_map = {seg.segment_index: seg for seg in transcript.segments}
        try:
            cleaned = cls._extract_json_text(raw_json)
            parsed_dict = json.loads(cleaned)
            normalized = cls._normalize_analysis_payload(parsed_dict, seg_map)
            validated = LLMAnalysisOutput.model_validate(normalized)
        except LLMOutputValidationError:
            raise
        except (json.JSONDecodeError, ValidationError) as exc:
            raise LLMOutputValidationError(f"Invalid LLM structured output: {exc}")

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

    def _repair_json_once(self, malformed_text: str, error_hint: str) -> str:
        """Bounded single recovery call sending ONLY the malformed draft (never the full transcript)."""
        settings = get_settings()
        snippet = (malformed_text or "").strip()[:3500]
        messages = [
            {
                "role": "system",
                "content": (
                    "Fix the malformed JSON below so it is a single valid JSON object matching: "
                    '{"summary": str, "main_topics": [str], "key_takeaways": [str], '
                    '"useful_facts": [str], "entities": [str], "topic_tags": [str], '
                    '"highlights": [{"title": str, "topic": str, "explanation": str, '
                    '"key_takeaway": str, "supporting_text": str, '
                    '"start_segment_index": int, "end_segment_index": int}]}. '
                    "Preserve existing content; do not invent timestamps or facts. Output raw JSON only."
                ),
            },
            {
                "role": "user",
                "content": f"Validation error: {error_hint[:250]}\n\nMalformed JSON:\n{snippet}",
            },
        ]
        if isinstance(self._provider, OpenAICompatibleProvider):
            return self._provider.complete_chat_json(
                messages=messages,
                model=settings.LLM_MODEL,
                max_tokens=settings.LLM_ANALYSIS_MAX_TOKENS,
                temperature=0.0,
                use_json_mode=False,
            )
        return self._provider.complete_chat_json(
            messages=messages,
            model=settings.LLM_MODEL,
            max_tokens=settings.LLM_ANALYSIS_MAX_TOKENS,
            temperature=0.0,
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
        with _llm_request_lock:
            try:
                raw_json = self._provider.complete_json(SYSTEM_PROMPT, user_prompt)
            except LLMProviderError as exc:
                # If Groq returned json_validate_failed with a failed_generation payload,
                # try validating it directly first, then at most one concise JSON repair call.
                if exc.error_code == "json_validate_failed" and exc.failed_generation:
                    try:
                        return self.validate_and_ground(
                            raw_json=exc.failed_generation,
                            transcript=transcript,
                            provider_name=settings.LLM_PROVIDER,
                            model_name=settings.LLM_MODEL,
                        )
                    except LLMOutputValidationError as val_exc:
                        repaired = self._repair_json_once(exc.failed_generation, str(val_exc))
                        return self.validate_and_ground(
                            raw_json=repaired,
                            transcript=transcript,
                            provider_name=settings.LLM_PROVIDER,
                            model_name=settings.LLM_MODEL,
                        )
                raise

            try:
                return self.validate_and_ground(
                    raw_json=raw_json,
                    transcript=transcript,
                    provider_name=settings.LLM_PROVIDER,
                    model_name=settings.LLM_MODEL,
                )
            except LLMOutputValidationError as val_exc:
                if not (raw_json or "").strip():
                    raise
                repaired = self._repair_json_once(raw_json, str(val_exc))
                return self.validate_and_ground(
                    raw_json=repaired,
                    transcript=transcript,
                    provider_name=settings.LLM_PROVIDER,
                    model_name=settings.LLM_MODEL,
                )


llm_analysis_service = LLMAnalysisService()
