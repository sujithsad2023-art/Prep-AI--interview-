"""Cloud speech-to-text adapter powered by Groq Whisper Large v3 Turbo (free tier)."""

from __future__ import annotations

import requests

from services.speech_service import (
    SpeechEngineStatus,
    STTProvider,
    TranscriptionResult,
    validate_audio_bytes,
)

GROQ_TRANSCRIPTION_URL = "https://api.groq.com/openai/v1/audio/transcriptions"

# Strict MIME type -> (extension, canonical MIME) supported by Groq Whisper API
SUPPORTED_AUDIO_FORMATS: dict[str, tuple[str, str]] = {
    "audio/wav": ("wav", "audio/wav"),
    "audio/x-wav": ("wav", "audio/wav"),
    "audio/wave": ("wav", "audio/wav"),
    "audio/webm": ("webm", "audio/webm"),
    "audio/mpeg": ("mp3", "audio/mpeg"),
    "audio/mp3": ("mp3", "audio/mpeg"),
    "audio/ogg": ("ogg", "audio/ogg"),
    "audio/opus": ("ogg", "audio/ogg"),
    "audio/x-m4a": ("m4a", "audio/mp4"),
    "audio/m4a": ("m4a", "audio/mp4"),
    "audio/mp4": ("mp4", "audio/mp4"),
    "audio/flac": ("flac", "audio/flac"),
    "audio/x-flac": ("flac", "audio/flac"),
}


def resolve_audio_format(mime_type: str | None) -> tuple[str, str]:
    """Validate and map a MIME type to (file_ext, canonical_mime) without mislabeling."""
    normalized = (mime_type or "").split(";", 1)[0].strip().lower()
    if normalized in SUPPORTED_AUDIO_FORMATS:
        return SUPPORTED_AUDIO_FORMATS[normalized]
    supported = ", ".join(sorted({ext.upper() for ext, _ in SUPPORTED_AUDIO_FORMATS.values()}))
    raise ValueError(
        f"Unsupported audio format '{mime_type or 'unknown'}'. "
        f"Supported formats: {supported}."
    )


class GroqWhisperSTT(STTProvider):
    """Lightweight cloud STT using Groq's OpenAI-compatible Whisper API."""

    def __init__(
        self,
        api_key: str,
        model: str = "whisper-large-v3-turbo",
        timeout: int = 45,
        session: requests.Session | None = None,
    ) -> None:
        self.api_key = (api_key or "").strip()
        self.model = model
        self.timeout = int(timeout)
        self.session = session or requests.Session()

    def check_status(self) -> SpeechEngineStatus:
        if not self.api_key:
            return SpeechEngineStatus(
                available=False,
                engine="groq-whisper",
                detail="GROQ_API_KEY is not configured.",
                device="cloud",
                instructions="Add GROQ_API_KEY in Streamlit Secrets to enable cloud voice transcription.",
            )
        return SpeechEngineStatus(
            available=True,
            engine="groq-whisper",
            detail=f"Groq Cloud Whisper ready ({self.model}).",
            device="cloud",
        )

    def transcribe(self, audio_bytes: bytes, *, mime_type: str = "audio/wav") -> TranscriptionResult:
        validate_audio_bytes(audio_bytes)
        if not self.api_key:
            raise RuntimeError("GROQ_API_KEY is not set. Add it in Streamlit Secrets or use text fallback.")

        ext, canonical_mime = resolve_audio_format(mime_type)

        files = {
            "file": (f"answer.{ext}", audio_bytes, canonical_mime),
        }
        data = {
            "model": self.model,
            "language": "en",
            "response_format": "verbose_json",
        }
        headers = {"Authorization": f"Bearer {self.api_key}"}

        try:
            resp = self.session.post(
                GROQ_TRANSCRIPTION_URL,
                headers=headers,
                files=files,
                data=data,
                timeout=self.timeout,
            )
            if resp.status_code in (401, 403):
                raise RuntimeError("Groq API key rejected (HTTP 401/403). Please check GROQ_API_KEY.")
            if resp.status_code == 429:
                raise RuntimeError("Groq Whisper rate limit reached (HTTP 429). Wait a moment or use text fallback.")
            if resp.status_code >= 400:
                raise RuntimeError(f"Groq Whisper rejected request (HTTP {resp.status_code}).")
            payload = resp.json()
        except requests.exceptions.Timeout as exc:
            raise RuntimeError("Voice transcription timed out. Please retry or use text fallback.") from exc
        except requests.RequestException as exc:
            raise RuntimeError(f"Cloud transcription failed ({type(exc).__name__}).") from exc

        text = str(payload.get("text") or "").strip()
        if not text:
            raise ValueError("No clear speech was detected. Please speak closer to the microphone and retry.")

        duration = payload.get("duration")
        return TranscriptionResult(
            text=text,
            confidence=None,
            language=str(payload.get("language") or "en"),
            duration_sec=float(duration) if duration is not None else None,
            engine="groq-whisper",
        )
