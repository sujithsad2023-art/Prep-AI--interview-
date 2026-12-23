"""Page 4: Comprehensive interview performance report with Plotly visualizations."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

from config import EVALUATION_CRITERIA
from database.db import InterviewDatabase
from services.report_service import ReportService
from utils.helpers import format_timestamp, safe_html
from utils.scoring import (
    get_criterion_color,
    get_labels_for_category,
    get_performance_band,
)


def render_performance_report(db: InterviewDatabase, report_service: ReportService) -> None:
    """Render the Performance Report page for the selected completed session."""
    completed_sessions = db.list_sessions(limit=50, status="completed")
    if not completed_sessions:
        st.markdown(
            """
            <div class="glass-card" style="text-align:center; padding:3rem 1.5rem;">
                <div style="font-size:1.3rem; font-weight:800; color:#f8fafc; margin-bottom:0.45rem;">
                    No Performance Reports Yet
                </div>
                <div style="color:#94a3b8; font-size:0.95rem;">
                    Complete an interview session to view detailed analytics, charts, and recommendations.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        if st.button("▶ Start New Interview", type="primary"):
            st.session_state["current_page"] = "Interview Setup"
            st.rerun()
        return

    # Session selector dropdown
    session_ids = [s["id"] for s in completed_sessions]
    selected_id = st.session_state.get("selected_report_session_id")
    if selected_id not in session_ids:
        selected_id = session_ids[0]

    label_map = {
        s["id"]: (
            f"Session #{s['id']} — {s['interview_type']} ({s['difficulty']}) "
            f"· {(s['overall_score'] or 0):.1f}/100 · {format_timestamp(s['completed_at'] or s['created_at'])}"
        )
        for s in completed_sessions
    }
    chosen_id = st.selectbox(
        "Select Interview Report",
        options=session_ids,
        index=session_ids.index(selected_id),
        format_func=lambda sid: label_map[sid],
    )
    st.session_state["selected_report_session_id"] = chosen_id

    session = db.get_session_details(chosen_id)
    if not session:
        st.error("Could not load session details.")
        return

    report = session.get("report") or report_service.build_report(session, use_llm_summary=False)
    overall = float(report.get("overall_score", session.get("overall_score") or 0.0))
    tech_score = float(report.get("technical_score", session.get("technical_score") or 0.0))
    comm_score = float(report.get("communication_score", session.get("communication_score") or 0.0))
    band, band_color = get_performance_band(overall)

    # Top Hero Summary
    st.markdown(
        f"""
        <div class="hero-card">
            <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:1rem;">
                <div style="max-width:680px;">
                    <span class="pill pill-indigo">{safe_html(session['interview_type'])}</span>
                    <span class="pill pill-purple">{safe_html(session['difficulty'])}</span>
                    <span class="pill pill-blue">Session #{session['id']}</span>
                    <div class="hero-title" style="font-size:1.65rem;">Performance Report · {band}</div>
                    <p class="hero-subtitle">{safe_html(report.get('executive_summary', ''))}</p>
                </div>
                <div style="text-align:right; min-width:140px;">
                    <div style="font-size:0.75rem; text-transform:uppercase; letter-spacing:0.08em; color:#94a3b8;">Overall Score</div>
                    <div style="font-size:3rem; font-weight:800; color:{band_color}; line-height:1.05;">{overall:.1f}</div>
                    <div style="color:#64748b; font-size:0.9rem;">out of 100</div>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Export actions
    ex1, ex2, ex3, _ = st.columns([1.1, 1.1, 1.2, 1.6])
    with ex1:
        st.download_button(
            "↓ Download Markdown",
            data=report_service.export_markdown(session),
            file_name=f"interview_report_session_{session['id']}.md",
            mime="text/markdown",
            use_container_width=True,
        )
    with ex2:
        st.download_button(
            "↓ Download JSON",
            data=report_service.export_json(session),
            file_name=f"interview_report_session_{session['id']}.json",
            mime="application/json",
            use_container_width=True,
        )
    with ex3:
        if st.button("▶ Practice Again", type="primary", use_container_width=True):
            st.session_state["current_page"] = "Interview Setup"
            st.rerun()

    st.markdown("<div style='height:0.6rem;'></div>", unsafe_allow_html=True)

    # Score KPIs
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Overall Score</div>
                <div class="kpi-value" style="color:{band_color};">{overall:.1f}</div>
                <div class="kpi-sub">{band}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with m2:
        tech_label = "Depth / Self-Awareness" if session["interview_type"] == "HR" else "Technical Knowledge"
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">{tech_label}</div>
                <div class="kpi-value" style="color:#60a5fa;">{tech_score:.1f}</div>
                <div class="kpi-sub">Normalized / 100</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with m3:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Communication Score</div>
                <div class="kpi-value" style="color:#c4b5fd;">{comm_score:.1f}</div>
                <div class="kpi-sub">Clarity &amp; articulation</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with m4:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Questions Evaluated</div>
                <div class="kpi-value">{report.get('questions_evaluated', 0)}</div>
                <div class="kpi-sub">{format_timestamp(session.get('completed_at') or session['created_at'])}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:0.9rem;'></div>", unsafe_allow_html=True)

    # Plotly Charts Row
    c_radar, c_bar = st.columns([1.0, 1.25])
    criteria_avg = report.get("criteria_averages", {})
    category_for_labels = "hr" if session["interview_type"] == "HR" else "technical"
    labels = get_labels_for_category(category_for_labels)

    with c_radar:
        st.markdown('<div class="section-title">Competency Radar (0–10)</div>', unsafe_allow_html=True)
        radar_labels = [labels[c] for c in EVALUATION_CRITERIA]
        radar_values = [float(criteria_avg.get(c, 0.0)) for c in EVALUATION_CRITERIA]
        # Close radar polygon loop
        radar_fig = go.Figure()
        radar_fig.add_trace(
            go.Scatterpolar(
                r=radar_values + [radar_values[0]],
                theta=radar_labels + [radar_labels[0]],
                fill="toself",
                fillcolor="rgba(139, 92, 246, 0.25)",
                line=dict(color="#8b5cf6", width=2.5),
                marker=dict(color="#38bdf8", size=7),
                hovertemplate="%{theta}: <b>%{r:.1f}/10</b><extra></extra>",
            )
        )
        radar_fig.update_layout(
            polar=dict(
                bgcolor="rgba(0,0,0,0)",
                radialaxis=dict(visible=True, range=[0, 10], gridcolor="rgba(148,163,184,0.18)", tickfont=dict(color="#94a3b8", size=10)),
                angularaxis=dict(gridcolor="rgba(148,163,184,0.14)", tickfont=dict(color="#cbd5e1", size=11)),
            ),
            paper_bgcolor="rgba(15, 23, 46, 0.65)",
            font=dict(color="#cbd5e1", family="Inter, sans-serif"),
            margin=dict(l=48, r=48, t=28, b=28),
            height=330,
            showlegend=False,
        )
        st.plotly_chart(radar_fig, width="stretch")

    with c_bar:
        st.markdown('<div class="section-title">Question-by-Question Scores</div>', unsafe_allow_html=True)
        eval_qs = [q for q in session.get("questions", []) if q.get("evaluation") is not None]
        if eval_qs:
            q_labels = [
                f"F-up Q{q['question_index']}" if q["is_follow_up"] else f"Q{q['question_index']}"
                for q in eval_qs
            ]
            q_scores = [float(q["evaluation"]["overall_score"]) for q in eval_qs]
            q_colors = [get_performance_band(s)[1] for s in q_scores]
            q_topics = [q["topic"] for q in eval_qs]

            bar_fig = go.Figure(
                data=[
                    go.Bar(
                        x=q_labels,
                        y=q_scores,
                        marker=dict(color=q_colors, line=dict(width=0)),
                        text=[f"{s:.0f}" for s in q_scores],
                        textposition="outside",
                        textfont=dict(color="#e2e8f0"),
                        customdata=q_topics,
                        hovertemplate="<b>%{x}</b> (%{customdata})<br>Score: %{y:.1f}/100<extra></extra>",
                    )
                ]
            )
            bar_fig.update_layout(
                paper_bgcolor="rgba(15, 23, 46, 0.65)",
                plot_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#cbd5e1", family="Inter, sans-serif"),
                margin=dict(l=20, r=20, t=28, b=28),
                height=330,
                yaxis=dict(range=[0, 112], gridcolor="rgba(148,163,184,0.12)", title="Score / 100"),
                xaxis=dict(gridcolor="rgba(0,0,0,0)"),
            )
            st.plotly_chart(bar_fig, width="stretch")

    # Topic breakdown chart when multiple topics exist
    topic_breakdown: dict[str, float] = report.get("topic_breakdown", {})
    if len(topic_breakdown) > 1:
        st.markdown('<div class="section-title">Topic Breakdown</div>', unsafe_allow_html=True)
        topics_sorted = sorted(topic_breakdown.items(), key=lambda kv: kv[1])
        t_fig = go.Figure(
            data=[
                go.Bar(
                    x=[v for _, v in topics_sorted],
                    y=[k for k, _ in topics_sorted],
                    orientation="h",
                    marker=dict(color=[get_performance_band(v)[1] for _, v in topics_sorted]),
                    text=[f"{v:.1f}/100" for _, v in topics_sorted],
                    textposition="inside",
                    hovertemplate="<b>%{y}</b>: %{x:.1f}/100<extra></extra>",
                )
            ]
        )
        t_fig.update_layout(
            paper_bgcolor="rgba(15, 23, 46, 0.65)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(color="#cbd5e1", family="Inter, sans-serif"),
            margin=dict(l=20, r=20, t=18, b=18),
            height=max(200, len(topics_sorted) * 44 + 60),
            xaxis=dict(range=[0, 105], gridcolor="rgba(148,163,184,0.12)"),
        )
        st.plotly_chart(t_fig, width="stretch")

    # Insights Grid
    col_s, col_w = st.columns(2)
    with col_s:
        items_html = "".join(f"<li>{safe_html(item)}</li>" for item in report.get("strong_areas", []))
        st.markdown(
            f"""
            <div class="glass-card" style="border-color:rgba(52,211,153,0.32); height:100%;">
                <div style="font-weight:700; color:#6ee7b7; margin-bottom:0.55rem;">✓ Strong Areas</div>
                <ul style="margin:0; padding-left:1.2rem; line-height:1.65;">{items_html or '<li>No strong areas recorded yet.</li>'}</ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col_w:
        items_html = "".join(f"<li>{safe_html(item)}</li>" for item in report.get("weak_areas", []))
        st.markdown(
            f"""
            <div class="glass-card" style="border-color:rgba(248,113,113,0.32); height:100%;">
                <div style="font-weight:700; color:#fca5a5; margin-bottom:0.55rem;">△ Weak Areas to Improve</div>
                <ul style="margin:0; padding-left:1.2rem; line-height:1.65;">{items_html or '<li>No weak areas recorded yet.</li>'}</ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    col_i, col_r = st.columns(2)
    with col_i:
        items_html = "".join(f"<li>{safe_html(item)}</li>" for item in report.get("suggested_improvements", []))
        st.markdown(
            f"""
            <div class="glass-card" style="height:100%;">
                <div style="font-weight:700; color:#7dd3fc; margin-bottom:0.55rem;">✦ Suggested Improvements</div>
                <ul style="margin:0; padding-left:1.2rem; line-height:1.65;">{items_html}</ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with col_r:
        items_html = "".join(f"<li>{safe_html(item)}</li>" for item in report.get("learning_recommendations", []))
        st.markdown(
            f"""
            <div class="glass-card" style="height:100%;">
                <div style="font-weight:700; color:#c4b5fd; margin-bottom:0.55rem;">◈ Personalized Learning Recommendations</div>
                <ul style="margin:0; padding-left:1.2rem; line-height:1.65;">{items_html}</ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Detailed Question-wise Evaluation Review
    st.markdown('<div class="section-title">Detailed Question-wise Review</div>', unsafe_allow_html=True)
    for q in session.get("questions", []):
        ev = q.get("evaluation")
        title_tag = f"Follow-up Q{q['question_index']}" if q["is_follow_up"] else f"Question {q['question_index']}"
        score_str = f"{ev['overall_score']:.1f}/100" if ev else "Unanswered / Skipped"
        with st.expander(f"{title_tag} · {q['topic']} ({q['category'].upper()}) — {score_str}"):
            st.markdown(f"**Question:** {q['question_text']}")
            st.markdown(f"**Your Answer:** {q['candidate_answer'] or '_Not answered_'}")
            if ev:
                c_labels = get_labels_for_category(q["category"])
                score_cols = st.columns(5)
                for col, key in zip(score_cols, EVALUATION_CRITERIA):
                    val = float(ev["scores"].get(key, 0.0))
                    color = get_criterion_color(val)
                    col.markdown(
                        f"<div style='background:rgba(15,23,46,0.7);padding:0.55rem;border-radius:10px;text-align:center;"
                        f"border:1px solid rgba(148,163,184,0.14);'>"
                        f"<div style='font-size:0.7rem;color:#94a3b8;'>{safe_html(c_labels[key])}</div>"
                        f"<div style='font-size:1.15rem;font-weight:800;color:{color};'>{val:.1f}/10</div>"
                        f"</div>",
                        unsafe_allow_html=True,
                    )
                if ev.get("strengths"):
                    st.markdown("**Strengths:** " + " · ".join(ev["strengths"]))
                if ev.get("missing_points"):
                    st.markdown("**Missing Points:** " + " · ".join(ev["missing_points"]))
                if ev.get("correct_explanation"):
                    st.markdown(f"**Correct Explanation:** {ev['correct_explanation']}")
                if ev.get("improved_answer"):
                    st.markdown(f"**Improved Sample Answer:** {ev['improved_answer']}")
                if ev.get("improvement_tips"):
                    st.markdown("**Tips:** " + " · ".join(ev["improvement_tips"]))
