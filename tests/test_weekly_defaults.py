"""Weekly Monitor defaults: Week = last 4 weeks, Note view = Release archive.

Rendered through the offline stub with no widget overrides, so the defaults
are what the first page load shows.
"""
import io
import os as _os
import sys

_REPO_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import streamlit as st  # noqa: E402

if not getattr(st, "__version__", "").endswith("test-stub"):
    print("  SKIP - needs the offline streamlit stub; run via `py run_tests.py`")
    print("\n0 ok, 0 fail")
    sys.exit(0)

from core.config import SCOPE_FILES  # noqa: E402
from core.loaders import LoadResult  # noqa: E402
import streamlit_app  # noqa: E402

PASS = 0
FAIL = 0
def expect(label, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ok - {label}")
    else:
        FAIL += 1
        print(f"  FAIL - {label}  {detail}")


def _week(n, day_start, day_end, month="Aug"):
    return (
        f"<<USD_WEEK_BEGIN>>\nDATA WINDOW: {day_start} {month} 2026 to {day_end} {month} 2026\n\n"
        f"A. USD WEEK - MACRO SYNTHESIS\n\nWeek {n} prose.\n\n"
        f"C. FULL RELEASE ARCHIVE\n\nUnited States - CPI (W{n})\nRelease Date: {day_end} {month} 2026\n"
        f"Importance: ****\n1. Reuters Data\nCPI YY: 2.{n}%\n\n"
        f"I. COMPRESSED WEEK NOTE\n\n### Regime\nWeek {n} regime.\n<<USD_WEEK_END>>\n"
    )


SIX = "".join(_week(n, 1 + 2 * n, 2 + 2 * n) for n in range(6))      # 6 weeks, all with an I
THREE = "".join(_week(n, 1 + 2 * n, 2 + 2 * n) for n in range(3))    # 3 weeks

SCOPE, VIEW = "USD", "frozen_week"
FILE = SCOPE_FILES[SCOPE][VIEW]
_text = SIX


def _fake_load_file(filename):
    return LoadResult(filename=filename, text=(_text if filename == FILE else ""),
                      source="cache", fetched_at=None, error=None)


streamlit_app._load_file = _fake_load_file
STATE = {"scope": SCOPE, "view": VIEW, "levels": [], "themes": [], "time_window": "All"}


def render():
    st.reset()
    streamlit_app.tab_weekly_monitor(STATE)
    calls = st.calls()
    sel = [c for c in calls if c[1] == "selectbox"]
    week = next((c for c in sel if c[2][0] == "Week"), None)
    note = next((c for c in sel if c[2][0] == "Note view"), None)
    md = [str(c[2][0]) for c in calls if c[1] == "markdown" and c[2]]
    return {
        "week_options": [week[3].get("format_func")(i) for i in week[2][1]] if week else [],
        "week_index": week[3].get("index") if week else None,
        "note_value": st.session_state.get(f"wm_note_view_{SCOPE}_{VIEW}"),
        "windows": [m for m in md if m.startswith("### Data window:")],
        "cards": [str(c[2][0]) for c in calls if c[1] == "expander" and c[2] and "  |  " in str(c[2][0])],
        "pm_panels": [m for m in md if "COMPRESSED WEEK NOTE" in m],
    }


expect("default week count is 4", streamlit_app._WM_DEFAULT_WEEKS == 4)

six = render()
expect("Week options: All, Last 4 weeks, then one per week",
       six["week_options"][:2] == ["All weeks", "Last 4 weeks"] and len(six["week_options"]) == 8,
       f"got {six['week_options']}")
expect("Week selector defaults to 'Last 4 weeks' (index 1)", six["week_index"] == 1)
expect("four data windows rendered by default", len(six["windows"]) == 4, f"got {len(six['windows'])}")
expect("the four are the most recent (newest first)",
       [w.split(": ")[1][:2].strip() for w in six["windows"]] == ["11", "9", "7", "5"],
       f"got {six['windows']}")
expect("Note view defaults to Release archive even though every week has an I",
       six["note_value"] == streamlit_app._WEEK_VIEW_ARCHIVE, f"got {six['note_value']!r}")
expect("release cards rendered (archive view active)", len(six["cards"]) == 4, f"got {len(six['cards'])}")
expect("no compressed-note panels rendered by default", six["pm_panels"] == [])

# Manual picks still work on the shifted indices.
st.reset()
st.set_widget_value(f"wm_week_{SCOPE}_{VIEW}", 0)
streamlit_app.tab_weekly_monitor(STATE)
expect("'All weeks' (index 0) shows all six",
       sum(1 for c in st.calls() if c[1] == "markdown" and str(c[2][0]).startswith("### Data window:")) == 6)
st.reset()
st.set_widget_value(f"wm_week_{SCOPE}_{VIEW}", 2)
streamlit_app.tab_weekly_monitor(STATE)
single = [str(c[2][0]) for c in st.calls() if c[1] == "markdown" and str(c[2][0]).startswith("### Data window:")]
expect("index 2 is the single newest week", len(single) == 1 and single[0] == six["windows"][0],
       f"got {single}")

# A file with 4 weeks or fewer: no 'Last 4 weeks' option, opens on All weeks.
_text = THREE
three = render()
expect("3-week file: no 'Last 4 weeks' option",
       three["week_options"][:1] == ["All weeks"] and "Last 4 weeks" not in three["week_options"]
       and len(three["week_options"]) == 4, f"got {three['week_options']}")
expect("3-week file: defaults to 'All weeks' (index 0)", three["week_index"] == 0)
expect("3-week file: all three windows rendered", len(three["windows"]) == 3)
expect("3-week file: Note view still Release archive",
       three["note_value"] == streamlit_app._WEEK_VIEW_ARCHIVE)

print(f"\n{PASS} ok, {FAIL} fail")
sys.exit(0 if FAIL == 0 else 1)
