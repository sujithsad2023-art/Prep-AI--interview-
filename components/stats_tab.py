"""Tab 3 — Stats: Consolidated Analytics, Clarity/Confidence Trends, Reports & History."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.state import reset_interview_state
from components.theme import get_active_theme, get_plotly_layout
from config import EVALUATION_CRITERIA
from database.db import InterviewDatabase
from services.report_service import ReportService
from utils.helpers import format_short_date, format_timestamp, safe_html, validate_safe_markdown
from utils.scoring import (
    get_criterion_color,
    get_labels_for_category,
    get_performance_band,
)


def render_stats_tab(db: InterviewDatabase, report_service: ReportService) -> None:
    """Render consolidated Stats tab containing Overview, Detailed Report & History."""
    st.markdown(
        """
        <div class="page-enter" style="margin-bottom:0.85rem;">
            <h2 style="margin:0 0 0.25rem 0;font-size:1.5rem;font-weight:800;">Stats &amp; Performance</h2>
            <p style="margin:0;color:var(--text-secondary);font-size:0.9rem;">
                Track overall readiness, communication, clarity, confidence trends, and full interview reports.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    subviews = ["Overview & Trends", "Detailed Report", "History Archive"]
    default_view = st.session_state.get("stats_subview", "Overview & Trends")
    if default_view not in subviews:
        default_view = "Overview & Trends"

    selected = st.segmented_control(
        "Section",
        options=subviews,
        default=default_view,
        label_visibility="collapsed",
        key="stats_subview_ctrl",
    )
    if selected and selected != default_view:
        st.session_state["stats_subview"] = selected
    active_view = selected or default_view

    if active_view == "Overview & Trends":
        _render_overview(db)
    elif active_view == "Detailed Report":
        _render_detailed_report(db, report_service)
    else:
        _render_history_archive(db)


def _render_overview(db: InterviewDatabase) -> None:
    theme = get_active_theme()
    stats = db.get_dashboard_stats()
    trend = db.get_score_trend(limit=20)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(
            f'<div class="kpi-card"><div class="kpi-label">Total Interviews</div>'
            f'<div class="kpi-value">{stats["total_all_sessions"]}</div>'
            f'<div class="kpi-sub">{stats["total_interviews"]} completed</div></div>',
            unsafe_allow_html=True,
        )
    with k2:
        avg_v = f'{stats["avg_score"]:.1f}' if stats["total_interviews"] > 0 else "—"
        st.markdown(
            f'<div class="kpi-card"><div class="kpi-label">Average Score</div>'
            f'<div class="kpi-value" style="color:var(--accent);">{avg_v}</div>'
            f'<div class="kpi-sub">Normalized / 100</div></div>',
            unsafe_allow_html=True,
        )
    with k3:
        st.markdown(
            f'<div class="kpi-card"><div class="kpi-label">Technical / Depth</div>'
            f'<div class="kpi-value">{stats["avg_technical"]:.1f}</div>'
            f'<div class="kpi-sub">{stats["total_questions_evaluated"]} answers scored</div></div>',
            unsafe_allow_html=True,
        )
    with k4:
        st.markdown(
            f'<div class="kpi-card"><div class="kpi-label">Communication</div>'
            f'<div class="kpi-value">{stats["avg_communication"]:.1f}</div>'
            f'<div class="kpi-sub">Clarity {stats["avg_clarity"]:.0f} · Confidence {stats["avg_confidence"]:.0f}</div></div>',
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:0.7rem;'></div>", unsafe_allow_html=True)

    if not trend:
        st.info("Complete at least one interview to unlock performance, clarity, and confidence trend charts.")
        return

    df = pd.DataFrame(trend)
    df["label"] = [
        f"#{r['id']} ({format_short_date(r['completed_at'] or r['created_at'])})"
        for _, r in df.iterrows()
    ]

    c1, c2 = st.columns(2)
    with c1:
        st.markdown('<div class="section-title">Overall, Technical &amp; Communication</div>', unsafe_allow_html=True)
        fig = go.Figure()
        fig.add_trace(
            go.Scatter(x=df["label"], y=df["overall_score"], name="Overall", mode="lines+markers", line=dict(color="#7775E8", width=3, shape="spline"))
        )
        fig.add_trace(
            go.Scatter(x=df["label"], y=df["technical_score"], name="Technical", mode="lines", line=dict(color="#38BDF8", width=2, dash="dot"))
        )
        fig.add_trace(
            go.Scatter(x=df["label"], y=df["communication_score"], name="Communication", mode="lines", line=dict(color="#10B981", width=2))
        )
        layout = get_plotly_layout(theme, height=295)
        layout["yaxis"]["range"] = [0, 105]
        fig.update_layout(**layout)
        st.plotly_chart(fig, width="stretch")

    with c2:
        st.markdown('<div class="section-title">Clarity &amp; Confidence Proxy Trends</div>', unsafe_allow_html=True)
        fig2 = go.Figure()
        fig2.add_trace(
            go.Scatter(
                x=df["label"],
                y=df["clarity_score"].fillna(0),
                name="Clarity",
                mode="lines+markers",
                line=dict(color="#F59E0B", width=2.5, shape="spline"),
                fill="tozeroy",
                fillcolor="rgba(245, 158, 11, 0.08)",
            )
        )
        fig2.add_trace(
            go.Scatter(
                x=df["label"],
                y=df["confidence_score"].fillna(0),
                name="Confidence (Rubric)",
                mode="lines+markers",
                line=dict(color="#EC4899", width=2.5, shape="spline"),
            )
        )
        layout2 = get_plotly_layout(theme, height=295)
        layout2["yaxis"]["range"] = [0, 105]
        fig2.update_layout(**layout2)
        st.plotly_chart(fig2, width="stretch")

    st.caption(
        "Confidence proxy is derived from your rubric scores (Communication 40%, Clarity 35%, Relevance 25%)."
    )


def _render_detailed_report(db: InterviewDatabase, report_service: ReportService) -> None:
    theme = get_active_theme()
    completed = db.list_sessions(limit=200, status="completed")
    if not completed:
        st.info("No completed interviews yet. Finish an interview to inspect detailed reports.")
        return

    ids = [s["id"] for s in completed]
    selected_id = st.session_state.get("selected_report_session_id")
    if selected_id not in ids:
        selected_id = ids[0]

    label_map = {
        s["id"]: f"Session #{s['id']} — {s['interview_type']} ({s['difficulty']}) · {(s['overall_score'] or 0):.1f}/100 · {format_timestamp(s['completed_at'] or s['created_at'])}"
        for s in completed
    }
    chosen_id = st.selectbox(
        "Select Interview Report",
        options=ids,
        index=ids.index(selected_id),
        format_func=lambda sid: label_map[sid],
    )
    st.session_state["selected_report_session_id"] = chosen_id

    session = db.get_session_details(chosen_id)
    if not session:
        st.error("Unable to load report details.")
        return

    report = session.get("report") or report_service.build_report(session, use_llm_summary=False)
    overall = float(report.get("overall_score", session.get("overall_score") or 0.0))
    tech = float(report.get("technical_score", session.get("technical_score") or 0.0))
    comm = float(report.get("communication_score", session.get("communication_score") or 0.0))
    band, color = get_performance_band(overall)

    st.markdown(
        f"""
        <div class="ui-card" style="padding:1.45rem 1.65rem;">
            <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:1rem;">
                <div style="max-width:650px;">
                    <span class="pill pill-accent">{safe_html(session['interview_type'])}</span>
                    <span class="pill pill-blue">{safe_html(session['difficulty'])}</span>
                    <h3 style="margin:0.4rem 0 0.35rem 0;">Session #{session['id']} · {band}</h3>
                    <p style="margin:0;color:var(--text-secondary);line-height:1.55;">
                        {safe_html(report.get('executive_summary', ''))}
                    </p>
                </div>
                <div style="text-align:right;">
                    <div class="kpi-label" style="margin-bottom:0.1rem;">Overall Score</div>
                    <div style="font-size:2.75rem;font-weight:800;color:{color};line-height:1;">{overall:.1f}</div>
                    <div style="font-size:0.8rem;color:var(--text-tertiary);">Tech {tech:.1f} · Comm {comm:.1f}</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    ex1, ex2, _ = st.columns([1.15, 1.15, 2.5])
    with ex1:
        st.download_button(
            "Download Markdown",
            data=report_service.export_markdown(session),
            file_name=f"prepai_report_{session['id']}.md",
            mime="text/markdown",
            width="stretch",
        )
    with ex2:
        st.download_button(
            "Download JSON",
            data=report_service.export_json(session),
            file_name=f"prepai_report_{session['id']}.json",
            mime="application/json",
            width="stretch",
        )

    c_radar, c_bar = st.columns([1.0, 1.25])
    criteria_avg = report.get("criteria_averages", {})
    labels = get_labels_for_category("hr" if session["interview_type"] == "HR" else "technical")

    with c_radar:
        st.markdown('<div class="section-title">Competency Radar (0–10)</div>', unsafe_allow_html=True)
        r_labels = [labels[c] for c in EVALUATION_CRITERIA]
        r_vals = [float(criteria_avg.get(c, 0.0)) for c in EVALUATION_CRITERIA]
        radar = go.Figure(
            go.Scatterpolar(
                r=r_vals + [r_vals[0]],
                theta=r_labels + [r_labels[0]],
                fill="toself",
                fillcolor="rgba(119, 117, 232, 0.22)",
                line=dict(color="#7775E8", width=2.5),
            )
        )
        is_light = theme == "light"
        radar.update_layout(
            polar=dict(
                bgcolor="rgba(0,0,0,0)",
                radialaxis=dict(range=[0, 10], gridcolor="rgba(115,120,139,0.2)", tickfont=dict(color="#73788B" if is_light else "#94a3b8", size=10)),
                angularaxis=dict(gridcolor="rgba(115,120,139,0.16)", tickfont=dict(color="#202334" if is_light else "#cbd5e1", size=11)),
            ),
            paper_bgcolor="rgba(0,0,0,0)",
            height=310,
            margin=dict(l=46, r=46, t=22, b=22),
            showlegend=False,
        )
        st.plotly_chart(radar, width="stretch")

    with c_bar:
        st.markdown('<div class="section-title">Question Scores</div>', unsafe_allow_html=True)
        eval_qs = [q for q in session.get("questions", []) if q.get("evaluation") is not None]
        if eval_qs:
            bar = go.Figure(
                go.Bar(
                    x=[f"F{q['question_index']}" if q["is_follow_up"] else f"Q{q['question_index']}" for q in eval_qs],
                    y=[float(q["evaluation"]["overall_score"]) for q in eval_qs],
                    marker=dict(color=[get_performance_band(q["evaluation"]["overall_score"])[1] for q in eval_qs]),
                    text=[f"{q['evaluation']['overall_score']:.0f}" for q in eval_qs],
                    textposition="outside",
                )
            )
            b_layout = get_plotly_layout(theme, height=310)
            b_layout["yaxis"]["range"] = [0, 112]
            bar.update_layout(**b_layout)
            st.plotly_chart(bar, width="stretch")

    col_s, col_w = st.columns(2)
    with col_s:
        s_items = "".join(f"<li>{safe_html(x)}</li>" for x in report.get("strong_areas", []))
        st.markdown(f'<div class="ui-card"><strong style="color:#10B981;">Strengths</strong><ul style="margin:0.4rem 0 0 1.1rem;">{s_items}</ul></div>', unsafe_allow_html=True)
    with col_w:
        w_items = "".join(f"<li>{safe_html(x)}</li>" for x in report.get("weak_areas", []))
        st.markdown(f'<div class="ui-card"><strong style="color:#EF4444;">Weak Areas</strong><ul style="margin:0.4rem 0 0 1.1rem;">{w_items}</ul></div>', unsafe_allow_html=True)

    col_i, col_r = st.columns(2)
    with col_i:
        i_items = "".join(f"<li>{safe_html(x)}</li>" for x in report.get("suggested_improvements", []))
        st.markdown(f'<div class="ui-card"><strong style="color:var(--accent);">Suggested Improvements</strong><ul style="margin:0.4rem 0 0 1.1rem;">{i_items}</ul></div>', unsafe_allow_html=True)
    with col_r:
        r_items = "".join(f"<li>{safe_html(x)}</li>" for x in report.get("learning_recommendations", []))
        st.markdown(f'<div class="ui-card"><strong style="color:var(--accent);">Learning Recommendations</strong><ul style="margin:0.4rem 0 0 1.1rem;">{r_items}</ul></div>', unsafe_allow_html=True)

    st.markdown('<div class="section-title">Question-by-Question Review</div>', unsafe_allow_html=True)
    for q in session.get("questions", []):
        ev = q.get("evaluation")
        tag = f"Follow-up Q{q['question_index']}" if q["is_follow_up"] else f"Question {q['question_index']}"
        if ev:
            status_str = f"{ev['overall_score']:.1f}/100"
        elif q.get("is_skipped"):
            status_str = "Skipped"
        else:
            status_str = "Unanswered"
        modality = q.get("answer_modality", "text").replace("_", " ").title()
        with st.expander(f"{tag} · {q['topic']} — {status_str}"):
            st.markdown(f"**Question:** {validate_safe_markdown(q['question_text'])}")
            st.markdown(f"**Your Answer ({modality}):** {validate_safe_markdown(q['candidate_answer'] or '_No answer_')}")
            if ev:
                cols = st.columns(5)
                c_labels = get_labels_for_category(q["category"])
                for col, key in zip(cols, EVALUATION_CRITERIA):
                    val = float(ev["scores"].get(key, 0.0))
                    col.markdown(
                        f"<div class='ui-card' style='padding:0.5rem;text-align:center;margin:0.35rem 0;'>"
                        f"<div style='font-size:0.68rem;color:var(--text-secondary);'>{safe_html(c_labels[key])}</div>"
                        f"<div style='font-weight:800;color:{get_criterion_color(val)};'>{val:.1f}/10</div></div>",
                        unsafe_allow_html=True,
                    )
                if ev.get("correct_explanation"):
                    st.markdown(f"**Explanation:** {validate_safe_markdown(ev['correct_explanation'])}")
                if ev.get("improved_answer"):
                    st.markdown(f"**Improved Answer:** {validate_safe_markdown(ev['improved_answer'])}")


def _render_history_archive(db: InterviewDatabase) -> None:
    f1, f2, f3 = st.columns([1.2, 1.2, 1.4])
    with f1:
        t_filter = st.selectbox("Type", ["All", "Technical", "HR", "Mixed"], key="stats_hist_type")
    with f2:
        s_filter = st.selectbox("Status", ["All", "completed", "in_progress", "abandoned"], key="stats_hist_status")
    with f3:
        st.markdown("<div style='height:1.65rem;'></div>", unsafe_allow_html=True)
        if st.button("Clear All History", width="stretch"):
            st.session_state["confirm_clear_all"] = True

    if st.session_state.get("confirm_clear_all"):
        st.warning("This permanently deletes all saved interview sessions, answers, and reports.")
        cy, cn, _ = st.columns([1.1, 1.1, 2.4])
        with cy:
            if st.button("Confirm Delete All", type="primary", width="stretch"):
                db.delete_all_sessions()
                reset_interview_state(active_session_id=None)
                st.session_state["selected_report_session_id"] = None
                st.session_state["confirm_clear_all"] = False
                st.rerun()
        with cn:
            if st.button("Cancel", width="stretch"):
                st.session_state["confirm_clear_all"] = False
                st.rerun()

    sessions = db.list_sessions(limit=150, interview_type=t_filter, status=s_filter)
    if not sessions:
        st.info("No sessions match these filters.")
        return

    for s in sessions:
        sid = s["id"]
        score = s["overall_score"]
        topics = ", ".join(s.get("topics", [])[:3]) or s["interview_type"]
        if s["status"] == "completed" and score is not None:
            band, color = get_performance_band(score)
            score_html = f'<strong style="font-size:1.2rem;color:{color};">{score:.1f}</strong><div style="font-size:0.72rem;color:{color};">{band}</div>'
        else:
            score_html = f'<span class="pill pill-amber">{safe_html(s["status"].replace("_", " ").title())}</span>'

        cm, cs, ca, cd = st.columns([3.0, 0.9, 1.0, 0.65])
        with cm:
            st.markdown(
                f"""
                <div class="ui-card" style="padding:0.85rem 1.05rem;margin-bottom:0.45rem;">
                    <span class="pill pill-accent">{safe_html(s['interview_type'])}</span>
                    <span class="pill pill-blue">{safe_html(s['difficulty'])}</span>
                    <strong>Session #{sid}</strong>
                    <div style="font-size:0.82rem;color:var(--text-secondary);margin-top:0.2rem;">
                        {safe_html(topics)} · {format_timestamp(s['created_at'])} · {s['answered_count']}/{s['question_count']} scored
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with cs:
            st.markdown(f"<div style='text-align:center;padding-top:0.9rem;'>{score_html}</div>", unsafe_allow_html=True)
        with ca:
            st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)
            if s["status"] == "completed":
                if st.button("Report", key=f"st_rep_{sid}", type="primary", width="stretch"):
                    st.session_state["selected_report_session_id"] = sid
                    st.session_state["stats_subview"] = "Detailed Report"
                    st.rerun()
            elif s["status"] == "in_progress":
                if st.button("Resume", key=f"st_res_{sid}", type="primary", width="stretch"):
                    reset_interview_state(active_session_id=sid)
                    st.session_state["interview_stage"] = "room"
                    st.session_state["current_tab"] = "Interview"
                    st.rerun()
        with cd:
            st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)
            if st.button("Del", key=f"st_del_{sid}", width="stretch", help=f"Delete session #{sid}"):
                db.delete_session(sid)
                if st.session_state.get("active_session_id") == sid:
                    reset_interview_state(active_session_id=None)
                if st.session_state.get("selected_report_session_id") == sid:
                    st.session_state["selected_report_session_id"] = None
                st.toast(f"Deleted session #{sid}.")
                st.rerun()
