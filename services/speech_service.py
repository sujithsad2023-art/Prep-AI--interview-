"""Abstract interfaces and data structures for modular STT/TTS speech services."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SpeechEngineStatus:
    """Health and capability report for a speech-to-text or text-to-speech backend."""

    available: bool
    engine: str
    detail: str
    device: str = "cpu"
    instructions: str = ""
    voices_ready: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class TranscriptionResult:
    """Output produced by speech-to-text transcription."""

    text: str
    confidence: float | None = None
    language: str = "en"
    duration_sec: float | None = None
    engine: str = "faster-whisper"


@dataclass(frozen=True)
class SynthesisResult:
    """Output produced by text-to-speech synthesis."""

    text: str
    voice_id: str
    engine: str  # "piper" | "web_speech"
    audio_bytes: bytes | None = None
    mime_type: str = "audio/wav"
    speed: float = 1.0
    label: str = ""

    def to_player_payload(self, play_id: str) -> dict[str, Any]:
        """Serialize into the payload expected by components.voice_ui.render_audio_player_widget."""
        return {
            "play_id": play_id,
            "text": self.text,
            "voice_id": self.voice_id,
            "engine": self.engine,
            "audio_bytes": self.audio_bytes,
            "mime_type": self.mime_type,
            "label": self.label,
        }


class STTProvider(ABC):
    """Replaceable speech-to-text provider contract."""

    @abstractmethod
    def check_status(self) -> SpeechEngineStatus:
        """Inspect whether the local STT backend is installed and usable."""

    @abstractmethod
    def transcribe(self, audio_bytes: bytes, *, mime_type: str = "audio/wav") -> TranscriptionResult:
        """Transcribe recorded candidate audio bytes into text."""


class TTSProvider(ABC):
    """Replaceable text-to-speech provider contract."""

    @abstractmethod
    def check_status(self) -> SpeechEngineStatus:
        """Inspect whether local TTS and voice models are available."""

    @abstractmethod
    def synthesize(
        self,
        text: str,
        *,
        voice_id: str = "aiden",
        speed: float = 1.0,
    ) -> SynthesisResult:
        """Synthesize spoken interviewer audio for the requested voice profile."""


def validate_audio_bytes(audio_bytes: bytes, *, max_bytes: int = 25 * 1024 * 1024) -> None:
    """Validate recorded audio input before running speech recognition."""
    if not audio_bytes or len(audio_bytes) < 200:
        raise ValueError("Recording is too short or empty. Please speak for at least a second and try again.")
    if len(audio_bytes) > max_bytes:
        limit_mb = max_bytes // (1024 * 1024)
        raise ValueError(f"Audio recording exceeds the {limit_mb} MB limit. Please record a shorter answer.")
