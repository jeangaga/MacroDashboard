"""PM summaries under release headers (Weekly Monitor -> Release archive).

Newer release blocks carry three one-line fields between "Importance:" and
"1. Reuters Data":  PM FLASH: / PM READ-THROUGH: / PM DEBATE & KEY TAKEAWAYS:.
Their texts are shown as three compact lines directly under the release
header, readable without expanding; the header, expander, ordering and the
full detailed content are untouched, and releases without the fields render
exactly as before.
"""
import inspect
import io
import os as _os
import sys

_REPO_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import streamlit as st  # the stub, when run via run_tests.py  # noqa: E402

_STUB = getattr(st, "__version__", "").endswith("test-stub")

from core.parsers import (  # noqa: E402
    PM_SUMMARY_FIELDS, Release, extract_blocks, extract_pm_summary, extract_releases,
)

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


FULL = """\
GERMANY — PRODUCTION IN INDUSTRY / INDUSTRIAL OUTPUT (AUG)

Release Date: 7 Oct 2026 | Local Time: 08:00

Importance: ***

PM FLASH: Industrial output +2.0% m/m vs +0.5% expected, driven by construction and machinery.

PM READ-THROUGH: August improves Q3 production arithmetic, with limited confirmation from underlying orders.

PM DEBATE & KEY TAKEAWAYS: Debate: Cyclical optimism contrasts with structural skepticism. Key takeaways: Machinery may reflect backlog execution; September output is the next test.

1. Reuters Data

Industrial Output MM: 2,0 | Prior: -1,3 | Poll: 0,5

2. Professional Market Commentary

PM FLASH: this line is inside the commentary and must never be picked up.
"""

LEGACY = """\
UNITED STATES — CPI (MAR)

Release Date: 15 Apr 2026

Importance: ****

1. Reuters Data

CPI: 2.6% | Prior: 2.4%
"""

PARTIAL = """\
FRANCE — CPI / HICP FINAL (SEP)

Release Date: 15 Oct 2026

Importance: ***

PM READ-THROUGH: Final confirms the flash; services inflation sticky.

1. Reuters Data
"""

MULTILINE = """\
ITALY — SERVICES PMI (SEP)

Importance: ***

PM FLASH: Services PMI fell to 51.7
from 55.2, missing the 54.5 poll.

PM DEBATE & KEY TAKEAWAYS:
Professional insight: Demand strength is more convincing because output,
orders and backlogs improved together.
Key takeaways: export orders reached their strongest growth
since May 2024, while   input-price diffusion rose to 65.4.

### 1. Reuters Data

Services PMI: 51,7
"""


# ---------------------------------------------------------------------------
# 1. Extraction: pure, per block, exact markers, bounded
# ---------------------------------------------------------------------------
got = extract_pm_summary(FULL)
expect("all three fields found, canonical order",
       [f for f, _v in got] == list(PM_SUMMARY_FIELDS), f"got {[f for f, _ in got]}")
vals = dict(got)
expect("FLASH text exact",
       vals["PM FLASH"] == "Industrial output +2.0% m/m vs +0.5% expected, driven by construction and machinery.",
       f"got {vals['PM FLASH']!r}")
expect("READ-THROUGH text exact",
       vals["PM READ-THROUGH"] == "August improves Q3 production arithmetic, with limited confirmation from underlying orders.")
expect("DEBATE keeps its sentences but drops 'Debate:' / 'Key takeaways:' sub-labels",
       vals["PM DEBATE & KEY TAKEAWAYS"] ==
       "Cyclical optimism contrasts with structural skepticism. Machinery may reflect backlog execution; September output is the next test.",
       f"got {vals['PM DEBATE & KEY TAKEAWAYS']!r}")
expect("no field label text survives in any value",
       not any("PM FLASH" in v or "PM READ" in v or "PM DEBATE" in v for v in vals.values()))
expect("a value stops at '1. Reuters Data' (detailed data not captured)",
       not any("Industrial Output MM" in v or "Reuters" in v for v in vals.values()))
expect("a later 'PM FLASH:' inside the commentary is ignored (first occurrence wins)",
       "inside the commentary" not in vals["PM FLASH"])
expect("numbers and punctuation preserved", "+2.0% m/m" in vals["PM FLASH"] and ";" in vals["PM DEBATE & KEY TAKEAWAYS"])

expect("legacy block with no fields -> []", extract_pm_summary(LEGACY) == [])
part = extract_pm_summary(PARTIAL)
expect("partial block -> only the present field",
       part == [("PM READ-THROUGH", "Final confirms the flash; services inflation sticky.")], f"got {part}")

multi = dict(extract_pm_summary(MULTILINE))
expect("multiline FLASH joined into one line",
       multi.get("PM FLASH") == "Services PMI fell to 51.7 from 55.2, missing the 54.5 poll.",
       f"got {multi.get('PM FLASH')!r}")
expect("multiline DEBATE: value on the next line, sub-labels removed, whitespace normalised",
       multi.get("PM DEBATE & KEY TAKEAWAYS") ==
       "Demand strength is more convincing because output, orders and backlogs improved together. "
       "export orders reached their strongest growth since May 2024, while input-price diffusion rose to 65.4.",
       f"got {multi.get('PM DEBATE & KEY TAKEAWAYS')!r}")
expect("multiline DEBATE stops at a markdown '### 1. Reuters Data'",
       "Services PMI: 51,7" not in multi.get("PM DEBATE & KEY TAKEAWAYS", ""))
expect("absent READ-THROUGH simply not listed", "PM READ-THROUGH" not in multi)

expect("empty-value field is not listed",
       extract_pm_summary("Importance: *\n\nPM FLASH:\n\n1. Reuters Data\n") == [])
expect("marker not at line start is not a field",
       extract_pm_summary("Importance: *\n\nsee PM FLASH: nothing\n\n1. Reuters Data\n") == [])
expect("safe on empty / None", extract_pm_summary("") == [] and extract_pm_summary(None) == [])

# Two releases concatenated into one text: the first release's values never
# reach into the second.
TWO = FULL + "\n\n" + MULTILINE
two = dict(extract_pm_summary(TWO))
expect("concatenated releases: first FLASH does not absorb the second release",
       two["PM FLASH"].startswith("Industrial output") and "Services PMI" not in two["PM FLASH"])

# Real archive: each parsed release's own block yields its own summary.
real_path = _os.path.join(_REPO_ROOT, "data", "cache", "EUR_WEEK.txt")
if _os.path.exists(real_path):
    text = io.open(real_path, encoding="utf-8").read()
    blk = extract_blocks(text, source_file="EUR_WEEK.txt")[0]
    rels = [r for r in extract_releases(blk) if getattr(r, "section", "data") == "archive"]
    sums = [extract_pm_summary(r.raw_block) for r in rels]
    expect("real EUR latest week: every archive release yields all three fields",
           rels and all(len(s) == 3 for s in sums), f"{[len(s) for s in sums]}")
    expect("real EUR: no value carries a field label or a sub-label",
           not any(any(k in v for k in ("PM FLASH", "PM READ", "PM DEBATE", "Debate:",
                                        "Key takeaways:", "Professional insight:"))
                   for s in sums for _f, v in s))
    expect("real EUR: summaries differ per release (none attached to a neighbour)",
           len({dict(s)["PM FLASH"] for s in sums}) == len(sums))
else:
    print("  skip - EUR_WEEK.txt not cached locally")


# ---------------------------------------------------------------------------
# 2. Rendering (stub only)
# ---------------------------------------------------------------------------
if not _STUB:
    print("  SKIP - render checks need the offline stub; run via `py run_tests.py`")
    print(f"\n{PASS} ok, {FAIL} fail")
    sys.exit(0 if FAIL == 0 else 1)

from core.article import to_markdown  # noqa: E402
from core.render import render_release_card  # noqa: E402


def _plain(s):
    """Text with Markdown escapes, emphasis marks and spacing removed."""
    import re as _re
    return _re.sub(r"[\\*#\s|-]+", "", s)
import streamlit_app  # noqa: E402


def _rel(raw, title="GERMANY — PRODUCTION IN INDUSTRY (AUG)", date="7 Oct 2026", imp="***"):
    return Release(source_file="EUR_WEEK.txt", block_stem="EUR_WEEK", region="EUR",
                   kind="frozen_week", title=title, importance=imp, date_str=date,
                   countries=["Germany"], themes=["Growth"], raw_block=raw, section="archive")


def card(raw, raw_text=False, **kw):
    st.reset()
    st.session_state["sb_raw_text"] = raw_text   # the sidebar's "Raw text" switch
    render_release_card(_rel(raw), **kw)
    calls = st.calls()
    return {
        "markdown": [str(c[2][0]) for c in calls if c[1] == "markdown" and c[2]],
        "seq": [(c[0], c[1]) for c in calls],
        "expander": [str(c[2][0]) for c in calls if c[1] == "expander" and c[2]],
        "exp_kwargs": [c[3] for c in calls if c[1] == "expander"],
        "root_captions": [str(c[2][0]) for c in calls
                          if c[1] == "caption" and c[0] == "root" and c[2]],
        "code": [str(c[2][0]) for c in calls if c[1] == "code" and c[2]],
        "n_caption": sum(1 for c in calls if c[1] == "caption"),
    }


on = card(FULL, pm_summary=True)
expect("header label unchanged (date | stars | title)",
       on["expander"] == ["7 Oct 2026  |  ***  |  GERMANY — PRODUCTION IN INDUSTRY (AUG)"],
       f"got {on['expander']}")
expect("expander still collapsed by default", on["exp_kwargs"][0].get("expanded") is False)
# Default: the block is rendered as an article (core.article.to_markdown), not
# as a monospace block. With "Raw text" on it is the stored text, verbatim.
expect("full block rendered as an article inside the expander",
       on["code"] == [] and to_markdown(FULL) in on["markdown"])
expect("article view loses no line of the block",
       all(_plain(ln) in _plain(to_markdown(FULL)) for ln in FULL.split("\n") if ln.strip()))
raw_on = card(FULL, raw_text=True, pm_summary=True)
expect("Raw text on: full raw block verbatim in a code block",
       raw_on["code"] == [FULL] and to_markdown(FULL) not in raw_on["markdown"])
expect("Raw text on: header and summary unchanged",
       raw_on["expander"] == on["expander"] and raw_on["root_captions"] == on["root_captions"])
expect("exactly one summary caption, placed after the expander",
       len(on["root_captions"]) == 1 and on["seq"].index(("root", "expander")) < on["seq"].index(("root", "caption")),
       f"captions={on['root_captions']}")
summary = on["root_captions"][0] if on["root_captions"] else ""
expect("summary shows the three texts as three lines, in order",
       summary == "Industrial output +2.0% m/m vs +0.5% expected, driven by construction and machinery.  \n"
                  "August improves Q3 production arithmetic, with limited confirmation from underlying orders.  \n"
                  "Cyclical optimism contrasts with structural skepticism. Machinery may reflect backlog execution; September output is the next test.",
       f"got {summary!r}")
expect("no labels in the summary",
       not any(k in summary for k in ("PM FLASH", "PM READ-THROUGH", "PM DEBATE", "Debate:", "Key takeaways:")))

off = card(FULL)
expect("pm_summary defaults to off: no summary caption even when fields exist",
       off["root_captions"] == [] and off["n_caption"] == 3)
expect("default rendering otherwise identical (header, body)",
       off["expander"] == on["expander"] and off["markdown"] == on["markdown"])

legacy = card(LEGACY, pm_summary=True)
expect("legacy release with no fields: no extra caption, nothing else changes",
       legacy["root_captions"] == [] and legacy["n_caption"] == 3
       and to_markdown(LEGACY) in legacy["markdown"]
       and card(LEGACY, raw_text=True, pm_summary=True)["code"] == [LEGACY])

partial = card(PARTIAL, pm_summary=True)
expect("partial release: only the available text, no placeholder lines",
       partial["root_captions"] == ["Final confirms the flash; services inflation sticky."],
       f"got {partial['root_captions']}")

expanded = card(FULL, pm_summary=True, default_expanded=True)
expect("expanded state: summary still rendered once, full content still present",
       len(expanded["root_captions"]) == 1 and expanded["exp_kwargs"][0].get("expanded") is True
       and to_markdown(FULL) in expanded["markdown"])

# --- archive loop end-to-end on the real EUR week ---
if _os.path.exists(real_path):
    from core.config import SCOPE_FILES
    from core.loaders import LoadResult
    text = io.open(real_path, encoding="utf-8").read()
    fn = SCOPE_FILES["EUR"]["frozen_week"]

    def _fake_load_file(filename):
        return LoadResult(filename=filename, text=(text if filename == fn else ""),
                          source="cache", fetched_at=None, error=None)

    streamlit_app._load_file = _fake_load_file
    st.reset()
    st.set_widget_value("wm_note_view_EUR_frozen_week", streamlit_app._WEEK_VIEW_ARCHIVE)
    # 0 = All weeks, 1 = Last 4 weeks, 2 = newest single week
    st.set_widget_value("wm_week_EUR_frozen_week", 2)
    streamlit_app.tab_weekly_monitor({"scope": "EUR", "view": "frozen_week",
                                      "levels": ["***", "****"], "themes": [], "time_window": "All"})
    calls = st.calls()
    exps = [str(c[2][0]) for c in calls if c[1] == "expander" and c[2]]
    cards = [e for e in exps if "  |  " in e]
    root_caps = [str(c[2][0]) for c in calls if c[1] == "caption" and c[0] == "root" and c[2]]
    sums = [c for c in root_caps if c.count("  \n") == 2]
    expect("real EUR archive: 10 release cards rendered", len(cards) == 10, f"got {len(cards)}")
    expect("real EUR archive: one three-line summary per card", len(sums) == 10, f"got {len(sums)}")
    expect("real EUR archive: summaries carry no labels",
           not any(k in s for s in sums for k in ("PM FLASH", "PM READ-THROUGH", "PM DEBATE", "Debate:")))
    # each summary directly follows its own card
    seq = [(c[0], c[1], str(c[2][0]) if c[2] else "") for c in calls]
    ok_follow = True
    for i, (surf, kind, txt) in enumerate(seq):
        if kind == "expander" and "  |  " in txt:
            # inside the expander: columns + 3 meta captions + code, then our caption
            nxt = [s for s in seq[i + 1:i + 9] if s[0] == "root" and s[1] in ("caption", "expander")]
            if not nxt or nxt[0][1] != "caption":
                ok_follow = False
                break
    expect("real EUR archive: every summary sits immediately under its own card", ok_follow)
    expect("real EUR archive: header labels keep the date | stars | title format",
           all(c.split("  |  ")[1] in ("*", "**", "***", "****") for c in cards))
    expect("real EUR archive: no st.code outside expanders / no new boxes",
           not any(c[1] == "container" for c in calls))

    # Other note views are untouched: PM view renders no summaries.
    st.reset()
    st.set_widget_value("wm_note_view_EUR_frozen_week", streamlit_app._WEEK_VIEW_PM)
    st.set_widget_value("wm_week_EUR_frozen_week", 2)
    streamlit_app.tab_weekly_monitor({"scope": "EUR", "view": "frozen_week",
                                      "levels": ["***", "****"], "themes": [], "time_window": "All"})
    pm_caps = [str(c[2][0]) for c in st.calls() if c[1] == "caption" and c[0] == "root" and c[2]]
    expect("PM view (section I) unaffected: no release summaries there",
           not any(c.count("  \n") == 2 for c in pm_caps))


# ---------------------------------------------------------------------------
# 3. Scope guards
# ---------------------------------------------------------------------------
src_app = inspect.getsource(streamlit_app.tab_weekly_monitor)
expect("archive loop opts in with pm_summary=True",
       "render_release_card(r, default_expanded=False, pm_summary=True)" in src_app)
import core.render as _render  # noqa: E402
src_render = inspect.getsource(_render)
import re as _re  # noqa: E402
_calls = _re.findall(r"render_release_card\([^)]*\)", src_render)
_calls = [c for c in _calls if not c.startswith("render_release_card(release")]  # drop the def line
expect("other callers (render_block, render_release_list) do not opt in",
       len(_calls) == 2 and not any("pm_summary" in c for c in _calls), f"calls={_calls}")

print(f"\n{PASS} ok, {FAIL} fail")
sys.exit(0 if FAIL == 0 else 1)
