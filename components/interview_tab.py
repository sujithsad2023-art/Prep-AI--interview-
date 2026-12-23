"""Tab 2 — Interview: Setup, Liquid-Glass Voice Interview Room, and Completion."""

from __future__ import annotations

import hashlib
from typing import Any

import streamlit as st

from components.state import reset_interview_state
from components.theme import get_active_theme
from components.voice_ui import render_audio_player_widget, render_mic_visualizer_banner
from config import (
    DEFAULT_VOICE_ID,
    DIFFICULTY_LEVELS,
    DURATION_OPTIONS,
    EVALUATION_CRITERIA,
    HR_TOPICS,
    INTERVIEW_TYPES,
    QUESTION_COUNTS,
    TECHNICAL_TOPICS,
    VOICE_PROFILES,
    get_settings,
    get_voice_profile,
)
from database.db import InterviewDatabase
from services.evaluation_service import EvaluationError, EvaluationService
from services.ollama_service import OllamaError, OllamaStatus
from services.question_service import QuestionService
from services.report_service import ReportService
from services.stt_service import FasterWhisperSTT
from services.tts_service import PiperTTSService
from utils.helpers import clean_text, extract_resume_text, safe_html, validate_safe_markdown
from utils.scoring import (
    get_criterion_color,
    get_labels_for_category,
    get_performance_band,
)


def render_interview_tab(
    db: InterviewDatabase,
    status: OllamaStatus,
    question_service: QuestionService,
    evaluation_service: EvaluationService,
    report_service: ReportService,
    stt_service: FasterWhisperSTT,
    tts_service: PiperTTSService,
) -> None:
    """Route cleanly between Setup, active Liquid-Glass Room, and Completion views."""
    stage = st.session_state.get("interview_stage", "setup")
    if st.session_state.get("active_session_id") and stage == "setup":
        stage = "room"
        st.session_state["interview_stage"] = "room"

    if stage == "complete":
        _render_completion(db, tts_service)
    elif stage == "room" and st.session_state.get("active_session_id"):
        _render_voice_room(
            db, status, question_service, evaluation_service, report_service, stt_service, tts_service
        )
    else:
        _render_setup(db, status)


def _provider_label(status: OllamaStatus) -> str:
    if status.base_url in ("Groq Cloud", "Google Gemini"):
        return status.base_url
    return "Ollama"


def _provider_fix_hint(status: OllamaStatus) -> str:
    if status.base_url in ("Groq Cloud", "Google Gemini"):
        return f"Verify your {status.base_url} API key/quota in Streamlit Secrets and refresh status on the Home tab."
    return "Start Ollama locally (`ollama serve`) and refresh status on the Home tab."


def _render_setup(db: InterviewDatabase, status: OllamaStatus) -> None:
    cfg = get_settings()
    saved_voice = db.get_preference("preferred_voice", DEFAULT_VOICE_ID)

    st.markdown(
        """
        <div class="liquid-stage">
            <span class="pill pill-accent">Voice-First Setup</span>
            <h2 style="margin:0.4rem 0 0.3rem 0; font-size:1.55rem; font-weight:800;">
                Configure Your Interview Session
            </h2>
            <p style="margin:0; font-size:0.92rem; color:var(--text-secondary);">
                Choose your focus topics, difficulty, duration, and interviewer voice before entering the studio.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not status.is_ready:
        p_name = _provider_label(status)
        detail = status.error_message or status.instructions
        hint = _provider_fix_hint(status)
        st.error(f"**{p_name} not ready:** {detail} {hint}")

    left, right = st.columns([1.25, 1.0])
    with left:
        st.markdown('<div class="section-title">Interview Format</div>', unsafe_allow_html=True)
        interview_type = st.radio(
            "Interview Type",
            options=list(INTERVIEW_TYPES),
            horizontal=True,
            index=0,
            key="setup_type",
        )

        c1, c2, c3 = st.columns(3)
        with c1:
            difficulty = st.selectbox("Difficulty", list(DIFFICULTY_LEVELS), index=1, key="setup_diff")
        with c2:
            question_count = st.selectbox("Questions", list(QUESTION_COUNTS), index=0, key="setup_count")
        with c3:
            target_duration = st.selectbox(
                "Target Duration (min)", list(DURATION_OPTIONS), index=1, key="setup_duration"
            )

        selected_topics: list[str] = []
        if interview_type in ("Technical", "Mixed"):
            st.markdown('<div class="section-title">Technical Topics</div>', unsafe_allow_html=True)
            selected_topics = st.multiselect(
                "Choose one or more topics",
                options=list(TECHNICAL_TOPICS),
                default=["Python", "SQL", "Machine Learning"],
                key="setup_topics",
            )
        else:
            st.markdown('<div class="section-title">HR Topics Covered</div>', unsafe_allow_html=True)
            pills = "".join(f'<span class="pill pill-blue">{safe_html(t)}</span>' for t in HR_TOPICS)
            st.markdown(f'<div class="ui-card">{pills}</div>', unsafe_allow_html=True)

        st.markdown('<div class="section-title">Interviewer Voice &amp; Adaptive Flow</div>', unsafe_allow_html=True)
        voice_ids = list(VOICE_PROFILES.keys())
        default_idx = voice_ids.index(saved_voice) if saved_voice in voice_ids else 0
        chosen_voice = st.selectbox(
            "Select AI Interviewer Voice",
            options=voice_ids,
            index=default_idx,
            format_func=lambda vid: f"{VOICE_PROFILES[vid].name} — {VOICE_PROFILES[vid].gender_label} · {VOICE_PROFILES[vid].best_for}",
            key="setup_voice",
        )
        follow_ups_enabled = st.toggle(
            "Enable adaptive AI follow-up questions",
            value=True,
            key="setup_followups",
            help="Up to 1 spoken follow-up question when an answer leaves important gaps.",
        )

    with right:
        st.markdown('<div class="section-title">Optional Context (Resume &amp; JD)</div>', unsafe_allow_html=True)
        uploaded_file = st.file_uploader(
            "Upload Resume (PDF, DOCX, or TXT)",
            type=["pdf", "docx", "txt"],
            key="setup_resume_upload",
        )
        resume_text = ""
        if uploaded_file is not None:
            try:
                resume_text = extract_resume_text(uploaded_file.name, uploaded_file.getvalue())
                st.success(f"Loaded {len(resume_text)} characters from uploaded resume.")
                with st.expander("Preview extracted text"):
                    st.text(resume_text[:1000] + ("..." if len(resume_text) > 1000 else ""))
            except ValueError as exc:
                st.error(str(exc))
            except Exception:
                st.error("Unable to parse the uploaded file. Please try another PDF, DOCX, or TXT file.")

        pasted_resume = st.text_area(
            "Or paste resume highlights",
            height=86,
            max_chars=cfg.max_resume_chars,
            placeholder="Skills, projects, or years of experience...",
            key="setup_resume_paste",
        )
        job_description = st.text_area(
            "Target Job Description (optional)",
            height=86,
            max_chars=cfg.max_jd_chars,
            placeholder="Role requirements or tech stack...",
            key="setup_jd",
        )

    final_resume = resume_text or clean_text(pasted_resume, cfg.max_resume_chars)
    final_jd = clean_text(job_description, cfg.max_jd_chars)
    profile = get_voice_profile(chosen_voice)

    st.markdown(
        f"""
        <div class="ui-card" style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:0.8rem;">
            <div style="display:flex;align-items:center;gap:0.85rem;">
                <div class="interviewer-avatar" style="width:46px;height:46px;font-size:0.95rem;background:{profile.avatar_accent};">
                    {safe_html(profile.avatar_initials)}
                </div>
                <div>
                    <div style="font-weight:700;color:var(--text-primary);">
                        {interview_type} · {difficulty} · {question_count} Questions · ~{target_duration} min
                    </div>
                    <div style="font-size:0.82rem;color:var(--text-secondary);">
                        Interviewer: {safe_html(profile.name)} ({safe_html(profile.title)}) · Follow-ups: {'On' if follow_ups_enabled else 'Off'}
                    </div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c_btn, _ = st.columns([1.4, 2.6])
    with c_btn:
        launch = st.button(
            "Enter Interview Room",
            type="primary",
            icon=":material/mic:",
            width="stretch",
            disabled=not status.is_ready,
        )

    if launch:
        if interview_type in ("Technical", "Mixed") and not selected_topics:
            st.error("Please select at least one technical topic before starting.")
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
            interviewer_voice=chosen_voice,
            target_duration_min=int(target_duration),
        )
        db.set_preference("preferred_voice", chosen_voice)
        reset_interview_state(active_session_id=session_id)
        st.session_state["question_plan"] = plan
        st.session_state["interview_stage"] = "room"
        st.rerun()


def _render_voice_room(
    db: InterviewDatabase,
    status: OllamaStatus,
    question_service: QuestionService,
    evaluation_service: EvaluationService,
    report_service: ReportService,
    stt_service: FasterWhisperSTT,
    tts_service: PiperTTSService,
) -> None:
    cfg = get_settings()
    theme = get_active_theme()
    session_id = int(st.session_state["active_session_id"])
    session = db.get_session_details(session_id)
    if not session:
        reset_interview_state(active_session_id=None)
        st.session_state["interview_stage"] = "setup"
        st.warning("Session could not be found. Please start a new interview.")
        return

    if session["status"] == "completed":
        st.session_state["last_completed_session_id"] = session_id
        st.session_state["interview_stage"] = "complete"
        st.rerun()
        return

    voice_id = session.get("interviewer_voice") or db.get_preference("preferred_voice", DEFAULT_VOICE_ID)
    voice = get_voice_profile(voice_id)
    speech_speed = float(db.get_preference("speech_speed", str(voice.default_speed)))
    speech_volume = float(db.get_preference("speech_volume", "0.95"))
    auto_play = db.get_preference("auto_play_questions", "true").lower() == "true"

    # Rebuild plan if resumed cleanly
    if not st.session_state.get("question_plan"):
        st.session_state["question_plan"] = QuestionService.build_question_plan(
            interview_type=session["interview_type"],
            selected_topics=session["topics"],
            question_count=session["question_count"],
        )

    plan: list[tuple[str, str]] = st.session_state["question_plan"]
    total_main = int(session["question_count"])
    existing_questions = session.get("questions", [])
    main_asked = [q for q in existing_questions if not q["is_follow_up"]]
    completed_main = sum(
        1 for q in main_asked if q["evaluation"] is not None or q.get("is_skipped", False)
    )

    # Restore current question safely on resume (skipping already-skipped/evaluated items)
    if st.session_state.get("current_question") is None and existing_questions:
        latest = existing_questions[-1]
        if latest["evaluation"] is None and not latest.get("is_skipped", False):
            st.session_state["current_question"] = {
                "id": latest["id"],
                "question_index": latest["question_index"],
                "category": latest["category"],
                "topic": latest["topic"],
                "difficulty": latest["difficulty"],
                "question_text": latest["question_text"],
                "interviewer_intro": "",
                "is_follow_up": latest["is_follow_up"],
                "parent_question_id": latest["parent_question_id"],
            }
            st.session_state["pending_answer"] = latest.get("candidate_answer", "")

    current_q = st.session_state.get("current_question")
    current_eval = st.session_state.get("current_evaluation")

    # Top Section: Progress, metadata, finish control
    top_l, top_r = st.columns([3.3, 1.0])
    with top_l:
        display_num = min(max(len(main_asked), 1), total_main)
        st.markdown(
            f"""
            <div style="margin-bottom:0.35rem;">
                <span class="liquid-pill">{safe_html(session['interview_type'])}</span>
                <span class="liquid-pill">{safe_html(session['difficulty'])}</span>
                <span class="liquid-pill">Question {display_num} / {total_main}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with top_r:
        if st.button("Finish", key="room_finish_btn", icon=":material/stop_circle:", width="stretch"):
            _finalize_session(db, report_service, session_id)
            return

    st.progress(min(1.0, completed_main / max(total_main, 1)))

    if not status.is_ready:
        p_name = _provider_label(status)
        detail = status.error_message or status.instructions
        st.error(f"**{p_name} issue:** {detail} {_provider_fix_hint(status)}")

    # Auto-generate next question or follow-up when no question is active
    if current_q is None:
        if st.session_state.get("pending_follow_up_ctx"):
            if not status.is_ready:
                return
            ctx = st.session_state["pending_follow_up_ctx"]
            with st.spinner(f"{voice.name} is preparing a follow-up question..."):
                try:
                    generated = question_service.generate_follow_up(
                        category=ctx["category"],
                        topic=ctx["topic"],
                        difficulty=session["difficulty"],
                        original_question=ctx["original_question"],
                        candidate_answer=ctx["candidate_answer"],
                        missing_points=ctx["missing_points"],
                        previous_questions=[q["question_text"] for q in existing_questions],
                        interviewer_voice=voice.id,
                    )
                    q_id = db.add_question(
                        session_id=session_id,
                        question_index=ctx["question_index"],
                        category=generated.category,
                        topic=generated.topic,
                        difficulty=generated.difficulty,
                        question_text=generated.question_text,
                        is_follow_up=True,
                        parent_question_id=ctx["parent_question_id"],
                    )
                    st.session_state["current_question"] = {
                        "id": q_id,
                        "question_index": ctx["question_index"],
                        "category": generated.category,
                        "topic": generated.topic,
                        "difficulty": generated.difficulty,
                        "question_text": generated.question_text,
                        "interviewer_intro": generated.interviewer_intro,
                        "is_follow_up": True,
                        "parent_question_id": ctx["parent_question_id"],
                    }
                    st.session_state["pending_follow_up_ctx"] = None
                    st.session_state["current_evaluation"] = None
                    st.session_state["eval_error"] = None
                    st.session_state["pending_answer"] = ""
                    st.session_state["answer_input_version"] = st.session_state.get("answer_input_version", 0) + 1
                    st.rerun()
                except (OllamaError, ValueError) as exc:
                    st.warning(f"Follow-up skipped ({exc}). Moving to next question.")
                    st.session_state["pending_follow_up_ctx"] = None

        cursor = len(main_asked)
        if cursor >= total_main:
            _finalize_session(db, report_service, session_id)
            return
        if not status.is_ready:
            st.info(_provider_fix_hint(status))
            return

        slot_cat, slot_topic = plan[cursor % len(plan)]
        with st.spinner(f"{voice.name} is preparing question {cursor + 1} of {total_main}..."):
            try:
                generated = question_service.generate_question(
                    category=slot_cat,
                    topic=slot_topic,
                    difficulty=session["difficulty"],
                    question_number=cursor + 1,
                    total_questions=total_main,
                    previous_questions=[q["question_text"] for q in existing_questions],
                    resume_summary=session.get("resume_summary", ""),
                    job_description=session.get("job_description", ""),
                    interviewer_voice=voice.id,
                )
            except (OllamaError, ValueError) as exc:
                st.error(f"**Failed to generate question:** {exc}")
                if st.button("Retry", type="primary"):
                    st.rerun()
                return

        q_id = db.add_question(
            session_id=session_id,
            question_index=cursor + 1,
            category=generated.category,
            topic=generated.topic,
            difficulty=generated.difficulty,
            question_text=generated.question_text,
            is_follow_up=False,
        )
        st.session_state["current_question"] = {
            "id": q_id,
            "question_index": cursor + 1,
            "category": generated.category,
            "topic": generated.topic,
            "difficulty": generated.difficulty,
            "question_text": generated.question_text,
            "interviewer_intro": generated.interviewer_intro,
            "is_follow_up": False,
            "parent_question_id": None,
        }
        st.session_state["current_evaluation"] = None
        st.session_state["eval_error"] = None
        st.session_state["pending_answer"] = ""
        st.session_state["answer_input_version"] = st.session_state.get("answer_input_version", 0) + 1
        st.rerun()

    # Middle Section: Liquid-Glass Interviewer Stage + Spoken Question
    is_follow_up = bool(current_q.get("is_follow_up"))
    q_label = f"Follow-up to Q{current_q['question_index']}" if is_follow_up else f"Question {current_q['question_index']} of {total_main}"
    spoken_text = (
        f"{current_q['interviewer_intro']} {current_q['question_text']}".strip()
        if current_q.get("interviewer_intro")
        else current_q["question_text"]
    )
    intro_html = (
        f'<div style="color:var(--text-secondary);font-size:0.88rem;font-style:italic;margin-bottom:0.4rem;">'
        f'{safe_html(current_q["interviewer_intro"])}</div>'
        if current_q.get("interviewer_intro")
        else ""
    )

    st.html(
        f"""
        <div class="liquid-stage">
            <div style="display:flex;align-items:center;gap:1rem;margin-bottom:1rem;">
                <div class="interviewer-avatar active" style="background:{voice.avatar_accent};">
                    {safe_html(voice.avatar_initials)}
                </div>
                <div>
                    <div style="font-weight:800;font-size:1.06rem;color:var(--text-primary);">{safe_html(voice.name)}</div>
                    <div style="font-size:0.8rem;color:var(--text-secondary);">
                        {safe_html(voice.title)} · {safe_html(q_label)} · {safe_html(current_q['topic'])}
                    </div>
                </div>
            </div>
            {intro_html}
            <div style="font-size:1.18rem;font-weight:600;line-height:1.58;color:var(--text-primary);">
                {safe_html(current_q['question_text'])}
            </div>
        </div>
        """
    )

    # Synthesize once per question (cached in session state so audio never glitches on rerun)
    audio_sig = f"q_{current_q['id']}_{voice.id}_{speech_speed:.2f}"
    if st.session_state.get("last_audio_hash") != audio_sig:
        synth = tts_service.synthesize(spoken_text, voice_id=voice.id, speed=speech_speed)
        st.session_state["speech_payload"] = synth.to_player_payload(play_id=audio_sig)
        st.session_state["last_audio_hash"] = audio_sig

    render_audio_player_widget(
        payload=st.session_state.get("speech_payload"),
        theme=theme,
        speed=speech_speed,
        volume=speech_volume,
        auto_play=auto_play and current_eval is None,
    )

    # Bottom Section: Voice-First Answer Input (or Evaluation View)
    if current_eval is None:
        stt_status = stt_service.check_status()
        st.markdown('<div class="section-title">Your Spoken Answer</div>', unsafe_allow_html=True)

        if stt_status.available:
            render_mic_visualizer_banner(
                "Microphone Ready — Speak your answer", active=True, theme=theme
            )
        else:
            render_mic_visualizer_banner(
                "Mic recording ready (install faster-whisper for local transcription)",
                active=False,
                theme=theme,
            )

        audio_input = st.audio_input(
            "Record your answer",
            key=f"mic_rec_{current_q['id']}_{st.session_state.get('answer_input_version', 0)}",
            label_visibility="collapsed",
        )

        if audio_input is not None:
            raw_audio = audio_input.getvalue()
            audio_digest = hashlib.sha256(raw_audio).hexdigest()[:16]
            last_transcribed = st.session_state.get("last_transcribed_digest")
            if audio_digest != last_transcribed:
                if stt_status.available:
                    with st.spinner("Transcribing your voice answer locally..."):
                        try:
                            tr = stt_service.transcribe(raw_audio, mime_type=audio_input.type or "audio/wav")
                            st.session_state["pending_answer"] = tr.text
                            st.session_state["pending_modality"] = "voice"
                            st.session_state["pending_confidence"] = tr.confidence
                            st.session_state["last_transcribed_digest"] = audio_digest
                            st.session_state["eval_error"] = None
                            st.toast("Transcription ready — review and submit below.")
                            st.rerun()
                        except Exception as exc:
                            st.error(f"**Voice transcription error:** {exc}")
                            st.session_state["last_transcribed_digest"] = audio_digest
                            st.session_state["show_text_fallback"] = True
                else:
                    st.warning(
                        f"**Speech-to-text unavailable:** {stt_status.instructions} "
                        "Use the text fallback below to continue your interview."
                    )
                    st.session_state["show_text_fallback"] = True

        # Transcription preview (st.html avoids Markdown indented code-block rendering)
        if st.session_state.get("pending_answer"):
            conf = st.session_state.get("pending_confidence")
            conf_txt = f" · Confidence {conf * 100:.0f}%" if conf is not None else ""
            st.html(
                f"""
                <div class="liquid-stage" style="padding:1rem 1.2rem;">
                    <div style="font-size:0.74rem;font-weight:700;text-transform:uppercase;letter-spacing:0.06em;color:var(--accent);margin-bottom:0.35rem;">
                        Transcript Preview{conf_txt}
                    </div>
                    <div style="font-size:0.96rem;line-height:1.55;color:var(--text-primary);">
                        {safe_html(st.session_state['pending_answer'])}
                    </div>
                </div>
                """
            )

        # Text fallback strictly secondary (auto-opens on mic/STT error or user toggle)
        fallback_open = st.toggle(
            "Use text fallback (if microphone or STT is unavailable)",
            value=bool(st.session_state.get("show_text_fallback", False) or not stt_status.available),
            key=f"fb_toggle_{current_q['id']}",
        )
        answer_to_submit = st.session_state.get("pending_answer", "")
        if fallback_open:
            typed = st.text_area(
                "Type or edit your answer",
                value=answer_to_submit,
                height=120,
                max_chars=cfg.max_answer_chars,
                placeholder="Type your response here only if voice capture isn't available...",
                key=f"fb_text_{current_q['id']}_{st.session_state.get('answer_input_version', 0)}",
            )
            if typed != answer_to_submit:
                answer_to_submit = typed
                if not st.session_state.get("last_transcribed_digest"):
                    st.session_state["pending_modality"] = "text_fallback"

        if st.session_state.get("eval_error"):
            st.error(
                f"**Evaluation Error (no score recorded):** {st.session_state['eval_error']} "
                "Your answer is preserved so you can retry safely."
            )

        b1, b2, b3 = st.columns([1.4, 1.1, 1.1])
        with b1:
            submit_lbl = "Retry Evaluation" if st.session_state.get("eval_error") else "Submit Answer"
            submit_clicked = st.button(
                submit_lbl,
                type="primary",
                icon=":material/send:",
                width="stretch",
                disabled=not status.is_ready,
            )
        with b2:
            skip_clicked = st.button(
                "Skip",
                icon=":material/skip_next:",
                width="stretch",
            )
        with b3:
            retry_rec = st.button(
                "Clear Answer",
                icon=":material/refresh:",
                width="stretch",
            )

        if retry_rec:
            st.session_state["pending_answer"] = ""
            st.session_state["pending_confidence"] = None
            st.session_state["last_transcribed_digest"] = None
            st.session_state["eval_error"] = None
            st.session_state["answer_input_version"] = st.session_state.get("answer_input_version", 0) + 1
            st.rerun()

        if skip_clicked:
            db.mark_question_skipped(int(current_q["id"]))
            st.session_state["current_question"] = None
            st.session_state["current_evaluation"] = None
            st.session_state["pending_answer"] = ""
            st.session_state["last_transcribed_digest"] = None
            st.session_state["eval_error"] = None
            st.rerun()

        if submit_clicked:
            cleaned = clean_text(answer_to_submit, cfg.max_answer_chars)
            if not cleaned:
                st.warning(
                    "No answer captured yet. Please record your answer with the microphone above, "
                    "or enable **Use text fallback** to type an answer before submitting."
                )
            else:
                eval_ids = set(st.session_state.get("evaluated_question_ids", set()))
                db_eval_ids = {q["id"] for q in existing_questions if q.get("evaluation") is not None}
                if int(current_q["id"]) in (eval_ids | db_eval_ids):
                    st.info("This question is already evaluated. Proceed to the next question.")
                    return

                st.session_state["pending_answer"] = cleaned
                modality = st.session_state.get("pending_modality", "text_fallback")
                confidence = st.session_state.get("pending_confidence")
                try:
                    db.save_candidate_answer(
                        int(current_q["id"]),
                        cleaned,
                        answer_modality=modality,
                        transcript_confidence=confidence,
                    )
                except Exception as exc:
                    st.error(f"**Could not save your answer:** {exc}")
                    return

                with st.spinner("Evaluating your answer across all 5 criteria..."):
                    try:
                        ev, raw_resp = evaluation_service.evaluate_answer(
                            category=current_q["category"],
                            topic=current_q["topic"],
                            difficulty=current_q["difficulty"],
                            question_text=current_q["question_text"],
                            candidate_answer=cleaned,
                        )
                    except EvaluationError as exc:
                        st.session_state["eval_error"] = str(exc)
                        st.rerun()
                        return
                    except Exception as exc:
                        st.session_state["eval_error"] = f"Unexpected evaluation error ({type(exc).__name__}). Please retry."
                        st.rerun()
                        return

                try:
                    db.save_evaluation(
                        question_id=int(current_q["id"]),
                        session_id=session_id,
                        scores=ev.scores.model_dump(),
                        overall_score=ev.overall_score,
                        strengths=ev.strengths,
                        missing_points=ev.missing_points,
                        correct_explanation=ev.correct_explanation,
                        improved_answer=ev.improved_answer,
                        improvement_tips=ev.improvement_tips,
                        raw_response=raw_resp,
                    )
                except Exception as exc:
                    st.session_state["eval_error"] = f"Evaluation finished but could not be saved ({type(exc).__name__})."
                    st.rerun()
                    return

                eval_ids.add(int(current_q["id"]))
                st.session_state["evaluated_question_ids"] = eval_ids
                st.session_state["current_evaluation"] = ev.model_dump()
                st.session_state["eval_error"] = None
                st.session_state["last_transcribed_digest"] = None
                st.rerun()
    else:
        _render_eval_feedback(current_eval, category=current_q["category"])

        follow_counts = db.get_follow_up_counts(session_id)
        can_follow_up = question_service.should_ask_follow_up(
            follow_ups_enabled=session["follow_ups_enabled"],
            current_is_follow_up=is_follow_up,
            follow_ups_used_for_question=follow_counts.get(int(current_q["id"]), 0),
            overall_score=float(current_eval["overall_score"]),
            missing_points=current_eval.get("missing_points", []),
        )
        more_main = len(main_asked) < total_main
        a1, a2, _ = st.columns([1.45, 1.35, 1.2])
        if can_follow_up:
            with a1:
                if st.button("Answer Follow-up", type="primary", icon=":material/forum:", width="stretch"):
                    st.session_state["pending_follow_up_ctx"] = {
                        "category": current_q["category"],
                        "topic": current_q["topic"],
                        "question_index": current_q["question_index"],
                        "parent_question_id": current_q["id"],
                        "original_question": current_q["question_text"],
                        "candidate_answer": st.session_state.get("pending_answer", ""),
                        "missing_points": current_eval.get("missing_points", []),
                    }
                    st.session_state["current_question"] = None
                    st.session_state["current_evaluation"] = None
                    st.rerun()

        next_col = a2 if can_follow_up else a1
        with next_col:
            if more_main:
                if st.button(
                    "Next Question",
                    type="secondary" if can_follow_up else "primary",
                    icon=":material/arrow_forward:",
                    width="stretch",
                ):
                    st.session_state["pending_follow_up_ctx"] = None
                    st.session_state["current_question"] = None
                    st.session_state["current_evaluation"] = None
                    st.session_state["pending_answer"] = ""
                    st.session_state["eval_error"] = None
                    st.rerun()
            else:
                if st.button(
                    "Finish & See Report",
                    type="primary",
                    icon=":material/check_circle:",
                    width="stretch",
                ):
                    _finalize_session(db, report_service, session_id)
                    return

    # Prior conversation history drawer
    prior = [q for q in existing_questions if q["id"] != current_q["id"]]
    if prior:
        with st.expander(f"Conversation History ({len(prior)} earlier turn(s))"):
            for turn in prior:
                tag = f"Follow-up Q{turn['question_index']}" if turn["is_follow_up"] else f"Q{turn['question_index']}"
                if turn["evaluation"]:
                    sc = f"{turn['evaluation']['overall_score']:.1f}/100"
                elif turn.get("is_skipped"):
                    sc = "Skipped"
                else:
                    sc = "Unanswered"
                st.markdown(
                    f"**{tag} · {turn['topic']}** — `{sc}`\n\n"
                    f"- *Interviewer:* {validate_safe_markdown(turn['question_text'])}\n"
                    f"- *You:* {validate_safe_markdown(turn['candidate_answer'] or '_No answer recorded_')}"
                )
                st.markdown("---")


def _render_eval_feedback(evaluation: dict[str, Any], category: str) -> None:
    overall = float(evaluation["overall_score"])
    band, color = get_performance_band(overall)
    labels = get_labels_for_category(category)
    scores = evaluation["scores"]

    bars_html = ""
    for key in EVALUATION_CRITERIA:
        val = float(scores.get(key, 0.0))
        bar_color = get_criterion_color(val)
        pct = max(0, min(100, val * 10))
        bars_html += (
            f'<div class="score-row">'
            f'<div class="score-row-head"><span>{safe_html(labels[key])}</span>'
            f'<strong style="color:{bar_color};">{val:.1f} / 10</strong></div>'
            f'<div class="score-track"><div class="score-fill" style="width:{pct:.0f}%;background:{bar_color};"></div></div>'
            f'</div>'
        )

    st.html(
        f"""
        <div class="liquid-stage">
            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.85rem;flex-wrap:wrap;">
                <div>
                    <div class="kpi-label" style="margin-bottom:0.15rem;">Answer Evaluation</div>
                    <div style="font-size:1.05rem;font-weight:700;">Rubric Breakdown</div>
                </div>
                <div style="text-align:right;">
                    <span style="font-size:2rem;font-weight:800;color:{color};line-height:1;">{overall:.1f}</span>
                    <span style="color:var(--text-tertiary);"> / 100</span>
                    <div style="font-size:0.78rem;font-weight:700;color:{color};">{band}</div>
                </div>
            </div>
            {bars_html}
        </div>
        """
    )

    f1, f2 = st.columns(2)
    with f1:
        st.markdown('<div class="section-title">Strengths</div>', unsafe_allow_html=True)
        for item in evaluation.get("strengths", []):
            st.markdown(f"- {validate_safe_markdown(item)}")
        if not evaluation.get("strengths"):
            st.caption("No specific strengths recorded.")
    with f2:
        st.markdown('<div class="section-title">Missing Points</div>', unsafe_allow_html=True)
        for item in evaluation.get("missing_points", []):
            st.markdown(f"- {validate_safe_markdown(item)}")
        if not evaluation.get("missing_points"):
            st.caption("No major gaps identified.")

    if evaluation.get("correct_explanation"):
        with st.expander("Correct Explanation", expanded=True):
            st.write(evaluation["correct_explanation"])
    if evaluation.get("improved_answer"):
        with st.expander("Improved Sample Answer", expanded=False):
            st.write(evaluation["improved_answer"])
    if evaluation.get("improvement_tips"):
        st.markdown('<div class="section-title">Tips</div>', unsafe_allow_html=True)
        for tip in evaluation["improvement_tips"]:
            st.markdown(f"- {validate_safe_markdown(tip)}")


def _finalize_session(
    db: InterviewDatabase, report_service: ReportService, session_id: int
) -> None:
    session = db.get_session_details(session_id)
    if not session:
        return
    evaluated = [q for q in session.get("questions", []) if q.get("evaluation") is not None]
    if not evaluated:
        db.abandon_session(session_id)
        reset_interview_state(active_session_id=None)
        st.session_state["interview_stage"] = "setup"
        st.session_state["current_tab"] = "Home"
        st.info("Interview ended with no evaluated answers.")
        st.rerun()
        return

    with st.spinner("Building your final performance report..."):
        report = report_service.build_report(session, use_llm_summary=True)

    db.complete_session(
        session_id=session_id,
        overall_score=report["overall_score"],
        technical_score=report["technical_score"],
        communication_score=report["communication_score"],
        report=report,
    )
    reset_interview_state(active_session_id=None)
    st.session_state["last_completed_session_id"] = session_id
    st.session_state["selected_report_session_id"] = session_id
    st.session_state["interview_stage"] = "complete"
    st.rerun()


def _render_completion(db: InterviewDatabase, tts_service: PiperTTSService) -> None:
    sid = st.session_state.get("last_completed_session_id")
    session = db.get_session_details(int(sid)) if sid else None
    if not session:
        st.session_state["interview_stage"] = "setup"
        st.rerun()
        return

    report = session.get("report") or {}
    overall = float(report.get("overall_score", session.get("overall_score") or 0.0))
    band, color = get_performance_band(overall)
    voice = get_voice_profile(session.get("interviewer_voice"))
    summary_text = report.get("executive_summary") or f"Great job completing your interview with a score of {overall:.1f} out of 100."

    st.html(
        f"""
        <div class="liquid-stage" style="text-align:center;padding:2.3rem 1.8rem;">
            <span class="pill pill-accent">Interview Complete</span>
            <div style="font-size:3.2rem;font-weight:800;color:{color};margin:0.4rem 0 0.1rem 0;line-height:1;">
                {overall:.1f}
            </div>
            <div style="font-size:1rem;font-weight:700;color:{color};margin-bottom:0.8rem;">{band} · Session #{session['id']}</div>
            <p style="max-width:600px;margin:0 auto;color:var(--text-secondary);line-height:1.6;">
                {safe_html(summary_text)}
            </p>
        </div>
        """
    )

    synth = tts_service.synthesize(summary_text, voice_id=voice.id, speed=voice.default_speed)
    render_audio_player_widget(
        payload=synth.to_player_payload(play_id=f"complete_{session['id']}"),
        theme=get_active_theme(),
        speed=float(db.get_preference("speech_speed", str(voice.default_speed))),
        volume=float(db.get_preference("speech_volume", "0.95")),
        auto_play=db.get_preference("auto_play_questions", "true").lower() == "true",
    )

    c1, c2, c3 = st.columns([1.2, 1.2, 1.2])
    with c1:
        if st.button("Open Full Report", type="primary", icon=":material/bar_chart:", width="stretch"):
            st.session_state["selected_report_session_id"] = session["id"]
            st.session_state["stats_subview"] = "Detailed Report"
            st.session_state["interview_stage"] = "setup"
            st.session_state["current_tab"] = "Stats"
            st.rerun()
    with c2:
        if st.button("Start Another Interview", icon=":material/mic:", width="stretch"):
            st.session_state["interview_stage"] = "setup"
            st.rerun()
    with c3:
        if st.button("Back to Home", icon=":material/home:", width="stretch"):
            st.session_state["interview_stage"] = "setup"
            st.session_state["current_tab"] = "Home"
            st.rerun()
