"""Centralized configuration, theme palettes, and voice profile registry."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

INTERVIEW_TYPES: tuple[str, ...] = ("Technical", "HR", "Mixed")
DIFFICULTY_LEVELS: tuple[str, ...] = ("Beginner", "Intermediate", "Advanced")
QUESTION_COUNTS: tuple[int, ...] = (5, 10, 15)
DURATION_OPTIONS: tuple[int, ...] = (10, 15, 20, 30, 45)
EXPERIENCE_LEVELS: tuple[str, ...] = ("Student / Fresher", "Junior (0–2 yrs)", "Mid-Level (2–5 yrs)", "Senior (5+ yrs)")

TECHNICAL_TOPICS: tuple[str, ...] = (
    "Python",
    "Machine Learning",
    "Deep Learning",
    "Artificial Intelligence",
    "SQL",
    "Data Structures and Algorithms",
    "Generative AI",
)

HR_TOPICS: tuple[str, ...] = (
    "Self Introduction",
    "Strengths and Weaknesses",
    "Career Goals",
    "Teamwork",
    "Leadership",
    "Conflict Resolution",
    "Problem-Solving",
    "Handling Pressure",
)

EVALUATION_CRITERIA: tuple[str, ...] = (
    "technical_correctness",
    "conceptual_understanding",
    "clarity",
    "relevance",
    "communication",
)

TECHNICAL_CRITERIA_LABELS: dict[str, str] = {
    "technical_correctness": "Technical Correctness",
    "conceptual_understanding": "Conceptual Understanding",
    "clarity": "Explanation Clarity",
    "relevance": "Relevance",
    "communication": "Communication Quality",
}

HR_CRITERIA_LABELS: dict[str, str] = {
    "technical_correctness": "Situation & Role Accuracy",
    "conceptual_understanding": "Self-Awareness & Depth",
    "clarity": "Structure & Clarity (STAR)",
    "relevance": "Relevance to Question",
    "communication": "Communication Quality",
}

# Exact weighted scoring specified for technical interviews (sum = 1.0)
TECHNICAL_WEIGHTS: dict[str, float] = {
    "technical_correctness": 0.30,
    "conceptual_understanding": 0.25,
    "clarity": 0.15,
    "relevance": 0.20,
    "communication": 0.10,
}

# Adapted weighted scoring for HR / behavioral interviews (sum = 1.0)
HR_WEIGHTS: dict[str, float] = {
    "technical_correctness": 0.10,
    "conceptual_understanding": 0.15,
    "clarity": 0.25,
    "relevance": 0.25,
    "communication": 0.25,
}

# Theme design tokens (exact Light palette requested + refined Dark palette)
THEME_PALETTES: dict[str, dict[str, str]] = {
    "light": {
        "bg": "#F6F7FB",
        "bg_secondary": "#FFFFFF",
        "card": "#FFFFFF",
        "text": "#202334",
        "text_muted": "#73788B",
        "accent": "#7775E8",
        "accent_soft": "rgba(119, 117, 232, 0.12)",
        "border": "#E8EAF2",
        "success": "#10B981",
        "warning": "#D97706",
        "danger": "#DC2626",
        "info": "#2563EB",
    },
    "dark": {
        "bg": "#0B0E1A",
        "bg_secondary": "#11162A",
        "card": "#141A31",
        "text": "#F1F5F9",
        "text_muted": "#94A3B8",
        "accent": "#8B88FF",
        "accent_soft": "rgba(139, 136, 255, 0.16)",
        "border": "rgba(148, 163, 184, 0.16)",
        "success": "#34D399",
        "warning": "#FBBF24",
        "danger": "#F87171",
        "info": "#38BDF8",
    },
}


@dataclass(frozen=True)
class VoiceProfile:
    """Interviewer persona and voice synthesis configuration."""

    id: str
    name: str
    title: str
    gender_label: str
    best_for: str
    description: str
    default_speed: float
    piper_model: str
    piper_speaker: int | None
    web_speech_hint: tuple[str, ...]
    web_speech_pitch: float
    avatar_initials: str
    avatar_accent: str
    style_instruction: str


VOICE_PROFILES: dict[str, VoiceProfile] = {
    "aiden": VoiceProfile(
        id="aiden",
        name="Aiden",
        title="Technical Interviewer",
        gender_label="Male",
        best_for="Technical Interviews",
        description="Calm, clear, and formal pacing suited for deep technical discussions.",
        default_speed=0.97,
        piper_model="en_US-ryan-medium",
        piper_speaker=None,
        web_speech_hint=("ryan", "david", "mark", "daniel", "google us english"),
        web_speech_pitch=0.92,
        avatar_initials="AI",
        avatar_accent="#6366F1",
        style_instruction="Adopt a calm, crisp, formal senior-engineer interviewer tone.",
    ),
    "sophia": VoiceProfile(
        id="sophia",
        name="Sophia",
        title="HR & Behavioral Coach",
        gender_label="Female",
        best_for="HR & General Interviews",
        description="Warm, natural, and encouraging delivery ideal for behavioral storytelling.",
        default_speed=1.0,
        piper_model="en_US-amy-medium",
        piper_speaker=None,
        web_speech_hint=("zira", "samantha", "aria", "jenny", "karen", "female"),
        web_speech_pitch=1.05,
        avatar_initials="SO",
        avatar_accent="#EC4899",
        style_instruction="Adopt a warm, supportive, articulate people-leader interviewer tone.",
    ),
    "alex": VoiceProfile(
        id="alex",
        name="Alex",
        title="Balanced Panel Lead",
        gender_label="Neutral",
        best_for="Mixed Interviews",
        description="Balanced, direct, and professional tone for hybrid technical/HR rounds.",
        default_speed=1.0,
        piper_model="en_US-libritts_r-medium",
        piper_speaker=0,
        web_speech_hint=("alex", "guy", "ava", "microsoft"),
        web_speech_pitch=1.0,
        avatar_initials="AX",
        avatar_accent="#0EA5E9",
        style_instruction="Adopt a balanced, direct, structured panel-interviewer tone.",
    ),
}

DEFAULT_VOICE_ID = "aiden"
VALID_SESSION_STATUSES: tuple[str, ...] = ("in_progress", "completed", "abandoned")
VALID_ANSWER_MODALITIES: tuple[str, ...] = ("text", "voice", "text_fallback")
VALID_LLM_PROVIDERS: tuple[str, ...] = ("auto", "groq", "gemini", "ollama")
VALID_STT_PROVIDERS: tuple[str, ...] = ("auto", "groq", "local")
# Preferred Groq production models checked against GET /openai/v1/models at runtime
GROQ_PREFERRED_MODELS: tuple[str, ...] = (
    "openai/gpt-oss-120b",
    "qwen/qwen3.8-27b",
)


def is_cloud_runtime() -> bool:
    """Detect cloud hosting environments (e.g., Streamlit Community Cloud)."""
    if os.getenv("PREPAI_CLOUD_MODE", "").strip().lower() in ("1", "true", "yes"):
        return True
    if os.getenv("STREAMLIT_SHARING_MODE") or os.getenv("STREAMLIT_CLOUD"):
        return True
    # Streamlit Community Cloud mounts apps under /mount/src/
    return str(BASE_DIR).replace("\\", "/").startswith("/mount/src/")


def _read_config_value(key: str, default: str = "") -> str:
    """Read a setting from environment variables first, falling back to Streamlit secrets."""
    val = os.getenv(key)
    if val is not None and val != "":
        return val
    try:
        import streamlit as st

        if key in st.secrets:
            secret_val = st.secrets[key]
            if secret_val is not None:
                return str(secret_val)
    except Exception:
        pass
    return default


@dataclass(frozen=True)
class Settings:
    """Application runtime settings read dynamically from env vars and Streamlit secrets."""

    app_name: str = "PrepAI"
    llm_provider: str = field(
        default_factory=lambda: _read_config_value("LLM_PROVIDER", "auto").strip().lower()
    )
    stt_provider: str = field(
        default_factory=lambda: _read_config_value("STT_PROVIDER", "auto").strip().lower()
    )
    groq_api_key: str = field(default_factory=lambda: _read_config_value("GROQ_API_KEY", "").strip())
    groq_model: str = field(
        default_factory=lambda: _read_config_value("GROQ_MODEL", "").strip()
    )
    groq_whisper_model: str = field(
        default_factory=lambda: _read_config_value("GROQ_WHISPER_MODEL", "whisper-large-v3-turbo").strip()
    )
    gemini_api_key: str = field(default_factory=lambda: _read_config_value("GEMINI_API_KEY", "").strip())
    gemini_model: str = field(
        default_factory=lambda: _read_config_value("GEMINI_MODEL", "gemini-3.8-flash").strip()
    )
    ollama_base_url: str = field(
        default_factory=lambda: _read_config_value("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
    )
    ollama_model: str = field(default_factory=lambda: _read_config_value("OLLAMA_MODEL", "qwen2.5:3b"))
    ollama_timeout: int = field(
        default_factory=lambda: int(_read_config_value("OLLAMA_TIMEOUT", "60"))
    )
    ollama_max_retries: int = field(
        default_factory=lambda: int(_read_config_value("OLLAMA_MAX_RETRIES", "1"))
    )
    question_temperature: float = field(
        default_factory=lambda: float(_read_config_value("QUESTION_TEMPERATURE", "0.55"))
    )
    evaluation_temperature: float = field(
        default_factory=lambda: float(_read_config_value("EVALUATION_TEMPERATURE", "0.1"))
    )
    report_temperature: float = field(
        default_factory=lambda: float(_read_config_value("REPORT_TEMPERATURE", "0.3"))
    )
    db_path: Path = field(
        default_factory=lambda: Path(_read_config_value("DATABASE_PATH", str(BASE_DIR / "data" / "interview_bot.db")))
    )
    models_dir: Path = field(
        default_factory=lambda: Path(_read_config_value("PREPAI_MODELS_DIR", str(BASE_DIR / "models")))
    )
    stt_model_size: str = field(default_factory=lambda: _read_config_value("PREPAI_STT_MODEL", "small.en"))
    max_resume_chars: int = 2500
    max_resume_file_bytes: int = 5 * 1024 * 1024  # 5 MB
    max_pdf_pages: int = 20
    max_docx_uncompressed_bytes: int = 15 * 1024 * 1024  # 15 MB
    max_jd_chars: int = 1800
    max_answer_chars: int = 5000
    max_audio_bytes: int = 25 * 1024 * 1024  # 25 MB
    follow_up_score_threshold: float = 72.0
    max_follow_ups_per_question: int = 1
    status_cache_ttl_seconds: int = 20


def get_settings() -> Settings:
    """Return a fresh Settings snapshot reflecting current environment variables."""
    return Settings()


class _LazySettingsProxy:
    """Backwards-compatible proxy delegating attribute reads to current env-backed Settings."""

    def __getattr__(self, name: str) -> Any:
        return getattr(get_settings(), name)


# Avoids eager import-time caching bugs when DATABASE_PATH or other env vars change
settings: Settings = _LazySettingsProxy()  # type: ignore[assignment]


def get_voice_profile(voice_id: str | None) -> VoiceProfile:
    """Return a valid VoiceProfile, falling back to the default interviewer."""
    key = (voice_id or DEFAULT_VOICE_ID).strip().lower()
    return VOICE_PROFILES.get(key, VOICE_PROFILES[DEFAULT_VOICE_ID])
