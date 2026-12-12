"""Macro FX Feed Dashboard - Streamlit entry point."""
from __future__ import annotations

import datetime as _dt
import os
import re
import sys
import time

import pandas as pd
import streamlit as st

# --- Deployment guard ---------------------------------------------------------
# Streamlit Cloud deploys a push by updating the files under a server process
# that keeps running, and re-executes this script. Project modules imported by
# the previous version can stay in sys.modules, so the new script would import
# a new module against the old `core.config` and fail with an ImportError on a
# name added in the same push (this took the app down on 12 Dec 2026). When
# the project's source files differ from the ones this process last ran with,
# its own modules are dropped here and re-imported from disk by the imports
# below. A cold start has nothing loaded, so nothing is dropped; an unchanged
# run costs a few file stats. This block must stay above the project imports.
_PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
_PROJECT_PACKAGES = ("core", "utils")
_CODE_STAMP_ATTR = "_macro_desk_code_stamp"


def _project_code_stamp(root=None):
    """((relative path, mtime_ns, size), ...) of the project's modules on disk."""
    root = root or _PROJECT_ROOT
    stamp = []
    for package in _PROJECT_PACKAGES:
        folder = os.path.join(root, package)
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            continue
        for name in names:
            if not name.endswith(".py"):
                continue
            try:
                info = os.stat(os.path.join(folder, name))
            except OSError:
                continue
            stamp.append((package + "/" + name, info.st_mtime_ns, info.st_size))
    return tuple(stamp)


def _project_module_names(modules=None, root=None):
    """Names in `sys.modules` that are this project's own modules: in one of
    its packages and loaded from a file under the project folder."""
    modules = sys.modules if modules is None else modules
    root = os.path.normcase(os.path.abspath(root or _PROJECT_ROOT)) + os.sep
    names = []
    for name, module in list(modules.items()):
        if not any(name == p or name.startswith(p + ".") for p in _PROJECT_PACKAGES):
            continue
        origin = getattr(module, "__file__", None)
        if origin and os.path.normcase(os.path.abspath(origin)).startswith(root):
            names.append(name)
    return sorted(names)


def _should_reload_project(previous, current, loaded):
    """`previous`: the stamp this process last ran with (None the first time
    this code runs in it); `current`: the stamp on disk; `loaded`: whether
    any project module is already imported."""
    if previous == current:
        return False
    if previous is None:
        # First run of this code in the process. Anything already loaded was
        # imported by an earlier version of the app.
        return bool(loaded)
    return True


def _drop_stale_project_modules():
    """Drop the project's modules from sys.modules when the code on disk has
    changed since this process last ran the app. Returns the names dropped."""
    current = _project_code_stamp()
    previous = getattr(sys, _CODE_STAMP_ATTR, None)
    dropped = []
    # The offline test stub imports and patches project modules in place
    # before importing this script, and there is no deployment to guard.
    under_test = getattr(st, "__version__", "").endswith("test-stub")
    if not under_test:
        loaded = _project_module_names()
        if _should_reload_project(previous, current, loaded):
            dropped = loaded
            for name in dropped:
                sys.modules.pop(name, None)
    setattr(sys, _CODE_STAMP_ATTR, current)
    return dropped


_drop_stale_project_modules()

from core.config import (
    ALL_NOTE_FILES,
    ALL_SCOPES,
    ALL_THEMES,
    COUNTRY_SOURCE_PRIORITY,
    CURRENCY_SCOPES_DM,
    CURRENCY_SCOPES_EM,
    GITHUB_BRANCH,
    GITHUB_OWNER,
    GITHUB_REPO,
    PM_SCOPES,
    REGION_SCOPES,
    SCOPE_COUNTRIES,
    SCOPE_FILES,
    SCOPE_GROUP,
    country_source_status,
    default_catalogue_country,
    sources_for_country,
)
from core.article import (
    escape_inline,
    escape_literals,
    guard_prose_line,
    promote_list_labels,
    to_markdown,
)
from core.freshness import (
    KIND_LIVE,
    KIND_MACRO,
    KIND_TRADING,
    KIND_WEEK,
    build_research_status,
    describe_macro_version,
    fmt_date,
    layer_file,
    order_macro_versions,
    paris_today,
    undated_above_latest,
)
from core.loaders import LoadResult, invalidate_cache, load_file, load_many
from core.normalize import (
    catalogue_key,
    dedup_releases,
    normalize_release_name,
    release_key,
)
from core.parsers import (
    NARRATIVE_SECTION_IDS,
    block_data_window,
    extract_blocks,
    extract_central_bank_tape_text,
    extract_macro_note_versions,
    extract_macro_synthesis,
    extract_releases,
    extract_week_sections,
    filter_subsections,
    has_week_section,
    releases_from_load_results,
    split_top_level_sections,
    subsection_titles,
    week_section_text,
)
from core.render import (
    importance_chip,
    render_block,
    render_central_bank_tape,
    render_load_status,
    render_release_card,
    RAW_TEXT_KEY,
    RESEARCH_DETAILS_TITLE,
    keyed_container,
    raw_text_mode,
    render_release_list,
    render_research_details,
    render_research_status,
    render_research_text,
    render_trading_text,
    render_week_note_sections,
    render_week_summary,
    source_badge,
)
from core.search import filter_releases
from core.theme import APP_TITLE, apply_theme, page_header
from core.trading import (
    READING_ROLES,
    ROLE_AHEAD,
    ROLE_ANCHORS,
    ROLE_APPENDIX,
    ROLE_BASELINE,
    ROLE_COMPRESSED,
    ROLE_FLASH,
    ROLE_OTHER,
    ROLE_TITLES,
    ROLE_TODAY,
    header_summary,
    parse_trading_note,
    section_subtitle,
    trading_filename,
)
from utils.text import parse_release_date

st.set_page_config(
    page_title=APP_TITLE,
    page_icon=":chart_with_upwards_trend:",
    layout="wide",
)

IMPORTANCE_LEVELS_UI = ["*", "**", "***", "****"]
TIME_WINDOWS = ["All", "Last 4 weeks", "Last 3 months", "Last 6 months", "Last 12 months", "YTD"]


@st.cache_data(ttl=300, show_spinner=False)
def _cached_load_file(filename, version):
    return load_file(filename)


@st.cache_data(ttl=300, show_spinner=False)
def _cached_load_many(filenames, version):
    return load_many(list(filenames))


def _refresh_token():
    return st.session_state.get("refresh_token", 0)


def _load_file(filename):
    return _cached_load_file(filename, _refresh_token())


def _load_many(filenames):
    return _cached_load_many(tuple(filenames), _refresh_token())


def _scope_label(scope):
    return f"{scope}  -  {SCOPE_GROUP.get(scope, '-')}"


def _available_views(scope):
    views = SCOPE_FILES.get(scope, {})
    order = ["frozen_week", "live_week", "pm_style", "macro_note"]
    return [(k, views.get(k, "")) for k in order if views.get(k)]


def _view_display(view_key):
    return {
        "frozen_week": "Frozen week",
        "live_week":   "Live week",
        "pm_style":    "PM style",
        "macro_note":  "Macro note",
    }.get(view_key, view_key)


def sidebar():
    st.sidebar.title(APP_TITLE)
    st.sidebar.caption(f"Source: `{GITHUB_OWNER}/{GITHUB_REPO}` @ `{GITHUB_BRANCH}`")

    st.sidebar.subheader("Scope")
    group = st.sidebar.radio(
        "Group",
        options=["Region", "DM currency", "EM currency", "PM / shared"],
        index=0, horizontal=True, label_visibility="collapsed",
        key="sb_group",
    )
    group_options = {
        "Region":       REGION_SCOPES,
        "DM currency":  CURRENCY_SCOPES_DM,
        "EM currency":  CURRENCY_SCOPES_EM,
        "PM / shared":  PM_SCOPES,
    }[group]
    scope = st.sidebar.selectbox(
        "Scope", options=group_options, index=0, label_visibility="collapsed",
        key="sb_scope",
    )

    st.sidebar.divider()
    st.sidebar.caption(
        "Research page filters. They drive the Weekly Monitor and do not "
        "change the Trading brief."
    )
    st.sidebar.subheader("View")
    views = _available_views(scope)
    if views:
        view_labels = [_view_display(k) for k, _ in views]
        view_idx = st.sidebar.radio(
            "View", options=list(range(len(views))),
            format_func=lambda i: view_labels[i],
            label_visibility="collapsed",
            key="sb_view",
        )
        view = views[view_idx][0]
    else:
        view = "frozen_week"
        st.sidebar.caption("No views available for this scope.")

    st.sidebar.subheader("Importance")
    levels = st.sidebar.multiselect(
        "Importance levels",
        options=IMPORTANCE_LEVELS_UI,
        default=["***", "****"],
        label_visibility="collapsed",
        key="sb_levels",
        help="Pick any combination of importance levels (* through ****).",
    )

    st.sidebar.subheader("Time window")
    time_window = st.sidebar.selectbox(
        "Time window",
        options=TIME_WINDOWS, index=0, label_visibility="collapsed",
        key="sb_time_window",
        help="Filter results to this window.",
    )

    st.sidebar.divider()
    st.sidebar.toggle(
        "Raw text (all tabs)",
        value=False,
        key=RAW_TEXT_KEY,
        help="Show research text exactly as stored, in a monospace block, "
             "instead of the formatted article view. Applies to every tab.",
    )
    if st.sidebar.button("Refresh from GitHub", use_container_width=True, key="sb_refresh"):
        st.session_state["refresh_token"] = _refresh_token() + 1
        invalidate_cache()
        st.cache_data.clear()
        st.rerun()
    st.sidebar.caption(f"Cache token: {_refresh_token()}")

    return {
        "scope": scope,
        "view": view,
        "levels": levels,
        "time_window": time_window,
    }


# --- Trading tab ------------------------------------------------------------
#
# The landing page: the scope's Trading Brief (`<CCY>_TRADING.txt`), laid out
# for a quick investment read. Read-only -- the page shows what the file says,
# in the file's own words, and adds nothing to it.
#
# It depends on the sidebar for the scope and nothing else: View, Importance
# and Time window belong to the WEEK-file pages and must not hide or reshape
# a Trading note.

# Research pages a reader can go to when a scope has no Trading Brief.
_RESEARCH_TAB_NAMES = "Week Recap, Weekly Monitor, Macro Synthesis and Macro Notes"


def _trading_not_found(error):
    """True when GitHub answered that the file does not exist (as opposed to
    being unreachable)."""
    return bool(error) and "404" in str(error)


def _trading_week_file(scope):
    """(filename, load result, parsed blocks) for the scope's frozen WEEK file.

    Loaded and parsed once per run of the Trading page; both the Research
    Status panel and the Compressed Week Note read from this one result.
    (None, None, []) when the scope has no WEEK file configured.
    """
    filename = SCOPE_FILES.get(scope, {}).get("frozen_week", "")
    if not filename:
        return "", None, []
    result = _load_file(filename)
    blocks = extract_blocks(result.text, source_file=result.filename) if result.text else []
    return filename, result, blocks


def _latest_compressed_week_note(scope, week=None):
    """(label, body, filename) -- the newest section I of the scope's WEEK file.

    Used for the Trading page's Compressed Week Note when the Trading file
    carries none of its own. Same source and ordering as the Week Recap tab.
    Returns ("", "", filename) when there is nothing to show. `week` is the
    `_trading_week_file` result when the caller already has it.
    """
    filename, _result, blocks = week if week is not None else _trading_week_file(scope)
    if not filename:
        return "", "", ""
    scope_blocks = [b for b in blocks if b.region == scope] or blocks
    for entry in _recap_entries(scope_blocks):
        if entry["body"]:
            return entry["label"] or "", entry["body"], filename
    return "", "", filename


# Session key of the "load the optional LIVE WEEK file" switch, per scope.
_LIVE_WEEK_KEY = "rs_live_%s"


def _trading_research_status(scope, trading_file, trading_result, note, week):
    """The Research Status model for the Trading page.

    Uses the three core files -- Trading (already loaded by the caller), the
    Macro Note and the frozen WEEK -- through the same cached loader as the
    other tabs, so no file is requested twice in a run. The optional LIVE WEEK
    file is requested only when the reader has ticked its switch.
    """
    files_cfg = SCOPE_FILES.get(scope, {})
    week_file, week_result, week_blocks = week
    macro_file = files_cfg.get("macro_note", "")
    live_file = files_cfg.get("live_week", "")
    live_wanted = bool(live_file) and bool(st.session_state.get(_LIVE_WEEK_KEY % scope, False))
    files = {
        KIND_TRADING: layer_file(KIND_TRADING, trading_file, trading_result),
        KIND_MACRO: layer_file(KIND_MACRO, macro_file,
                               _load_file(macro_file) if macro_file else None),
        KIND_WEEK: layer_file(KIND_WEEK, week_file, week_result),
        KIND_LIVE: layer_file(KIND_LIVE, live_file,
                              _load_file(live_file) if live_wanted else None,
                              requested=live_wanted),
    }
    return build_research_status(
        scope, files, paris_today(time.time()),
        week_blocks=week_blocks, trading_note=note,
    )


def _render_trading_research_status(scope, status):
    """The panel, then the collapsed optional/technical section under it."""
    render_research_status(status)
    with st.expander(RESEARCH_DETAILS_TITLE, expanded=False):
        if status.optional.configured:
            st.checkbox(
                f"Load the optional LIVE WEEK file ({status.optional.filename})",
                key=_LIVE_WEEK_KEY % scope,
                help="LIVE WEEK is an optional, rarely used source. It is only "
                     "downloaded when this box is ticked, and it never changes "
                     "the status of the three core research files.",
            )
        render_research_details(status)


def _render_trading_body(section):
    """One section's text: an article structured for the section's role, or
    the stored text when the sidebar's "Raw text" switch is on. An empty
    section says so."""
    if not (section.body or "").strip():
        st.caption("This section is empty in the source file.")
        return
    render_trading_text(section.body, section.role)


# CSS hooks (st-key-<key>) of the Trading page: the section links and the brief.
TRADING_NAV_KEY = "trading-nav"
TRADING_BRIEF_KEY = "trading-brief"
TRADING_FLASH_KEY = "trading-flash"
TRADING_METADATA_TITLE = "Research metadata & audit"


def _trading_nav(note):
    """[(title, anchor)] of the reading sections this brief actually has."""
    roles = ([ROLE_FLASH] if note.by_role(ROLE_FLASH) else []) + [
        role for role in READING_ROLES if note.by_role(role)]
    return [(ROLE_TITLES[role], ROLE_ANCHORS[role]) for role in roles]


def _render_trading_nav(note):
    """Section links under the Research status panel.

    Plain in-page links to the section headings' anchors: a click scrolls the
    browser and nothing else - no rerun, no download, no change of currency.
    The anchors are the same for every currency, so the links always point at
    the brief on screen.
    """
    links = _trading_nav(note)
    if len(links) < 2:
        return
    with keyed_container(TRADING_NAV_KEY):
        st.markdown(" \u00b7 ".join(f"[{title}](#{anchor})" for title, anchor in links))


def _render_trading_header(note, summary):
    """The two or three lines that stay visible above the brief: the research
    date as written, the horizon line, and any line in which the file states
    a limit on its own reliability. The full header is in the metadata
    section at the foot of the page."""
    bits = []
    if note.as_of:
        bits.append(f"**Research as of:** {escape_inline(note.as_of)}")
    if summary.horizon:
        bits.append(escape_inline(summary.horizon))
    if bits:
        st.caption("  \n".join(bits))
    for line in summary.caveats:
        st.caption(escape_inline(line))


def _render_trading_metadata(note, filename, sections):
    """Collapsed reference material: the file's header exactly as written,
    where the technical details are, and the baseline / appendix sections."""
    with st.expander(TRADING_METADATA_TITLE, expanded=False):
        if note.header_lines:
            st.markdown("#### Header of the file, as written")
            st.markdown("  \n".join(
                guard_prose_line(escape_inline(ln)) for ln in note.header_lines))
        st.caption(
            f"Source file: `{filename}`. Research dates, file versions and "
            "retrieval times are in Research status and its technical details, "
            "at the top of this page."
        )
        st.caption(
            "Shown as written in the source file. The sidebar's View, Importance "
            "and Time window filters apply to the research pages, not to this brief."
        )
        for s in sections:
            st.markdown("#### " + escape_inline(s.header))
            _render_trading_body(s)


def _cutoff_note(role, note):
    """A reminder that a dated section speaks as of the research cutoff, not
    as of the day the page is opened. "" when the file states no date."""
    if not note.as_of:
        return ""
    when = escape_inline(note.as_of)
    if role == ROLE_TODAY:
        return f"Market tape as of the research cutoff: {when}"
    if role == ROLE_AHEAD:
        return (f"Outlook as of the research cutoff: {when}. Dates listed may "
                "have passed since; their outcomes are not shown here.")
    return ""


def tab_trading(state):
    """TRADING: the scope's Trading Brief, structured for a quick read."""
    scope = state["scope"]
    st.header(f"{scope} - Trading Brief")

    if scope in PM_SCOPES:
        st.info(
            f"Trading Briefs are written per currency or region. `{scope}` is a "
            "shared PM file, so it has none. Pick a currency or region to read "
            f"its brief, or open `{scope}` in the Weekly Monitor."
        )
        return

    filename = trading_filename(scope)
    result = _load_file(filename)
    note = (parse_trading_note(result.text, scope=scope, source_file=filename)
            if result.text else None)

    # Research status first: how old each research layer is, and whether the
    # brief was built on the latest WEEK and Macro Note. Shown even when the
    # scope has no Trading Brief, for the layers that do exist.
    week = _trading_week_file(scope)
    status = _trading_research_status(scope, filename, result, note, week)
    if note is not None and note.title:
        st.caption(note.title)
    _render_trading_research_status(scope, status)

    if not result.text:
        if _trading_not_found(result.error) or not result.error:
            st.info(
                f"No Trading Brief has been published for **{scope}** yet "
                f"(`{filename}` is not in the research repository). "
                f"The existing research for {scope} is available now in the "
                f"{_RESEARCH_TAB_NAMES} tabs."
            )
        else:
            st.warning(
                f"`{filename}` could not be retrieved from GitHub and there is "
                f"no saved copy to fall back on. {result.error}"
            )
            st.caption(f"Other research for {scope}: {_RESEARCH_TAB_NAMES} tabs.")
        return

    if result.error:
        st.warning(
            "GitHub could not be reached, so this is the last copy that was "
            f"retrieved. {result.error}"
        )

    # Research dates, the source file and the retrieval time are in the
    # Research status panel above. Here: the research date and horizon as the
    # file writes them, and any caveat it states about itself.
    _render_trading_header(note, header_summary(note))

    if not note.structured:
        st.info(
            "This file does not use the lettered section layout, so the full "
            "note is shown as written."
        )
        render_research_text(note.text)
        _render_trading_metadata(note, filename, [])
    else:
        _render_trading_nav(note)

        with keyed_container(TRADING_BRIEF_KEY):
            flash = note.by_role(ROLE_FLASH)
            if flash:
                with keyed_container(TRADING_FLASH_KEY, border=True):
                    st.subheader(ROLE_TITLES[ROLE_FLASH], anchor=ROLE_ANCHORS[ROLE_FLASH])
                    for s in flash:
                        _render_trading_body(s)

            number = 0
            for role in READING_ROLES:
                sections = note.by_role(role)
                if not sections:
                    continue
                number += 1
                st.subheader(f"{number}. {ROLE_TITLES[role]}", anchor=ROLE_ANCHORS[role])
                # Under the display title, only what the source header adds
                # to it ("3-6 MONTHS"); the header itself is in Raw source.
                lines = []
                if len(sections) == 1:
                    subtitle = section_subtitle(sections[0])
                    if subtitle:
                        lines.append(escape_inline(subtitle))
                cutoff = _cutoff_note(role, note)
                if cutoff:
                    lines.append(cutoff)
                if lines:
                    st.caption("  \n".join(lines))
                for s in sections:
                    if len(sections) > 1:
                        st.markdown("#### " + escape_inline(s.title))
                    _render_trading_body(s)

            # Sections the layout does not recognise are still part of the
            # note: shown open, under their own titles, after the reading
            # sections.
            for s in note.by_role(ROLE_OTHER):
                st.subheader(escape_inline(s.header))
                _render_trading_body(s)

        # Compressed Week Note: the Trading file's own if it has one, else the
        # newest compressed note of the scope's WEEK file, labelled as such.
        own = note.by_role(ROLE_COMPRESSED)
        if own:
            with st.expander(ROLE_TITLES[ROLE_COMPRESSED], expanded=False):
                for s in own:
                    st.caption(s.header)
                    _render_trading_body(s)
        else:
            label, body, week_file = _latest_compressed_week_note(scope, week)
            if body:
                title = ROLE_TITLES[ROLE_COMPRESSED]
                if label:
                    title += f"  -  data window {label}"
                with st.expander(title, expanded=False):
                    st.caption(
                        f"From `{week_file}`, the latest finalized week. The "
                        "Trading file has no compressed note of its own."
                    )
                    if raw_text_mode():
                        st.code(body, language="text", wrap_lines=True)
                    else:
                        st.markdown(to_markdown(body, min_heading_level=4))

        # Reference material: the file's header and its baseline / appendix
        # sections, kept in full, collapsed.
        _render_trading_metadata(
            note, filename, note.by_role(ROLE_BASELINE) + note.by_role(ROLE_APPENDIX))

    with st.expander(f"Raw source  -  {filename}", expanded=False):
        st.caption("The file exactly as stored, for verification.")
        st.code(result.text, language="text", wrap_lines=True)


# --- Week Recap tab ---------------------------------------------------------
#
# Section I (COMPRESSED WEEK NOTE) of the most recent weeks,
# stacked newest-first so you read back through time by scrolling down. Two
# weeks by default -- the comparison the note is usually read for.
_RECAP_WEEK_OPTIONS = [1, 2, 3, 4, 6, 8]
_RECAP_DEFAULT_WEEKS = 2


# A standalone run of 2-4 asterisks: an importance flag ("**** US - CPI"), not
# markdown emphasis. Must be whitespace-delimited on both sides, which is what
# separates it from a `**bold**` pair or a `* ` bullet.
_IMPORTANCE_FLAG_RE = re.compile(r"(?<!\S)(\*{2,4})(?!\S)")


def _escape_importance_flags(text):
    """Escape bare importance flags so markdown renders them literally.

    Compressed notes are markdown: ~28 bullets and ~28 bold pairs each, which
    is unreadable as preformatted text. But they also carry bare importance
    flags, and `* **** **Employment Situation**` hands markdown an unmatched
    emphasis run that swallows the flag. Escaping just the standalone runs
    keeps `****` visible while leaving real `**bold**` and `* ` bullets alone.

    Content is unchanged -- this only escapes markup so the stored text renders
    as written.
    """
    if not text:
        return text
    # Also escape '$' and '~': a pair of either in one paragraph would be
    # typeset as LaTeX / struck through and garble the figures between them.
    return escape_literals(_IMPORTANCE_FLAG_RE.sub(
        lambda m: "\\" + "\\".join(m.group(1)), text
    ))


def _recap_entries(blocks):
    """Weekly blocks paired with their compressed note, most recent first.

    Sorted by data-window end then start, both descending. Blocks with no
    window sink to the bottom in stable document order. `body` is the section
    I text, or "" for a week that predates the A-I format.
    """
    entries = []
    for i, b in enumerate(blocks or []):
        label, start, end = block_data_window(b)
        entries.append({
            "block": b,
            "label": label,
            "start": start,
            "end": end,
            "body": week_section_text(b, "compressed"),
            "idx": i,
        })
    entries.sort(
        key=lambda e: (e["end"] or _dt.date.min,
                       e["start"] or _dt.date.min,
                       -e["idx"]),
        reverse=True,
    )
    return entries


def _recap_week_choices(available):
    """Week-count options for the picker, capped at what the file actually has."""
    choices = [n for n in _RECAP_WEEK_OPTIONS if n <= available]
    if available and available not in choices:
        choices.append(available)
    return sorted(set(choices))


def _recap_subsection_titles(entries):
    """Every `###` subsection title across the shown weeks, in document order.

    Newest week first, so its running order sets the option order; titles a
    newer note dropped still appear, appended where an older week has them.
    """
    seen = []
    for entry in entries or []:
        for title in subsection_titles(entry.get("body") or ""):
            if title not in seen:
                seen.append(title)
    return seen


def _seed_recap_sections(session_state, key, options):
    """Default the subsection picker to everything, and keep it valid.

    First render selects all. On later renders the stored selection is pruned
    to options that still exist (weeks change, and a note may drop a
    subsection), because streamlit rejects a default holding values that are
    no longer in `options`. A selection pruned to nothing falls back to all,
    so the tab can't get stuck showing an empty note.
    """
    if key not in session_state:
        session_state[key] = list(options)
        return session_state[key]
    kept = [t for t in session_state[key] if t in options]
    session_state[key] = kept if kept else list(options)
    return session_state[key]


def tab_week_recap(state):
    """WEEK RECAP: the compressed note (I) for the last N weeks, newest first."""
    scope = state["scope"]

    # Always the scope's canonical frozen WEEK file -- the recap is about the
    # week object itself, so it doesn't follow the sidebar's view selector
    # (which can point at a macro note or PM file that has no section I).
    scope_file = SCOPE_FILES.get(scope, {}).get("frozen_week", "")

    st.header(f"{scope} - Week Recap")
    if not scope_file:
        st.warning(f"No weekly file configured for `{scope}`.")
        return

    result = _load_file(scope_file)
    if result.error:
        st.warning(result.error)
    if not result.text:
        st.info(f"No content available for `{scope_file}`.")
        return

    blocks = extract_blocks(result.text, source_file=result.filename)
    scope_blocks = [b for b in blocks if b.region == scope] or blocks
    entries = _recap_entries(scope_blocks)
    with_note = [e for e in entries if e["body"]]

    st.caption(
        f"File: `{scope_file}`  |  Scope: `{scope}`  |  {source_badge(result)}"
    )

    if not with_note:
        st.info(
            f"No compressed week note (section I) in `{scope_file}`. Notes "
            "written before the A-I format don't have one - read those in "
            "full on the Weekly Monitor tab."
        )
        return

    choices = _recap_week_choices(len(with_note))
    default = (_RECAP_DEFAULT_WEEKS if _RECAP_DEFAULT_WEEKS in choices
               else choices[-1])
    ctl = st.columns([2, 3])
    count = ctl[0].selectbox(
        "Weeks to show",
        options=choices,
        index=choices.index(default),
        key=f"wr_count_{scope}",
        help="Most recent weeks first, newest on the left.",
    )
    raw = ctl[1].checkbox(
        "Raw text",
        value=False,
        key=f"wr_raw_{scope}",
        help="Show the note exactly as stored, markdown syntax and all. "
             "Off renders it as written.",
    )
    raw = raw or raw_text_mode()      # the sidebar switch covers every tab

    shown = with_note[:count]

    # Subsection picker: the note's own ### parts (Regime / Scoreboard / Major
    # Release Tape / ...). Everything is selected by default; narrowing it
    # reads one part across several weeks instead of whole notes.
    titles = _recap_subsection_titles(shown)
    selected = None
    if titles:
        sec_key = f"wr_sections_{scope}"
        _seed_recap_sections(st.session_state, sec_key, titles)
        selected = st.multiselect(
            "Parts of the note to show",
            options=titles,
            key=sec_key,
            help="All parts by default. Narrow it to compare one part "
                 "week over week.",
        )

    skipped = len(entries) - len(with_note)
    if skipped:
        st.caption(
            f"{skipped} older week(s) in this file have no compressed note "
            "and are not shown here."
        )

    if titles and not selected:
        st.info("Select at least one part of the note to show.")
        return

    # Stacked top to bottom, most recent first -- a compressed note is a column
    # of prose, and side-by-side columns cut it too narrow to read.
    for i, entry in enumerate(shown):
        label = entry["label"] or (entry["block"].stem + " (no data window)")
        body = filter_subsections(entry["body"], selected)
        # `##`, so the week header outranks the note's own `###` subsections.
        st.markdown(f"## {label}")
        if not (body or "").strip():
            st.caption("None of the selected parts appear in this week's note.")
        elif raw:
            st.code(body, language="text", wrap_lines=True)
        else:
            st.markdown(promote_list_labels(_escape_importance_flags(body)))
        if i < len(shown) - 1:
            st.divider()


# --- Weekly Monitor note views ---------------------------------------------
#
# The canonical WEEK object is a lettered spine A-I. A-H are the authoritative
# intelligence; I is a compressed derivative the note author wrote, which we
# display verbatim and never regenerate from A-H.
_WEEK_VIEW_PM = "PM view - compressed note (I)"
_WEEK_VIEW_ANALYSIS = "Full analysis (A, B, D-H)"
_WEEK_VIEW_ARCHIVE = "Release archive (C)"
_WEEK_VIEW_FULL = "Full note (A-I)"
_WEEK_VIEWS = [_WEEK_VIEW_PM, _WEEK_VIEW_ANALYSIS, _WEEK_VIEW_ARCHIVE, _WEEK_VIEW_FULL]

# Narrative sections each view renders as text. C (the release archive) is not
# listed: it is rendered as release cards, not as a raw body. D is included in
# the analysis views, where it replaces the standalone tape card.
_WEEK_VIEW_SECTIONS = {
    _WEEK_VIEW_PM: ["compressed"],
    _WEEK_VIEW_ANALYSIS: ["synthesis", "scoreboard", "central_bank_tape",
                          "signal_tension", "key_releases", "red_team",
                          "fx_consensus"],
    _WEEK_VIEW_ARCHIVE: [],
    _WEEK_VIEW_FULL: ["synthesis", "scoreboard", "central_bank_tape",
                      "signal_tension", "key_releases", "red_team",
                      "fx_consensus", "compressed"],
}

# Views that render the section-C release cards.
_WEEK_VIEWS_WITH_RELEASES = {_WEEK_VIEW_ARCHIVE, _WEEK_VIEW_FULL}

# How many of the most recent weeks the Week selector opens on. A file with
# this many weeks or fewer simply opens on "All weeks".
_WM_DEFAULT_WEEKS = 4


def _default_week_view(blocks):
    """The Weekly Monitor's default note view: the release archive, always.

    The monitor opens on the week-by-week release cards; the compressed note
    (section I) is one Note-view switch away and has its own Week Recap tab.
    `blocks` is accepted but unused so the seeding logic and the tests keep a
    single place to ask.
    """
    return _WEEK_VIEW_ARCHIVE


def _seed_week_view(session_state, key, default_view):
    """Seed the note-view picker without overriding a manual choice.

    Streamlit ignores a selectbox's `index=` once the keyed widget has a value
    in session_state, so the default has to be written in directly. Only writes
    when the key is absent, or when the previously seeded default has changed
    (i.e. the user moved to a scope/week whose format differs).
    """
    prev_key = key + "__seeded"
    if key not in session_state or session_state.get(prev_key) != default_view:
        session_state[key] = default_view
        session_state[prev_key] = default_view
    return session_state[key]


def tab_weekly_monitor(state):
    scope = state["scope"]
    view = state["view"]
    levels = state["levels"]
    scope_file = SCOPE_FILES.get(scope, {}).get(view, "")

    header_cols = st.columns([3, 2])
    header_cols[0].header(f"{scope} - {_view_display(view)}")
    if levels:
        header_cols[1].caption("Importance: " + " ".join(levels))

    if not scope_file:
        st.warning(f"No `{_view_display(view)}` file configured for `{scope}`.")
        return

    result = _load_file(scope_file)
    if result.error:
        st.warning(result.error)
    if not result.text:
        st.info(f"No content available for `{scope_file}`.")
        return

    blocks = extract_blocks(result.text, source_file=result.filename)
    scope_blocks = [b for b in blocks if b.region == scope] or blocks
    if not scope_blocks:
        st.info(f"No `{scope}` blocks parsed from `{scope_file}`.")
        return

    # File / region heading once, with source + timestamp.
    st.caption(
        f"File: `{scope_file}`  |  Region: `{scope}`  |  {source_badge(result)}"
    )

    # Build (label, block, start, end) entries so the Week selector can rank
    # by date even when only an inferred range is available.
    entries = []
    for b in scope_blocks:
        label, start, end = block_data_window(b)
        entries.append({"label": label, "block": b, "start": start, "end": end})

    # For an individual DM/EM currency, the regional bucket file
    # (DM_WEEK.txt / EM_WEEK.txt) may carry weeks more recent than the
    # currency's own frozen file. Fold those windows into the same entry
    # list -- being the newest they sort to the top and join the Week
    # selector -- showing ONLY this country's release cards for them
    # (no week summary, no central-bank tape, no narrative sections).
    regional_scope = ("DM" if scope in CURRENCY_SCOPES_DM
                      else "EM" if scope in CURRENCY_SCOPES_EM
                      else None)
    regional_file = (SCOPE_FILES.get(regional_scope, {}).get("frozen_week", "")
                     if regional_scope else "")
    scope_countries = set(SCOPE_COUNTRIES.get(scope, []))
    if regional_file and scope_countries:
        latest_end = max(
            (e["end"] or e["start"] for e in entries if e["end"] or e["start"]),
            default=None,
        )
        reg_result = _load_file(regional_file)
        if not reg_result.error and reg_result.text:
            reg_blocks = extract_blocks(
                reg_result.text, source_file=reg_result.filename
            )
            reg_blocks = ([b for b in reg_blocks if b.region == regional_scope]
                          or reg_blocks)
            _EXCLUDED_SECTIONS = set(NARRATIVE_SECTION_IDS) | {"central_bank_tape"}
            for b in reg_blocks:
                label, start, end = block_data_window(b)
                newest = end or start
                if newest is None:
                    continue
                if latest_end is not None and newest <= latest_end:
                    continue
                rels = [
                    r for r in dedup_releases(extract_releases(b))
                    if getattr(r, "section", "data") not in _EXCLUDED_SECTIONS
                    and scope_countries.intersection(r.countries or [])
                ]
                if rels:
                    entries.append({
                        "label": label, "block": b, "start": start, "end": end,
                        "regional_releases": rels, "source": regional_file,
                    })

    # Sort weekly entries with most recent first. Blocks without any date
    # information sink to the bottom in stable order.
    entries.sort(
        key=lambda e: (e["start"] or _dt.date.min),
        reverse=True,
    )

    # Week selector if there is more than one weekly entry. Aggregate options
    # first ("All weeks", then "Last N weeks" when the file holds more than
    # N), then one entry per week, newest first.
    if len(entries) > 1:
        has_recent = len(entries) > _WM_DEFAULT_WEEKS
        options = ["All weeks"]
        if has_recent:
            options.append(f"Last {_WM_DEFAULT_WEEKS} weeks")
        n_aggregate = len(options)
        options += [
            (e["label"] or f"{e['block'].stem} (no window)")
            + (f"  -  {e['source']}" if e.get("source") else "")
            for e in entries
        ]
        choice = st.selectbox(
            "Week",
            options=list(range(len(options))),
            format_func=lambda i: options[i],
            index=1 if has_recent else 0,  # default = "Last 4 weeks" when available
            key=f"wm_week_{scope}_{view}",
        )
        if choice == 0:
            selected_entries = entries
        elif has_recent and choice == 1:
            selected_entries = entries[:_WM_DEFAULT_WEEKS]
        else:
            selected_entries = [entries[choice - n_aggregate]]
    else:
        selected_entries = entries

    # Which parts of the lettered A-I spine to show. Default is the PM view
    # when the displayed weeks actually have a section I, else the release
    # archive (see _default_week_view).
    view_key = f"wm_note_view_{scope}_{view}"
    _seed_week_view(
        st.session_state, view_key,
        _default_week_view([e["block"] for e in selected_entries
                            if e.get("regional_releases") is None]),
    )
    note_view = st.selectbox(
        "Note view",
        options=_WEEK_VIEWS,
        key=view_key,
        help="A-H are the authoritative week object; I is the author's "
             "compressed PM version of it, shown verbatim. Notes predating "
             "the A-I format have only A, B, C plus unlettered narrative "
             "sections, and fall back to the release archive.",
    )
    show_releases = note_view in _WEEK_VIEWS_WITH_RELEASES

    if show_releases:
        sort_desc = st.checkbox(
            "Sort releases newest-first",
            value=False,
            key=f"wm_sort_{scope}_{view}",
            help="Off = chronological order (Mon to Fri). On = newest first.",
        )
    else:
        sort_desc = False

    min_importance = min(levels, key=len) if levels else None

    for entry in selected_entries:
        b = entry["block"]
        label = entry["label"]
        regional_rels = entry.get("regional_releases")
        suffix = f"  -  from `{entry['source']}`" if regional_rels is not None else ""
        if label:
            st.markdown(f"### Data window: {label}{suffix}")
        else:
            st.markdown(f"### {b.stem} (no data window declared){suffix}")

        if regional_rels is not None:
            # Regional supplement week: country-filtered release cards only.
            # These weeks are borrowed from the regional file and carry no
            # narrative spine of their own, so the note view doesn't apply.
            releases = list(regional_rels)
        else:
            # Narrative sections for the selected view, in the note's own
            # document order. The PM view opens expanded -- it exists to be
            # read at a glance.
            n_sections = render_week_note_sections(
                b, _WEEK_VIEW_SECTIONS[note_view],
                expanded=(note_view == _WEEK_VIEW_PM),
            )
            if not n_sections and not show_releases:
                missing = ("compressed note (I)" if note_view == _WEEK_VIEW_PM
                           else "narrative sections")
                st.info(
                    f"This week's note has no {missing}. It predates the A-I "
                    f"format - switch to `{_WEEK_VIEW_ARCHIVE}` to read it."
                )
            if not show_releases:
                continue

            if note_view == _WEEK_VIEW_ARCHIVE:
                # Per-week narrative summary (Synthesis / Scoreboard / Signal
                # Tension / Key Releases / Red Team), collapsed by default with
                # the scoreboard glyphs in the row. Sits between the data-window
                # header and the cards. Skipped in the Full note view, which
                # already renders those sections individually.
                render_week_summary(b)

            releases = extract_releases(b)
            # Dedup by stable key (country|normalized|date|importance) so the
            # same Reuters event parsed twice in the same archive doesn't
            # surface twice.
            releases = dedup_releases(releases)
        if min_importance:
            releases = filter_releases(releases, min_importance=min_importance)

        # The CENTRAL BANK TAPE section is grouped into a single card shown
        # AFTER the data releases, rather than as peer cards interleaved by
        # date. Split it out here.
        #
        # The narrative sections (E SIGNAL TENSION CHECK, F KEY RELEASES, G RED
        # TEAM, H MARKET-CONSENSUS SCAN, I COMPRESSED NOTE) only *reference*
        # releases -- they are commentary, not the release archive. Their
        # importance-flagged, country-dashed lines (e.g. "**** Japan - CGPI
        # (10 Jun)") otherwise get parsed as phantom peer release cards that
        # duplicate the real archive entries. Keep them out of the data stream.
        # NOTE: "archive" (section C) and "synthesis"/"scoreboard" (A/B) are
        # intentionally NOT excluded -- C carries the *real* releases.
        if regional_rels is not None:
            cb_releases = []
            data_releases = releases
            tape_text = ""
        else:
            cb_releases = [r for r in releases
                           if getattr(r, "section", "data") == "central_bank_tape"]
            data_releases = [r for r in releases
                             if getattr(r, "section", "data") != "central_bank_tape"
                             and getattr(r, "section", "data") not in NARRATIVE_SECTION_IDS]
            tape_text = extract_central_bank_tape_text(b)

        if not data_releases and not (cb_releases or tape_text):
            st.info("No releases at the selected importance in this week.")
            continue

        # Stable sort: by parsed date (asc by default), preserving original
        # order on ties (which mirrors how the source file is laid out).
        def _sort_key(idx_r):
            idx, r = idx_r
            d = parse_release_date(r.date_str) or _dt.date.min
            return (d, idx)

        indexed = list(enumerate(data_releases))
        indexed.sort(key=_sort_key, reverse=sort_desc)
        sorted_releases = [r for _, r in indexed]

        st.caption(f"{len(sorted_releases)} release(s) in this window")
        for r in sorted_releases:
            render_release_card(r, default_expanded=False, pm_summary=True)

        # Central Bank Tape last, as one grouped card. Only in the archive
        # view -- the analysis and full-note views already render section D
        # in its own right, and two copies of the tape is worse than none.
        if (cb_releases or tape_text) and note_view == _WEEK_VIEW_ARCHIVE:
            render_central_bank_tape(tape_text, cb_releases)


# Macro Synthesis cross-week view: signal expanders in this fixed order.
_SYNTH_SIGNAL_ORDER = [
    "Growth", "Labor", "Inflation", "Policy Constraint", "Financial Conditions",
]
_SYNTH_DEFAULT_WEEKS = 4


def tab_macro_synthesis(state):
    """Cross-week Macro Synthesis view for the selected scope.

    Compares the most recent N weeks (default 4, newest-first):
      - one expander gathering each week's A. MACRO SYNTHESIS prose, and
      - one expander per scoreboard signal (Growth, Labor, Inflation, Policy
        Constraint, Financial Conditions) gathering that signal's line and
        supporting evidence across the weeks.
    The release archive (C) and central bank tape are NOT shown here.
    """
    scope = state["scope"]
    scope_file = SCOPE_FILES.get(scope, {}).get("frozen_week", "")
    st.header(f"{scope} - Macro Synthesis")
    if not scope_file:
        st.info(f"No `Frozen week` file configured for `{scope}`.")
        return

    result = _load_file(scope_file)
    if result.error:
        st.warning(result.error)
    if not result.text:
        st.info(f"No content available for `{scope_file}`.")
        return

    blocks = extract_blocks(result.text, source_file=result.filename)
    scope_blocks = [b for b in blocks if b.region == scope] or blocks
    if not scope_blocks:
        st.info(f"No `{scope}` weekly blocks parsed from `{scope_file}`.")
        return

    st.caption(
        f"File: `{scope_file}`  |  Scope: `{scope}`  |  {source_badge(result)}"
    )

    # Week entries, newest-first.
    entries = []
    for b in scope_blocks:
        label, start, end = block_data_window(b)
        entries.append({"block": b, "label": label, "start": start, "end": end})
    entries.sort(key=lambda e: e["start"] or _dt.date.min, reverse=True)

    # How many recent weeks to compare (default 4).
    if len(entries) > 1:
        n_weeks = st.number_input(
            "Weeks to compare (most recent)",
            min_value=1,
            max_value=len(entries),
            value=min(_SYNTH_DEFAULT_WEEKS, len(entries)),
            step=1,
            key=f"ms_nweeks_{scope}",
        )
    else:
        n_weeks = 1
    recent = entries[: int(n_weeks)]

    parsed = [(e, extract_macro_synthesis(e["block"])) for e in recent]
    if not any(syn["synthesis"] or syn["signals"] for _e, syn in parsed):
        st.info(
            "No A/B synthesis sections found in the recent weeks. The file "
            "may not yet contain the synthesis layer for this window."
        )
        return

    def _wk(entry):
        return entry["label"] or entry["block"].stem

    # 1) MACRO SYNTHESIS prose across weeks (newest-first).
    syn_header = next(
        (syn["synthesis_header"] for _e, syn in parsed if syn["synthesis_header"]),
        f"{scope} WEEK — MACRO SYNTHESIS",
    )
    syn_label = syn_header
    if len(syn_label) > 3 and syn_label[0] in "ABCD" and syn_label[1:3] == ". ":
        syn_label = syn_label[3:]
    with st.expander(syn_label, expanded=False):
        any_syn = False
        for e, syn in parsed:
            if syn["synthesis"]:
                any_syn = True
                st.markdown(f"**{_wk(e)}**")
                render_research_text(syn["synthesis"])
        if not any_syn:
            st.caption("No synthesis prose in the selected weeks.")

    # 2) One expander per scoreboard signal, in the requested order, each
    #    gathering that signal across the weeks (newest-first).
    for sig_name in _SYNTH_SIGNAL_ORDER:
        rows = []
        for e, syn in parsed:
            match = next((s for s in syn["signals"] if s[0] == sig_name), None)
            if match:
                rows.append((e, match))
        if not rows:
            continue
        latest_glyph = rows[0][1][1]
        with st.expander(f"{sig_name}: {latest_glyph}", expanded=False):
            for e, (name, glyph, evidence) in rows:
                st.markdown(f"**{_wk(e)}**")
                body = f"{name}: {glyph}\n{evidence}".rstrip()
                render_research_text(body)

    # 3) KEY RELEASES TO DIG INTO across weeks (newest-first). The section
    #    name carries the count ("3 KEY RELEASES" / "5 KEY RELEASES"); use the
    #    latest week's header for the band label.
    kr_rows = [(e, syn) for e, syn in parsed if syn.get("key_releases")]
    if kr_rows:
        kr_label = next(
            (syn["key_releases_header"] for _e, syn in parsed
             if syn.get("key_releases_header")),
            "KEY RELEASES TO DIG INTO",
        )
        with st.expander(kr_label, expanded=False):
            for e, syn in kr_rows:
                st.markdown(f"**{_wk(e)}**")
                render_research_text(syn["key_releases"])


_MACRO_NOTE_VIEWS = ["Latest note only", "Previous notes", "All notes archive"]


def _macro_note_versions(blocks):
    """Order parsed note blocks (in document order) so the most recent
    version is first. Returns (block, window label, start, end, index) tuples.

    The ordering itself is `core.freshness.order_macro_versions`, shared with
    the Trading page's Research Status panel so that both always name the same
    latest note. Each version is dated by what its own header states -- an
    "As of" line in any of the spellings in use, an "Updated through" or
    "Information cut-off" line, a "Reference date", a legacy "Date:" -- and
    only then by its data window. Until this was shared, only a plain
    `As of:` line was read, and a newer note written as `**As of:** ...` or
    with a `Reference date:` ranked below older notes. Undated notes go last;
    the file's own order (newest on top) breaks ties.
    """
    out = []
    for v in order_macro_versions(blocks):
        label, start, end = block_data_window(v.block)
        out.append((v.block, label, start, end, v.index))
    return out


def _seed_macro_note_picker(session_state, sidebar_scope, note_options):
    """Keep the Macro Notes file picker following the sidebar scope.

    Streamlit ignores a selectbox's `index=` argument once that keyed widget
    already has a value in session_state, so on reruns the picker would stay
    stuck on whatever file it first showed even after the user changes the
    sidebar scope. This re-seeds `mn_select` to the scope's own macro note
    whenever the sidebar scope changes to a scope that HAS one.

    Behavior:
      - First render, or scope changed to one with its own note -> seed to it.
      - Scope changed to one with NO note (e.g. CAD) -> leave the current pick.
      - Same scope across reruns -> leave the user's manual pick untouched.

    Mutates `session_state` in place; returns the resolved default index.
    """
    matched_idx = None
    for i, (s, _) in enumerate(note_options):
        if s == sidebar_scope:
            matched_idx = i
            break
    default_idx = matched_idx if matched_idx is not None else 0
    if session_state.get("mn_last_scope") != sidebar_scope:
        session_state["mn_last_scope"] = sidebar_scope
        if matched_idx is not None:
            session_state["mn_select"] = matched_idx
    if "mn_select" not in session_state:
        session_state["mn_select"] = default_idx
    return default_idx


# --- Macro Notes presentation helpers ---------------------------------------
#
# Display only. Nothing here touches parsing, version detection or a block's
# stored raw_text: each helper takes a note's text and returns or renders a
# view of it. The Markdown in the note stays the source of truth.

# A structural wrapper marker on its own line -- <<CAD_MACRO_NOTE_BEGIN>>,
# <<<USD_MACRO_NOTE_END>>>. Parser scaffolding, never research content.
_MACRO_NOTE_MARKER_RE = re.compile(
    r"^[ \t]*<{2,3}[A-Z0-9_]+_(?:BEGIN|END)>{2,3}[ \t]*$", re.M
)

# The compressed-note heading: "# I. COMPRESSED NOTE" or "## I. COMPRESSED
# NOTE", tolerating only surrounding whitespace and case. Deliberately narrow:
# a looser match could cut ordinary note text ("the compressed note says...").
_COMPRESSED_HEADING_RE = re.compile(
    r"^[ \t]*#{1,2}[ \t]*I\.[ \t]+COMPRESSED[ \t]+NOTE[ \t]*$", re.M | re.I
)

_MD_H1_RE = re.compile(r"^[ \t]*#[ \t]+\S", re.M)
_MD_H2_RE = re.compile(r"^[ \t]*##[ \t]+\S", re.M)


def _strip_macro_note_markers(text):
    """Drop <<STEM_BEGIN>> / <<STEM_END>> wrapper lines from a note's text."""
    if not text:
        return ""
    return _MACRO_NOTE_MARKER_RE.sub("", text).strip("\n")


def _split_compressed_note(text):
    """Return (full_note, compressed_note) for display. Pure.

    `full_note` is the marker-stripped text up to, but not including, the
    "# I. COMPRESSED NOTE" heading. `compressed_note` is the body under that
    heading -- the heading line itself is dropped because the page supplies
    its own -- or None when the note has no such section. A heading with
    nothing under it yields "" (present but empty). The first match wins.
    """
    cleaned = _strip_macro_note_markers(text)
    if not cleaned:
        return "", None
    m = _COMPRESSED_HEADING_RE.search(cleaned)
    if not m:
        return cleaned, None
    full = cleaned[:m.start()].rstrip()
    compressed = cleaned[m.end():].strip("\n")
    return full, (compressed if compressed.strip() else "")


def _note_has_h1(text):
    """True when the note carries its own Markdown H1 title."""
    return bool(text) and _MD_H1_RE.search(_strip_macro_note_markers(text)) is not None


def _split_note_head(full_note):
    """(head, body): the H1 + metadata block before the first '## ' heading.

    Lets the title and its As-of / Horizon lines sit above the compressed
    block while the sections follow below it. Nothing is dropped: head + body
    is the whole note. A note with no '## ' heading has an empty head.
    """
    if not full_note:
        return "", ""
    m = _MD_H2_RE.search(full_note)
    if not m:
        return "", full_note
    return full_note[:m.start()].rstrip(), full_note[m.start():]


def _markdown_for_display(text):
    """Make note text render faithfully through st.markdown, content unchanged.

    * Every source line break is honoured (two-space hard break). These notes
      put "As of date:" / "Horizon:" and each signal-board row on consecutive
      lines with no blank line between; plain Markdown would fold them into
      one paragraph. Paragraphs in the notes are single lines, so authored
      Markdown is unaffected. Blank lines stay blank.
    * Bare importance flags ("****") are escaped so Markdown prints them
      rather than eating them as emphasis -- same rule as the Week Recap.
    """
    if not text:
        return ""
    escaped = _escape_importance_flags(text)
    return "\n".join((ln + "  ") if ln.strip() else ln
                     for ln in escaped.split("\n"))


def _render_macro_note_content(text):
    """Render one macro-note version as a research page.

    Layout when the note carries "# I. COMPRESSED NOTE":
        title + metadata (the note's own H1 block)
        PM COMPRESSED NOTE           (bordered, 30-60 second read)
        --- divider ---
        Full Macro Note              (everything else, compressed part removed)

    Otherwise the whole note, formatted. Legacy plain-text notes render the
    same way; only the display order changes, never the source text.
    """
    full, compressed = _split_compressed_note(text)
    if not full and not compressed:
        st.info("This note version is empty.")
        return

    if raw_text_mode():
        # Sidebar "Raw text": the stored version, verbatim and in file order.
        st.code(text, language="text", wrap_lines=True)
        return

    if compressed:
        head, body = _split_note_head(full) if _note_has_h1(full) else ("", full)
        if head:
            st.markdown(_markdown_for_display(head))
        with st.container(border=True):
            st.markdown("### PM COMPRESSED NOTE")
            st.caption("30\u201360 second read")
            st.markdown(_markdown_for_display(compressed))
        st.divider()
        st.markdown("### Full Macro Note")
        if body:
            st.markdown(_markdown_for_display(body))
        return

    st.markdown(_markdown_for_display(full))


def tab_macro_notes(state):
    st.header("Macro Notes")
    note_options = [
        (scope, SCOPE_FILES[scope]["macro_note"])
        for scope in ALL_SCOPES
        if SCOPE_FILES[scope].get("macro_note")
    ]
    if not note_options:
        st.info("No macro note files configured.")
        return

    # Scope-aware default: pre-select the macro note tied to the sidebar
    # scope (e.g. sidebar=USD -> USD_MACRO_NOTE.txt). Streamlit ignores the
    # `index=` arg once a keyed widget's value lives in session_state, so this
    # helper re-seeds `mn_select` whenever the sidebar scope changes.
    sidebar_scope = (state or {}).get("scope", "")
    _seed_macro_note_picker(st.session_state, sidebar_scope, note_options)

    cols = st.columns([3, 2])
    labels = [f"{s}  -  {fn}" for s, fn in note_options]
    idx = cols[0].selectbox(
        "Macro note file",
        options=list(range(len(note_options))),
        format_func=lambda i: labels[i],
        key="mn_select",
        help="Default tracks the sidebar scope. Pick another to view it.",
    )
    view_mode = cols[1].selectbox(
        "View",
        options=_MACRO_NOTE_VIEWS,
        index=0,
        key="mn_view_mode",
        help="Latest = most recent note version only. "
             "Previous = older versions as collapsed cards. "
             "Archive = latest + all previous, all collapsed.",
    )

    scope, filename = note_options[idx]
    result = _load_file(filename)
    if result.error:
        st.warning(result.error)
    if not result.text:
        st.info(f"No content available for `{filename}`.")
        return

    blocks = extract_macro_note_versions(result.text, source_file=result.filename)
    versions = _macro_note_versions(blocks)
    if not versions:
        st.info(f"No note versions parsed from `{filename}`.")
        return

    latest_block, latest_label, latest_start, latest_end, latest_idx = versions[0]
    previous = versions[1:]
    latest_version = describe_macro_version(latest_block, latest_idx)

    # File / scope / latest window header - shown ONCE at the top, never
    # repeated before each historical block.
    header_bits = [f"File: `{filename}`", f"Scope: `{scope}`",
                   source_badge(result)]
    if latest_label:
        header_bits.append(f"Latest data window: {latest_label}")
    elif latest_end:
        header_bits.append(f"Latest as-of: {latest_end.isoformat()}")
    if latest_version.date:
        header_bits.append(
            f"Latest note dated {fmt_date(latest_version.date)} ({latest_version.date_label})")
    st.caption("  |  ".join(header_bits))
    undated = undated_above_latest(order_macro_versions(blocks))
    if undated:
        st.caption(
            f"{undated} version(s) higher in the file carry no readable date; "
            "the latest note is chosen among the dated versions only."
        )

    if view_mode == "Latest note only":
        # A note that opens with its own H1 is titled by it; only a legacy
        # plain-text note gets the synthetic scope heading, so there is never
        # a "### CAD - Macro Note" stacked on "# CAD Macro Note - ...".
        if not _note_has_h1(latest_block.raw_text):
            st.markdown(f"### {scope} - Macro Note")
        if latest_label:
            st.caption(f"Data window: {latest_label}")
        _render_macro_note_content(latest_block.raw_text)
        if previous:
            st.caption(
                f"{len(previous)} earlier version(s) hidden. "
                "Switch View to 'Previous notes' or 'All notes archive' to see them."
            )
        return

    if view_mode == "Previous notes":
        if not previous:
            st.info("No previous note versions in this file.")
            return
        st.caption(f"{len(previous)} previous version(s).")
        for blk, lbl, s, e, _ in previous:
            label = lbl or (e.isoformat() if e else f"{blk.stem} (no window)")
            with st.expander(f"Data window: {label}", expanded=False):
                _render_macro_note_content(blk.raw_text)
        return

    # Archive mode: latest + all previous, all collapsed in one timeline.
    st.caption(f"{len(versions)} note version(s) in archive.")
    for j, (blk, lbl, s, e, _) in enumerate(versions):
        label = lbl or (e.isoformat() if e else f"{blk.stem} (no window)")
        prefix = "Latest" if j == 0 else "Previous"
        with st.expander(f"{prefix}  -  Data window: {label}", expanded=False):
            _render_macro_note_content(blk.raw_text)


_CONFIDENCE_ICON = {"High": "H", "Medium": "M", "Low": "L"}
_CATALOGUE_THEMES = ["Inflation", "Labor", "Growth", "Policy", "External", "Housing"]


def _release_sort_key(r):
    d = parse_release_date(r.date_str) or parse_release_date(r.raw_block)
    return d or _dt.date.min


def _catalogue_sort_key(r):
    """Catalogue chronology sorts by reference period (what the release
    describes), with the publication date as a tiebreak.

    Period-less releases sink to the bottom so a delayed publication for
    Mar can never outrank a fresh print for Apr. The publication date is
    used only to break ties between releases for the same period (e.g.
    a frozen vs live read of the same Mar CPI).
    """
    period = getattr(r, "reference_period", None) or ""
    pub = parse_release_date(r.date_str) or _dt.date.min
    return (period, pub)


_EXPORT_SEPARATOR = "-" * 50


def format_release_export(country, release_name, releases, *, limit=None):
    """Build a plain-text export of `releases` for the given catalogue row.

    Designed for paste into an LLM:
      - no markdown / no formatting
      - one block per occurrence with `date | importance` + title + full
        raw_block, separated by a 50-dash divider
      - caller is responsible for sorting (latest reference period first)

    `limit` truncates to the first N occurrences. None = all.
    """
    rels_all = list(releases or [])
    rels = rels_all[:limit] if (limit and limit < len(rels_all)) else rels_all

    header = f"{country} - {release_name}"
    parts = [header, ""]
    if not rels:
        parts.append("(no occurrences)")
        return "\n".join(parts) + "\n"

    if limit and limit < len(rels_all):
        parts.append(f"Latest {len(rels)} of {len(rels_all)} occurrences")
    else:
        parts.append(f"All {len(rels)} occurrences")
    parts.append("")

    for i, r in enumerate(rels):
        date = (getattr(r, "date_str", None) or "no date").strip()
        imp = getattr(r, "importance", None) or "?"
        title = getattr(r, "title", "") or ""
        raw = (getattr(r, "raw_block", "") or "").rstrip("\n")
        period = getattr(r, "reference_period", None)
        head_bits = [f"{date} | {imp}"]
        if period:
            head_bits.append(f"period {period}")
        parts.append(" | ".join(head_bits))
        parts.append(title)
        parts.append("")
        parts.append(raw)
        if i < len(rels) - 1:
            parts.append("")
            parts.append(_EXPORT_SEPARATOR)
            parts.append("")
    return "\n".join(parts) + "\n"


def _export_filename(country, release_name):
    safe = f"{country}_{release_name}".replace("/", "-").replace(" ", "_")
    safe = "".join(c for c in safe if c.isalnum() or c in "-_.")
    return f"{safe or 'export'}.txt"


def _catalogue_dedup(releases):
    """Collapse duplicate occurrences without ever silently losing a release.

    Caller must order `releases` so the preferred occurrence comes first
    (frozen before live -- the catalogue orders `allowed_files` frozen-first).

    Three narrow rules:

    * No `catalogue_key` (reference_period couldn't be inferred) -> always
      kept. We never merge unrelated releases just because the period is
      unknown.
    * Same `catalogue_key` from a DIFFERENT source file -> the same event
      parsed twice, live and frozen. Collapse; frozen wins by ordering.
    * Same `catalogue_key` AND same `release_key` within one file -> a true
      duplicate parse of one event. Collapse.

    What is deliberately NOT collapsed: two releases sharing a catalogue_key
    *within the same file* but differing in date or importance. Those are
    different releases the normalizer hasn't learned to tell apart yet
    (Nationwide vs Halifax house prices, New vs Existing home sales,
    Nationwide vs Tokyo CPI). The old rule collapsed them on
    (country, name, period) alone, which silently dropped 41 rows from the
    real archive with nothing in the UI to indicate anything was missing.
    A duplicate-looking row is a much better failure than a vanished release.
    """
    ck_file = {}
    seen_rk = set()
    out = []
    for r in releases or []:
        k = catalogue_key(r)
        if not k:
            out.append(r)
            continue
        rk = release_key(r)
        if rk and rk in seen_rk:
            continue
        first_file = ck_file.get(k)
        this_file = getattr(r, "source_file", "")
        if first_file is not None and first_file != this_file:
            continue
        ck_file.setdefault(k, this_file)
        if rk:
            seen_rk.add(rk)
        out.append(r)
    return out


def tab_country_release_catalogue():
    """Per-country index of recurring releases. Click a row to see latest +
    previous occurrences, with optional latest-vs-previous compare."""
    st.header("Country Release Catalogue")
    st.caption(
        "For each country, list every recurring macro release in the archive. "
        "Click a row to open the latest occurrence and compare with previous prints."
    )

    # Load only the country-priority files later, but we still need an
    # initial pass to know which countries appear in the archive at all.
    # We use the union of every country's frozen+live source set so the
    # selectbox lists exactly the countries we have data for.
    catalogue_countries = list(COUNTRY_SOURCE_PRIORITY.keys())
    if not catalogue_countries:
        st.info("No countries are mapped to source files. See COUNTRY_SOURCE_PRIORITY.")
        return

    cols = st.columns([2, 2, 3])
    country = cols[0].selectbox(
        "Country",
        options=sorted(catalogue_countries),
        key="cc_country",
        help="Catalogue is built only from this country's dedicated source files.",
    )
    theme_filter = cols[1].multiselect(
        "Theme", options=_CATALOGUE_THEMES, default=[], key="cc_themes",
        help="Filter the catalogue to one or more themes.",
    )
    name_query = cols[2].text_input(
        "Search release name", value="",
        placeholder="cpi | labour | retail | central bank",
        key="cc_search",
    )

    cols_opts = st.columns([2, 2, 2])
    include_live = cols_opts[0].checkbox(
        "Include current live week",
        value=False,
        key="cc_include_live",
        help="Default = frozen archive only. Toggle to add *_WEEK_LIVE_MACRO.txt "
             "(provisional, current week). Frozen takes precedence on duplicates.",
    )
    only_known = cols_opts[1].checkbox(
        "Hide unknown / low-confidence rows",
        value=True,
        key="cc_only_known",
        help="On (default): only show releases that map to a known recurring "
             "indicator. Off: also show low-confidence titles.",
    )

    # Resolve the country -> file allow-list for this view.
    allowed_files = sources_for_country(country, include_live=include_live)
    if not allowed_files:
        st.info(f"No source files mapped for `{country}`. Add an entry to COUNTRY_SOURCE_PRIORITY.")
        return

    # Sources used label: split frozen vs live for visual clarity.
    frozen_used = [f for f in allowed_files if country_source_status(f) == "frozen"]
    live_used   = [f for f in allowed_files if country_source_status(f) == "live"]
    src_caption_bits = []
    if frozen_used:
        src_caption_bits.append("Frozen: " + ", ".join(f"`{f}`" for f in frozen_used))
    if live_used:
        src_caption_bits.append("Live: " + ", ".join(f"`{f}`" for f in live_used))
    st.caption("Sources used  |  " + "  |  ".join(src_caption_bits))

    # Load only the files in the allow-list. Restrict releases to (a) the
    # selected country AND (b) source_file in the allow-list.
    all_results = _load_many(allowed_files)
    render_load_status(all_results)
    all_releases = releases_from_load_results(all_results)
    if not all_releases:
        st.info(f"No releases parsed from {', '.join(allowed_files)}.")
        return

    country_releases = [
        r for r in all_releases
        if country in (r.countries or []) and r.source_file in allowed_files
    ]
    if not country_releases:
        st.info(f"No releases tagged with {country} in the allowed source files.")
        return

    # Catalogue dedup uses (country, normalized_name, reference_period) so
    # two parses of the same Mar CPI (frozen + live, possibly with different
    # importance flags) collapse into one occurrence. Frozen wins because
    # frozen files come first in `allowed_files` and _catalogue_dedup keeps
    # the FIRST occurrence. Releases with no reference_period are kept
    # un-collapsed (we never merge unrelated releases just because the
    # period couldn't be inferred from the title).
    country_releases = _catalogue_dedup(country_releases)

    groups = {}
    meta = {}
    for r in country_releases:
        name, theme, conf = normalize_release_name(r.title)
        if not name:
            continue
        if only_known and conf == "Low":
            continue
        if theme_filter and theme not in theme_filter:
            continue
        groups.setdefault(name, []).append(r)
        if name not in meta:
            meta[name] = (theme, conf)

    if not groups:
        st.info("No recurring releases match these filters.")
        return

    rows = []
    for name, rels in groups.items():
        # Sort by reference period (what the release describes), with the
        # publication date as a tiebreak. The row's "latest" is therefore
        # the freshest reference period available, not whichever block was
        # published last.
        rels_sorted = sorted(rels, key=_catalogue_sort_key, reverse=True)
        latest = rels_sorted[0]
        regions = sorted({(r.region or "-") for r in rels})
        files = sorted({r.source_file for r in rels})
        theme, conf = meta[name]
        rows.append({
            "Release": name,
            "Theme": theme or "-",
            "Conf": _CONFIDENCE_ICON.get(conf, conf),
            "Occurrences": len(rels),
            "Latest period": latest.reference_period or "-",
            "Latest date": latest.date_str or "-",
            "Imp": latest.importance or "-",
            "Regions": ", ".join(regions),
            "Files": ", ".join(files),
        })
    rows.sort(key=lambda x: (-x["Occurrences"], x["Release"].lower()))

    df = pd.DataFrame(rows)
    st.caption(f"{len(rows)} recurring release(s) for {country}.")
    selection = st.dataframe(
        df,
        use_container_width=True,
        height=min(420, 60 + 36 * max(len(rows), 1)),
        hide_index=True,
        on_select="rerun",
        selection_mode="single-row",
        key="cc_table",
    )

    selected_idx = []
    sel = getattr(selection, "selection", None)
    if sel is not None:
        selected_idx = list(getattr(sel, "rows", []) or [])

    if not selected_idx:
        st.caption("Select a row above to see latest + previous occurrences.")
        return

    selected_name = rows[selected_idx[0]]["Release"]
    # Same chronology rule as the table: latest reference period first, with
    # publication date as the tiebreak.
    rels = sorted(groups[selected_name], key=_catalogue_sort_key, reverse=True)

    st.divider()
    theme, conf = meta[selected_name]
    st.subheader(f"{country}  -  {selected_name}")
    st.caption(
        f"Theme: `{theme or '-'}`  |  Confidence: `{conf}`  |  "
        f"Occurrences in archive: `{len(rels)}`"
    )

    # Export panel: latest N occurrences as one LLM-ready text blob.
    exp_cols = st.columns([1, 1, 2])
    limit_options = [3, 4, 6, "All"]
    limit_choice = exp_cols[0].selectbox(
        "Export count",
        options=limit_options,
        index=1,  # default = 4
        key="cc_export_limit",
        help="Number of latest occurrences (sorted by reference period) "
             "to include in the export.",
    )
    limit = None if limit_choice == "All" else int(limit_choice)
    export_text = format_release_export(country, selected_name, rels, limit=limit)
    exp_cols[1].download_button(
        "Download .txt",
        data=export_text,
        file_name=_export_filename(country, selected_name),
        mime="text/plain",
        key="cc_export_download",
        use_container_width=True,
    )
    with st.expander("Show export text (click to copy)", expanded=False):
        st.code(export_text, language="text", wrap_lines=True)

    compare = st.checkbox(
        "Compare latest vs previous side-by-side",
        value=False, key="cc_compare",
        disabled=(len(rels) < 2),
        help="Disabled when only one occurrence is available.",
    )

    if compare and len(rels) >= 2:
        c1, c2 = st.columns(2)
        with c1:
            st.markdown(f"**Latest**  -  {rels[0].date_str or 'no date'}  -  `{rels[0].importance or '?'}`")
            st.caption(f"Original title: {rels[0].title}  |  File: `{rels[0].source_file}`")
            if rels[0].raw_block:
                render_research_text(rels[0].raw_block)
            else:
                st.warning("raw block unavailable")
        with c2:
            st.markdown(f"**Previous**  -  {rels[1].date_str or 'no date'}  -  `{rels[1].importance or '?'}`")
            st.caption(f"Original title: {rels[1].title}  |  File: `{rels[1].source_file}`")
            if rels[1].raw_block:
                render_research_text(rels[1].raw_block)
            else:
                st.warning("raw block unavailable")
        if len(rels) > 2:
            st.markdown(f"**Earlier occurrences** ({len(rels) - 2})")
            for r in rels[2:]:
                label = f"{r.date_str or 'no date'}  |  {r.importance or '?'}  |  {r.title}"
                with st.expander(label, expanded=False):
                    st.caption(f"File: `{r.source_file}`  |  Scope: `{r.region or '-'}`")
                    if r.raw_block:
                        render_research_text(r.raw_block)
                    else:
                        st.warning("raw block unavailable")
        return

    # Default layout: latest is a collapsed expander, identical format to previous
    latest = rels[0]
    st.markdown("**Latest occurrence**")
    latest_label = f"{latest.date_str or 'no date'}  |  {latest.importance or '?'}  |  {latest.title}"
    with st.expander(latest_label, expanded=False):
        st.caption(f"File: `{latest.source_file}`  |  Scope: `{latest.region or '-'}`")
        if latest.raw_block:
            render_research_text(latest.raw_block)
        else:
            st.warning("raw block unavailable")

    if len(rels) > 1:
        st.markdown(f"**Previous occurrences** ({len(rels) - 1})")
        for r in rels[1:]:
            label = f"{r.date_str or 'no date'}  |  {r.importance or '?'}  |  {r.title}"
            with st.expander(label, expanded=False):
                st.caption(f"File: `{r.source_file}`  |  Scope: `{r.region or '-'}`")
                if r.raw_block:
                    render_research_text(r.raw_block)
                else:
                    st.warning("raw block unavailable")
    else:
        st.caption("No previous occurrences in archive.")


# ---------------------------------------------------------------------------
# Scope as a global state driver
# ---------------------------------------------------------------------------
# Sidebar scope (sb_scope) is the source of truth. Every tab keeps its own
# widget state (file selection, country selection, search, levels, themes,
# weeks). When scope changes, those persisted selections must be cleared so
# each tab re-derives its defaults from the new scope.

# Tab-local widget keys to drop on scope change. The sidebar keys
# (sb_group, sb_scope, sb_view, sb_levels, sb_time_window) and
# the refresh token are deliberately NOT listed here.
_SCOPE_RESET_KEYS = (
    # Macro Notes
    "mn_select", "mn_view_mode",
    # Country Release Catalogue
    "cc_country", "cc_themes", "cc_search", "cc_include_live",
    "cc_only_known", "cc_table", "cc_compare",
    "cc_export_limit",
)


def _reset_state_for_scope(new_scope, session=None):
    """Pop tab-local widget keys and seed scope-driven defaults.

    Pulled out as a pure function (with `session` injectable) so it is
    unit-testable without spinning up Streamlit. Returns the same session
    dict for chaining.
    """
    if session is None:
        session = st.session_state
    for key in _SCOPE_RESET_KEYS:
        try:
            del session[key]
        except KeyError:
            pass
    new_country = default_catalogue_country(new_scope)
    if new_country:
        session["cc_country"] = new_country
    session["_prev_scope"] = new_scope
    return session


def _handle_scope_change(scope):
    """If sidebar scope changed since the last render, reset tab state and rerun.

    First render: just records the scope, no reset. Subsequent renders: on
    real change, reset and rerun so widgets pick up new defaults. Returns
    True when a reset happened.
    """
    prev = st.session_state.get("_prev_scope")
    if prev is None:
        # First render: don't reset tab state, but DO seed cc_country so
        # the Catalogue tab opens on the sidebar scope's representative
        # country (USD -> US, EUR -> Eurozone, GBP -> UK ...).
        if "cc_country" not in st.session_state:
            seeded = default_catalogue_country(scope)
            if seeded:
                st.session_state["cc_country"] = seeded
        st.session_state["_prev_scope"] = scope
        return False
    if prev == scope:
        return False
    _reset_state_for_scope(scope)
    st.rerun()
    return True


def _apply_header_scope():
    """on_change for the header picker: drive the sidebar's own scope widgets.

    The sidebar (`sb_group` + `sb_scope`) stays the single source of truth;
    the header picker only writes to it. Runs as a widget callback, i.e.
    before the next script run instantiates the sidebar widgets.
    """
    picked = st.session_state.get("hdr_scope")
    if picked in SCOPE_GROUP:
        st.session_state["sb_group"] = SCOPE_GROUP[picked]
        st.session_state["sb_scope"] = picked


def _header_scope_picker(container, scope):
    """Currency / region picker in the page header.

    Same choice as the sidebar, reachable without opening it -- on a phone
    the sidebar is collapsed by default. Mirrors the sidebar scope on every
    run, so the two can never disagree.
    """
    st.session_state["hdr_scope"] = scope
    container.selectbox(
        "Currency / region",
        options=ALL_SCOPES,
        format_func=_scope_label,
        key="hdr_scope",
        on_change=_apply_header_scope,
        help="Same selection as the sidebar scope.",
    )


def main():
    state = sidebar()
    # Scope is global. The moment it changes, every tab forgets its prior
    # widget state and re-derives defaults from the new scope.
    _handle_scope_change(state["scope"])

    apply_theme()
    head = st.columns([2, 1])
    page_header(head[0])
    _header_scope_picker(head[1], state["scope"])
    st.caption(f"Current scope: `{state['scope']}`")

    # Trading first: st.tabs opens on its first tab, so this is the landing
    # page. The five research tabs follow in their original order.
    tab0, tab1, tab2, tab3, tab4, tab5 = st.tabs([
        "Trading",
        "Week Recap",
        "Weekly Monitor",
        "Macro Synthesis",
        "Macro Notes",
        "Country Release Catalogue",
    ])
    with tab0:
        tab_trading(state)
    with tab1:
        tab_week_recap(state)
    with tab2:
        tab_weekly_monitor(state)
    with tab3:
        tab_macro_synthesis(state)
    with tab4:
        tab_macro_notes(state)
    with tab5:
        tab_country_release_catalogue()


if __name__ == "__main__":
    main()
