"""Streamlit render helpers."""
from __future__ import annotations

import time
from typing import Iterable, Optional

import streamlit as st

from core.article import escape_literals, to_markdown
from core.event_format import trading_markdown
from core.config import IMPORTANCE_LABELS
from core.loaders import LoadResult
from core.parsers import Block, Release
from utils.text import collapse_blank_lines, importance_rank


# Session key of the sidebar's "Raw text" switch.
RAW_TEXT_KEY = "sb_raw_text"


def raw_text_mode():
    """True when the reader asked for research text exactly as stored."""
    try:
        return bool(st.session_state.get(RAW_TEXT_KEY, False))
    except Exception:
        return False


def render_research_text(text, *, empty="(no content)"):
    """Show a piece of research text.

    Default: as an article -- headings, paragraphs, lists, tables and links,
    converted by `core.article.to_markdown`, which adds or escapes markup and
    never drops or rewrites content. With the sidebar's "Raw text" switch on:
    the stored text verbatim in a monospace block, as the app showed it before.
    """
    if raw_text_mode():
        st.code(text or empty, language="text", wrap_lines=True)
        return
    body = to_markdown(text or "")
    if body:
        st.markdown(body)
    else:
        st.caption(empty)


def render_trading_text(text, role, *, empty="(no content)"):
    """Show one section of a Trading Brief.

    Same contract as `render_research_text` - an article by default, the
    stored text verbatim when the "Raw text" switch is on - with the Trading
    page's presentation structure on top: dated events, analytical labels and
    the file's own importance flags (`core.event_format.trading_markdown`).
    Markdown only, no HTML; the text itself is never changed.
    """
    if raw_text_mode():
        st.code(text or empty, language="text", wrap_lines=True)
        return
    body = trading_markdown(text or "", role)
    if body:
        st.markdown(body)
    else:
        st.caption(empty)


def source_badge(result):
    when = time.strftime("%H:%M:%S", time.localtime(result.fetched_at)) if result.fetched_at else "-"
    if result.source == "github":
        return f"GitHub  fetched {when}"
    if result.source == "cache":
        return f"local cache  {when}"
    if result.source == "cache-stale":
        suffix = f"  last fetched {when}" if result.fetched_at else ""
        return f"stale cache (GitHub unreachable){suffix}"
    return result.source


def importance_chip(flag):
    if not flag:
        return "-"
    label = IMPORTANCE_LABELS.get(flag, flag)
    return f"{flag} ({label})"


def render_block(block, *, min_importance=None, levels=None):
    """Render a parsed block. If `levels` (list of '*'..'****') or `min_importance`
    is provided, filter the contained releases. Always renders compact cards
    that are collapsed by default.
    """
    header = f"**{block.stem}**  {block.source_file}"
    if block.region:
        header += f"  region: `{block.region}`"
    st.markdown(header)

    if not levels and not min_importance:
        render_research_text(collapse_blank_lines(block.raw_text))
        return

    from core.parsers import extract_releases
    from core.search import filter_releases

    releases = extract_releases(block)
    releases = filter_releases(releases, levels=levels, min_importance=min_importance)
    if not releases:
        label = "/".join(levels) if levels else f">= {min_importance}"
        st.info(f"No releases at importance {label} in this block.")
        return
    label = "/".join(levels) if levels else f">= {min_importance}"
    st.caption(f"{len(releases)} release(s) at importance {label}")
    for r in releases:
        render_release_card(r)


def render_release_card(release, *, default_expanded=False, pm_summary=False):
    """Compact, collapsed-by-default release card.

    Header: title  ·  ****  ·  date  ·  country (if any)
    Body (when expanded): scope/file/themes meta + the full raw block.

    `pm_summary=True` (Weekly Monitor -> Release archive only) also prints the
    release's PM FLASH / READ-THROUGH / DEBATE texts as three compact lines
    directly under the header, readable without expanding. Streamlit cannot
    put content inside a collapsed expander's header, so the lines sit
    immediately below the expander box, before the next card; a release with
    no PM fields renders exactly as before.
    """
    # Header format: "[date] | [importance] | [country] - [title]"
    date_part = release.date_str or "no date"
    imp_part = release.importance or "?"
    country_part = ", ".join(release.countries) if release.countries else ""
    title_part = release.title or "(untitled release)"
    if country_part and country_part.lower() not in title_part.lower():
        tail = f"{country_part} - {title_part}"
    else:
        tail = title_part
    label = f"{date_part}  |  {imp_part}  |  {tail}"

    with st.expander(label, expanded=default_expanded):
        meta_cols = st.columns(3)
        meta_cols[0].caption(f"Scope: `{release.region or '-'}`")
        meta_cols[1].caption(f"File: `{release.source_file}`")
        meta_cols[2].caption(
            "Themes: " + (", ".join(release.themes) if release.themes else "-")
        )
        render_research_text(release.raw_block)

    if pm_summary:
        from core.parsers import extract_pm_summary

        lines = [value for _field, value in extract_pm_summary(release.raw_block)]
        if lines:
            # One caption, hard line breaks between the three texts: small
            # proportional type, no box, minimal spacing. Labels are not shown.
            # '$' and '~' are escaped: "$105bn versus $108bn" would otherwise be
            # typeset as LaTeX and the figures run together.
            st.caption("  \n".join(escape_literals(ln) for ln in lines))


def render_central_bank_tape(tape_text, releases=None, *, default_expanded=False):
    """Render the CENTRAL BANK TAPE section as ONE collapsible card so the
    speaker tape sits below the data releases instead of as peer cards.

    `tape_text` is the raw section body (summary + speeches); `releases` are
    the individual speaker items parsed from the section, used for the count
    and speaker line.
    """
    releases = list(releases or [])
    n = len(releases)
    suffix = f"  -  {n} speaker item(s)" if n else ""
    with st.expander(f"Central Bank Tape{suffix}", expanded=default_expanded):
        if releases:
            speakers = [r.title for r in releases if r.title]
            if speakers:
                st.caption("Speakers: " + ", ".join(speakers))
        render_research_text(tape_text, empty="(no central bank tape content)")


def render_week_summary(block, *, default_expanded=False):
    """Render the per-week narrative summary as ONE collapsible expander that
    sits between the "Data window" header and the release cards.

    Collapsed, the row shows only the scoreboard glyphs
    ("Growth: -   Labor: -   Inflation: ~"). Expanded, it shows the Macro
    Synthesis (A), Signal Scoreboard (B), Signal Tension Check, Key Releases
    and Red Team / Second Pass sections in document order.
    """
    from core.parsers import extract_week_summary

    summary = extract_week_summary(block)
    sections = summary.get("sections") or []
    if not sections:
        return
    signals = summary.get("signals") or []
    label = ("   ".join(f"{name}: {glyph}" for name, glyph in signals)
             if signals else "Week summary")
    body = "\n\n".join(
        (f"{header}\n\n{sec_body}".rstrip() if sec_body else header)
        for header, sec_body in sections
    )
    with st.expander(label, expanded=default_expanded):
        render_research_text(body)


def render_week_note_sections(block, section_ids, *, expanded=False,
                              empty_message=None):
    """Render the given canonical sections (A-I) of a weekly block.

    `section_ids` is an iterable of ids from `LETTER_SECTION_IDS` (e.g.
    "synthesis", "central_bank_tape", "compressed"). Sections render in the
    note's own document order, not the order of `section_ids`, and missing ones
    are skipped silently -- older notes simply have fewer.

    Bodies render verbatim. Nothing here regenerates a section: `H` (currency
    market-consensus scan) is historical as of that note's DATA WINDOW and must
    never be refreshed against today's market, and `I` (compressed note) is the
    author's own derivative, never rebuilt from A-H.

    Returns the number of sections rendered.
    """
    from core.parsers import extract_week_sections

    wanted = set(section_ids or ())
    sections = [s for s in extract_week_sections(block) if s["id"] in wanted]
    if not sections:
        if empty_message:
            st.info(empty_message)
        return 0
    for s in sections:
        with st.expander(s["header"], expanded=expanded):
            render_research_text(s["body"], empty="(section is empty)")
    return len(sections)


def render_release_list(releases, *, empty_message="No matching releases.", limit=None):
    releases = list(releases)
    if not releases:
        st.info(empty_message)
        return
    total = len(releases)
    if limit is not None and total > limit:
        st.caption(f"Showing first {limit} of {total} result(s).")
        releases = releases[:limit]
    else:
        st.caption(f"{total} result(s).")
    for r in releases:
        render_release_card(r, default_expanded=False)


def render_load_status(results):
    results = list(results)
    if not results:
        return
    ok = sum(1 for r in results if r.text and not r.error)
    stale = sum(1 for r in results if r.source == "cache-stale" and r.text)
    missing = sum(1 for r in results if not r.text)
    bits = [f"{ok} loaded"]
    if stale:
        bits.append(f"{stale} from stale cache")
    if missing:
        bits.append(f"{missing} missing")
    st.caption("  ".join(bits))


# --- Research Status panel (Trading tab) -------------------------------------
#
# Presentation only. Every date, age and status shown here is computed by
# core/freshness.py; these helpers turn that model into two small Markdown
# tables. The wording is the app's own, so nothing here is research text --
# strings that come out of a research file are escaped before they are shown.

RESEARCH_STATUS_TITLE = "Research status"
RESEARCH_DETAILS_TITLE = "Optional sources & technical details"

# Status tone -> the colour of a small dot in front of the words. The words
# carry the meaning on their own; the dot only helps the eye.
_TONE_COLOR = {"ok": "green", "warn": "orange", "alert": "red", "neutral": "gray"}
_DOT = "\u25cf"


def _cell(text):
    """Text shown literally inside a Markdown table cell or list item: every
    character Markdown or Streamlit would interpret is escaped, so a string
    quoted from a research file can add no markup of its own."""
    out = str(text or "").replace("\\", "\\\\")
    for ch in "$~<`|[]*_":
        out = out.replace(ch, "\\" + ch)
    return " ".join(out.split())


def _status_phrase(parts):
    bits = []
    for p in parts or []:
        color = _TONE_COLOR.get(p.tone)
        text = _cell(p.text)
        bits.append(":%s[%s] %s" % (color, _DOT, text) if color else text)
    return " \u00b7 ".join(bits)


def research_status_table(status):
    """The main panel as a Markdown table: the three core research layers and
    the GitHub retrieval row. LIVE WEEK never appears here."""
    lines = ["| Research status | Date | Status |", "|---|---|---|"]
    for row in status.rows:
        lines.append("| **%s** | %s | %s |" % (
            _cell(row.label), _cell(row.date_text), _status_phrase(row.parts)))
    return "\n".join(lines)


def research_files_table(status):
    """Per-file retrieval facts, for the collapsed details section."""
    details = list(status.details)
    if status.optional.detail is not None:
        details.append(status.optional.detail)
    lines = ["| Source | File | Retrieved (Paris) | State | Version |", "|---|---|---|---|---|"]
    for d in details:
        lines.append("| %s | %s | %s | %s | %s |" % (
            _cell(d.label),
            "`%s`" % d.filename if d.filename else "\u2014",
            _cell(d.retrieved_text) or "\u2014",
            _cell(d.state_label),
            "`%s`" % d.version_short if d.version_short else "\u2014"))
    return "\n".join(lines)


RESEARCH_STATUS_KEY = "research-status"


def keyed_container(key, **kwargs):
    """A container that carries the CSS class `st-key-<key>`, the hook
    assets/style.css uses to style one part of a page (the Research status
    table, the Trading brief). Streamlit before 1.39 has no `key` argument;
    the content is then shown with the default styling."""
    try:
        return st.container(key=key, **kwargs)
    except TypeError:
        return st.container(**kwargs)


_keyed_container = keyed_container


def render_research_status(status):
    """The compact Research Status panel: open by default, collapsible."""
    with _keyed_container(RESEARCH_STATUS_KEY):
        with st.expander(RESEARCH_STATUS_TITLE, expanded=True):
            st.markdown(research_status_table(status))
            for line in status.attention:
                st.caption(":orange[%s] %s" % (_DOT, _cell(line)))
            st.caption(
                "Research dates are the ones the files state. The last row is when "
                "the files were downloaded (Paris time); it says nothing about how "
                "recent the research is."
            )


def render_research_details(status):
    """Body of the collapsed "Optional sources & technical details" section.
    The caller opens the expander (and places the LIVE WEEK control in it)."""
    opt = status.optional
    st.markdown("**Optional source**")
    st.caption("  \n".join(_cell(x) for x in [opt.headline] + list(opt.lines) if x))

    st.markdown("**Files**")
    st.markdown(research_files_table(status))
    st.caption("Version = the first characters of the file's git blob id, which "
               "names one exact version of the file.")

    for d in status.details:
        if not d.lines:
            continue
        st.markdown("**%s**" % _cell(d.label))
        st.markdown("\n".join("- %s" % _cell(x) for x in d.lines))

    if status.limitations:
        st.markdown("**Limitations**")
        st.markdown("\n".join("- %s" % _cell(x) for x in status.limitations))
