"""Sidebar navigation and live Ollama health panel."""

from __future__ import annotations

import streamlit as st

from services.ollama_service import OllamaStatus
from utils.helpers import safe_html

PAGES: tuple[str, ...] = (
    "Dashboard",
    "Interview Setup",
    "Interview Room",
    "Performance Report",
    "Interview History",
)

PAGE_ICONS: dict[str, str] = {
    "Dashboard": "◈",
    "Interview Setup": "⚙",
    "Interview Room": "◉",
    "Performance Report": "▤",
    "Interview History": "◷",
}


def render_sidebar(status: OllamaStatus) -> str:
    """Render sidebar navigation, Ollama status indicator, and return selected page."""
    with st.sidebar:
        st.markdown(
            """
            <div style="padding: 0.25rem 0 1.1rem 0;">
                <div style="display:flex; align-items:center; gap:0.65rem;">
                    <div style="
                        width:38px; height:38px; border-radius:11px;
                        background: linear-gradient(135deg, #6366f1 0%, #8b5cf6 60%, #38bdf8 100%);
                        display:flex; align-items:center; justify-content:center;
                        font-weight:800; color:#fff; font-size:1.1rem;
                        box-shadow: 0 6px 18px rgba(99, 102, 241, 0.35);
                    ">AI</div>
                    <div>
                        <div style="font-weight:800; font-size:1.08rem; color:#f8fafc; line-height:1.1;">PrepAI Studio</div>
                        <div style="font-size:0.74rem; color:#94a3b8;">Local Interview Coach</div>
                    </div>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown(
            '<div style="font-size:0.72rem; font-weight:700; text-transform:uppercase; '
            'letter-spacing:0.08em; color:#64748b; margin-bottom:0.35rem;">Navigation</div>',
            unsafe_allow_html=True,
        )

        current_page = st.session_state.get("current_page", "Dashboard")
        if current_page not in PAGES:
            current_page = "Dashboard"

        selected_page = st.radio(
            "Navigation",
            options=list(PAGES),
            index=PAGES.index(current_page),
            format_func=lambda p: f"{PAGE_ICONS[p]}  {p}",
            label_visibility="collapsed",
        )
        if selected_page != current_page:
            st.session_state["current_page"] = selected_page
            st.rerun()

        st.markdown("<hr>", unsafe_allow_html=True)

        # Active session quick indicator
        active_session_id = st.session_state.get("active_session_id")
        if active_session_id:
            st.markdown(
                f"""
                <div class="status-box" style="margin-bottom:0.75rem; border-color:rgba(99,102,241,0.38);">
                    <div style="font-weight:600; color:#a5b4fc; margin-bottom:0.2rem;">
                        Active Session #{active_session_id}
                    </div>
                    <div style="color:#94a3b8; font-size:0.78rem;">
                        Interview in progress. Return to Interview Room to continue.
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        # Live Ollama status card
        if status.is_ready:
            dot_color = "#34d399"
            state_text = "Ollama Connected"
            latency_text = f" · {status.latency_ms:.0f} ms" if status.latency_ms is not None else ""
            sub_text = f"Model: {safe_html(status.model)}{latency_text}"
        elif status.connected:
            dot_color = "#fbbf24"
            state_text = "Model Missing"
            sub_text = f"Pull `{safe_html(status.model)}` manually"
        else:
            dot_color = "#f87171"
            state_text = "Ollama Offline"
            sub_text = "Run `ollama serve` locally"

        st.markdown(
            f"""
            <div class="status-box">
                <div style="display:flex; align-items:center; font-weight:600; color:#f1f5f9; margin-bottom:0.28rem;">
                    <span class="status-dot" style="background:{dot_color}; box-shadow:0 0 8px {dot_color};"></span>
                    {state_text}
                </div>
                <div style="color:#94a3b8; font-size:0.77rem;">{sub_text}</div>
                <div style="color:#64748b; font-size:0.72rem; margin-top:0.25rem;">
                    {safe_html(status.base_url)}
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        if st.button("↻ Refresh Status", use_container_width=True):
            st.session_state["force_status_refresh"] = True
            st.rerun()

        st.markdown(
            """
            <div style="margin-top:1.1rem; font-size:0.72rem; color:#64748b; line-height:1.45;">
                100% local &amp; private · No API keys required.<br/>
                Powered by Ollama, Qwen2.5:3b &amp; SQLite.
            </div>
            """,
            unsafe_allow_html=True,
        )

    return st.session_state.get("current_page", "Dashboard")
