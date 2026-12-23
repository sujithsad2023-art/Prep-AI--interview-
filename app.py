"""PrepAI — Voice-First AI Interview Platform entry point (4-tab bottom navigation)."""

from __future__ import annotations

import time

import streamlit as st

from components.bottom_nav import render_bottom_nav
from components.home import render_home_tab
from components.interview_tab import render_interview_tab
from components.profile_tab import render_profile_tab
from components.state import init_app_session_state
from components.stats_tab import render_stats_tab
from components.theme import inject_theme_css
from config import (
    VALID_LLM_PROVIDERS,
    VALID_STT_PROVIDERS,
    get_settings,
    is_cloud_runtime,
)
from database.db import InterviewDatabase
from services.cloud_llm_service import FallbackLLMService, GeminiLLMService, GroqLLMService
from services.evaluation_service import EvaluationService
from services.groq_stt_service import GroqWhisperSTT
from services.ollama_service import OllamaService, OllamaStatus
from services.question_service import QuestionService
from services.report_service import ReportService
from services.speech_service import STTProvider
from services.stt_service import FasterWhisperSTT
from services.tts_service import PiperTTSService


def get_database() -> InterviewDatabase:
    """Return a cached SQLite database manager keyed by the current configured path."""
    db_path = str(get_settings().db_path)
    return _get_database_for_path(db_path)


@st.cache_resource
def _get_database_for_path(db_path: str) -> InterviewDatabase:
    return InterviewDatabase(db_path)


def resolve_llm_provider() -> tuple[str, str]:
    """Resolve active LLM backend strictly, refusing unknown values & silent cloud->Ollama fallback."""
    cfg = get_settings()
    pref = cfg.llm_provider
    if pref not in VALID_LLM_PROVIDERS:
        raise ValueError(
            f"Unknown LLM_PROVIDER '{pref}'. Valid options: {', '.join(VALID_LLM_PROVIDERS)}."
        )

    if pref == "groq":
        return "groq", f"groq::{cfg.groq_model}::{bool(cfg.groq_api_key)}"
    if pref == "gemini":
        return "gemini", f"gemini::{cfg.gemini_model}::{bool(cfg.gemini_api_key)}"
    if pref == "ollama":
        return "ollama", f"ollama::{cfg.ollama_base_url}::{cfg.ollama_model}"

    # auto mode: Groq+Gemini fallback when both keys present -> Groq -> Gemini -> local Ollama (local only)
    if cfg.groq_api_key and cfg.gemini_api_key:
        return (
            "groq_gemini",
            f"groq_gemini::{cfg.groq_model}::{cfg.gemini_model}",
        )
    if cfg.groq_api_key:
        return "groq", f"groq::{cfg.groq_model}::{bool(cfg.groq_api_key)}"
    if cfg.gemini_api_key:
        return "gemini", f"gemini::{cfg.gemini_model}::{bool(cfg.gemini_api_key)}"
    if is_cloud_runtime():
        raise ValueError(
            "Cloud hosting detected, but neither GROQ_API_KEY nor GEMINI_API_KEY is configured. "
            "Add one in Streamlit Secrets (PrepAI never silently falls back to localhost Ollama in the cloud)."
        )
    return "ollama", f"ollama::{cfg.ollama_base_url}::{cfg.ollama_model}"


def resolve_stt_provider(stt_model: str) -> tuple[str, str]:
    """Resolve active STT provider strictly, refusing unknown values."""
    cfg = get_settings()
    pref = cfg.stt_provider
    if pref not in VALID_STT_PROVIDERS:
        raise ValueError(
            f"Unknown STT_PROVIDER '{pref}'. Valid options: {', '.join(VALID_STT_PROVIDERS)}."
        )
    if pref == "groq" or (pref == "auto" and cfg.groq_api_key):
        return "groq", f"groq::{cfg.groq_whisper_model}"
    return "local", f"local::{stt_model}"


@st.cache_resource
def get_services(provider_key: str) -> tuple[
    object,
    QuestionService,
    EvaluationService,
    ReportService,
    PiperTTSService,
]:
    """Create and reuse AI and TTS services keyed by active provider."""
    cfg = get_settings()
    provider_name = provider_key.split("::", 1)[0]
    if provider_name == "groq_gemini":
        groq = GroqLLMService(
            api_key=cfg.groq_api_key,
            model=cfg.groq_model,
            timeout=cfg.ollama_timeout,
            max_retries=cfg.ollama_max_retries,
        )
        gemini = GeminiLLMService(
            api_key=cfg.gemini_api_key,
            model=cfg.gemini_model,
            timeout=cfg.ollama_timeout,
            max_retries=cfg.ollama_max_retries,
        )
        llm: object = FallbackLLMService(primary=groq, fallback=gemini)
    elif provider_name == "groq":
        llm = GroqLLMService(
            api_key=cfg.groq_api_key,
            model=cfg.groq_model,
            timeout=cfg.ollama_timeout,
            max_retries=cfg.ollama_max_retries,
        )
    elif provider_name == "gemini":
        llm = GeminiLLMService(
            api_key=cfg.gemini_api_key,
            model=cfg.gemini_model,
            timeout=cfg.ollama_timeout,
            max_retries=cfg.ollama_max_retries,
        )
    else:
        llm = OllamaService(
            base_url=cfg.ollama_base_url,
            model=cfg.ollama_model,
            timeout=cfg.ollama_timeout,
            max_retries=cfg.ollama_max_retries,
        )
    return (
        llm,
        QuestionService(llm),  # type: ignore[arg-type]
        EvaluationService(llm),  # type: ignore[arg-type]
        ReportService(llm),  # type: ignore[arg-type]
        PiperTTSService(models_dir=cfg.models_dir / "piper"),
    )


@st.cache_resource
def get_stt_service(model_size: str, provider_key: str, _cache_version: int = 4) -> STTProvider:
    """Cache active STT provider (Groq Cloud Whisper in cloud mode, faster-whisper locally)."""
    cfg = get_settings()
    if provider_key.startswith("groq::"):
        return GroqWhisperSTT(
            api_key=cfg.groq_api_key,
            model=cfg.groq_whisper_model,
            timeout=45,
        )
    return FasterWhisperSTT(model_size=model_size)


def get_ollama_status(ollama: OllamaService) -> OllamaStatus:
    """Check Ollama status with TTL caching and manual refresh."""
    cfg = get_settings()
    cached: OllamaStatus | None = st.session_state.get("cached_ollama_status")
    force_refresh = st.session_state.pop("force_status_refresh", False)
    stale = (
        cached is None
        or (time.time() - getattr(cached, "checked_at", 0.0)) >= cfg.status_cache_ttl_seconds
    )
    if stale or force_refresh:
        cached = ollama.check_status()
        st.session_state["cached_ollama_status"] = cached
    return cached


def main() -> None:
    """Initialize theme, database, services, route 4 tabs, and mount bottom dock."""
    st.set_page_config(
        page_title="PrepAI — Voice-First AI Interview Studio",
        page_icon=":material/mic:",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    init_app_session_state()

    db = get_database()
    # Hydrate persistent theme preference once per session
    if st.session_state.get("theme_mode") is None:
        saved_theme = db.get_preference("theme", "dark")
        st.session_state["theme_mode"] = "light" if saved_theme == "light" else "dark"

    try:
        _, provider_key = resolve_llm_provider()
        cfg = get_settings()
        stt_model = db.get_preference("stt_model_size", cfg.stt_model_size)
        _, stt_key = resolve_stt_provider(stt_model)
    except ValueError as cfg_err:
        inject_theme_css(theme=st.session_state["theme_mode"], liquid_mode=False)
        st.error(f"**Configuration Error:** {cfg_err}")
        return

    llm_service, question_service, evaluation_service, report_service, tts_service = get_services(provider_key)
    stt_service = get_stt_service(stt_model, stt_key)
    status = get_ollama_status(llm_service)  # type: ignore[arg-type]

    # Sync UI display name if a runtime fallback switched Groq -> Gemini
    if isinstance(llm_service, FallbackLLMService) and status.is_ready:
        status.base_url = llm_service.last_provider_used

    current_tab = st.session_state.get("current_tab", "Home")
    # Apply Liquid-Glass ambient theme on the Interview tab
    inject_theme_css(
        theme=st.session_state["theme_mode"],
        liquid_mode=(current_tab == "Interview"),
    )

    # Render active primary tab
    if current_tab == "Home":
        render_home_tab(db, status)
    elif current_tab == "Interview":
        render_interview_tab(
            db,
            status,
            question_service,
            evaluation_service,
            report_service,
            stt_service,
            tts_service,
        )
    elif current_tab == "Stats":
        render_stats_tab(db, report_service)
    elif current_tab == "Profile":
        render_profile_tab(db, stt_service, tts_service, status)
    else:
        render_home_tab(db, status)

    # Fixed 4-item bottom navigation dock
    render_bottom_nav()


if __name__ == "__main__":
    main()
