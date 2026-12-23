"""Unified Light/Dark design system, animated theme switcher, transitions & Liquid-Glass UI."""

from __future__ import annotations

from typing import Any

import streamlit as st

from config import THEME_PALETTES


def get_active_theme() -> str:
    """Return 'light' or 'dark' from current session state."""
    mode = str(st.session_state.get("theme_mode") or "dark").lower()
    return "light" if mode == "light" else "dark"


def get_palette(theme: str | None = None) -> dict[str, str]:
    """Return design tokens for the active theme."""
    return THEME_PALETTES[theme or get_active_theme()]


def get_plotly_layout(theme: str | None = None, *, height: int = 290, margin: dict[str, int] | None = None) -> dict[str, Any]:
    """Return theme-synchronized Plotly layout defaults."""
    mode = theme or get_active_theme()
    is_light = mode == "light"
    return {
        "paper_bgcolor": "rgba(255,255,255,0)" if is_light else "rgba(0,0,0,0)",
        "plot_bgcolor": "rgba(255,255,255,0)" if is_light else "rgba(0,0,0,0)",
        "font": {
            "color": "#202334" if is_light else "#cbd5e1",
            "family": "Inter, -apple-system, BlinkMacSystemFont, sans-serif",
            "size": 12,
        },
        "height": height,
        "margin": margin or {"l": 20, "r": 20, "t": 24, "b": 24},
        "xaxis": {
            "gridcolor": "rgba(115, 120, 139, 0.14)" if is_light else "rgba(148, 163, 184, 0.10)",
            "linecolor": "#E8EAF2" if is_light else "rgba(148, 163, 184, 0.16)",
            "tickfont": {"color": "#73788B" if is_light else "#94a3b8"},
        },
        "yaxis": {
            "gridcolor": "rgba(115, 120, 139, 0.14)" if is_light else "rgba(148, 163, 184, 0.12)",
            "linecolor": "#E8EAF2" if is_light else "rgba(148, 163, 184, 0.16)",
            "tickfont": {"color": "#73788B" if is_light else "#94a3b8"},
        },
        "legend": {
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "right",
            "x": 1,
            "font": {"color": "#73788B" if is_light else "#94a3b8"},
        },
    }


def inject_theme_css(theme: str | None = None, *, liquid_mode: bool = False) -> None:
    """Inject complete Light or Dark theme CSS, transitions, bottom dock & Liquid-Glass rules."""
    mode = theme or get_active_theme()
    is_light = mode == "light"

    if is_light:
        vars_css = """
        --bg-main: #F6F7FB;
        --bg-surface: #FFFFFF;
        --bg-elevated: #FFFFFF;
        --bg-soft: #EEF0F7;
        --bg-nav: rgba(255, 255, 255, 0.88);
        --bg-ambient: #F6F7FB;
        --text-primary: #202334;
        --text-secondary: #73788B;
        --text-tertiary: #8B90A3;
        --accent: #7775E8;
        --accent-hover: #6462DC;
        --accent-soft: rgba(119, 117, 232, 0.11);
        --accent-border: rgba(119, 117, 232, 0.30);
        --border: #E8EAF2;
        --shadow-sm: 0 2px 10px rgba(32, 35, 52, 0.04);
        --shadow-md: 0 10px 28px rgba(32, 35, 52, 0.06);
        --shadow-dock: 0 12px 36px rgba(32, 35, 52, 0.11);
        --glass-bg: rgba(255, 255, 255, 0.78);
        --glass-border: rgba(232, 234, 242, 0.95);
        --glass-highlight: inset 0 1px 0 rgba(255, 255, 255, 0.95);
        --pill-green-bg: rgba(16, 185, 129, 0.10);
        --pill-green-fg: #059669;
        --pill-amber-bg: rgba(217, 119, 6, 0.10);
        --pill-amber-fg: #B45309;
        --pill-red-bg: rgba(220, 38, 38, 0.10);
        --pill-red-fg: #B91C1C;
        --pill-blue-bg: rgba(37, 99, 235, 0.10);
        --pill-blue-fg: #1D4ED8;
        --input-bg: #FFFFFF;
        --code-bg: #EEF0F7;
        """
    else:
        vars_css = """
        --bg-main: #0B0E1A;
        --bg-surface: #13192F;
        --bg-elevated: #171F3B;
        --bg-soft: rgba(255, 255, 255, 0.05);
        --bg-nav: rgba(15, 20, 38, 0.84);
        --bg-ambient:
            radial-gradient(880px 460px at 10% -6%, rgba(119, 117, 232, 0.15), transparent 55%),
            radial-gradient(760px 420px at 90% 2%, rgba(56, 189, 248, 0.09), transparent 55%),
            #0B0E1A;
        --text-primary: #F1F5F9;
        --text-secondary: #94A3B8;
        --text-tertiary: #64748B;
        --accent: #8B88FF;
        --accent-hover: #9D9BFF;
        --accent-soft: rgba(139, 136, 255, 0.16);
        --accent-border: rgba(139, 136, 255, 0.36);
        --border: rgba(148, 163, 184, 0.16);
        --shadow-sm: 0 4px 14px rgba(2, 6, 23, 0.30);
        --shadow-md: 0 12px 34px rgba(2, 6, 23, 0.42);
        --shadow-dock: 0 14px 44px rgba(2, 6, 23, 0.62);
        --glass-bg: rgba(20, 27, 52, 0.66);
        --glass-border: rgba(148, 163, 184, 0.20);
        --glass-highlight: inset 0 1px 0 rgba(255, 255, 255, 0.10);
        --pill-green-bg: rgba(52, 211, 153, 0.14);
        --pill-green-fg: #6EE7B7;
        --pill-amber-bg: rgba(251, 191, 36, 0.14);
        --pill-amber-fg: #FCD34D;
        --pill-red-bg: rgba(248, 113, 113, 0.14);
        --pill-red-fg: #FCA5A5;
        --pill-blue-bg: rgba(56, 189, 248, 0.14);
        --pill-blue-fg: #7DD3FC;
        --input-bg: rgba(11, 16, 33, 0.85);
        --code-bg: rgba(255, 255, 255, 0.08);
        """

    # Subtle ambient liquid glow specifically for the Interview tab
    liquid_bg_override = (
        """
        .stApp {
            background:
                radial-gradient(760px 440px at 18% 12%, rgba(119, 117, 232, 0.16), transparent 60%),
                radial-gradient(640px 420px at 82% 80%, rgba(56, 189, 248, 0.12), transparent 60%),
                var(--bg-main) !important;
        }
        """
        if liquid_mode and not is_light
        else (
            """
            .stApp {
                background:
                    radial-gradient(760px 440px at 18% 12%, rgba(119, 117, 232, 0.07), transparent 60%),
                    radial-gradient(640px 420px at 82% 80%, rgba(14, 165, 233, 0.05), transparent 60%),
                    #F6F7FB !important;
            }
            """
            if liquid_mode and is_light
            else ""
        )
    )

    css = f"""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    :root {{
        {vars_css}
        --radius-sm: 10px;
        --radius-md: 16px;
        --radius-lg: 22px;
        --transition: 0.24s cubic-bezier(0.22, 1, 0.36, 1);
    }}

    /* Hide sidebar completely — replaced by 4-item bottom navigation */
    section[data-testid="stSidebar"],
    button[data-testid="stSidebarCollapsedControl"],
    div[data-testid="collapsedControl"] {{
        display: none !important;
    }}

    header[data-testid="stHeader"],
    div.stAppToolbar,
    div[data-testid="stToolbar"] {{
        background: transparent !important;
        pointer-events: none !important;
    }}
    div.stAppToolbar button,
    div[data-testid="stToolbar"] button,
    header[data-testid="stHeader"] [data-testid="stAppDeployButton"] {{
        pointer-events: auto !important;
    }}

    html, body, [class*="css"] {{
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
    }}

    .stApp {{
        background: var(--bg-ambient) !important;
        color: var(--text-primary) !important;
        transition: background 0.35s ease, color 0.25s ease;
    }}

    /* Room for top header controls & fixed bottom navigation dock */
    .block-container {{
        max-width: 1120px !important;
        padding-top: 3.6rem !important;
        padding-bottom: 8.5rem !important;
        padding-left: 1.5rem !important;
        padding-right: 1.5rem !important;
    }}

    /* Subtle page entrance animation */
    @keyframes prepaiFadeSlide {{
        0% {{ opacity: 0; transform: translateY(10px) scale(0.992); }}
        100% {{ opacity: 1; transform: translateY(0) scale(1); }}
    }}

    @keyframes prepaiPulseRing {{
        0% {{ transform: scale(1); opacity: 0.7; }}
        70% {{ transform: scale(1.22); opacity: 0; }}
        100% {{ transform: scale(1.22); opacity: 0; }}
    }}

    @keyframes prepaiFloat {{
        0%, 100% {{ transform: translateY(0); }}
        50% {{ transform: translateY(-2px); }}
    }}

    @keyframes prepaiWave {{
        0%, 100% {{ height: 6px; }}
        50% {{ height: 24px; }}
    }}

    .page-enter {{
        animation: prepaiFadeSlide 0.32s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}

    h1, h2, h3, h4, strong {{
        color: var(--text-primary) !important;
        letter-spacing: -0.02em;
    }}

    p, li, label, span {{
        color: inherit;
    }}

    .stMarkdown p, .stMarkdown li {{
        color: var(--text-primary);
    }}

    .stCaption, [data-testid="stCaptionContainer"] p {{
        color: var(--text-secondary) !important;
    }}

    /* Top app header strip */
    .top-bar {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 1rem;
        margin-bottom: 1.15rem;
        padding-bottom: 0.85rem;
        border-bottom: 1px solid var(--border);
    }}

    .brand-mark {{
        display: inline-flex;
        align-items: center;
        gap: 0.65rem;
    }}

    .brand-badge {{
        width: 34px;
        height: 34px;
        border-radius: 10px;
        background: var(--accent);
        color: #FFFFFF;
        display: flex;
        align-items: center;
        justify-content: center;
        font-weight: 800;
        font-size: 0.9rem;
        box-shadow: 0 4px 14px rgba(119, 117, 232, 0.30);
    }}

    .brand-title {{
        font-weight: 800;
        font-size: 1.05rem;
        color: var(--text-primary);
        line-height: 1.1;
    }}

    .brand-sub {{
        font-size: 0.74rem;
        color: var(--text-secondary);
    }}

    /* Standard cards (clean & plain in Light Mode) */
    .ui-card {{
        background: var(--bg-surface);
        border: 1px solid var(--border);
        border-radius: var(--radius-md);
        padding: 1.25rem 1.35rem;
        box-shadow: var(--shadow-sm);
        transition: border-color var(--transition), transform var(--transition), background var(--transition);
        margin-bottom: 0.9rem;
    }}

    .ui-card:hover {{
        border-color: var(--accent-border);
    }}

    /* KPI Card */
    .kpi-card {{
        background: var(--bg-surface);
        border: 1px solid var(--border);
        border-radius: var(--radius-md);
        padding: 1.1rem 1.25rem;
        box-shadow: var(--shadow-sm);
        height: 100%;
        transition: transform var(--transition), border-color var(--transition);
    }}

    .kpi-card:hover {{
        transform: translateY(-2px);
        border-color: var(--accent-border);
    }}

    .kpi-label {{
        font-size: 0.73rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: var(--text-secondary);
        margin-bottom: 0.42rem;
    }}

    .kpi-value {{
        font-size: 1.85rem;
        font-weight: 800;
        color: var(--text-primary);
        line-height: 1.1;
    }}

    .kpi-sub {{
        font-size: 0.79rem;
        color: var(--text-secondary);
        margin-top: 0.35rem;
    }}

    /* Liquid-Glass Surfaces (used in Interview Tab) */
    .liquid-stage {{
        background: var(--glass-bg);
        border: 1px solid var(--glass-border);
        border-radius: 26px;
        padding: 1.7rem 1.85rem;
        backdrop-filter: blur(18px) saturate(140%);
        -webkit-backdrop-filter: blur(18px) saturate(140%);
        box-shadow: var(--shadow-md), var(--glass-highlight);
        margin-bottom: 1.1rem;
        animation: prepaiFadeSlide 0.34s cubic-bezier(0.22, 1, 0.36, 1) both;
    }}

    .liquid-pill {{
        display: inline-flex;
        align-items: center;
        gap: 0.38rem;
        padding: 0.30rem 0.78rem;
        border-radius: 999px;
        background: var(--glass-bg);
        border: 1px solid var(--glass-border);
        backdrop-filter: blur(10px);
        font-size: 0.76rem;
        font-weight: 600;
        color: var(--text-primary);
        margin-right: 0.35rem;
        margin-bottom: 0.25rem;
    }}

    .interviewer-avatar {{
        width: 58px;
        height: 58px;
        border-radius: 50%;
        display: flex;
        align-items: center;
        justify-content: center;
        color: #FFFFFF;
        font-weight: 800;
        font-size: 1.15rem;
        position: relative;
        flex-shrink: 0;
        box-shadow: 0 8px 22px rgba(119, 117, 232, 0.32);
    }}

    .interviewer-avatar.active::after {{
        content: '';
        position: absolute;
        inset: -6px;
        border-radius: 50%;
        border: 2px solid var(--accent);
        animation: prepaiPulseRing 1.9s ease-out infinite;
    }}

    /* Pills & status badges */
    .pill {{
        display: inline-flex;
        align-items: center;
        gap: 0.35rem;
        padding: 0.22rem 0.65rem;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
        margin-right: 0.3rem;
        margin-bottom: 0.2rem;
    }}

    .pill-accent {{
        background: var(--accent-soft);
        color: var(--accent);
        border: 1px solid var(--accent-border);
    }}

    .pill-green {{
        background: var(--pill-green-bg);
        color: var(--pill-green-fg);
    }}

    .pill-amber {{
        background: var(--pill-amber-bg);
        color: var(--pill-amber-fg);
    }}

    .pill-red {{
        background: var(--pill-red-bg);
        color: var(--pill-red-fg);
    }}

    .pill-blue {{
        background: var(--pill-blue-bg);
        color: var(--pill-blue-fg);
    }}

    .status-banner {{
        display: flex;
        align-items: center;
        justify-content: space-between;
        flex-wrap: wrap;
        gap: 0.75rem;
        background: var(--bg-surface);
        border: 1px solid var(--border);
        border-radius: var(--radius-md);
        padding: 0.72rem 1.05rem;
        box-shadow: var(--shadow-sm);
        margin-bottom: 1.05rem;
    }}

    .status-dot {{
        width: 8px;
        height: 8px;
        border-radius: 50%;
        display: inline-block;
        margin-right: 0.35rem;
    }}

    /* Progress score bars */
    .score-row {{
        margin-bottom: 0.70rem;
    }}
    .score-row-head {{
        display: flex;
        justify-content: space-between;
        font-size: 0.84rem;
        color: var(--text-primary);
        margin-bottom: 0.28rem;
    }}
    .score-track {{
        width: 100%;
        height: 7px;
        background: var(--bg-soft);
        border-radius: 999px;
        overflow: hidden;
    }}
    .score-fill {{
        height: 100%;
        border-radius: 999px;
        transition: width 0.5s cubic-bezier(0.22, 1, 0.36, 1);
    }}

    .section-title {{
        font-size: 0.96rem;
        font-weight: 700;
        color: var(--text-primary);
        margin: 0.55rem 0 0.65rem 0;
        letter-spacing: -0.01em;
    }}

    /* Voice profile cards */
    .voice-card {{
        background: var(--bg-surface);
        border: 1.5px solid var(--border);
        border-radius: var(--radius-md);
        padding: 1.05rem 1.15rem;
        box-shadow: var(--shadow-sm);
        transition: border-color var(--transition), transform var(--transition);
        height: 174px;
        display: flex;
        flex-direction: column;
        justify-content: flex-start;
    }}
    .voice-card.selected {{
        border-color: var(--accent);
        background: var(--bg-elevated);
        box-shadow: 0 0 0 3px var(--accent-soft), var(--shadow-sm);
    }}

    /* Animated Moon/Sun Theme Indicator */
    .theme-badge {{
        display: inline-flex;
        align-items: center;
        gap: 0.45rem;
        padding: 0.36rem 0.78rem;
        border-radius: 999px;
        background: var(--bg-surface);
        border: 1px solid var(--border);
        font-size: 0.78rem;
        font-weight: 600;
        color: var(--text-primary);
        box-shadow: var(--shadow-sm);
    }}
    .theme-icon-spin {{
        display: inline-flex;
        animation: prepaiFloat 2.8s ease-in-out infinite;
    }}

    /* Buttons — descendant selector so buttons with help= tooltips are styled identically */
    .stButton button,
    .stDownloadButton button,
    [data-testid="stFormSubmitButton"] button {{
        border-radius: 12px !important;
        font-weight: 600 !important;
        font-size: 0.88rem !important;
        border: 1px solid var(--border) !important;
        background: var(--bg-surface) !important;
        color: var(--text-primary) !important;
        padding: 0.5rem 0.95rem !important;
        box-shadow: var(--shadow-sm) !important;
        transition: all var(--transition) !important;
    }}

    .stButton button:hover,
    .stDownloadButton button:hover,
    [data-testid="stFormSubmitButton"] button:hover {{
        border-color: var(--accent-border) !important;
        color: var(--accent) !important;
        transform: translateY(-1px);
    }}

    .stButton button[kind="primary"],
    [data-testid="stFormSubmitButton"] button[kind="primary"] {{
        background: var(--accent) !important;
        border-color: var(--accent) !important;
        color: #FFFFFF !important;
        box-shadow: 0 6px 18px rgba(119, 117, 232, 0.28) !important;
    }}

    .stButton button[kind="primary"]:hover,
    [data-testid="stFormSubmitButton"] button[kind="primary"]:hover {{
        background: var(--accent-hover) !important;
        border-color: var(--accent-hover) !important;
        color: #FFFFFF !important;
    }}

    /* Inline code chips (About & Help, README snippets) */
    .stMarkdown code,
    .ui-card code {{
        background: var(--code-bg) !important;
        color: var(--accent) !important;
        border: 1px solid var(--border) !important;
        border-radius: 6px !important;
        padding: 0.1rem 0.38rem !important;
        font-size: 0.83em !important;
    }}

    /* Segmented control pills (Stats & Profile subviews) */
    [data-testid="stButtonGroup"] [role="radiogroup"] {{
        gap: 0.4rem !important;
        flex-wrap: wrap !important;
    }}
    [data-testid="stButtonGroup"] button[role="radio"] {{
        background: var(--bg-surface) !important;
        border: 1px solid var(--border) !important;
        color: var(--text-secondary) !important;
        border-radius: 11px !important;
        padding: 0.42rem 0.95rem !important;
        font-weight: 600 !important;
        font-size: 0.85rem !important;
        box-shadow: var(--shadow-sm) !important;
        transition: all var(--transition) !important;
    }}
    [data-testid="stButtonGroup"] button[role="radio"]:hover {{
        border-color: var(--accent-border) !important;
        color: var(--accent) !important;
    }}
    [data-testid="stButtonGroup"] button[role="radio"][aria-checked="true"],
    [data-testid="stButtonGroup"] button[role="radio"][data-selected="true"] {{
        background: var(--accent) !important;
        border-color: var(--accent) !important;
        color: #FFFFFF !important;
        box-shadow: 0 4px 12px rgba(119, 117, 232, 0.28) !important;
    }}
    [data-testid="stButtonGroup"] button[role="radio"][aria-checked="true"] *,
    [data-testid="stButtonGroup"] button[role="radio"][data-selected="true"] * {{
        color: #FFFFFF !important;
    }}

    /* Streamlit alert boxes (st.info, st.warning, st.error, st.success) */
    [data-testid="stAlertContainer"] {{
        border-radius: 14px !important;
        border: 1px solid var(--border) !important;
        box-shadow: var(--shadow-sm) !important;
    }}
    [data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"]) {{
        background: var(--pill-blue-bg) !important;
        border-color: rgba(59, 130, 246, 0.24) !important;
    }}
    [data-testid="stAlertContainer"]:has([data-testid="stAlertContentInfo"]) * {{
        color: var(--text-primary) !important;
    }}
    [data-testid="stAlertContainer"]:has([data-testid="stAlertContentSuccess"]) {{
        background: var(--pill-green-bg) !important;
        border-color: rgba(16, 185, 129, 0.28) !important;
    }}
    [data-testid="stAlertContainer"]:has([data-testid="stAlertContentWarning"]) {{
        background: var(--pill-amber-bg) !important;
        border-color: rgba(217, 119, 6, 0.28) !important;
    }}
    [data-testid="stAlertContainer"]:has([data-testid="stAlertContentError"]) {{
        background: var(--pill-red-bg) !important;
        border-color: rgba(220, 38, 38, 0.28) !important;
    }}

    /* Inputs, selectboxes, multiselect & dropdown menus (Streamlit 1.69 React Aria) */
    .stTextArea textarea,
    .stTextInput input,
    [data-testid="stSelectbox"] .react-aria-ComboBox > div[role="group"],
    [data-testid="stMultiSelect"] .react-aria-ComboBox > div[role="group"] {{
        background: var(--input-bg) !important;
        background-color: var(--input-bg) !important;
        border: 1px solid var(--border) !important;
        color: var(--text-primary) !important;
        border-radius: 12px !important;
        box-shadow: var(--shadow-sm) !important;
    }}
    [data-testid="stMultiSelectTagsContainer"],
    [data-testid="stMultiSelectTagsContainer"] > span[role="group"] {{
        background: transparent !important;
        border: none !important;
    }}
    [data-testid="stSelectbox"] input[role="combobox"],
    [data-testid="stMultiSelect"] input[role="combobox"] {{
        color: var(--text-primary) !important;
        background: transparent !important;
        -webkit-text-fill-color: var(--text-primary) !important;
    }}
    [data-testid="stSelectbox"] button[aria-label="Open"],
    [data-testid="stMultiSelect"] button[aria-label="Open"],
    [data-testid="stMultiSelect"] button[aria-label="Clear all"] {{
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
        color: var(--text-secondary) !important;
    }}
    [data-testid="stSelectbox"] button[aria-label="Open"] svg,
    [data-testid="stMultiSelect"] button[aria-label="Open"] svg,
    [data-testid="stMultiSelect"] button[aria-label="Clear all"] svg {{
        color: var(--text-secondary) !important;
        fill: currentColor !important;
        background: transparent !important;
    }}
    /* React Aria dropdown listbox popover */
    .react-aria-Popover,
    [data-rac][role="listbox"],
    [data-testid="stSelectboxVirtualDropdown"],
    ul[role="listbox"] {{
        background-color: var(--bg-surface) !important;
        border: 1px solid var(--border) !important;
        border-radius: 12px !important;
        color: var(--text-primary) !important;
        box-shadow: var(--shadow-md) !important;
    }}
    [role="option"] {{
        color: var(--text-primary) !important;
        background-color: transparent !important;
    }}
    [role="option"]:hover,
    [role="option"][aria-selected="true"],
    [role="option"][data-focused="true"] {{
        background-color: var(--accent-soft) !important;
        color: var(--accent) !important;
    }}
    /* Multiselect tags (React Aria span[data-tag]) */
    span[data-tag],
    span[data-baseweb="tag"],
    div[data-baseweb="tag"] {{
        background-color: var(--accent-soft) !important;
        border: 1px solid var(--accent-border) !important;
        color: var(--accent) !important;
        border-radius: 8px !important;
    }}
    span[data-tag] *,
    span[data-baseweb="tag"] *,
    div[data-baseweb="tag"] * {{
        color: var(--accent) !important;
        fill: var(--accent) !important;
    }}
    /* Placeholder text contrast */
    .stTextArea textarea::placeholder,
    .stTextInput input::placeholder {{
        color: var(--text-tertiary) !important;
        opacity: 0.9 !important;
    }}
    .stTextArea textarea:focus,
    .stTextInput input:focus {{
        border-color: var(--accent) !important;
        box-shadow: 0 0 0 3px var(--accent-soft) !important;
    }}

    /* Widget labels, help tooltips, radio & toggle */
    [data-testid="stWidgetLabel"] label,
    [data-testid="stWidgetLabel"] p,
    div[data-testid="stRadio"] label,
    div[data-testid="stRadio"] label p,
    div[data-testid="stCheckbox"] label,
    div[data-testid="stCheckbox"] label p,
    div[data-testid="stToggle"] label,
    div[data-testid="stToggle"] label p {{
        color: var(--text-primary) !important;
        font-weight: 500 !important;
    }}
    [data-testid="stTooltipIcon"] button,
    [data-testid="stTooltipHoverTarget"] button {{
        background: transparent !important;
        border: none !important;
        box-shadow: none !important;
        padding: 0 !important;
    }}
    [data-testid="stTooltipIcon"] svg,
    [data-testid="stTooltipIcon"] svg *,
    [data-testid="stTooltipHoverTarget"] svg,
    [data-testid="stTooltipHoverTarget"] svg * {{
        color: var(--text-secondary) !important;
        stroke: var(--text-secondary) !important;
        fill: none !important;
    }}
    /* Radio outer ring & inner dot (crisp hollow unselected ring in both Light & Dark modes) */
    [data-testid="stRadioOption"] > div:first-child > div:first-child {{
        background: var(--bg-surface) !important;
        background-color: var(--bg-surface) !important;
        border: 2px solid var(--text-tertiary) !important;
        box-shadow: none !important;
    }}
    [data-testid="stRadioOption"]:not([data-selected="true"]) > div:first-child > div:first-child > div:first-child {{
        background: var(--bg-surface) !important;
        background-color: var(--bg-surface) !important;
        opacity: 0 !important;
    }}
    [data-testid="stRadioOption"][data-selected="true"] > div:first-child > div:first-child {{
        background: var(--accent) !important;
        background-color: var(--accent) !important;
        border-color: var(--accent) !important;
    }}
    [data-testid="stRadioOption"][data-selected="true"] > div:first-child > div:first-child > div:first-child {{
        background: #FFFFFF !important;
        background-color: #FFFFFF !important;
        opacity: 1 !important;
    }}
    /* Toggle track accent */
    div[data-testid="stToggle"] [data-baseweb="checkbox"] > div:first-child {{
        background-color: var(--border) !important;
    }}
    div[data-testid="stToggle"] [data-baseweb="checkbox"]:has(input:checked) > div:first-child {{
        background-color: var(--accent) !important;
    }}

    /* Expanders */
    details {{
        background: var(--bg-surface) !important;
        border: 1px solid var(--border) !important;
        border-radius: 14px !important;
        padding: 0.2rem 0.65rem !important;
        margin-bottom: 0.55rem !important;
    }}
    details summary {{
        color: var(--text-primary) !important;
    }}

    /* Progress bar (Streamlit 1.69 React Aria track) */
    [data-testid="stProgressBarTrack"],
    .stProgress > div > div > div {{
        background: var(--bg-soft) !important;
        border-radius: 999px !important;
    }}
    [data-testid="stProgressBarTrack"] > div,
    .stProgress > div > div > div > div {{
        background: var(--accent) !important;
        border-radius: 999px !important;
    }}

    /* Audio recorder bar (st.audio_input — clean surface in both Light & Dark modes) */
    [data-testid="stAudioInput"],
    [data-testid="stAudioInput"] > div {{
        background: var(--bg-surface) !important;
        border: 1px solid var(--border) !important;
        border-radius: 14px !important;
        color: var(--text-primary) !important;
        box-shadow: var(--shadow-sm) !important;
    }}
    [data-testid="stAudioInput"] span,
    [data-testid="stAudioInput"] p,
    [data-testid="stAudioInput"] div {{
        color: var(--text-primary) !important;
    }}
    [data-testid="stAudioInputWaveformTimeCode"] {{
        background: transparent !important;
        background-color: transparent !important;
        color: var(--text-secondary) !important;
    }}
    [data-testid="stAudioInput"] button[data-testid="stAudioInputActionButton"] {{
        background: var(--accent-soft) !important;
        border: 1px solid var(--accent-border) !important;
        border-radius: 50% !important;
        color: var(--accent) !important;
    }}
    [data-testid="stAudioInput"] button svg {{
        color: var(--accent) !important;
        fill: var(--accent) !important;
    }}

    /* Visible checkbox / toggle track in Light Mode */
    div[data-testid="stCheckbox"] label > div:first-child {{
        border: 1.5px solid var(--text-tertiary) !important;
        background: var(--bg-surface) !important;
    }}
    div[data-testid="stCheckbox"] label[data-checked="true"] > div:first-child,
    div[data-testid="stCheckbox"] label[data-selected="true"] > div:first-child {{
        background: var(--accent) !important;
        border-color: var(--accent) !important;
    }}
    div[data-testid="stToggle"] > label > div:first-child,
    [data-testid="stCheckbox"] [role="switch"] {{
        background: #CBD5E1 !important;
        border: 1px solid #94A3B8 !important;
    }}

    /* File uploader (crisp themed dropzone + legible button in both modes) */
    section[data-testid="stFileUploaderDropzone"],
    div[data-testid="stFileUploaderDropzone"] {{
        background: var(--bg-surface) !important;
        border: 1.5px dashed var(--accent-border) !important;
        border-radius: 14px !important;
        color: var(--text-primary) !important;
    }}
    section[data-testid="stFileUploaderDropzone"] *,
    div[data-testid="stFileUploaderDropzone"] * {{
        color: var(--text-secondary) !important;
    }}
    section[data-testid="stFileUploaderDropzone"] button,
    div[data-testid="stFileUploaderDropzone"] button {{
        background: var(--accent-soft) !important;
        border: 1px solid var(--accent-border) !important;
        color: var(--accent) !important;
        border-radius: 10px !important;
        font-weight: 600 !important;
    }}
    section[data-testid="stFileUploaderDropzone"] button span,
    div[data-testid="stFileUploaderDropzone"] button span {{
        color: var(--accent) !important;
    }}

    /* Fixed 4-item Bottom Navigation Dock */
    .st-key-bottom_nav_dock {{
        position: fixed !important;
        bottom: 14px !important;
        left: 50% !important;
        transform: translateX(-50%) !important;
        width: min(560px, calc(100vw - 24px)) !important;
        z-index: 9999 !important;
        background: var(--bg-nav) !important;
        border: 1px solid var(--glass-border) !important;
        border-radius: 22px !important;
        padding: 0.42rem 0.55rem !important;
        backdrop-filter: blur(20px) saturate(150%) !important;
        -webkit-backdrop-filter: blur(20px) saturate(150%) !important;
        box-shadow: var(--shadow-dock), var(--glass-highlight) !important;
        gap: 0.35rem !important;
    }}

    .st-key-bottom_nav_dock button {{
        border: none !important;
        background: transparent !important;
        box-shadow: none !important;
        border-radius: 15px !important;
        padding: 0.52rem 0.65rem !important;
        font-size: 0.84rem !important;
        font-weight: 600 !important;
        color: var(--text-secondary) !important;
        transition: all var(--transition) !important;
    }}

    .st-key-bottom_nav_dock button:hover {{
        background: var(--bg-soft) !important;
        color: var(--text-primary) !important;
        transform: translateY(-1px);
    }}

    .st-key-bottom_nav_dock button[kind="primary"] {{
        background: var(--accent) !important;
        color: #FFFFFF !important;
        box-shadow: 0 4px 14px rgba(119, 117, 232, 0.34) !important;
    }}

    .st-key-bottom_nav_dock button[kind="primary"]:hover {{
        background: var(--accent-hover) !important;
        color: #FFFFFF !important;
    }}

    /* Clean dividers */
    hr {{
        border-color: var(--border) !important;
        margin: 0.7rem 0 !important;
    }}

    /* Responsive tweaks */
    @media (max-width: 720px) {{
        .block-container {{
            padding-left: 0.85rem !important;
            padding-right: 0.85rem !important;
        }}
        .liquid-stage {{
            padding: 1.15rem 1.05rem;
        }}
        .st-key-bottom_nav_dock button {{
            font-size: 0.74rem !important;
            padding: 0.48rem 0.32rem !important;
        }}
    }}

    {liquid_bg_override}
    </style>
    """
    st.html(css)
