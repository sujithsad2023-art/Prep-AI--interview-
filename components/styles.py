"""Premium dark-themed AI SaaS styling for Streamlit."""

from __future__ import annotations

import streamlit as st

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

:root {
    --bg-canvas: #070b18;
    --bg-surface: rgba(15, 23, 46, 0.78);
    --bg-surface-strong: #0f172e;
    --bg-sidebar: #090e1f;
    --border-subtle: rgba(139, 92, 246, 0.18);
    --border-soft: rgba(148, 163, 184, 0.14);
    --text-primary: #f1f5f9;
    --text-secondary: #94a3b8;
    --accent-indigo: #6366f1;
    --accent-purple: #8b5cf6;
    --accent-blue: #38bdf8;
    --accent-green: #34d399;
    --accent-amber: #fbbf24;
    --accent-red: #f87171;
}

html, body, [class*="css"] {
    font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
}

/* Main app canvas with subtle indigo/purple ambient glow */
.stApp {
    background:
        radial-gradient(900px 500px at 8% -5%, rgba(99, 102, 241, 0.14), transparent 55%),
        radial-gradient(800px 460px at 92% 4%, rgba(139, 92, 246, 0.11), transparent 55%),
        var(--bg-canvas);
    color: var(--text-primary);
}

/* Tighten default top padding */
.block-container {
    padding-top: 2rem !important;
    padding-bottom: 3rem !important;
    max-width: 1180px !important;
}

/* Sidebar refinement */
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0b1124 0%, #070b18 100%) !important;
    border-right: 1px solid var(--border-soft);
}

section[data-testid="stSidebar"] .block-container {
    padding-top: 1.5rem !important;
}

/* Hide default Streamlit deploy chrome subtly */
header[data-testid="stHeader"] {
    background: rgba(7, 11, 24, 0.6) !important;
    backdrop-filter: blur(8px);
}

/* Typography */
h1, h2, h3, h4 {
    color: var(--text-primary) !important;
    letter-spacing: -0.02em;
}

p, li, label {
    color: #cbd5e1;
}

/* Reusable glass cards */
.glass-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-subtle);
    border-radius: 16px;
    padding: 1.25rem 1.4rem;
    backdrop-filter: blur(12px);
    -webkit-backdrop-filter: blur(12px);
    box-shadow: 0 8px 30px rgba(2, 6, 23, 0.35);
    margin-bottom: 1rem;
}

.hero-card {
    background: linear-gradient(135deg, rgba(99, 102, 241, 0.18) 0%, rgba(15, 23, 46, 0.90) 58%, rgba(56, 189, 248, 0.10) 100%);
    border: 1px solid rgba(129, 140, 248, 0.30);
    border-radius: 20px;
    padding: 1.8rem 2rem;
    margin-bottom: 1.4rem;
    box-shadow: 0 14px 40px rgba(2, 6, 23, 0.45);
}

.hero-title {
    font-size: 1.9rem;
    font-weight: 800;
    color: #f8fafc;
    margin: 0.25rem 0 0.5rem 0;
    line-height: 1.2;
}

.hero-subtitle {
    color: #94a3b8;
    font-size: 0.98rem;
    margin: 0;
    max-width: 680px;
    line-height: 1.55;
}

/* KPI Metric Card */
.kpi-card {
    background: var(--bg-surface);
    border: 1px solid var(--border-soft);
    border-radius: 16px;
    padding: 1.15rem 1.3rem;
    backdrop-filter: blur(10px);
    transition: border-color 0.2s ease, transform 0.2s ease;
    height: 100%;
}

.kpi-card:hover {
    border-color: rgba(129, 140, 248, 0.42);
    transform: translateY(-2px);
}

.kpi-label {
    font-size: 0.78rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: #94a3b8;
    margin-bottom: 0.45rem;
}

.kpi-value {
    font-size: 1.95rem;
    font-weight: 800;
    color: #f8fafc;
    line-height: 1.1;
}

.kpi-sub {
    font-size: 0.80rem;
    color: #64748b;
    margin-top: 0.35rem;
}

/* Pill badges */
.pill {
    display: inline-block;
    padding: 0.22rem 0.68rem;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 600;
    letter-spacing: 0.02em;
    border: 1px solid transparent;
    margin-right: 0.35rem;
    margin-bottom: 0.25rem;
}

.pill-indigo {
    background: rgba(99, 102, 241, 0.16);
    color: #a5b4fc;
    border-color: rgba(99, 102, 241, 0.35);
}

.pill-blue {
    background: rgba(56, 189, 248, 0.14);
    color: #7dd3fc;
    border-color: rgba(56, 189, 248, 0.32);
}

.pill-purple {
    background: rgba(139, 92, 246, 0.16);
    color: #c4b5fd;
    border-color: rgba(139, 92, 246, 0.35);
}

.pill-green {
    background: rgba(52, 211, 153, 0.14);
    color: #6ee7b7;
    border-color: rgba(52, 211, 153, 0.35);
}

.pill-amber {
    background: rgba(251, 191, 36, 0.14);
    color: #fcd34d;
    border-color: rgba(251, 191, 36, 0.35);
}

.pill-red {
    background: rgba(248, 113, 113, 0.14);
    color: #fca5a5;
    border-color: rgba(248, 113, 113, 0.35);
}

/* Status indicator */
.status-box {
    background: rgba(15, 23, 46, 0.85);
    border: 1px solid var(--border-soft);
    border-radius: 12px;
    padding: 0.75rem 0.9rem;
    font-size: 0.82rem;
    line-height: 1.45;
}

.status-dot {
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    margin-right: 6px;
}

/* Conversational interview bubbles */
.chat-bubble-ai {
    background: linear-gradient(135deg, rgba(30, 41, 79, 0.88), rgba(19, 27, 52, 0.92));
    border: 1px solid rgba(129, 140, 248, 0.30);
    border-left: 4px solid #6366f1;
    border-radius: 14px;
    padding: 1.15rem 1.35rem;
    margin-bottom: 1rem;
    box-shadow: 0 8px 24px rgba(2, 6, 23, 0.35);
}

.chat-bubble-user {
    background: rgba(15, 23, 42, 0.75);
    border: 1px solid rgba(56, 189, 248, 0.25);
    border-left: 4px solid #38bdf8;
    border-radius: 14px;
    padding: 1rem 1.25rem;
    margin-bottom: 1rem;
}

.bubble-role {
    font-size: 0.72rem;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: #a5b4fc;
    margin-bottom: 0.45rem;
}

.bubble-text {
    font-size: 1.03rem;
    line-height: 1.62;
    color: #f8fafc;
}

/* Criterion score progress bar */
.score-row {
    margin-bottom: 0.72rem;
}

.score-row-head {
    display: flex;
    justify-content: space-between;
    font-size: 0.85rem;
    margin-bottom: 0.28rem;
}

.score-track {
    width: 100%;
    height: 8px;
    background: rgba(148, 163, 184, 0.16);
    border-radius: 999px;
    overflow: hidden;
}

.score-fill {
    height: 100%;
    border-radius: 999px;
}

/* Section header */
.section-title {
    font-size: 1.05rem;
    font-weight: 700;
    color: #e2e8f0;
    margin: 0.35rem 0 0.75rem 0;
}

/* Primary & secondary buttons */
.stButton > button {
    border-radius: 10px !important;
    font-weight: 600 !important;
    border: 1px solid rgba(148, 163, 184, 0.22) !important;
    background: rgba(20, 29, 58, 0.85) !important;
    color: #f1f5f9 !important;
    padding: 0.52rem 1.05rem !important;
    transition: all 0.18s ease !important;
}

.stButton > button:hover {
    border-color: rgba(129, 140, 248, 0.65) !important;
    background: rgba(39, 50, 94, 0.92) !important;
    color: #ffffff !important;
}

.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, #6366f1 0%, #8b5cf6 100%) !important;
    border: 1px solid rgba(167, 139, 250, 0.55) !important;
    color: #ffffff !important;
    box-shadow: 0 6px 18px rgba(99, 102, 241, 0.32) !important;
}

.stButton > button[kind="primary"]:hover {
    background: linear-gradient(135deg, #7174f5 0%, #9b70f8 100%) !important;
    box-shadow: 0 8px 22px rgba(139, 92, 246, 0.42) !important;
}

/* Inputs */
.stTextArea textarea,
.stTextInput input,
.stSelectbox > div > div,
.stMultiSelect > div > div {
    background-color: rgba(12, 19, 39, 0.9) !important;
    border-color: rgba(148, 163, 184, 0.22) !important;
    color: #f1f5f9 !important;
    border-radius: 10px !important;
}

.stTextArea textarea:focus,
.stTextInput input:focus {
    border-color: rgba(129, 140, 248, 0.68) !important;
    box-shadow: 0 0 0 2px rgba(99, 102, 241, 0.18) !important;
}

/* Progress bar accent */
.stProgress > div > div > div > div {
    background: linear-gradient(90deg, #6366f1, #8b5cf6, #38bdf8) !important;
}

/* Expander styling */
details {
    background: rgba(15, 23, 46, 0.65) !important;
    border: 1px solid var(--border-soft) !important;
    border-radius: 12px !important;
    padding: 0.25rem 0.6rem !important;
    margin-bottom: 0.6rem !important;
}

/* Sidebar radio clean styling */
section[data-testid="stSidebar"] .stRadio > div {
    gap: 0.25rem;
}

section[data-testid="stSidebar"] .stRadio label {
    border-radius: 10px;
    padding: 0.35rem 0.55rem;
}

/* Subtle horizontal divider */
hr {
    border-color: rgba(148, 163, 184, 0.14) !important;
}
</style>
"""


def inject_custom_css() -> None:
    """Apply the dark AI SaaS stylesheet to the active Streamlit page."""
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
