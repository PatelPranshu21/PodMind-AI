import gc
import os
import subprocess
from pathlib import Path

from fastapi import status

from app.core.config import get_settings
from app.core.exceptions import AppException
from app.services.transcript_parser import ParsedSegment, ParsedTranscript

ALLOWED_AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".webm"}


class WhisperTranscriptionService:
    """Local CPU-only Whisper transcription service.

    Models are NEVER downloaded during Docker builds or application startup.
    A model is only loaded when an authorized transcription is explicitly invoked.
    """

    def validate_audio_file(self, file_path: str) -> None:
        settings = get_settings()
        path = Path(file_path)
        if not path.exists() or not path.is_file():
            raise AppException(
                message="Authorized audio file not found.",
                status_code=status.HTTP_404_NOT_FOUND,
                code="AUDIO_NOT_FOUND",
            )

        if path.suffix.lower() not in ALLOWED_AUDIO_EXTENSIONS:
            raise AppException(
                message=f"Unsupported audio format. Allowed: {', '.join(sorted(ALLOWED_AUDIO_EXTENSIONS))}.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="UNSUPPORTED_AUDIO_FORMAT",
            )

        max_bytes = settings.MAX_AUDIO_FILE_SIZE_MB * 1024 * 1024
        if path.stat().st_size > max_bytes:
            raise AppException(
                message=f"Audio file exceeds the {settings.MAX_AUDIO_FILE_SIZE_MB} MB limit.",
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                code="AUDIO_TOO_LARGE",
            )

        duration = self._probe_duration_seconds(str(path))
        if duration is not None and duration > settings.MAX_AUDIO_DURATION_SECONDS:
            raise AppException(
                message=f"Audio duration exceeds the {settings.MAX_AUDIO_DURATION_SECONDS}s limit.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="AUDIO_TOO_LONG",
            )

    @staticmethod
    def _probe_duration_seconds(file_path: str) -> float | None:
        try:
            proc = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    file_path,
                ],
                capture_output=True,
                text=True,
                timeout=15,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return float(proc.stdout.strip())
        except Exception:
            return None
        return None

    def transcribe_audio_file(self, file_path: str, cleanup_after: bool = False) -> ParsedTranscript:
        """Transcribe an authorized audio file on CPU using OpenAI Whisper."""
        settings = get_settings()
        self.validate_audio_file(file_path)

        if not settings.WHISPER_DOWNLOAD_ENABLED:
            raise AppException(
                message="Local Whisper model download is disabled (WHISPER_DOWNLOAD_ENABLED=false).",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                code="WHISPER_DISABLED",
            )

        model = None
        try:
            try:
                import whisper  # type: ignore
            except ImportError:
                raise AppException(
                    message="OpenAI Whisper package is not installed in this environment.",
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    code="WHISPER_NOT_INSTALLED",
                )

            model = whisper.load_model(settings.WHISPER_MODEL, device="cpu")
            result = model.transcribe(file_path, fp16=False)

            raw_segments = result.get("segments", [])
            segments: list[ParsedSegment] = []
            for idx, seg in enumerate(raw_segments):
                text = str(seg.get("text", "")).strip()
                if not text:
                    continue
                segments.append(
                    ParsedSegment(
                        segment_index=idx,
                        text=text,
                        start_seconds=round(float(seg.get("start", 0.0)), 3),
                        end_seconds=round(float(seg.get("end", 0.0)), 3),
                    )
                )

            raw_text = str(result.get("text", "")).strip() or "\n".join(s.text for s in segments)
            return ParsedTranscript(
                raw_text=raw_text,
                segments=segments,
                has_timestamps=bool(segments),
                language=result.get("language"),
            )
        finally:
            if model is not None:
                del model
                gc.collect()
            if cleanup_after and os.path.exists(file_path):
                try:
                    os.remove(file_path)
                except OSError:
                    pass


whisper_service = WhisperTranscriptionService()
