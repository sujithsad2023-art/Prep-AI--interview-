"""Page 2: Configure interview type, difficulty, topics, resume/JD, and follow-ups."""

from __future__ import annotations

import streamlit as st

from config import (
    DIFFICULTY_LEVELS,
    HR_TOPICS,
    INTERVIEW_TYPES,
    QUESTION_COUNTS,
    TECHNICAL_TOPICS,
    settings,
)
from database.db import InterviewDatabase
from services.ollama_service import OllamaStatus
from services.question_service import QuestionService
from utils.helpers import clean_text, extract_resume_text, safe_html


def render_interview_setup(db: InterviewDatabase, status: OllamaStatus) -> None:
    """Render the Interview Setup page and initialize new sessions on launch."""
    st.markdown(
        """
        <div class="hero-card" style="padding:1.4rem 1.8rem;">
            <span class="pill pill-purple">Session Configuration</span>
            <div class="hero-title" style="font-size:1.55rem;">Configure Your Mock Interview</div>
            <p class="hero-subtitle">
                Tailor the interview format, difficulty, topics, and optional resume context.
                Questions are generated dynamically in real time using your local Qwen2.5:3b model.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not status.is_ready:
        st.error(
            f"**Ollama is not ready:** {status.error_message}\n\n"
            f"{status.instructions}"
        )

    col_left, col_right = st.columns([1.25, 1.0])

    with col_left:
        st.markdown('<div class="section-title">1. Interview Format</div>', unsafe_allow_html=True)
        interview_type = st.radio(
            "Interview Type",
            options=list(INTERVIEW_TYPES),
            horizontal=True,
            index=0,
        )

        c_diff, c_count = st.columns(2)
        with c_diff:
            difficulty = st.selectbox(
                "Difficulty Level",
                options=list(DIFFICULTY_LEVELS),
                index=1,
            )
        with c_count:
            question_count = st.selectbox(
                "Question Count",
                options=list(QUESTION_COUNTS),
                index=0,
            )

        selected_topics: list[str] = []
        if interview_type in ("Technical", "Mixed"):
            st.markdown('<div class="section-title">2. Technical Topics</div>', unsafe_allow_html=True)
            selected_topics = st.multiselect(
                "Select one or more topics to focus on",
                options=list(TECHNICAL_TOPICS),
                default=["Python", "Machine Learning", "SQL"],
                placeholder="Choose technical topics...",
            )
        else:
            st.markdown('<div class="section-title">2. HR Topics Covered Automatically</div>', unsafe_allow_html=True)
            pills = "".join(f'<span class="pill pill-blue">{t}</span>' for t in HR_TOPICS)
            st.markdown(f'<div class="glass-card">{pills}</div>', unsafe_allow_html=True)

        if interview_type == "Mixed":
            st.caption(
                "Mixed interviews alternate between your selected technical topics (60%) "
                "and behavioral HR topics (40%)."
            )

        st.markdown('<div class="section-title">3. Adaptive Interviewing</div>', unsafe_allow_html=True)
        follow_ups_enabled = st.toggle(
            "Enable adaptive AI follow-up questions",
            value=True,
            help=(
                "When enabled, the interviewer may ask up to 1 concise follow-up question "
                "when an answer is vague or missing key concepts."
            ),
        )

    with col_right:
        st.markdown(
            '<div class="section-title">Optional: Resume &amp; Job Description</div>',
            unsafe_allow_html=True,
        )
        uploaded_file = st.file_uploader(
            "Upload Resume (PDF, DOCX, or TXT)",
            type=["pdf", "docx", "txt"],
            help="Text is extracted locally and never leaves your machine.",
        )

        resume_text = ""
        if uploaded_file is not None:
            try:
                resume_text = extract_resume_text(uploaded_file.name, uploaded_file.getvalue())
                st.success(f"Extracted {len(resume_text)} characters from `{uploaded_file.name}`.")
                with st.expander("Preview extracted resume text"):
                    st.text(resume_text[:1200] + ("..." if len(resume_text) > 1200 else ""))
            except Exception as exc:
                st.error(f"Could not read resume file: {exc}")

        pasted_resume = st.text_area(
            "Or paste brief resume highlights (optional)",
            height=92,
            placeholder="e.g., 2 years building Python APIs, SQL analytics pipelines, and scikit-learn models...",
            max_chars=settings.max_resume_chars,
        )

        job_description = st.text_area(
            "Target Job Description (optional)",
            height=96,
            placeholder="Paste role responsibilities or key skills to tailor questions...",
            max_chars=settings.max_jd_chars,
        )

        final_resume = resume_text or clean_text(pasted_resume, settings.max_resume_chars)
        final_jd = clean_text(job_description, settings.max_jd_chars)

    # Preview Summary Card
    display_topics = selected_topics if interview_type != "HR" else list(HR_TOPICS[:5])
    topics_summary = ", ".join(display_topics) if display_topics else "None selected"
    st.markdown(
        f"""
        <div class="glass-card" style="margin-top:0.8rem;">
            <div style="display:flex; flex-wrap:wrap; gap:1.2rem; align-items:center; justify-content:space-between;">
                <div>
                    <div style="font-size:0.78rem; color:#94a3b8; text-transform:uppercase; letter-spacing:0.06em;">Session Preview</div>
                    <div style="font-size:1rem; font-weight:700; color:#f8fafc; margin-top:0.2rem;">
                        {interview_type} · {difficulty} · {question_count} Questions
                    </div>
                    <div style="font-size:0.84rem; color:#94a3b8; margin-top:0.15rem;">
                        Topics: {safe_html(topics_summary)} · Follow-ups: {'Enabled' if follow_ups_enabled else 'Disabled'}
                        · Context: {'Resume/JD attached' if (final_resume or final_jd) else 'General'}
                    </div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    btn_col, _ = st.columns([1.4, 2.6])
    with btn_col:
        start_clicked = st.button(
            "🚀 Launch Interview Room",
            type="primary",
            use_container_width=True,
            disabled=not status.is_ready,
        )

    if start_clicked:
        if interview_type in ("Technical", "Mixed") and not selected_topics:
            st.error("Please select at least one technical topic to begin.")
            return

        topics_to_save = list(HR_TOPICS) if interview_type == "HR" else list(selected_topics)
        plan = QuestionService.build_question_plan(
            interview_type=interview_type,
            selected_topics=topics_to_save,
            question_count=int(question_count),
        )

        session_id = db.create_session(
            interview_type=interview_type,
            difficulty=difficulty,
            topics=topics_to_save,
            question_count=int(question_count),
            follow_ups_enabled=follow_ups_enabled,
            resume_summary=final_resume,
            job_description=final_jd,
        )

        # Initialize clean Interview Room state
        st.session_state["active_session_id"] = session_id
        st.session_state["question_plan"] = plan
        st.session_state["main_q_cursor"] = 0
        st.session_state["current_question"] = None
        st.session_state["current_evaluation"] = None
        st.session_state["eval_error"] = None
        st.session_state["pending_answer"] = ""
        st.session_state["follow_ups_used"] = {}
        st.session_state["follow_up_parent_id"] = None
        st.session_state["last_submitted_sig"] = None
        st.session_state["is_generating_question"] = False
        st.session_state["pending_follow_up_ctx"] = None
        st.session_state["answer_input_version"] = 0
        st.session_state["current_page"] = "Interview Room"
        st.rerun()
