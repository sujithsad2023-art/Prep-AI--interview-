"""Unit tests for modular STT/TTS interfaces, audio validation, and voice profile registry."""

from __future__ import annotations

from pathlib import Path

import pytest

from config import VOICE_PROFILES, get_voice_profile
from services.speech_service import validate_audio_bytes
from services.stt_service import FasterWhisperSTT
from services.tts_service import PiperTTSService


def test_voice_profiles_have_distinct_configurations() -> None:
    assert set(VOICE_PROFILES.keys()) == {"aiden", "sophia", "alex"}
    models = {vp.piper_model for vp in VOICE_PROFILES.values()}
    assert len(models) == 3
    assert get_voice_profile("unknown").id == "aiden"
    assert get_voice_profile("SOPHIA").name == "Sophia"


def test_validate_audio_bytes() -> None:
    with pytest.raises(ValueError, match="too short or empty"):
        validate_audio_bytes(b"")
    with pytest.raises(ValueError, match="too short or empty"):
        validate_audio_bytes(b"abc")
    with pytest.raises(ValueError, match="exceeds"):
        validate_audio_bytes(b"0" * 500, max_bytes=300)
    validate_audio_bytes(b"0" * 400, max_bytes=1000)


def test_tts_falls_back_cleanly_to_web_speech_when_models_missing(tmp_path: Path) -> None:
    tts = PiperTTSService(models_dir=tmp_path / "piper")
    assert tts.available_local_voices() == []
    status = tts.check_status()
    assert status.engine == "web_speech"

    res = tts.synthesize("Welcome to your interview.", voice_id="sophia", speed=1.05)
    assert res.engine == "web_speech"
    assert res.voice_id == "sophia"
    assert res.audio_bytes is None
    payload = res.to_player_payload(play_id="p1")
    assert payload["play_id"] == "p1"
    assert payload["voice_id"] == "sophia"


def test_tts_rejects_empty_text(tmp_path: Path) -> None:
    tts = PiperTTSService(models_dir=tmp_path / "piper")
    with pytest.raises(ValueError, match="empty text"):
        tts.synthesize("   ", voice_id="aiden")


def test_stt_status_does_not_crash_without_package() -> None:
    stt = FasterWhisperSTT(model_size="base.en")
    status = stt.check_status()
    assert status.engine == "faster-whisper"
    assert isinstance(status.available, bool)
    if not status.available:
        with pytest.raises(RuntimeError, match="not installed"):
            stt.transcribe(b"0" * 500)


def test_stt_reports_cpu_when_cuda_runtime_library_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    import types

    fake_ct2 = types.SimpleNamespace(get_cuda_device_count=lambda: 1)
    monkeypatch.setitem(__import__("sys").modules, "ctranslate2", fake_ct2)
    monkeypatch.setattr(FasterWhisperSTT, "is_installed", staticmethod(lambda: True))
    monkeypatch.setattr(
        FasterWhisperSTT,
        "_probe_cuda_runtime",
        staticmethod(lambda: (False, "missing cublas64_12.dll")),
    )

    stt = FasterWhisperSTT(model_size="small.en")
    assert stt._detect_device() == ("cpu", "int8")
    status = stt.check_status()
    assert status.available is True
    assert status.device == "cpu"
    assert "CPU, int8" in status.detail
    assert "missing cublas64_12.dll" in status.detail


def test_stt_reports_cuda_only_when_gpu_and_runtime_ready(monkeypatch: pytest.MonkeyPatch) -> None:
    import types

    fake_ct2 = types.SimpleNamespace(get_cuda_device_count=lambda: 1)
    monkeypatch.setitem(__import__("sys").modules, "ctranslate2", fake_ct2)
    monkeypatch.setattr(FasterWhisperSTT, "is_installed", staticmethod(lambda: True))
    monkeypatch.setattr(FasterWhisperSTT, "_probe_cuda_runtime", staticmethod(lambda: (True, "")))

    stt = FasterWhisperSTT(model_size="small.en")
    assert stt._detect_device() == ("cuda", "int8_float16")
    status = stt.check_status()
    assert status.device == "cuda"
    assert "CUDA, int8_float16" in status.detail


def test_stt_status_reflects_loaded_cpu_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(FasterWhisperSTT, "is_installed", staticmethod(lambda: True))
    monkeypatch.setattr(
        FasterWhisperSTT,
        "_detect_device_with_reason",
        classmethod(lambda cls: ("cuda", "int8_float16", None)),
    )

    stt = FasterWhisperSTT(model_size="small.en")
    stt._model = object()
    stt._loaded_key = ("small.en", "cpu")
    stt._loaded_compute_type = "int8"
    stt._fallback_reason = "CUDA runtime error during transcription; using CPU fallback"

    status = stt.check_status()
    assert status.device == "cpu"
    assert "CPU, int8" in status.detail
    assert "CPU fallback" in status.detail

