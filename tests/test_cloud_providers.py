"""Comprehensive regression tests for deployment blockers, cloud routing, security & JS safety."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from config import GROQ_PREFERRED_MODELS
from services.cloud_llm_service import (
    FallbackLLMService,
    GeminiLLMService,
    GroqLLMService,
)
from services.groq_stt_service import GroqWhisperSTT, resolve_audio_format
from services.ollama_service import (
    OllamaAuthError,
    OllamaRateLimitError,
    OllamaResponseError,
    OllamaService,
)


def test_retired_groq_model_removed_from_defaults() -> None:
    assert "llama-3.3-70b-versatile" not in GROQ_PREFERRED_MODELS
    for rel in ("config.py", "services/cloud_llm_service.py", ".streamlit/secrets.toml.example"):
        text = Path(rel).read_text(encoding="utf-8")
        assert "llama-3.3-70b-versatile" not in text, f"Retired model still in {rel}"


def test_groq_status_and_chat_verify_models_live() -> None:
    mock_sess = MagicMock()
    models_resp = MagicMock(status_code=200)
    models_resp.json.return_value = {
        "data": [
            {"id": "whisper-large-v3-turbo"},
            {"id": "qwen/qwen3.8-27b"},
            {"id": "openai/gpt-oss-120b"},
        ]
    }
    mock_sess.get.return_value = models_resp

    chat_resp = MagicMock(status_code=200)
    chat_resp.json.return_value = {
        "choices": [{"message": {"content": '{"question": "What is a hash map?"}'}}]
    }
    mock_sess.post.return_value = chat_resp

    svc = GroqLLMService(api_key="gsk_test", session=mock_sess)
    status = svc.check_status()
    assert status.is_ready is True
    assert status.model == "openai/gpt-oss-120b"

    data, _ = svc.chat_json(system_prompt="sys", user_prompt="usr")
    assert data["question"] == "What is a hash map?"
    posted_json = mock_sess.post.call_args.kwargs["json"]
    assert posted_json["model"] == "openai/gpt-oss-120b"


def test_groq_401_raises_auth_error_and_429_raises_rate_limit() -> None:
    mock_sess = MagicMock()
    models_resp = MagicMock(status_code=200)
    models_resp.json.return_value = {"data": [{"id": "openai/gpt-oss-120b"}]}
    mock_sess.get.return_value = models_resp

    svc = GroqLLMService(api_key="gsk_bad", session=mock_sess)
    mock_sess.post.return_value = MagicMock(status_code=401, text="invalid key")
    with pytest.raises(OllamaAuthError):
        svc.chat_json(system_prompt="sys", user_prompt="usr")

    mock_sess.post.return_value = MagicMock(status_code=429, text="rate limit")
    with pytest.raises(OllamaRateLimitError):
        svc.chat_json(system_prompt="sys", user_prompt="usr")


def test_gemini_uses_header_auth_never_query_param() -> None:
    mock_sess = MagicMock()
    mock_sess.get.return_value = MagicMock(status_code=200)
    post_resp = MagicMock(status_code=200)
    post_resp.json.return_value = {
        "candidates": [
            {"content": {"parts": [{"text": '{"question": "Explain SQL joins."}'}]}}
        ]
    }
    mock_sess.post.return_value = post_resp

    svc = GeminiLLMService(api_key="AIza_secret_test", session=mock_sess)
    assert svc.check_status().is_ready is True
    assert mock_sess.get.call_args.kwargs["headers"]["x-goog-api-key"] == "AIza_secret_test"
    assert "params" not in mock_sess.get.call_args.kwargs

    data, _ = svc.chat_json(system_prompt="sys", user_prompt="usr")
    assert data["question"] == "Explain SQL joins."
    assert mock_sess.post.call_args.kwargs["headers"]["x-goog-api-key"] == "AIza_secret_test"
    assert "params" not in mock_sess.post.call_args.kwargs


def test_fallback_switches_on_429_and_5xx_but_not_on_auth_error() -> None:
    primary = MagicMock(spec=GroqLLMService)
    primary.model = "openai/gpt-oss-120b"
    fallback = MagicMock(spec=GeminiLLMService)
    combo = FallbackLLMService(primary=primary, fallback=fallback)

    # 429 triggers fallback
    primary.chat_json.side_effect = OllamaRateLimitError("429 limit")
    fallback.chat_json.return_value = ({"question": "Fallback Q"}, "{}")
    data, _ = combo.chat_json(system_prompt="s", user_prompt="u")
    assert data["question"] == "Fallback Q"
    assert combo.last_provider_used == "Google Gemini"

    # 503 triggers fallback
    primary.chat_json.side_effect = OllamaResponseError("Groq API server error HTTP 503.")
    combo.chat_json(system_prompt="s", user_prompt="u")
    assert combo.last_provider_used == "Google Gemini"

    # 401/403 auth error must NEVER fall back
    fallback.chat_json.reset_mock()
    primary.chat_json.side_effect = OllamaAuthError("Invalid key")
    with pytest.raises(OllamaAuthError):
        combo.chat_json(system_prompt="s", user_prompt="u")
    fallback.chat_json.assert_not_called()


def test_groq_whisper_all_7_audio_formats_and_unsupported_rejection() -> None:
    expected = {
        "audio/wav": ("wav", "audio/wav"),
        "audio/webm;codecs=opus": ("webm", "audio/webm"),
        "audio/mpeg": ("mp3", "audio/mpeg"),
        "audio/ogg": ("ogg", "audio/ogg"),
        "audio/x-m4a": ("m4a", "audio/mp4"),
        "audio/mp4": ("mp4", "audio/mp4"),
        "audio/flac": ("flac", "audio/flac"),
    }
    for mime, want in expected.items():
        assert resolve_audio_format(mime) == want

    with pytest.raises(ValueError, match="Unsupported audio format"):
        resolve_audio_format("application/octet-stream")
    with pytest.raises(ValueError, match="Unsupported audio format"):
        resolve_audio_format("audio/aac")

    mock_sess = MagicMock()
    resp = MagicMock(status_code=200)
    resp.json.return_value = {"text": "Lists are mutable.", "language": "en", "duration": 2.4}
    mock_sess.post.return_value = resp
    stt = GroqWhisperSTT(api_key="gsk_test", session=mock_sess)
    result = stt.transcribe(b"0" * 500, mime_type="audio/mp4")
    assert result.text == "Lists are mutable."
    assert mock_sess.post.call_args.kwargs["files"]["file"][0] == "answer.mp4"


def test_provider_routing_and_invalid_provider_and_cloud_guard(monkeypatch) -> None:
    import app

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("PREPAI_CLOUD_MODE", raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "auto")
    monkeypatch.setenv("STT_PROVIDER", "auto")
    assert app.resolve_llm_provider()[0] == "ollama"

    monkeypatch.setenv("GEMINI_API_KEY", "g_key")
    assert app.resolve_llm_provider()[0] == "gemini"

    monkeypatch.setenv("GROQ_API_KEY", "q_key")
    assert app.resolve_llm_provider()[0] == "groq_gemini"

    monkeypatch.setenv("LLM_PROVIDER", "groq")
    assert app.resolve_llm_provider()[0] == "groq"

    monkeypatch.setenv("LLM_PROVIDER", "bogus_provider")
    with pytest.raises(ValueError, match="Unknown LLM_PROVIDER"):
        app.resolve_llm_provider()

    monkeypatch.setenv("STT_PROVIDER", "bogus_stt")
    with pytest.raises(ValueError, match="Unknown STT_PROVIDER"):
        app.resolve_stt_provider("small.en")

    # On cloud hosting with no keys, NEVER silently fall back to Ollama
    monkeypatch.setenv("LLM_PROVIDER", "auto")
    monkeypatch.setenv("PREPAI_CLOUD_MODE", "true")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ValueError, match="never silently falls back"):
        app.resolve_llm_provider()


def test_voice_ui_guards_window_parent_and_preserves_controls() -> None:
    src = Path("components/voice_ui.py").read_text(encoding="utf-8")
    assert "function getSafeHostWindow()" in src
    assert "void pw.location.href;" in src
    assert "catch (e)" in src
    # No unguarded direct parentWin usage outside helper
    assert "const parentWin = window.parent" not in src
    for control in ("btnPlayPause", "btnReplay", "btnStop", "spdRange", "volRange"):
        assert control in src


def test_local_ollama_compatibility() -> None:
    mock_sess = MagicMock()
    tags_resp = MagicMock(status_code=200)
    tags_resp.json.return_value = {"models": [{"name": "qwen2.5:3b"}]}
    mock_sess.get.return_value = tags_resp
    svc = OllamaService(session=mock_sess)
    assert svc.check_status().is_ready is True
