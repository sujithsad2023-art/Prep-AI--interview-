"""Tab 1 — Home: Dashboard, prominent Ollama status, animated theme switcher & quick start."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.state import reset_interview_state
from components.theme import get_active_theme, get_plotly_layout
from config import is_cloud_runtime
from database.db import InterviewDatabase
from services.ollama_service import OllamaStatus
from utils.helpers import format_short_date, format_timestamp, safe_html
from utils.scoring import get_performance_band


def _sun_svg() -> str:
    return (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#F59E0B" '
        'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41'
        'M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>'
    )


def _moon_svg() -> str:
    return (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#8B88FF" '
        'stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/></svg>'
    )


def render_home_tab(db: InterviewDatabase, status: OllamaStatus) -> None:
    """Render the redesigned Home dashboard tab."""
    theme = get_active_theme()
    is_light = theme == "light"
    profile = db.get_profile()
    stats = db.get_dashboard_stats()
    recent_sessions = db.list_sessions(limit=5)
    trend = db.get_score_trend(limit=15)

    # Top Header Bar with Brand + Animated Theme Toggle
    head_l, head_r = st.columns([3.0, 1.15])
    with head_l:
        st.markdown(
            f"""
            <div class="page-enter">
                <div class="brand-mark">
                    <div class="brand-badge">PA</div>
                    <div>
                        <div class="brand-title">PrepAI</div>
                        <div class="brand-sub">Voice-First Interview Studio</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with head_r:
        t_col1, t_col2 = st.columns([1.0, 1.0])
        with t_col1:
            icon_svg = _sun_svg() if is_light else _moon_svg()
            mode_label = "Light" if is_light else "Dark"
            st.markdown(
                f'<div style="display:flex;justify-content:flex-end;padding-top:0.25rem;">'
                f'<span class="theme-badge"><span class="theme-icon-spin">{icon_svg}</span>{mode_label}</span>'
                f'</div>',
                unsafe_allow_html=True,
            )
        with t_col2:
            toggle_label = "Dark" if is_light else "Light"
            if st.button(toggle_label, key="home_theme_toggle", width="stretch"):
                next_theme = "dark" if is_light else "light"
                st.session_state["theme_mode"] = next_theme
                db.set_preference("theme", next_theme)
                st.rerun()

    # Prominent AI Engine Status Banner at the top (Cloud or Local Ollama)
    is_cloud = status.base_url in ("Groq Cloud", "Google Gemini")
    engine_name = status.base_url if is_cloud else "Ollama"
    if status.is_ready:
        latency_str = f" · {status.latency_ms:.0f} ms" if status.latency_ms is not None else ""
        dot_color = "#10B981"
        pill_cls = "pill-green"
        status_label = f"{engine_name} Connected"
        mode_tag = "Cloud Free Tier" if is_cloud else "100% Local · Private"
        detail_txt = f"Model {safe_html(status.model)} ready{latency_str}"
    elif status.connected:
        dot_color = "#F59E0B"
        pill_cls = "pill-amber"
        status_label = "Model Missing"
        mode_tag = "Cloud Free Tier" if is_cloud else "Local Mode"
        detail_txt = safe_html(status.instructions)
    else:
        dot_color = "#EF4444"
        pill_cls = "pill-red"
        status_label = f"{engine_name} Offline"
        mode_tag = "Setup Needed"
        detail_txt = safe_html(status.error_message if is_cloud else status.instructions)

    st_left, st_right = st.columns([4.2, 0.9])
    with st_left:
        st.markdown(
            f"""
            <div class="status-banner page-enter">
                <div style="display:flex; align-items:center; gap:0.55rem; flex-wrap:wrap;">
                    <span class="pill {pill_cls}">
                        <span class="status-dot" style="background:{dot_color};"></span>
                        {safe_html(status_label)}
                    </span>
                    <span style="font-size:0.84rem; color:var(--text-secondary);">{detail_txt}</span>
                </div>
                <span style="font-size:0.74rem; color:var(--text-tertiary);">{mode_tag}</span>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with st_right:
        if st.button("↻ Check", key="home_refresh_ollama", width="stretch"):
            st.session_state["force_status_refresh"] = True
            st.rerun()

    if is_cloud or is_cloud_runtime():
        st.warning(
            "**Cloud Storage Warning:** Running with local SQLite on cloud hosting (such as Streamlit Community Cloud) "
            "is **ephemeral** — saved interview history, reports, and settings are cleared on restart or sleep. "
            "Export your reports from **Stats → Detailed Report**, or connect **Supabase PostgreSQL** for permanent cloud storage."
        )

    # Welcome Card + Quick-Start CTA
    display_name = safe_html(profile.get("display_name") or "Candidate")
    target_role = safe_html(profile.get("target_role") or "Software Engineer")
    active_sid = st.session_state.get("active_session_id")

    st.markdown(
        f"""
        <div class="ui-card page-enter" style="padding:1.55rem 1.7rem;">
            <span class="pill pill-accent">{target_role}</span>
            <h2 style="margin:0.45rem 0 0.35rem 0; font-size:1.65rem; font-weight:800;">
                Welcome back, {display_name}
            </h2>
            <p style="margin:0; font-size:0.94rem; color:var(--text-secondary); max-width:650px; line-height:1.55;">
                Sharpen your technical depth and spoken confidence with realistic AI voice interviews,
                adaptive follow-ups, and rubric-backed performance reports.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    cta1, cta2, _ = st.columns([1.35, 1.15, 2.2])
    with cta1:
        if active_sid:
            if st.button("Resume Active Interview", type="primary", icon=":material/mic:", width="stretch"):
                st.session_state["interview_stage"] = "room"
                st.session_state["current_tab"] = "Interview"
                st.rerun()
        else:
            if st.button("Start New Interview", type="primary", icon=":material/mic:", width="stretch"):
                st.session_state["interview_stage"] = "setup"
                st.session_state["current_tab"] = "Interview"
                st.rerun()
    with cta2:
        if st.button("View Stats & Reports", icon=":material/bar_chart:", width="stretch"):
            st.session_state["current_tab"] = "Stats"
            st.rerun()

    st.markdown("<div style='height:0.65rem;'></div>", unsafe_allow_html=True)

    # KPI Row
    avg_band, avg_color = get_performance_band(stats["avg_score"])
    k1, k2, k3, k4 = st.columns(4)
    kpis = [
        (
            "Interviews Completed",
            str(stats["total_interviews"]),
            f"{stats['total_questions_evaluated']} answers evaluated",
            "var(--text-primary)",
        ),
        (
            "Average Score",
            f"{stats['avg_score']:.1f}" if stats["total_interviews"] > 0 else "—",
            f"<span style='color:{avg_color}; font-weight:600;'>{avg_band}</span>" if stats["total_interviews"] > 0 else "Complete a session",
            avg_color if stats["total_interviews"] > 0 else "var(--text-primary)",
        ),
        (
            "Best Score",
            f"{stats['best_score']:.1f}" if stats["total_interviews"] > 0 else "—",
            "Personal benchmark (/ 100)",
            "var(--accent)",
        ),
        (
            "Avg Communication",
            f"{stats['avg_communication']:.1f}" if stats["total_interviews"] > 0 else "—",
            "Clarity & articulation",
            "var(--text-primary)",
        ),
    ]
    for col, (label, val, sub, color) in zip((k1, k2, k3, k4), kpis):
        with col:
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-label">{label}</div>
                    <div class="kpi-value" style="color:{color};">{val}</div>
                    <div class="kpi-sub">{sub}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("<div style='height:0.85rem;'></div>", unsafe_allow_html=True)

    # Trend Chart + Quick Activity Summary
    left, right = st.columns([1.65, 1.0])
    with left:
        st.markdown('<div class="section-title">Recent Score Trend</div>', unsafe_allow_html=True)
        if trend:
            df = pd.DataFrame(trend)
            df["label"] = [
                f"#{r['id']} ({format_short_date(r['completed_at'] or r['created_at'])})"
                for _, r in df.iterrows()
            ]
            fig = go.Figure()
            fig.add_trace(
                go.Scatter(
                    x=df["label"],
                    y=df["overall_score"],
                    mode="lines+markers",
                    name="Overall",
                    line=dict(color="#7775E8", width=3, shape="spline"),
                    marker=dict(size=7, color="#7775E8"),
                    fill="tozeroy",
                    fillcolor="rgba(119, 117, 232, 0.12)",
                    hovertemplate="<b>%{x}</b><br>Overall: %{y:.1f}/100<extra></extra>",
                )
            )
            layout = get_plotly_layout(theme, height=255, margin={"l": 18, "r": 16, "t": 16, "b": 24})
            layout["yaxis"]["range"] = [0, 105]
            fig.update_layout(**layout)
            st.plotly_chart(fig, width="stretch")
        else:
            st.markdown(
                """
                <div class="ui-card" style="text-align:center; padding:2.6rem 1.2rem;">
                    <div style="font-weight:700; margin-bottom:0.35rem;">No trend data yet</div>
                    <div style="font-size:0.86rem; color:var(--text-secondary);">
                        Finish your first mock interview to see your score progression here.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    with right:
        st.markdown('<div class="section-title">Recent Activity</div>', unsafe_allow_html=True)
        if not recent_sessions:
            st.markdown(
                """
                <div class="ui-card" style="text-align:center; padding:2.6rem 1.2rem;">
                    <div style="font-weight:700; margin-bottom:0.35rem;">Ready to begin</div>
                    <div style="font-size:0.86rem; color:var(--text-secondary);">
                        Switch to the <b>Interview</b> tab to practice with voice or text.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            for s in recent_sessions:
                sid = s["id"]
                score = s["overall_score"]
                if s["status"] == "completed" and score is not None:
                    _, color = get_performance_band(score)
                    badge_html = f'<strong style="color:{color};">{score:.1f}</strong><span style="color:var(--text-tertiary);font-size:0.76rem;">/100</span>'
                else:
                    badge_html = f'<span class="pill pill-amber">{safe_html(s["status"].replace("_", " ").title())}</span>'

                c_a, c_b = st.columns([2.2, 1.0])
                with c_a:
                    st.markdown(
                        f"""
                        <div style="padding:0.25rem 0;">
                            <div style="font-size:0.88rem; font-weight:600; color:var(--text-primary);">
                                #{sid} · {safe_html(s['interview_type'])} ({safe_html(s['difficulty'])})
                            </div>
                            <div style="font-size:0.76rem; color:var(--text-secondary);">
                                {format_timestamp(s['created_at'])}
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                with c_b:
                    st.markdown(f"<div style='text-align:right;padding-top:0.28rem;'>{badge_html}</div>", unsafe_allow_html=True)

                if s["status"] == "completed":
                    if st.button("Open Report", key=f"home_rep_{sid}", width="stretch"):
                        st.session_state["selected_report_session_id"] = sid
                        st.session_state["stats_subview"] = "Detailed Report"
                        st.session_state["current_tab"] = "Stats"
                        st.rerun()
                elif s["status"] == "in_progress":
                    if st.button("Resume", key=f"home_res_{sid}", width="stretch"):
                        reset_interview_state(active_session_id=sid)
                        st.session_state["interview_stage"] = "room"
                        st.session_state["current_tab"] = "Interview"
                        st.rerun()
                st.markdown("<hr style='margin:0.35rem 0;'>", unsafe_allow_html=True)
