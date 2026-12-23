"""Local text-to-speech service supporting Piper TTS ONNX models + Web Speech fallback."""

from __future__ import annotations

import importlib.util
import io
import shutil
import subprocess
import wave
from pathlib import Path
from typing import Any

from config import VOICE_PROFILES, get_settings, get_voice_profile
from services.speech_service import SpeechEngineStatus, SynthesisResult, TTSProvider


class PiperTTSService(TTSProvider):
    """Synthesizes natural interviewer voices locally on CPU via Piper TTS.

    Falls back gracefully to browser Web Speech API metadata when Piper or
    specific ONNX voice models are not installed locally.
    """

    def __init__(self, models_dir: Path | None = None) -> None:
        self.models_dir = Path(models_dir) if models_dir is not None else Path(get_settings().models_dir) / "piper"
        self._loaded_voices: dict[str, Any] = {}

    @staticmethod
    def _has_python_piper() -> bool:
        return (
            importlib.util.find_spec("piper_tts") is not None
            or importlib.util.find_spec("piper") is not None
        )

    @staticmethod
    def _find_piper_binary() -> str | None:
        return shutil.which("piper")

    def _model_path_for(self, voice_id: str) -> Path:
        profile = get_voice_profile(voice_id)
        return self.models_dir / f"{profile.piper_model}.onnx"

    def available_local_voices(self) -> list[str]:
        """Return voice profile IDs whose ONNX models exist locally."""
        ready: list[str] = []
        for vid in VOICE_PROFILES:
            onnx = self._model_path_for(vid)
            cfg = onnx.with_suffix(".onnx.json")
            if onnx.exists() and cfg.exists():
                ready.append(vid)
        return ready

    def check_status(self) -> SpeechEngineStatus:
        has_py = self._has_python_piper()
        has_bin = self._find_piper_binary() is not None
        voices_ready = self.available_local_voices()

        if (has_py or has_bin) and voices_ready:
            return SpeechEngineStatus(
                available=True,
                engine="piper",
                detail=f"Piper TTS ready with {len(voices_ready)}/3 local voice model(s).",
                device="cpu",
                voices_ready=voices_ready,
            )
        if has_py or has_bin:
            return SpeechEngineStatus(
                available=False,
                engine="web_speech",
                detail="Piper installed, but ONNX voice models are not downloaded yet.",
                device="browser",
                voices_ready=[],
                instructions=(
                    f"Download Piper ONNX voice files into `{self.models_dir}` "
                    "for studio-quality local voices. Using browser Web Speech API fallback."
                ),
            )
        return SpeechEngineStatus(
            available=False,
            engine="web_speech",
            detail="Using browser Web Speech API fallback (Piper TTS not installed).",
            device="browser",
            voices_ready=[],
            instructions=(
                "Install `piper-tts` (or standalone Piper binary) and place voice models "
                f"in `{self.models_dir}` for dedicated local voices."
            ),
        )

    def synthesize(
        self,
        text: str,
        *,
        voice_id: str = "aiden",
        speed: float = 1.0,
    ) -> SynthesisResult:
        profile = get_voice_profile(voice_id)
        cleaned = (text or "").strip()
        if not cleaned:
            raise ValueError("Cannot synthesize empty text.")

        onnx_path = self._model_path_for(profile.id)
        cfg_path = onnx_path.with_suffix(".onnx.json")
        safe_speed = max(0.75, min(1.5, float(speed)))

        # Path 1: Local Piper Python API
        if onnx_path.exists() and cfg_path.exists() and self._has_python_piper():
            audio_bytes = self._synth_with_python_piper(
                cleaned, onnx_path, cfg_path, speaker_id=profile.piper_speaker, speed=safe_speed
            )
            return SynthesisResult(
                text=cleaned,
                voice_id=profile.id,
                engine="piper",
                audio_bytes=audio_bytes,
                mime_type="audio/wav",
                speed=safe_speed,
                label=f"{profile.name} · Piper TTS",
            )

        # Path 2: Local Piper standalone CLI binary
        binary = self._find_piper_binary()
        if onnx_path.exists() and cfg_path.exists() and binary:
            audio_bytes = self._synth_with_binary(
                binary, cleaned, onnx_path, cfg_path, speaker_id=profile.piper_speaker, speed=safe_speed
            )
            return SynthesisResult(
                text=cleaned,
                voice_id=profile.id,
                engine="piper",
                audio_bytes=audio_bytes,
                mime_type="audio/wav",
                speed=safe_speed,
                label=f"{profile.name} · Piper TTS",
            )

        # Path 3: Honest Browser Web Speech API fallback (distinct pitch/voice hint per persona)
        return SynthesisResult(
            text=cleaned,
            voice_id=profile.id,
            engine="web_speech",
            audio_bytes=None,
            mime_type="audio/wav",
            speed=safe_speed,
            label=f"{profile.name} · Browser voice",
        )

    def _synth_with_python_piper(
        self,
        text: str,
        onnx_path: Path,
        cfg_path: Path,
        *,
        speaker_id: int | None,
        speed: float,
    ) -> bytes:
        try:
            from piper_tts.config import SynthesisConfig  # type: ignore[import-not-found]
            from piper_tts.voice import PiperVoice  # type: ignore[import-not-found]
        except ImportError:
            from piper.config import SynthesisConfig  # type: ignore[import-not-found]
            from piper.voice import PiperVoice  # type: ignore[import-not-found]

        key = str(onnx_path)
        voice = self._loaded_voices.get(key)
        if voice is None:
            voice = PiperVoice.load(str(onnx_path), config_path=str(cfg_path))
            self._loaded_voices[key] = voice

        buffer = io.BytesIO()
        length_scale = round(1.0 / speed, 2)
        syn_cfg = SynthesisConfig(
            length_scale=length_scale,
            speaker_id=int(speaker_id) if speaker_id is not None else None,
        )
        with wave.open(buffer, "wb") as wf:
            voice.synthesize_wav(text, wf, syn_config=syn_cfg)
        return buffer.getvalue()

    @staticmethod
    def _synth_with_binary(
        binary: str,
        text: str,
        onnx_path: Path,
        cfg_path: Path,
        *,
        speaker_id: int | None,
        speed: float,
    ) -> bytes:
        cmd = [
            binary,
            "--model",
            str(onnx_path),
            "--config",
            str(cfg_path),
            "--length_scale",
            str(round(1.0 / speed, 2)),
            "--output_file",
            "-",
        ]
        if speaker_id is not None:
            cmd.extend(["--speaker", str(int(speaker_id))])
        proc = subprocess.run(
            cmd,
            input=text.encode("utf-8"),
            capture_output=True,
            timeout=30,
            check=True,
        )
        return proc.stdout
