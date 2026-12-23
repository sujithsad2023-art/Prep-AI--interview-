"""Page 3: Conversational interview room with live evaluation and adaptive follow-ups."""

from __future__ import annotations

import hashlib
from typing import Any

import streamlit as st

from config import EVALUATION_CRITERIA, settings
from database.db import InterviewDatabase
from services.evaluation_service import EvaluationError, EvaluationService
from services.ollama_service import OllamaError, OllamaStatus
from services.question_service import QuestionService
from services.report_service import ReportService
from utils.helpers import clean_text, safe_html
from utils.scoring import (
    get_criterion_color,
    get_labels_for_category,
    get_performance_band,
)


def render_interview_room(
    db: InterviewDatabase,
    status: OllamaStatus,
    question_service: QuestionService,
    evaluation_service: EvaluationService,
    report_service: ReportService,
) -> None:
    """Render the interactive Interview Room page."""
    session_id = st.session_state.get("active_session_id")
    if not session_id:
        st.markdown(
            """
            <div class="glass-card" style="text-align:center; padding:3rem 1.5rem;">
                <div style="font-size:1.35rem; font-weight:800; color:#f8fafc; margin-bottom:0.5rem;">
                    No Active Interview Session
                </div>
                <div style="color:#94a3b8; font-size:0.95rem; margin-bottom:1.2rem;">
                    Configure your interview type, difficulty, and topics to enter the Interview Room.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        col_c1, col_c2, col_c3 = st.columns([1.4, 1.2, 1.4])
        with col_c2:
            if st.button("⚙ Go to Interview Setup", type="primary", use_container_width=True):
                st.session_state["current_page"] = "Interview Setup"
                st.rerun()
        return

    session = db.get_session_details(int(session_id))
    if not session:
        st.warning("The active session could not be found. Starting fresh.")
        st.session_state["active_session_id"] = None
        return

    if session["status"] == "completed":
        st.success(f"Session #{session_id} is already completed.")
        if st.button("View Performance Report", type="primary"):
            st.session_state["selected_report_session_id"] = session_id
            st.session_state["current_page"] = "Performance Report"
            st.rerun()
        return

    # Restore question plan if user resumed an in-progress session
    if "question_plan" not in st.session_state or not st.session_state["question_plan"]:
        st.session_state["question_plan"] = QuestionService.build_question_plan(
            interview_type=session["interview_type"],
            selected_topics=session["topics"],
            question_count=session["question_count"],
        )

    plan: list[tuple[str, str]] = st.session_state["question_plan"]
    total_main = int(session["question_count"])
    existing_questions = session.get("questions", [])
    main_questions_asked = [q for q in existing_questions if not q["is_follow_up"]]

    # Sync current question state on session resume (never reload skipped or evaluated questions)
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
            st.session_state["main_q_cursor"] = len(main_questions_asked)

    # Header bar
    answered_main = sum(
        1 for q in main_questions_asked if q["evaluation"] is not None
    )
    current_q = st.session_state.get("current_question")
    current_eval = st.session_state.get("current_evaluation")

    h_left, h_right = st.columns([3.0, 1.0])
    with h_left:
        st.markdown(
            f"""
            <div style="margin-bottom:0.4rem;">
                <span class="pill pill-indigo">{safe_html(session['interview_type'])}</span>
                <span class="pill pill-purple">{safe_html(session['difficulty'])}</span>
                <span class="pill pill-blue">Session #{session_id}</span>
                <span style="color:#94a3b8; font-size:0.86rem; margin-left:0.3rem;">
                    Main Question {min(max(len(main_questions_asked), 1), total_main)} of {total_main}
                </span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with h_right:
        if st.button("■ Finish Interview", use_container_width=True):
            _finalize_interview(db, report_service, session_id)
            return

    progress_val = min(1.0, answered_main / max(total_main, 1))
    st.progress(progress_val)

    if not status.is_ready:
        st.error(f"**Ollama connection issue:** {status.error_message} {status.instructions}")

    # Generate next question automatically if none is currently displayed
    if current_q is None:
        if st.session_state.get("pending_follow_up_ctx"):
            if not status.is_ready:
                return
            ctx = st.session_state["pending_follow_up_ctx"]
            with st.spinner("Interviewer is crafting a targeted follow-up question..."):
                try:
                    generated = question_service.generate_follow_up(
                        category=ctx["category"],
                        topic=ctx["topic"],
                        difficulty=session["difficulty"],
                        original_question=ctx["original_question"],
                        candidate_answer=ctx["candidate_answer"],
                        missing_points=ctx["missing_points"],
                        previous_questions=[q["question_text"] for q in existing_questions],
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
                    follow_ups_used = dict(st.session_state.get("follow_ups_used", {}))
                    parent_key = str(ctx["parent_question_id"])
                    follow_ups_used[parent_key] = follow_ups_used.get(parent_key, 0) + 1
                    st.session_state["follow_ups_used"] = follow_ups_used
                    st.session_state["pending_follow_up_ctx"] = None
                    st.session_state["current_evaluation"] = None
                    st.session_state["eval_error"] = None
                    st.session_state["pending_answer"] = ""
                    st.session_state["answer_input_version"] = st.session_state.get("answer_input_version", 0) + 1
                    st.rerun()
                except (OllamaError, ValueError) as exc:
                    st.warning(f"Could not generate follow-up ({exc}). Proceeding to the next main question.")
                    st.session_state["pending_follow_up_ctx"] = None

        cursor = len(main_questions_asked)
        if cursor >= total_main:
            _finalize_interview(db, report_service, session_id)
            return

        if not status.is_ready:
            st.info("Start Ollama and click **Refresh Status** in the sidebar to generate the next question.")
            return

        slot_category, slot_topic = plan[cursor % len(plan)]
        with st.spinner(f"Preparing question {cursor + 1} of {total_main} ({slot_topic})..."):
            try:
                generated = question_service.generate_question(
                    category=slot_category,
                    topic=slot_topic,
                    difficulty=session["difficulty"],
                    question_number=cursor + 1,
                    total_questions=total_main,
                    previous_questions=[q["question_text"] for q in existing_questions],
                    resume_summary=session.get("resume_summary", ""),
                    job_description=session.get("job_description", ""),
                )
            except (OllamaError, ValueError) as exc:
                st.error(f"**Failed to generate question:** {exc}")
                if st.button("↻ Retry Question Generation", type="primary"):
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
        st.session_state["main_q_cursor"] = cursor + 1
        st.session_state["current_evaluation"] = None
        st.session_state["eval_error"] = None
        st.session_state["pending_answer"] = ""
        st.session_state["answer_input_version"] = st.session_state.get("answer_input_version", 0) + 1
        st.rerun()

    # Render active interviewer question bubble
    is_follow_up = bool(current_q.get("is_follow_up"))
    q_badge = (
        f"Follow-up · Q{current_q['question_index']}"
        if is_follow_up
        else f"Question {current_q['question_index']} of {total_main}"
    )
    intro_html = (
        f'<div style="color:#94a3b8; font-size:0.9rem; font-style:italic; margin-bottom:0.45rem;">'
        f'{safe_html(current_q["interviewer_intro"])}</div>'
        if current_q.get("interviewer_intro")
        else ""
    )
    st.markdown(
        f"""
        <div class="chat-bubble-ai">
            <div class="bubble-role">
                AI Interviewer · {safe_html(q_badge)} · {safe_html(current_q['topic'])} ({safe_html(current_q['category'].upper())})
            </div>
            {intro_html}
            <div class="bubble-text">{safe_html(current_q['question_text'])}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Answer Input (locked after successful evaluation to prevent duplicate submissions)
    if current_eval is None:
        input_key = f"answer_box_{current_q['id']}_{st.session_state.get('answer_input_version', 0)}"
        answer_text = st.text_area(
            "Your Answer",
            value=st.session_state.get("pending_answer", ""),
            height=175,
            placeholder="Type your interview answer clearly. Include reasoning, trade-offs, or a concrete example...",
            max_chars=settings.max_answer_chars,
            key=input_key,
        )

        # Show non-zero evaluation error banner + retry action when prior LLM eval failed
        if st.session_state.get("eval_error"):
            st.error(
                f"**Evaluation Error (no score recorded):** {st.session_state['eval_error']}\n\n"
                "Your answer is preserved below. You can safely retry evaluation without losing your response."
            )

        btn_c1, btn_c2, _ = st.columns([1.3, 1.3, 2.0])
        with btn_c1:
            submit_label = "↻ Retry Evaluation" if st.session_state.get("eval_error") else "Submit Answer"
            submit_clicked = st.button(
                submit_label,
                type="primary",
                use_container_width=True,
                disabled=not status.is_ready,
            )
        with btn_c2:
            skip_clicked = st.button("Skip Question", use_container_width=True)

        if skip_clicked:
            db.mark_question_skipped(int(current_q["id"]))
            st.session_state["current_question"] = None
            st.session_state["current_evaluation"] = None
            st.session_state["eval_error"] = None
            st.session_state["pending_answer"] = ""
            st.rerun()

        if submit_clicked:
            cleaned = clean_text(answer_text, settings.max_answer_chars)
            if not cleaned:
                st.warning("Please enter an answer before submitting.")
            else:
                evaluated_ids = set(st.session_state.get("evaluated_question_ids", set()))
                existing_eval_q_ids = {
                    q["id"] for q in existing_questions if q.get("evaluation") is not None
                }
                if int(current_q["id"]) in (evaluated_ids | existing_eval_q_ids):
                    st.info("This question has already been evaluated. Click Next Question to continue.")
                    return

                submission_sig = hashlib.sha256(f"{current_q['id']}::{cleaned}".encode("utf-8")).hexdigest()
                st.session_state["pending_answer"] = cleaned
                db.save_candidate_answer(int(current_q["id"]), cleaned)

                with st.spinner("Evaluating your answer across all 5 criteria..."):
                    try:
                        eval_result, raw_response = evaluation_service.evaluate_answer(
                            category=current_q["category"],
                            topic=current_q["topic"],
                            difficulty=current_q["difficulty"],
                            question_text=current_q["question_text"],
                            candidate_answer=cleaned,
                        )
                    except EvaluationError as exc:
                        # Never save a silent 0 score on failure
                        st.session_state["eval_error"] = str(exc)
                        st.rerun()
                        return

                db.save_evaluation(
                    question_id=int(current_q["id"]),
                    session_id=session_id,
                    scores=eval_result.scores.model_dump(),
                    overall_score=eval_result.overall_score,
                    strengths=eval_result.strengths,
                    missing_points=eval_result.missing_points,
                    correct_explanation=eval_result.correct_explanation,
                    improved_answer=eval_result.improved_answer,
                    improvement_tips=eval_result.improvement_tips,
                    raw_response=raw_response,
                )

                evaluated_ids = set(st.session_state.get("evaluated_question_ids", set()))
                evaluated_ids.add(int(current_q["id"]))
                st.session_state["evaluated_question_ids"] = evaluated_ids
                st.session_state["current_evaluation"] = eval_result.model_dump()
                st.session_state["eval_error"] = None
                st.session_state["last_submitted_sig"] = submission_sig
                st.rerun()
    else:
        # Display submitted candidate answer + structured evaluation card
        st.markdown(
            f"""
            <div class="chat-bubble-user">
                <div class="bubble-role" style="color:#7dd3fc;">Your Answer</div>
                <div class="bubble-text" style="font-size:0.96rem;">{safe_html(st.session_state.get('pending_answer', ''))}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        _render_evaluation_card(current_eval, category=current_q["category"])

        # Derive follow-up count directly from SQLite so browser reloads cannot bypass limit
        follow_ups_used = db.get_follow_up_counts(session_id)
        parent_id = int(current_q["id"])
        can_follow_up = question_service.should_ask_follow_up(
            follow_ups_enabled=session["follow_ups_enabled"],
            current_is_follow_up=is_follow_up,
            follow_ups_used_for_question=follow_ups_used.get(parent_id, 0),
            overall_score=float(current_eval["overall_score"]),
            missing_points=current_eval.get("missing_points", []),
        )

        more_main_questions = len(main_questions_asked) < total_main
        act_cols = st.columns([1.4, 1.4, 1.2])

        if can_follow_up:
            with act_cols[0]:
                if st.button("↳ Answer Follow-up Question", type="primary", use_container_width=True):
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

        next_col = act_cols[1] if can_follow_up else act_cols[0]
        with next_col:
            if more_main_questions:
                if st.button(
                    "Next Question →",
                    type="secondary" if can_follow_up else "primary",
                    use_container_width=True,
                ):
                    st.session_state["pending_follow_up_ctx"] = None
                    st.session_state["current_question"] = None
                    st.session_state["current_evaluation"] = None
                    st.session_state["eval_error"] = None
                    st.session_state["pending_answer"] = ""
                    st.rerun()
            else:
                if st.button(
                    "✓ Complete & View Report",
                    type="primary",
                    use_container_width=True,
                ):
                    _finalize_interview(db, report_service, session_id)
                    return

    # Conversation History Drawer
    prior_turns = [q for q in existing_questions if q["id"] != current_q["id"]]
    if prior_turns:
        st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)
        with st.expander(f"Conversation History ({len(prior_turns)} earlier turn(s))"):
            for turn in prior_turns:
                tag = f"Follow-up Q{turn['question_index']}" if turn["is_follow_up"] else f"Q{turn['question_index']}"
                score_txt = (
                    f"{turn['evaluation']['overall_score']:.1f}/100"
                    if turn["evaluation"]
                    else "Skipped"
                )
                st.markdown(
                    f"**{tag} · {turn['topic']}** — `{score_txt}`\n\n"
                    f"- *Interviewer:* {turn['question_text']}\n"
                    f"- *You:* {turn['candidate_answer'] or '_No answer recorded_'}"
                )
                st.markdown("---")


def _render_evaluation_card(evaluation: dict[str, Any], category: str) -> None:
    """Display structured 5-criterion rubric evaluation and feedback."""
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
            f'<div class="score-row-head">'
            f'<span>{safe_html(labels[key])}</span>'
            f'<span style="font-weight:700; color:{bar_color};">{val:.1f} / 10</span>'
            f'</div>'
            f'<div class="score-track">'
            f'<div class="score-fill" style="width:{pct:.0f}%; background:{bar_color};"></div>'
            f'</div>'
            f'</div>'
        )

    st.markdown(
        f"""
        <div class="glass-card" style="border-color: rgba(99, 102, 241, 0.35);">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; margin-bottom:0.9rem;">
                <div>
                    <div style="font-size:0.75rem; font-weight:700; text-transform:uppercase; letter-spacing:0.08em; color:#94a3b8;">
                        AI Answer Evaluation
                    </div>
                    <div style="font-size:1.15rem; font-weight:700; color:#f8fafc;">
                        Rubric Breakdown
                    </div>
                </div>
                <div style="text-align:right;">
                    <span style="font-size:2rem; font-weight:800; color:{color}; line-height:1;">{overall:.1f}</span>
                    <span style="color:#64748b; font-size:0.95rem;"> / 100</span>
                    <div><span style="font-size:0.78rem; font-weight:700; color:{color};">{band}</span></div>
                </div>
            </div>
            {bars_html}
        </div>
        """,
        unsafe_allow_html=True,
    )

    f1, f2 = st.columns(2)
    with f1:
        st.markdown('<div class="section-title">✓ Strengths</div>', unsafe_allow_html=True)
        strengths = evaluation.get("strengths", [])
        if strengths:
            for item in strengths:
                st.markdown(f"- {item}")
        else:
            st.caption("No specific strengths noted.")

    with f2:
        st.markdown('<div class="section-title">△ Missing Points / Mistakes</div>', unsafe_allow_html=True)
        missing = evaluation.get("missing_points", [])
        if missing:
            for item in missing:
                st.markdown(f"- {item}")
        else:
            st.caption("No major gaps identified.")

    if evaluation.get("correct_explanation"):
        with st.expander("Correct Explanation", expanded=True):
            st.write(evaluation["correct_explanation"])

    if evaluation.get("improved_answer"):
        with st.expander("Improved Sample Answer", expanded=False):
            st.write(evaluation["improved_answer"])

    tips = evaluation.get("improvement_tips", [])
    if tips:
        st.markdown('<div class="section-title">Improvement Tips</div>', unsafe_allow_html=True)
        for tip in tips:
            st.markdown(f"- {tip}")


def _finalize_interview(
    db: InterviewDatabase,
    report_service: ReportService,
    session_id: int,
) -> None:
    """Compute final report, save to SQLite, and transition to Performance Report."""
    session = db.get_session_details(session_id)
    if not session:
        return

    evaluated = [q for q in session.get("questions", []) if q.get("evaluation") is not None]
    if not evaluated:
        db.abandon_session(session_id)
        st.session_state["active_session_id"] = None
        st.session_state["current_question"] = None
        st.session_state["current_evaluation"] = None
        st.info("Interview ended with no evaluated answers. No score was recorded.")
        st.session_state["current_page"] = "Dashboard"
        st.rerun()
        return

    with st.spinner("Generating your personalized performance report..."):
        report = report_service.build_report(session, use_llm_summary=True)

    db.complete_session(
        session_id=session_id,
        overall_score=report["overall_score"],
        technical_score=report["technical_score"],
        communication_score=report["communication_score"],
        report=report,
    )

    from components.state import reset_interview_state

    reset_interview_state(active_session_id=None)
    st.session_state["selected_report_session_id"] = session_id
    st.session_state["current_page"] = "Performance Report"
    st.rerun()
