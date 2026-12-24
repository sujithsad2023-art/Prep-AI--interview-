"""Local speech-to-text service powered by faster-whisper (CUDA/CPU auto-detect)."""

from __future__ import annotations

import ctypes
import importlib.util
import io
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any

from config import get_settings
from services.speech_service import (
    SpeechEngineStatus,
    STTProvider,
    TranscriptionResult,
    validate_audio_bytes,
)


class FasterWhisperSTT(STTProvider):
    """Modular local STT adapter wrapping faster-whisper with lazy model loading."""

    def __init__(self, model_size: str | None = None) -> None:
        cfg = get_settings()
        self.model_size = model_size or cfg.stt_model_size
        self._model: Any = None
        self._loaded_key: tuple[str, str] | None = None
        self._loaded_compute_type: str | None = None
        self._fallback_reason: str | None = None

    @staticmethod
    def is_installed() -> bool:
        return importlib.util.find_spec("faster_whisper") is not None

    @staticmethod
    def _probe_cuda_runtime() -> tuple[bool, str]:
        """Verify that required CUDA 12 cuBLAS runtime libraries are actually loadable."""
        if sys.platform == "win32":
            required_libs = ("cublas64_12.dll", "cublasLt64_12.dll")
            loader = ctypes.WinDLL
        elif sys.platform.startswith("linux"):
            required_libs = ("libcublas.so.12",)
            loader = ctypes.CDLL
        else:
            return False, "CUDA runtime is not supported on this platform"

        for lib_name in required_libs:
            try:
                loader(lib_name)
            except OSError:
                return False, f"missing {lib_name}"
        return True, ""

    @classmethod
    def _detect_device_with_reason(cls) -> tuple[str, str, str | None]:
        """Prefer CUDA int8_float16 only when both a CUDA GPU and runtime libs are loadable."""
        try:
            import ctranslate2  # type: ignore[import-not-found]

            if ctranslate2.get_cuda_device_count() > 0:
                runtime_ok, reason = cls._probe_cuda_runtime()
                if runtime_ok:
                    return "cuda", "int8_float16", None
                return (
                    "cpu",
                    "int8",
                    f"CUDA GPU detected, but runtime library unavailable ({reason}); using CPU fallback",
                )
        except Exception:
            pass
        return "cpu", "int8", None

    @classmethod
    def _detect_device(cls) -> tuple[str, str]:
        """Return the effective (device, compute_type) execution backend."""
        device, compute_type, _ = cls._detect_device_with_reason()
        return device, compute_type

    def check_status(self) -> SpeechEngineStatus:
        if not self.is_installed():
            return SpeechEngineStatus(
                available=False,
                engine="faster-whisper",
                detail="faster-whisper is not installed yet.",
                device="cpu",
                instructions=(
                    "Install optional voice dependencies to enable local speech-to-text: "
                    "`pip install faster-whisper`. Text fallback remains available."
                ),
            )
        if self._model is not None and self._loaded_key is not None and self._loaded_key[0] == self.model_size:
            device = self._loaded_key[1]
            compute_type = self._loaded_compute_type or ("int8_float16" if device == "cuda" else "int8")
            reason = self._fallback_reason
        else:
            device, compute_type, reason = self._detect_device_with_reason()

        if reason:
            detail = f"Model '{self.model_size}' ready ({device.upper()}, {compute_type} — {reason})."
        else:
            detail = f"Model '{self.model_size}' ready ({device.upper()}, {compute_type})."
        return SpeechEngineStatus(
            available=True,
            engine="faster-whisper",
            detail=detail,
            device=device,
        )

    def _get_model(self) -> Any:
        if (
            self._model is not None
            and self._loaded_key == (self.model_size, "cpu")
            and self._fallback_reason is not None
        ):
            return self._model

        device, compute_type, reason = self._detect_device_with_reason()
        key = (self.model_size, device)
        if self._model is not None and self._loaded_key == key:
            return self._model

        from faster_whisper import WhisperModel  # type: ignore[import-not-found]

        try:
            self._model = WhisperModel(self.model_size, device=device, compute_type=compute_type)
            self._loaded_key = key
            self._loaded_compute_type = compute_type
            self._fallback_reason = reason
        except Exception as exc:
            # Safe fallback to CPU if CUDA libraries (cuBLAS/cuDNN) fail to load at init time
            self._model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
            self._loaded_key = (self.model_size, "cpu")
            self._loaded_compute_type = "int8"
            self._fallback_reason = f"CUDA initialization failed ({type(exc).__name__}); using CPU fallback"
        return self._model

    @staticmethod
    def _probe_wav_duration(audio_bytes: bytes) -> float | None:
        try:
            with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                if rate > 0:
                    return round(frames / float(rate), 2)
        except Exception:
            return None
        return None

    @staticmethod
    def _decode_to_float32_16k(audio_bytes: bytes, mime_type: str = "audio/wav") -> tuple[Any, float | None]:
        """Decode WAV or compressed audio bytes to mono 16 kHz float32 numpy array.

        Bypasses faster-whisper's internal av.open(..., metadata_errors='ignore') call,
        which breaks on PyAV >= 17 (av 19.1.0 on Python 3.14).
        """
        import numpy as np

        target_sr = 16000
        # Fast, zero-PyAV path for PCM WAV (produced by Streamlit st.audio_input & Piper)
        if audio_bytes[:4] == b"RIFF" and b"WAVE" in audio_bytes[:16]:
            with wave.open(io.BytesIO(audio_bytes), "rb") as wf:
                channels = wf.getnchannels()
                sample_width = wf.getsampwidth()
                rate = wf.getframerate()
                frames = wf.getnframes()
                raw = wf.readframes(frames)
                duration = round(frames / float(rate), 2) if rate > 0 else None

            if sample_width == 2:
                samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            elif sample_width == 4:
                samples = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
            elif sample_width == 1:
                samples = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
            else:
                raise ValueError(f"Unsupported WAV sample width: {sample_width} bytes.")

            if channels > 1:
                samples = samples.reshape(-1, channels).mean(axis=1)
            if rate > 0 and rate != target_sr and len(samples) > 0:
                new_len = int(round(len(samples) * (target_sr / float(rate))))
                old_idx = np.linspace(0.0, 1.0, num=len(samples), endpoint=False)
                new_idx = np.linspace(0.0, 1.0, num=max(1, new_len), endpoint=False)
                samples = np.interp(new_idx, old_idx, samples).astype(np.float32)
            return samples, duration

        # Fallback path for webm/ogg/mp3 via PyAV without deprecated metadata_errors kwarg
        import av  # type: ignore[import-not-found]

        resampler = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=target_sr)
        chunks: list[np.ndarray] = []
        with av.open(io.BytesIO(audio_bytes), mode="r") as container:
            for frame in container.decode(audio=0):
                resampled = resampler.resample(frame)
                if not isinstance(resampled, list):
                    resampled = [resampled]
                for r_frame in resampled:
                    arr = r_frame.to_ndarray()
                    chunks.append(arr.reshape(-1).astype(np.float32) / 32768.0)

        if not chunks:
            raise ValueError("No decodable audio frames found in the recording.")
        audio = np.concatenate(chunks)
        duration = round(len(audio) / float(target_sr), 2)
        return audio, duration

    def transcribe(self, audio_bytes: bytes, *, mime_type: str = "audio/wav") -> TranscriptionResult:
        cfg = get_settings()
        validate_audio_bytes(audio_bytes, max_bytes=cfg.max_audio_bytes)

        if not self.is_installed():
            raise RuntimeError(
                "Local speech recognition (faster-whisper) is not installed yet. "
                "Please use the text fallback or install faster-whisper."
            )

        audio_np, duration = self._decode_to_float32_16k(audio_bytes, mime_type=mime_type)
        model = self._get_model()

        def _run_transcribe(active_model: Any) -> tuple[list[str], list[float], Any]:
            segments, info = active_model.transcribe(
                audio_np,
                language="en",
                vad_filter=True,
                beam_size=2,
            )
            pieces: list[str] = []
            lps: list[float] = []
            for seg in segments:
                piece = (seg.text or "").strip()
                if piece:
                    pieces.append(piece)
                if getattr(seg, "avg_logprob", None) is not None:
                    lps.append(float(seg.avg_logprob))
            return pieces, lps, info

        try:
            texts, logprobs, info = _run_transcribe(model)
        except RuntimeError as exc:
            err_lower = str(exc).lower()
            if any(tok in err_lower for tok in ("cublas", "cudnn", "cuda", "dll")):
                # CUDA DLLs missing on Windows; fall back seamlessly to CPU int8
                from faster_whisper import WhisperModel  # type: ignore[import-not-found]

                self._model = WhisperModel(self.model_size, device="cpu", compute_type="int8")
                self._loaded_key = (self.model_size, "cpu")
                self._loaded_compute_type = "int8"
                self._fallback_reason = "CUDA runtime error during transcription; using CPU fallback"
                texts, logprobs, info = _run_transcribe(self._model)
            else:
                raise

        transcript = " ".join(texts).strip()
        if not transcript:
            raise ValueError("No clear speech was detected. Please speak closer to the microphone and retry.")

        # Convert average log-probability (~ -1.0 to 0.0) into a 0..1 confidence estimate
        confidence: float | None = None
        if logprobs:
            avg_lp = sum(logprobs) / len(logprobs)
            confidence = round(max(0.0, min(1.0, 1.0 + avg_lp)), 2)

        return TranscriptionResult(
            text=transcript,
            confidence=confidence,
            language=str(getattr(info, "language", "en") or "en"),
            duration_sec=duration or getattr(info, "duration", None),
            engine="faster-whisper",
        )
