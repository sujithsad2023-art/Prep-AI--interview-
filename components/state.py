"""Centralized Streamlit session-state management helpers."""

from __future__ import annotations

import streamlit as st

INTERVIEW_EPHEMERAL_KEYS: tuple[str, ...] = (
    "question_plan",
    "main_q_cursor",
    "current_question",
    "current_evaluation",
    "eval_error",
    "pending_answer",
    "pending_modality",
    "pending_confidence",
    "pending_follow_up_ctx",
    "last_submitted_sig",
    "evaluated_question_ids",
    "last_audio_hash",
    "speech_payload",
    "show_text_fallback",
)


def reset_interview_state(active_session_id: int | None = None) -> None:
    """Clear all transient Interview Room state to eliminate cross-session bleed."""
    st.session_state["active_session_id"] = active_session_id
    st.session_state["question_plan"] = []
    st.session_state["main_q_cursor"] = 0
    st.session_state["current_question"] = None
    st.session_state["current_evaluation"] = None
    st.session_state["eval_error"] = None
    st.session_state["pending_answer"] = ""
    st.session_state["pending_modality"] = "voice"
    st.session_state["pending_confidence"] = None
    st.session_state["pending_follow_up_ctx"] = None
    st.session_state["last_submitted_sig"] = None
    st.session_state["evaluated_question_ids"] = set()
    st.session_state["last_audio_hash"] = None
    st.session_state["speech_payload"] = None
    st.session_state["show_text_fallback"] = False
    st.session_state["answer_input_version"] = st.session_state.get("answer_input_version", 0) + 1


def init_app_session_state() -> None:
    """Ensure every expected key exists in st.session_state on first load."""
    defaults = {
        "current_tab": "Home",
        "current_page": "Dashboard",
        "interview_stage": "setup",  # setup | room | complete
        "active_session_id": None,
        "selected_report_session_id": None,
        "question_plan": [],
        "main_q_cursor": 0,
        "current_question": None,
        "current_evaluation": None,
        "eval_error": None,
        "pending_answer": "",
        "pending_modality": "voice",
        "pending_confidence": None,
        "pending_follow_up_ctx": None,
        "last_submitted_sig": None,
        "evaluated_question_ids": set(),
        "last_audio_hash": None,
        "speech_payload": None,
        "show_text_fallback": False,
        "answer_input_version": 0,
        "confirm_clear_all": False,
        "theme_mode": None,
        "preview_voice_payload": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value
