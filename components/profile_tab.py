"""Tab 4 — Profile: Profile Editing, Voice Selection, Preferences, About & Support."""

from __future__ import annotations

import streamlit as st

from components.theme import get_active_theme
from components.voice_ui import render_audio_player_widget
from config import (
    DEFAULT_VOICE_ID,
    EXPERIENCE_LEVELS,
    VOICE_PROFILES,
    get_voice_profile,
    is_cloud_runtime,
)
from database.db import InterviewDatabase
from services.ollama_service import OllamaStatus
from services.speech_service import STTProvider
from services.tts_service import PiperTTSService
from utils.helpers import safe_html


def render_profile_tab(
    db: InterviewDatabase,
    stt_service: STTProvider,
    tts_service: PiperTTSService,
    llm_status: OllamaStatus | None = None,
) -> None:
    """Render consolidated Profile, Voice Selection, Settings & About tab."""
    st.markdown(
        """
        <div class="page-enter" style="margin-bottom:0.85rem;">
            <h2 style="margin:0 0 0.25rem 0;font-size:1.5rem;font-weight:800;">Profile &amp; Settings</h2>
            <p style="margin:0;color:var(--text-secondary);font-size:0.9rem;">
                Manage your candidate profile, choose your AI interviewer voice, and customize PrepAI.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    sections = ["Profile", "Voices & Audio", "Preferences", "About & Help"]
    active_section = st.segmented_control(
        "Profile Section",
        options=sections,
        default="Profile",
        label_visibility="collapsed",
        key="profile_subview_ctrl",
    ) or "Profile"

    if active_section == "Profile":
        _render_profile_editor(db)
    elif active_section == "Voices & Audio":
        _render_voice_settings(db, stt_service, tts_service)
    elif active_section == "Preferences":
        _render_app_preferences(db)
    else:
        _render_about_help(llm_status, stt_service)


def _render_profile_editor(db: InterviewDatabase) -> None:
    profile = db.get_profile()
    with st.form("profile_edit_form"):
        name = st.text_input("Display Name", value=profile["display_name"], max_chars=80)
        c1, c2 = st.columns(2)
        with c1:
            role = st.text_input("Target Role", value=profile["target_role"], max_chars=100)
        with c2:
            exp_idx = (
                EXPERIENCE_LEVELS.index(profile["experience_level"])
                if profile["experience_level"] in EXPERIENCE_LEVELS
                else 1
            )
            exp = st.selectbox("Experience Level", list(EXPERIENCE_LEVELS), index=exp_idx)
        bio = st.text_area(
            "Focus Summary / Career Goal",
            value=profile["bio"],
            height=90,
            max_chars=500,
            placeholder="e.g., Preparing for Python & ML Engineer interviews...",
        )
        submitted = st.form_submit_button("Save Profile", type="primary")
        if submitted:
            db.save_profile(
                display_name=name,
                target_role=role,
                experience_level=exp,
                bio=bio,
            )
            st.success("Profile saved locally to SQLite.")


def _render_voice_settings(
    db: InterviewDatabase,
    stt_service: STTProvider,
    tts_service: PiperTTSService,
) -> None:
    theme = get_active_theme()
    tts_status = tts_service.check_status()
    stt_status = stt_service.check_status()
    saved_voice = db.get_preference("preferred_voice", DEFAULT_VOICE_ID)

    # Engine transparency card
    st.markdown(
        f"""
        <div class="ui-card">
            <div style="font-weight:700;margin-bottom:0.35rem;">Speech Engine Status</div>
            <div style="font-size:0.84rem;color:var(--text-secondary);line-height:1.6;">
                <b>STT:</b> {safe_html(stt_status.detail)}<br/>
                <b>TTS:</b> {safe_html(tts_status.detail)}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if tts_status.engine == "web_speech":
        st.caption(
            "Note: Browser Web Speech API fallback is currently active. Distinct voice profiles use your "
            "OS/browser's available English voices plus tuned pitch and pacing until Piper ONNX models are installed."
        )

    st.markdown('<div class="section-title">Choose Your AI Interviewer</div>', unsafe_allow_html=True)
    cols = st.columns(3)
    for col, (vid, vp) in zip(cols, VOICE_PROFILES.items()):
        is_sel = vid == saved_voice
        with col:
            st.markdown(
                f"""
                <div class="voice-card {'selected' if is_sel else ''}">
                    <div style="display:flex;align-items:center;gap:0.75rem;margin-bottom:0.65rem;">
                        <div class="interviewer-avatar" style="width:44px;height:44px;font-size:0.95rem;background:{vp.avatar_accent};">
                            {safe_html(vp.avatar_initials)}
                        </div>
                        <div>
                            <div style="font-weight:800;color:var(--text-primary);">{safe_html(vp.name)}</div>
                            <div style="font-size:0.75rem;color:var(--text-secondary);">{safe_html(vp.gender_label)} · {safe_html(vp.best_for)}</div>
                        </div>
                    </div>
                    <div style="font-size:0.82rem;color:var(--text-secondary);line-height:1.45;">
                        {safe_html(vp.description)}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            bc1, bc2 = st.columns(2)
            with bc1:
                if st.button("Preview", key=f"prev_voice_{vid}", width="stretch"):
                    sample = (
                        f"Hello, I am {vp.name}. I will be leading your interview today. "
                        "Take your time and explain your reasoning clearly."
                    )
                    res = tts_service.synthesize(sample, voice_id=vid, speed=vp.default_speed)
                    st.session_state["preview_voice_payload"] = res.to_player_payload(play_id=f"preview_{vid}")
                    st.rerun()
            with bc2:
                btn_lbl = "Selected" if is_sel else "Select"
                if st.button(btn_lbl, key=f"sel_voice_{vid}", type="primary" if is_sel else "secondary", width="stretch"):
                    db.set_preference("preferred_voice", vid)
                    st.toast(f"{vp.name} saved as your default interviewer voice.")
                    st.rerun()

    if st.session_state.get("preview_voice_payload"):
        render_audio_player_widget(
            payload=st.session_state["preview_voice_payload"],
            theme=theme,
            speed=float(db.get_preference("speech_speed", "1.0")),
            volume=float(db.get_preference("speech_volume", "0.95")),
            auto_play=True,
        )

    st.markdown('<div class="section-title">Audio Playback Defaults</div>', unsafe_allow_html=True)
    cur_profile = get_voice_profile(saved_voice)
    speed = st.slider(
        "Default Speaking Speed",
        0.75, 1.45, float(db.get_preference("speech_speed", str(cur_profile.default_speed))), 0.05,
    )
    volume = st.slider(
        "Default Volume",
        0.0, 1.0, float(db.get_preference("speech_volume", "0.95")), 0.05,
    )
    auto_play = st.toggle(
        "Auto-play new interviewer questions",
        value=db.get_preference("auto_play_questions", "true").lower() == "true",
    )
    if st.button("Save Audio Settings", type="primary"):
        db.set_preference("speech_speed", f"{speed:.2f}")
        db.set_preference("speech_volume", f"{volume:.2f}")
        db.set_preference("auto_play_questions", "true" if auto_play else "false")
        st.success("Audio settings saved.")


def _render_app_preferences(db: InterviewDatabase) -> None:
    cur_theme = get_active_theme()
    chosen_theme = st.radio(
        "Appearance Theme",
        options=["dark", "light"],
        index=0 if cur_theme == "dark" else 1,
        format_func=lambda t: "Dark Mode (Studio)" if t == "dark" else "Light Mode (Soft Minimal)",
        horizontal=True,
    )
    if chosen_theme != cur_theme:
        st.session_state["theme_mode"] = chosen_theme
        db.set_preference("theme", chosen_theme)
        st.rerun()

    cur_stt = db.get_preference("stt_model_size", "small.en")
    stt_choice = st.selectbox(
        "Preferred Whisper STT Model",
        options=["base.en", "small.en"],
        index=1 if cur_stt == "small.en" else 0,
        help="small.en (~460 MB) offers better accuracy on technical terms; base.en (~145 MB) is faster.",
    )
    if st.button("Save Preferences", type="primary"):
        db.set_preference("stt_model_size", stt_choice)
        st.success("Preferences saved locally.")


def _render_about_help(
    llm_status: OllamaStatus | None = None,
    stt_service: STTProvider | None = None,
) -> None:
    is_cloud_llm = bool(llm_status and llm_status.base_url in ("Groq Cloud", "Google Gemini"))
    active_llm = (
        f"{llm_status.base_url} ({llm_status.model})"
        if llm_status
        else "Local Ollama (qwen2.5:3b)"
    )
    stt_status = stt_service.check_status() if stt_service is not None else None
    active_stt = stt_status.detail if stt_status else "Not initialized"

    if is_cloud_llm or is_cloud_runtime():
        mode_summary = (
            f"PrepAI is currently running in <b>Cloud Mode</b> powered by <b>{safe_html(active_llm)}</b>, "
            "<b>Streamlit</b>, <b>Plotly</b>, and <b>SQLite</b>."
        )
        setup_notes = (
            f"• <b>Active AI Provider:</b> {safe_html(active_llm)}<br/>"
            f"• <b>Active Speech-to-Text:</b> {safe_html(active_stt)}<br/>"
            "• <b>Voice Output:</b> Browser Web Speech API (varies by browser/OS).<br/>"
            "• <b>Mic Permissions:</b> Allow microphone access in your HTTPS browser bar."
        )
    else:
        mode_summary = (
            f"PrepAI is running in <b>Local Mode</b> powered by <b>{safe_html(active_llm)}</b>, "
            "<b>Streamlit</b>, <b>Plotly</b>, and <b>SQLite</b>. "
            "All transcripts, audio, evaluations, and reports stay privately on your computer."
        )
        setup_notes = (
            "• <b>Local LLM:</b> Run <code>ollama serve</code> and ensure <code>qwen2.5:3b</code> is pulled.<br/>"
            f"• <b>Speech-to-Text:</b> {safe_html(active_stt)}<br/>"
            "• <b>Local TTS:</b> Piper ONNX models stored in <code>models/piper/</code>.<br/>"
            "• <b>Mic Permissions:</b> Allow microphone access in your browser bar when recording answers."
        )

    st.html(
        f"""
        <div class="ui-card">
            <h3 style="margin-top:0;">About PrepAI</h3>
            <p style="color:var(--text-secondary);line-height:1.6;">{mode_summary}</p>
            <div style="font-size:0.86rem;color:var(--text-secondary);line-height:1.7;">
                {setup_notes}
            </div>
        </div>
        """
    )

    if is_cloud_llm or is_cloud_runtime():
        st.warning(
            "**Temporary Cloud Storage Notice:** SQLite data on Streamlit Community Cloud is **ephemeral** — "
            "interview history, reports, profile edits, and preferences are wiped whenever the container restarts or sleeps. "
            "Download your Markdown/JSON reports after important sessions. "
            "For permanent multi-user persistence, connect **Supabase PostgreSQL**."
        )
