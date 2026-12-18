from dataclasses import dataclass
import re

from fastapi import status

from app.core.exceptions import AppException

ALLOWED_TRANSCRIPT_EXTENSIONS = {".txt", ".srt", ".vtt"}

_SRT_TIME_RE = re.compile(
    r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})"
)
_VTT_TIME_RE = re.compile(
    r"(?:(\d{2}):)?(\d{2}):(\d{2})\.(\d{3})\s*-->\s*(?:(\d{2}):)?(\d{2}):(\d{2})\.(\d{3})"
)


@dataclass
class ParsedSegment:
    segment_index: int
    text: str
    start_seconds: float | None = None
    end_seconds: float | None = None


@dataclass
class ParsedTranscript:
    raw_text: str
    segments: list[ParsedSegment]
    has_timestamps: bool
    language: str | None = None


def _hms_to_seconds(h: str | None, m: str, s: str, ms: str) -> float:
    hours = int(h) if h else 0
    return round(hours * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0, 3)


def parse_srt(content: str) -> ParsedTranscript:
    blocks = re.split(r"\r?\n\r?\n+", content.strip())
    segments: list[ParsedSegment] = []
    idx = 0
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines:
            continue
        time_line_idx = None
        match = None
        for i, line in enumerate(lines):
            m = _SRT_TIME_RE.search(line)
            if m:
                time_line_idx = i
                match = m
                break
        if match is None or time_line_idx is None:
            continue
        text = " ".join(lines[time_line_idx + 1 :]).strip()
        if not text:
            continue
        start_s = _hms_to_seconds(match.group(1), match.group(2), match.group(3), match.group(4))
        end_s = _hms_to_seconds(match.group(5), match.group(6), match.group(7), match.group(8))
        segments.append(
            ParsedSegment(
                segment_index=idx,
                text=text,
                start_seconds=start_s,
                end_seconds=end_s,
            )
        )
        idx += 1

    if not segments:
        raise AppException(
            message="SRT file does not contain valid timed subtitle cues.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_TRANSCRIPT_FORMAT",
        )

    raw_text = "\n".join(seg.text for seg in segments)
    return ParsedTranscript(raw_text=raw_text, segments=segments, has_timestamps=True)


def parse_vtt(content: str) -> ParsedTranscript:
    cleaned = content.lstrip("\ufeff").strip()
    if not cleaned.upper().startswith("WEBVTT"):
        raise AppException(
            message="VTT file must start with a WEBVTT header.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_TRANSCRIPT_FORMAT",
        )

    blocks = re.split(r"\r?\n\r?\n+", cleaned)
    segments: list[ParsedSegment] = []
    idx = 0
    for block in blocks[1:]:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if not lines or lines[0].upper().startswith(("NOTE", "STYLE", "REGION")):
            continue
        time_line_idx = None
        match = None
        for i, line in enumerate(lines):
            m = _VTT_TIME_RE.search(line)
            if m:
                time_line_idx = i
                match = m
                break
        if match is None or time_line_idx is None:
            continue
        text = " ".join(lines[time_line_idx + 1 :]).strip()
        text = re.sub(r"<[^>]+>", "", text).strip()
        if not text:
            continue
        start_s = _hms_to_seconds(match.group(1), match.group(2), match.group(3), match.group(4))
        end_s = _hms_to_seconds(match.group(5), match.group(6), match.group(7), match.group(8))
        segments.append(
            ParsedSegment(
                segment_index=idx,
                text=text,
                start_seconds=start_s,
                end_seconds=end_s,
            )
        )
        idx += 1

    if not segments:
        raise AppException(
            message="VTT file does not contain valid timed cues.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_TRANSCRIPT_FORMAT",
        )

    raw_text = "\n".join(seg.text for seg in segments)
    return ParsedTranscript(raw_text=raw_text, segments=segments, has_timestamps=True)


def parse_txt(content: str) -> ParsedTranscript:
    cleaned = content.lstrip("\ufeff").strip()
    if not cleaned:
        raise AppException(
            message="Transcript file is empty.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="EMPTY_TRANSCRIPT",
        )

    paragraphs = [p.strip() for p in re.split(r"\r?\n\r?\n+|\r?\n", cleaned) if p.strip()]
    segments = [
        ParsedSegment(segment_index=i, text=p, start_seconds=None, end_seconds=None)
        for i, p in enumerate(paragraphs)
    ]
    return ParsedTranscript(raw_text=cleaned, segments=segments, has_timestamps=False)


def parse_transcript_file(filename: str, raw_bytes: bytes, max_bytes: int) -> ParsedTranscript:
    if len(raw_bytes) == 0:
        raise AppException(
            message="Uploaded transcript file is empty.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="EMPTY_TRANSCRIPT",
        )
    if len(raw_bytes) > max_bytes:
        raise AppException(
            message="Uploaded transcript file exceeds the maximum allowed size.",
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            code="TRANSCRIPT_TOO_LARGE",
        )

    lower_name = (filename or "").lower()
    ext = ""
    for allowed in ALLOWED_TRANSCRIPT_EXTENSIONS:
        if lower_name.endswith(allowed):
            ext = allowed
            break

    if not ext:
        raise AppException(
            message="Unsupported transcript format. Allowed formats: .txt, .srt, .vtt.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="UNSUPPORTED_TRANSCRIPT_FORMAT",
        )

    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError:
        raise AppException(
            message="Transcript file must be valid UTF-8 text.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="INVALID_ENCODING",
        )

    if ext == ".srt":
        return parse_srt(text)
    if ext == ".vtt":
        return parse_vtt(text)
    return parse_txt(text)
