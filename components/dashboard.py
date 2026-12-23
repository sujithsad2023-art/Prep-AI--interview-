"""Page 1: Executive dashboard with KPIs, trend chart, and recent interview history."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from database.db import InterviewDatabase
from services.ollama_service import OllamaStatus
from utils.helpers import format_short_date, format_timestamp, safe_html
from utils.scoring import get_performance_band


def render_dashboard(db: InterviewDatabase, status: OllamaStatus) -> None:
    """Render the Dashboard landing page."""
    stats = db.get_dashboard_stats()
    recent_sessions = db.list_sessions(limit=6)
    trend = db.get_score_trend(limit=15)

    # Hero Banner
    st.markdown(
        """
        <div class="hero-card">
            <span class="pill pill-indigo">AI Interview Coach</span>
            <span class="pill pill-blue">100% Local · Qwen2.5:3b</span>
            <div class="hero-title">Welcome back to PrepAI Studio</div>
            <p class="hero-subtitle">
                Practice realistic technical, HR, and mixed interviews with instant rubric-based
                evaluations, targeted follow-ups, and actionable performance reports saved locally.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if not status.is_ready:
        st.warning(f"**Ollama setup required:** {status.error_message} {status.instructions}")

    # Primary CTA Row
    cta_col1, cta_col2, _ = st.columns([1.3, 1.1, 2.2])
    with cta_col1:
        if st.button("▶ Start New Interview", type="primary", use_container_width=True):
            st.session_state["current_page"] = "Interview Setup"
            st.rerun()
    with cta_col2:
        if st.button("View Full History", use_container_width=True):
            st.session_state["current_page"] = "Interview History"
            st.rerun()

    st.markdown("<div style='height:0.9rem;'></div>", unsafe_allow_html=True)

    # KPI Cards
    avg_band, avg_color = get_performance_band(stats["avg_score"])
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Interviews Completed</div>
                <div class="kpi-value">{stats['total_interviews']}</div>
                <div class="kpi-sub">{stats['total_questions_evaluated']} answers evaluated</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k2:
        avg_display = f"{stats['avg_score']:.1f}" if stats["total_interviews"] > 0 else "—"
        sub_text = f'<span style="color:{avg_color};">{avg_band}</span>' if stats["total_interviews"] > 0 else "No completed sessions"
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Average Score</div>
                <div class="kpi-value">{avg_display}<span style="font-size:1rem;color:#64748b;"> / 100</span></div>
                <div class="kpi-sub">{sub_text}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k3:
        best_display = f"{stats['best_score']:.1f}" if stats["total_interviews"] > 0 else "—"
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Best Interview Score</div>
                <div class="kpi-value" style="color:#60a5fa;">{best_display}<span style="font-size:1rem;color:#64748b;"> / 100</span></div>
                <div class="kpi-sub">Personal benchmark</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with k4:
        comm_display = f"{stats['avg_communication']:.1f}" if stats["total_interviews"] > 0 else "—"
        st.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">Avg Communication</div>
                <div class="kpi-value" style="color:#c4b5fd;">{comm_display}<span style="font-size:1rem;color:#64748b;"> / 100</span></div>
                <div class="kpi-sub">Clarity &amp; articulation</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height:1.1rem;'></div>", unsafe_allow_html=True)

    # Trend Chart + Quick Tips
    left_col, right_col = st.columns([1.85, 1.0])
    with left_col:
        st.markdown('<div class="section-title">Score Progress Over Time</div>', unsafe_allow_html=True)
        if trend:
            df = pd.DataFrame(trend)
            df["label"] = [
                f"#{row['id']} ({format_short_date(row['completed_at'] or row['created_at'])})"
                for _, row in df.iterrows()
            ]
            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=df["label"],
                    y=df["overall_score"],
                    mode="lines+markers",
                    name="Overall",
                    line=dict(color="#8b5cf6", width=3, shape="spline"),
                    marker=dict(size=8, color="#38bdf8", line=dict(color="#0f172e", width=2)),
                    fill="tozeroy",
                    fillcolor="rgba(139, 92, 246, 0.14)",
                    hovertemplate="<b>%{x}</b><br>Overall: %{y:.1f}/100<extra></extra>",
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=df["label"],
                    y=df["communication_score"],
                    mode="lines",
                    name="Communication",
                    line=dict(color="#38bdf8", width=2, dash="dot"),
                    hovertemplate="<b>%{x}</b><br>Communication: %{y:.1f}/100<extra></extra>",
                )
            )
            fig.update_layout(
                paper_bgcolor="rgba(15, 23, 46, 0.65)",
                plot_bgcolor="rgba(0,0,0,0)",
                font=dict(color="#cbd5e1", family="Inter, sans-serif"),
                margin=dict(l=20, r=20, t=24, b=24),
                height=290,
                yaxis=dict(range=[0, 105], gridcolor="rgba(148,163,184,0.12)", title="Score / 100"),
                xaxis=dict(gridcolor="rgba(148,163,184,0.06)"),
                legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
            )
            st.plotly_chart(fig, width="stretch")
        else:
            st.markdown(
                """
                <div class="glass-card" style="text-align:center; padding:3rem 1.5rem;">
                    <div style="font-size:1.1rem; font-weight:700; color:#e2e8f0; margin-bottom:0.4rem;">
                        Your progress curve starts with Interview #1
                    </div>
                    <div style="color:#94a3b8; font-size:0.9rem;">
                        Complete your first mock interview to unlock trend charts and personalized analytics.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with right_col:
        st.markdown('<div class="section-title">How Evaluation Works</div>', unsafe_allow_html=True)
        st.markdown(
            """
            <div class="glass-card" style="min-height:290px;">
                <div style="color:#cbd5e1; font-size:0.86rem; line-height:1.6;">
                    Every answer is scored strictly from <b>0–10</b> across five criteria and normalized to <b>100</b>:
                </div>
                <div style="margin-top:0.85rem;">
                    <div class="score-row">
                        <div class="score-row-head"><span>Technical Correctness</span><span style="color:#a5b4fc;">30%</span></div>
                        <div class="score-track"><div class="score-fill" style="width:100%; background:#6366f1;"></div></div>
                    </div>
                    <div class="score-row">
                        <div class="score-row-head"><span>Conceptual Understanding</span><span style="color:#a5b4fc;">25%</span></div>
                        <div class="score-track"><div class="score-fill" style="width:83%; background:#8b5cf6;"></div></div>
                    </div>
                    <div class="score-row">
                        <div class="score-row-head"><span>Relevance</span><span style="color:#7dd3fc;">20%</span></div>
                        <div class="score-track"><div class="score-fill" style="width:67%; background:#38bdf8;"></div></div>
                    </div>
                    <div class="score-row">
                        <div class="score-row-head"><span>Explanation Clarity</span><span style="color:#6ee7b7;">15%</span></div>
                        <div class="score-track"><div class="score-fill" style="width:50%; background:#34d399;"></div></div>
                    </div>
                    <div class="score-row" style="margin-bottom:0;">
                        <div class="score-row-head"><span>Communication Quality</span><span style="color:#fcd34d;">10%</span></div>
                        <div class="score-track"><div class="score-fill" style="width:33%; background:#fbbf24;"></div></div>
                    </div>
                </div>
                <div style="margin-top:0.85rem; font-size:0.78rem; color:#64748b;">
                    HR interviews adapt weights toward STAR clarity, relevance, and communication.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # Recent Interview History
    st.markdown('<div class="section-title">Recent Interview History</div>', unsafe_allow_html=True)
    if not recent_sessions:
        st.info("No interviews recorded yet. Click **Start New Interview** to launch your first session.")
        return

    for session in recent_sessions:
        s_id = session["id"]
        score = session["overall_score"]
        topics = ", ".join(session.get("topics", [])[:3]) or session["interview_type"]
        if len(session.get("topics", [])) > 3:
            topics += f" +{len(session['topics']) - 3}"

        if session["status"] == "completed" and score is not None:
            band, color = get_performance_band(score)
            score_html = f'<span style="font-size:1.15rem;font-weight:800;color:{color};">{score:.1f}</span><span style="color:#64748b;font-size:0.82rem;"> / 100 · {band}</span>'
        else:
            score_html = f'<span class="pill pill-amber">{safe_html(session["status"].replace("_", " ").title())}</span>'

        c_info, c_score, c_btn = st.columns([3.2, 1.4, 0.9])
        with c_info:
            st.markdown(
                f"""
                <div style="padding:0.4rem 0;">
                    <span class="pill pill-indigo">{safe_html(session['interview_type'])}</span>
                    <span class="pill pill-purple">{safe_html(session['difficulty'])}</span>
                    <span style="color:#e2e8f0;font-weight:600;margin-left:0.25rem;">Session #{s_id}</span>
                    <div style="color:#94a3b8;font-size:0.83rem;margin-top:0.22rem;">
                        {safe_html(topics)} · {format_timestamp(session['created_at'])}
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        with c_score:
            st.markdown(f"<div style='padding:0.7rem 0;'>{score_html}</div>", unsafe_allow_html=True)
        with c_btn:
            if session["status"] == "completed":
                if st.button("Report", key=f"dash_rep_{s_id}", use_container_width=True):
                    st.session_state["selected_report_session_id"] = s_id
                    st.session_state["current_page"] = "Performance Report"
                    st.rerun()
            elif session["status"] == "in_progress":
                if st.button("Resume", key=f"dash_res_{s_id}", use_container_width=True):
                    from components.state import reset_interview_state

                    reset_interview_state(active_session_id=s_id)
                    st.session_state["current_page"] = "Interview Room"
                    st.rerun()
        st.markdown("<hr style='margin:0.35rem 0;'>", unsafe_allow_html=True)
