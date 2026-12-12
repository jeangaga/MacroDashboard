"""Visual identity: application title, stylesheet and page header.

Colours and base font live in `.streamlit/config.toml` (Streamlit's own theme
mechanism). `assets/style.css` adds spacing, typography and responsive rules
on top. Both are static files written by us; nothing from a research file is
ever passed through `unsafe_allow_html`.
"""
from __future__ import annotations

import html

import streamlit as st

from core.config import PROJECT_ROOT

APP_TITLE = "Macro Trading Desk"
APP_SUBTITLE = "Global Macro Research & Investment Intelligence"

CSS_PATH = PROJECT_ROOT / "assets" / "style.css"


def load_css():
    """The stylesheet's text, or "" if the file is missing (the app then
    simply renders with the plain Streamlit theme)."""
    try:
        return CSS_PATH.read_text(encoding="utf-8")
    except OSError:
        return ""


def apply_theme():
    """Inject the stylesheet. Call once per run, before rendering content."""
    css = load_css()
    if css:
        st.markdown(f"<style>\n{css}\n</style>", unsafe_allow_html=True)


def header_html():
    """The page header as static HTML (title and subtitle are escaped)."""
    return (
        '<div class="mtd-header">'
        f'<div class="mtd-title">{html.escape(APP_TITLE)}</div>'
        f'<div class="mtd-subtitle">{html.escape(APP_SUBTITLE)}</div>'
        "</div>"
    )


def page_header(container=None):
    """Render the compact title block into `container` (default: the page)."""
    (container or st).markdown(header_html(), unsafe_allow_html=True)
