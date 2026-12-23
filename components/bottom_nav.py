"""Fixed four-item bottom navigation dock (Home, Interview, Stats, Profile)."""

from __future__ import annotations

import streamlit as st

PRIMARY_TABS: tuple[tuple[str, str], ...] = (
    ("Home", ":material/home:"),
    ("Interview", ":material/mic:"),
    ("Stats", ":material/bar_chart:"),
    ("Profile", ":material/person:"),
)


def render_bottom_nav() -> str:
    """Render the fixed 4-tab bottom navigation bar and return the active tab name.

    Preserves active interview session state across tab switches.
    """
    current_tab = st.session_state.get("current_tab", "Home")
    valid_names = [name for name, _ in PRIMARY_TABS]
    if current_tab not in valid_names:
        current_tab = "Home"

    # Keep live interview indicator subtle inside tab label when active
    has_active_interview = st.session_state.get("active_session_id") is not None

    with st.container(key="bottom_nav_dock", horizontal=True, gap="small"):
        for tab_name, icon in PRIMARY_TABS:
            is_active = tab_name == current_tab
            display_label = f"{tab_name} •" if (tab_name == "Interview" and has_active_interview and not is_active) else tab_name
            clicked = st.button(
                display_label,
                key=f"nav_tab_{tab_name.lower()}",
                icon=icon,
                type="primary" if is_active else "secondary",
                width="stretch",
            )
            if clicked and not is_active:
                st.session_state["current_tab"] = tab_name
                st.rerun()

    return st.session_state.get("current_tab", "Home")
