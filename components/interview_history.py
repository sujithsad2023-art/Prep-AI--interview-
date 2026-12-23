"""Page 5: Interview history management, report access, and safe deletion."""

from __future__ import annotations

import streamlit as st

from database.db import InterviewDatabase
from utils.helpers import format_timestamp, safe_html
from utils.scoring import get_performance_band


def render_interview_history(db: InterviewDatabase) -> None:
    """Render the Interview History page with filtering, report links, and delete controls."""
    st.markdown(
        """
        <div class="hero-card" style="padding:1.4rem 1.8rem;">
            <span class="pill pill-blue">Local Archive</span>
            <div class="hero-title" style="font-size:1.55rem;">Interview History</div>
            <p class="hero-subtitle">
                Review past interview sessions, compare scores across difficulty levels,
                open detailed reports, or remove old records from your local SQLite database.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    f1, f2, f3 = st.columns([1.2, 1.2, 1.6])
    with f1:
        type_filter = st.selectbox("Interview Type", ["All", "Technical", "HR", "Mixed"])
    with f2:
        status_filter = st.selectbox("Status", ["All", "completed", "in_progress", "abandoned"])
    with f3:
        st.markdown("<div style='height:1.75rem;'></div>", unsafe_allow_html=True)
        if st.button("Clear All History", use_container_width=True):
            st.session_state["confirm_clear_all"] = True

    if st.session_state.get("confirm_clear_all"):
        st.warning("This will permanently delete **all** interview sessions, answers, and reports from SQLite.")
        c_yes, c_no, _ = st.columns([1.1, 1.1, 2.5])
        with c_yes:
            if st.button("Yes, Delete All", type="primary", use_container_width=True):
                deleted = db.delete_all_sessions()
                st.session_state["confirm_clear_all"] = False
                st.session_state["active_session_id"] = None
                st.session_state["selected_report_session_id"] = None
                st.success(f"Deleted {deleted} session(s).")
                st.rerun()
        with c_no:
            if st.button("Cancel", use_container_width=True):
                st.session_state["confirm_clear_all"] = False
                st.rerun()

    sessions = db.list_sessions(limit=100, interview_type=type_filter, status=status_filter)
    if not sessions:
        st.info("No interview sessions match the selected filters.")
        return

    st.caption(f"Showing {len(sessions)} session(s).")
    st.markdown("<div style='height:0.3rem;'></div>", unsafe_allow_html=True)

    for session in sessions:
        sid = session["id"]
        score = session["overall_score"]
        topics_text = ", ".join(session.get("topics", [])[:4]) or session["interview_type"]
        if len(session.get("topics", [])) > 4:
            topics_text += f" +{len(session['topics']) - 4} more"

        if session["status"] == "completed" and score is not None:
            band, color = get_performance_band(score)
            score_html = (
                f'<div style="font-size:1.45rem;font-weight:800;color:{color};line-height:1.1;">{score:.1f}</div>'
                f'<div style="font-size:0.75rem;color:{color};font-weight:600;">{band}</div>'
            )
        else:
            status_label = session["status"].replace("_", " ").title()
            score_html = f'<span class="pill pill-amber">{safe_html(status_label)}</span>'

        col_meta, col_score, col_act1, col_act2 = st.columns([3.0, 1.0, 1.0, 0.7])
        with col_meta:
            st.markdown(
                f"""
                <div class="glass-card" style="padding:0.9rem 1.15rem; margin-bottom:0.55rem;">
                    <div>
                        <span class="pill pill-indigo">{safe_html(session['interview_type'])}</span>
                        <span class="pill pill-purple">{safe_html(session['difficulty'])}</span>
                        <strong style="color:#f8fafc; margin-left:0.25rem;">Session #{sid}</strong>
                    </div>
                    <div style="color:#cbd5e1; font-size:0.86rem; margin-top:0.3rem;">
                        {safe_html(topics_text)}
                    </div>
                    <div style="color:#64748b; font-size:0.78rem; margin-top:0.2rem;">
                        {format_timestamp(session['created_at'])} · {session['answered_count']} / {session['question_count']} answered
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with col_score:
            st.markdown(
                f"<div style='text-align:center; padding-top:1.1rem;'>{score_html}</div>",
                unsafe_allow_html=True,
            )
        with col_act1:
            st.markdown("<div style='height:0.85rem;'></div>", unsafe_allow_html=True)
            if session["status"] == "completed":
                if st.button("View Report", key=f"hist_rep_{sid}", type="primary", use_container_width=True):
                    st.session_state["selected_report_session_id"] = sid
                    st.session_state["current_page"] = "Performance Report"
                    st.rerun()
            elif session["status"] == "in_progress":
                if st.button("Resume", key=f"hist_res_{sid}", type="primary", use_container_width=True):
                    from components.state import reset_interview_state

                    reset_interview_state(active_session_id=sid)
                    st.session_state["current_page"] = "Interview Room"
                    st.rerun()
        with col_act2:
            st.markdown("<div style='height:0.85rem;'></div>", unsafe_allow_html=True)
            if st.button("🗑", key=f"hist_del_{sid}", help=f"Delete session #{sid}", use_container_width=True):
                db.delete_session(sid)
                if st.session_state.get("active_session_id") == sid:
                    from components.state import reset_interview_state

                    reset_interview_state(active_session_id=None)
                if st.session_state.get("selected_report_session_id") == sid:
                    st.session_state["selected_report_session_id"] = None
                st.toast(f"Deleted session #{sid}.")
                st.rerun()
