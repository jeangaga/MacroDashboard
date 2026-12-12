"""The Trading tab, end to end through the offline streamlit stub.

Covers: a complete file, a differently structured file, a currency with no
file, an unstructured file, the raw-source view, research date vs retrieval
time, independence from the WEEK-page sidebar filters, currency switching,
the compressed-note fallback, tab order, and the refresh path in the loader.

The research date, source file and retrieval time used to be three header
facts; since V2 phase 2 they live in the Research status panel at the top of
the page (tests/test_research_status.py covers the panel itself). The checks
here still assert the same things about them, read from the panel.
"""
import datetime as _dt
import inspect
import os as _os
import sys
import tempfile

_REPO_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import streamlit as st  # noqa: E402

if not getattr(st, "__version__", "").endswith("test-stub"):
    print("  SKIP - needs the offline streamlit stub; run via `py run_tests.py`")
    print("\n0 ok, 0 fail")
    sys.exit(0)

from core import loaders  # noqa: E402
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


USD = """<<USD_TRADING_BEGIN>>

USD — MACRO TRADING DESK
Status: INITIALIZATION v1.0 — provisional pre-FOMC state
Initialized / last analytical update: 9 December 2026, 07:35 Paris desk cutoff.

PM FLASH
USD-FLASH-TEXT job-light expansion at $4.25.

A. RESEARCH BASELINE & COVERAGE
USD-BASELINE-TEXT

B. MACRO SCENARIO — 3–6 MONTHS
USD-SCENARIO-TEXT

C. MACRO IMPULSE — ROLLING 4–6 WEEKS
USD-IMPULSE-TEXT

D. RECENT MARKET DYNAMICS — LAST 3–5 TRADING DAYS
USD-RECENT-TEXT

E. YESTERDAY / TODAY — MARKET TAPE
USD-TODAY-TEXT

F. MARKET EXPECTATIONS, POSITIONING & TRADING THESIS
USD-THESIS-TEXT

G. FORWARD CATALYST MAP — PARIS TIME
USD-CATALYST-TEXT

OPEN RESEARCH GAPS
USD-GAPS-TEXT
METHODOLOGY FEEDBACK
USD-METHOD-TEXT

<<USD_TRADING_END>>
"""

EUR = USD.replace("USD", "EUR").replace("9 December 2026, 07:35", "8 December 2026, 18:00")

TEMPLATE = """<<SEK_TRADING_BEGIN>>
SEK — MACRO TRADING DESK
Last analytical update: Not yet performed

A. RESEARCH BASELINE & COVERAGE
SEK-BASELINE-TEXT

B. MACRO CATCH-UP
SEK-CATCHUP-TEXT

D. MARKET INTELLIGENCE
SEK-INTEL-TEXT

G. UPCOMING CATALYSTS & OPEN QUESTIONS
SEK-CATALYST-TEXT

H. COMPRESSED WEEK NOTE
SEK-OWN-COMPRESSED-TEXT
<<SEK_TRADING_END>>
"""

PROSE = "JPY desk note\n\nJPY-PROSE-TEXT with no sections at all.\n"

USD_WEEK = (
    "<<USD_WEEK_BEGIN>>\nDATA WINDOW: 29 Nov 2026 to 5 Dec 2026\n\n"
    "A. USD WEEK - MACRO SYNTHESIS\n\nSynthesis prose.\n\n"
    "I. COMPRESSED WEEK NOTE\n\n### Regime\nUSD-WEEK-COMPRESSED-TEXT\n<<USD_WEEK_END>>\n"
)

FETCHED = 1796913720.0   # 2026-12-10 14:42 UTC = 15:42 in Paris -- not the research date
TODAY = _dt.date(2026, 12, 10)
FILES = {}               # filename -> LoadResult

# The page asks for "today in Paris"; pin it so ages do not depend on the clock.
streamlit_app.paris_today = lambda _now: TODAY


def _fake_load_file(filename):
    if filename in FILES:
        return FILES[filename]
    return LoadResult(filename=filename, text="", source="cache-stale",
                      fetched_at=0.0, error=f"not found (404): {filename}")


streamlit_app._load_file = _fake_load_file


def put(filename, text, source="github", fetched_at=FETCHED, error=None):
    FILES[filename] = LoadResult(filename=filename, text=text, source=source,
                                 fetched_at=fetched_at, error=error)


def render(scope, raw_text=False, **state):
    st.reset()
    st.session_state["sb_raw_text"] = raw_text   # the sidebar's "Raw text (all tabs)" switch
    full = {"scope": scope, "view": "frozen_week", "levels": ["***", "****"],
            "time_window": "All"}
    full.update(state)
    streamlit_app.tab_trading(full)
    calls = st.calls()
    text_of = lambda c: str(c[2][0]) if c[2] else ""   # noqa: E731
    return {
        "calls": calls,
        "contexts": st.call_contexts(),
        "markdown": [text_of(c) for c in calls if c[1] == "markdown"],
        "captions": [text_of(c) for c in calls if c[1] == "caption"],
        "headers": [text_of(c) for c in calls if c[1] == "header"],
        "expanders": [text_of(c) for c in calls if c[1] == "expander"],
        "code": [text_of(c) for c in calls if c[1] == "code"],
        "info": [text_of(c) for c in calls if c[1] == "info"],
        "warning": [text_of(c) for c in calls if c[1] == "warning"],
        "all_text": "\n".join(text_of(c) for c in calls),
        "signature": [(c[0], c[1], text_of(c)) for c in calls],
    }


def section_headings(out):
    """Titles of the page's sections: the `st.subheader` calls (each carries
    an in-page anchor), in order."""
    return [str(c[2][0]) for c in out["calls"] if c[1] == "subheader"]


def in_expander(out, text):
    """True when the call that renders `text` sits inside an expander."""
    return opened_by(out, text) in out["expanders"]


def opened_by(out, text):
    """The box the call that renders `text` was made inside: an expander's
    label, "<container>" for a bordered container, "" for the open page, or
    None if nothing renders it. Read from the stub's record of which
    `with st.expander(...)` / `with st.container()` block was open.
    """
    for (_surface, method, body), box in zip(out["signature"], out["contexts"]):
        if method in ("markdown", "code") and text in body:
            return box
    return None


def status_table(out):
    """The Research status panel's table, as Markdown."""
    return next((m for m in out["markdown"] if m.startswith("| Research status |")), "")


def status_row(out, label):
    """One row of the panel -> (date cell, status cell)."""
    for line in status_table(out).split("\n"):
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 3 and cells[0] == "**%s**" % label:
            return cells[1], cells[2]
    return "", ""


def files_table(out):
    """The per-file table of the collapsed technical section."""
    return next((m for m in out["markdown"] if m.startswith("| Source | File |")), "")


PANEL = ["Research status", "Optional sources & technical details"]


# ---------------------------------------------------------------------------
# 1. A complete Trading file
# ---------------------------------------------------------------------------
put("USD_TRADING.txt", USD)
put("USD_WEEK.txt", USD_WEEK)
out = render("USD")

expect("page header names the scope and the brief", out["headers"] == ["USD - Trading Brief"], str(out["headers"]))
expect("the note's own title is shown", "USD — MACRO TRADING DESK" in out["captions"])
expect("reading sections appear in order, numbered",
       section_headings(out) == ["PM Flash", "1. Macro Scenario", "2. Macro Impulse",
                                 "3. Recent Developments", "4. Yesterday / Today",
                                 "5. Looking Ahead"], str(section_headings(out)))
# V2.0 phase 3: the source header is no longer printed under a title that
# says the same thing ("1. Macro Scenario" / "B. MACRO SCENARIO - 3-6
# MONTHS"). What the header adds is kept, as written; the header itself
# stays in the raw source.
first_lines = [c.split("  \n")[0] for c in out["captions"]]
expect("each section shows what its original header adds to the title, as written",
       all(h in first_lines for h in [
           "3–6 MONTHS", "ROLLING 4–6 WEEKS",
           "RECENT MARKET DYNAMICS — LAST 3–5 TRADING DAYS", "MARKET TAPE"])
       and all(h in out["markdown"] for h in [
           "#### MARKET EXPECTATIONS, POSITIONING & TRADING THESIS",
           "#### FORWARD CATALYST MAP — PARIS TIME"]), str(first_lines))
expect("a section title is not printed twice",
       not any(c.startswith(("B. MACRO SCENARIO", "C. MACRO IMPULSE", "E. YESTERDAY"))
               for c in out["captions"]))
expect("every original section header is still in the raw source, letter included",
       all(h in out["code"][-1] for h in [
           "B. MACRO SCENARIO — 3–6 MONTHS", "C. MACRO IMPULSE — ROLLING 4–6 WEEKS",
           "D. RECENT MARKET DYNAMICS — LAST 3–5 TRADING DAYS",
           "E. YESTERDAY / TODAY — MARKET TAPE",
           "F. MARKET EXPECTATIONS, POSITIONING & TRADING THESIS",
           "G. FORWARD CATALYST MAP — PARIS TIME"]))
order = [out["all_text"].index(t) for t in ["USD-FLASH-TEXT", "USD-SCENARIO-TEXT", "USD-IMPULSE-TEXT",
                                            "USD-RECENT-TEXT", "USD-TODAY-TEXT", "USD-THESIS-TEXT",
                                            "USD-CATALYST-TEXT"]]
expect("section bodies are rendered in reading order", order == sorted(order), str(order))
expect("Looking Ahead holds both F and G",
       out["all_text"].index("5. Looking Ahead") < out["all_text"].index("USD-THESIS-TEXT")
       < out["all_text"].index("USD-CATALYST-TEXT"))
expect("PM Flash sits in its own bordered box",
       opened_by(out, "USD-FLASH-TEXT") == "<container>"
       and any(c[1] == "container" and c[3].get("border") for c in out["calls"]))
expect("the reading sections are not inside any expander (open by default)",
       all(opened_by(out, t) is not None and not in_expander(out, t)
           for t in ["USD-SCENARIO-TEXT", "USD-CATALYST-TEXT"]))
expect("research text is rendered as an article, with '$' escaped",
       any("USD-FLASH-TEXT job-light expansion at \\$4.25." in m for m in out["markdown"]))
METADATA = "Research metadata & audit"
expect("reference sections are kept, collapsed, under their original headers",
       METADATA in out["expanders"]
       and all("#### " + h in out["markdown"] for h in [
           "A. RESEARCH BASELINE & COVERAGE", "OPEN RESEARCH GAPS", "METHODOLOGY FEEDBACK"])
       and all(c[3].get("expanded") is False for c in out["calls"]
               if c[1] == "expander" and str(c[2][0]) != "Research status"))
expect("reference bodies are inside the collapsed metadata section",
       opened_by(out, "USD-BASELINE-TEXT") == METADATA
       and opened_by(out, "USD-GAPS-TEXT") == METADATA
       and opened_by(out, "USD-METHOD-TEXT") == METADATA)
expect("no content of the file is missing from the page",
       all(t in out["all_text"] for t in ["USD-FLASH-TEXT", "USD-BASELINE-TEXT", "USD-SCENARIO-TEXT",
                                          "USD-IMPULSE-TEXT", "USD-RECENT-TEXT", "USD-TODAY-TEXT",
                                          "USD-THESIS-TEXT", "USD-CATALYST-TEXT", "USD-GAPS-TEXT",
                                          "USD-METHOD-TEXT", "Status: INITIALIZATION v1.0"]))

# ---------------------------------------------------------------------------
# 2. Research date vs GitHub retrieval time
# ---------------------------------------------------------------------------
trading_date, trading_status = status_row(out, "Trading")
retrieval_date, retrieval_status = status_row(out, "GitHub retrieval")
expect("the panel carries a Trading row and a GitHub retrieval row",
       bool(trading_date) and bool(retrieval_date), status_table(out))
expect("research date is the note's own date", trading_date == "9 Dec 2026", trading_date)
expect("research date is also quoted as written, in the technical section",
       any("Research date as written: Last analytical update: 9 December 2026, 07:35 Paris desk cutoff"
           in m for m in out["markdown"]))
expect("source filename is shown", "`USD_TRADING.txt`" in files_table(out), files_table(out))
expect("retrieval time is the download time, in Paris time",
       retrieval_date == "10 Dec 2026, 15:42", retrieval_date)
expect("retrieval says where the copy came from",
       "GitHub · Successful" in files_table(out) and "GitHub" in retrieval_status,
       retrieval_status)
expect("the two dates are not confused",
       "10 Dec" not in trading_date and "9 Dec" not in retrieval_date)
expect("the page says the retrieval time is not a research date",
       any("says nothing about how" in c and "recent the research is" in c for c in out["captions"]))

put("USD_TRADING.txt", USD, source="cache", fetched_at=FETCHED)
cached = render("USD")
expect("a cached copy says so",
       "cached" in status_row(cached, "GitHub retrieval")[1] and "Local cache" in files_table(cached),
       status_row(cached, "GitHub retrieval")[1])
put("USD_TRADING.txt", USD, source="cache", fetched_at=None)
del FILES["USD_WEEK.txt"]
untimed = render("USD")
expect("a missing retrieval time is reported, not invented",
       status_row(untimed, "GitHub retrieval")[0] == "\u2014"
       and "2026" not in files_table(untimed), status_row(untimed, "GitHub retrieval")[0])
put("USD_TRADING.txt", USD)
put("USD_WEEK.txt", USD_WEEK)

# ---------------------------------------------------------------------------
# 3. Raw source view
# ---------------------------------------------------------------------------
expect("raw source expander is present and collapsed",
       "Raw source  -  USD_TRADING.txt" in out["expanders"])
expect("raw source is the stored file, byte for byte", out["code"] == [USD])
expect("the only st.code on the page is the raw source, inside its expander",
       len(out["code"]) == 1 and out["signature"][-1][1] == "code"
       and opened_by(out, "<<USD_TRADING_BEGIN>>") == "Raw source  -  USD_TRADING.txt")

# The sidebar's "Raw text (all tabs)" switch: same layout, stored text.
raw_view = render("USD", raw_text=True)
expect("Raw text on: same sections in the same order",
       section_headings(raw_view) == section_headings(out)
       and raw_view["expanders"] == out["expanders"])
expect("Raw text on: section bodies are the stored text, verbatim",
       "USD-FLASH-TEXT job-light expansion at $4.25." in raw_view["code"]
       and "USD-SCENARIO-TEXT" in raw_view["code"] and raw_view["code"][-1] == USD)
expect("Raw text on: the research status panel is unchanged",
       status_table(raw_view) == status_table(out) and status_table(out) != ""
       and files_table(raw_view) == files_table(out))

# ---------------------------------------------------------------------------
# 4. Independence from the WEEK-page sidebar filters
# ---------------------------------------------------------------------------
base = render("USD", levels=["***", "****"], view="frozen_week", time_window="All")["signature"]
for label, kwargs in [("importance = **** only", {"levels": ["****"]}),
                      ("importance = none", {"levels": []}),
                      ("view = live week", {"view": "live_week"}),
                      ("view = PM style", {"view": "pm_style"}),
                      ("time window = last 4 weeks", {"time_window": "Last 4 weeks"})]:
    expect(f"sidebar {label}: Trading page unchanged", render("USD", **kwargs)["signature"] == base)
expect("the page tells the reader those filters do not apply",
       any("apply to the research pages, not to this brief" in c for c in out["captions"]))

# ---------------------------------------------------------------------------
# 5. Compressed Week Note
# ---------------------------------------------------------------------------
comp = [e for e in out["expanders"] if e.startswith("Compressed Week Note")]
expect("compressed note falls back to the WEEK file, labelled with its window",
       comp == ["Compressed Week Note  -  data window 29 Nov 2026 to 5 Dec 2026"], str(comp))
expect("the fallback names its source file",
       any("From `USD_WEEK.txt`" in c for c in out["captions"]))
expect("the WEEK note's text is shown inside that expander",
       opened_by(out, "USD-WEEK-COMPRESSED-TEXT") == comp[0])
del FILES["USD_WEEK.txt"]
expect("no WEEK file -> no compressed section, and none invented",
       not any(e.startswith("Compressed Week Note") for e in render("USD")["expanders"]))
put("USD_WEEK.txt", USD_WEEK)

# ---------------------------------------------------------------------------
# 6. A currency with no Trading file
# ---------------------------------------------------------------------------
miss = render("CAD")
expect("missing file: a clear availability message naming the scope and file",
       len(miss["info"]) == 1 and "No Trading Brief has been published for **CAD** yet" in miss["info"][0]
       and "`CAD_TRADING.txt`" in miss["info"][0], str(miss["info"]))
expect("missing file: points to the existing research pages",
       "Week Recap, Weekly Monitor, Macro Synthesis and Macro Notes" in miss["info"][0])
expect("missing file: no sections, no raw view, nothing fabricated",
       section_headings(miss) == [] and miss["code"] == [] and miss["expanders"] == PANEL,
       str(miss["expanders"]))
expect("missing file: the panel says the Trading file is unavailable, before the message",
       "File unavailable" in status_row(miss, "Trading")[1]
       and miss["all_text"].index("| Research status |")
       < miss["all_text"].index("No Trading Brief has been published"))
expect("missing file: no other currency's research is shown",
       "USD-" not in miss["all_text"] and "EUR-" not in miss["all_text"])
expect("missing file: no warning (this is not an error)", miss["warning"] == [])

FILES["NOK_TRADING.txt"] = LoadResult(filename="NOK_TRADING.txt", text="", source="cache-stale",
                                      fetched_at=0.0, error="network error fetching x: timeout")
net = render("NOK")
expect("GitHub unreachable and no saved copy: a warning, not 'not published'",
       len(net["warning"]) == 1 and "could not be retrieved" in net["warning"][0] and net["info"] == [])

put("USD_TRADING.txt", USD, source="cache-stale", error="network error fetching x: timeout")
stale = render("USD")
expect("GitHub unreachable with a saved copy: note still shown, with a warning",
       len(stale["warning"]) == 1 and "last copy that was retrieved" in stale["warning"][0]
       and "USD-SCENARIO-TEXT" in stale["all_text"]
       and "stale cache" in status_row(stale, "GitHub retrieval")[1]
       and "Stale cache \u00b7 GitHub unavailable" in files_table(stale),
       status_row(stale, "GitHub retrieval")[1])
put("USD_TRADING.txt", USD)

pm = render("WEEKPM")
expect("PM / shared scope: explained, nothing loaded or invented",
       len(pm["info"]) == 1 and "shared PM file" in pm["info"][0] and section_headings(pm) == []
       and pm["expanders"] == [] and status_table(pm) == "")

# ---------------------------------------------------------------------------
# 7. A differently structured file
# ---------------------------------------------------------------------------
put("SEK_TRADING.txt", TEMPLATE)
alt = render("SEK")
expect("different structure: only the sections that exist, numbered from 1",
       section_headings(alt) == ["1. Recent Developments", "2. Looking Ahead",
                                 "B. MACRO CATCH-UP"], str(section_headings(alt)))
expect("different structure: an unrecognised section is shown open under its own title",
       opened_by(alt, "SEK-CATCHUP-TEXT") is not None and not in_expander(alt, "SEK-CATCHUP-TEXT"))
expect("different structure: the file's own compressed note is used, not the WEEK file's",
       "Compressed Week Note" in alt["expanders"]
       and opened_by(alt, "SEK-OWN-COMPRESSED-TEXT") == "Compressed Week Note")
expect("different structure: research date shown as written, and no date read from it",
       any("Research date as written: Last analytical update: Not yet performed" in m
           for m in alt["markdown"])
       and status_row(alt, "Trading")[0] == "Date unavailable", status_row(alt, "Trading")[0])
expect("different structure: nothing lost",
       all(t in alt["all_text"] for t in ["SEK-BASELINE-TEXT", "SEK-CATCHUP-TEXT", "SEK-INTEL-TEXT",
                                          "SEK-CATALYST-TEXT", "SEK-OWN-COMPRESSED-TEXT"]))

# ---------------------------------------------------------------------------
# 8. A malformed / unstructured file
# ---------------------------------------------------------------------------
put("JPY_TRADING.txt", PROSE)
bad = render("JPY")
expect("unstructured file: says so and shows the full note",
       len(bad["info"]) == 1 and "full note is shown as written" in bad["info"][0]
       and any("JPY-PROSE-TEXT" in m for m in bad["markdown"]))
expect("unstructured file: no numbered sections are invented", section_headings(bad) == [])
expect("unstructured file: research date reported as not stated",
       any("The file states no research date in its header." in m for m in bad["markdown"])
       and status_row(bad, "Trading")[0] == "Date unavailable", status_row(bad, "Trading")[0])
expect("unstructured file: raw source still available", bad["code"] == [PROSE])

put("CHF_TRADING.txt", "<<CHF_TRADING_BEGIN>>\n\n<<CHF_TRADING_END>>\n")
empty = render("CHF")
expect("a file with markers and nothing else does not raise",
       empty["headers"] == ["CHF - Trading Brief"] and empty["code"] != [])

# ---------------------------------------------------------------------------
# 9. Currency switching
# ---------------------------------------------------------------------------
put("EUR_TRADING.txt", EUR)
eur = render("EUR")
expect("switching to EUR shows EUR's brief only",
       eur["headers"] == ["EUR - Trading Brief"] and "EUR-SCENARIO-TEXT" in eur["all_text"]
       and "USD-" not in eur["all_text"])
expect("EUR carries its own research date",
       status_row(eur, "Trading")[0] == "8 Dec 2026"
       and any("8 December 2026, 18:00 Paris desk cutoff" in m for m in eur["markdown"]),
       status_row(eur, "Trading")[0])
back = render("USD")
expect("switching back shows USD's brief only",
       "USD-SCENARIO-TEXT" in back["all_text"] and "EUR-" not in back["all_text"])

st.session_state.clear()
st.session_state["hdr_scope"] = "ZAR"
streamlit_app._apply_header_scope()
expect("header picker drives the sidebar scope widgets",
       st.session_state.get("sb_group") == "EM currency" and st.session_state.get("sb_scope") == "ZAR")
st.session_state["hdr_scope"] = "NOT_A_SCOPE"
streamlit_app._apply_header_scope()
expect("header picker ignores an unknown value", st.session_state.get("sb_scope") == "ZAR")

# ---------------------------------------------------------------------------
# 10. Navigation: Trading first, research tabs kept in their order
# ---------------------------------------------------------------------------
main_src = inspect.getsource(streamlit_app.main)
names = ['"Trading"', '"Week Recap"', '"Weekly Monitor"', '"Macro Synthesis"', '"Macro Notes"',
         '"Country Release Catalogue"']
pos = [main_src.find(n) for n in names]
expect("all six tabs are declared", all(p > 0 for p in pos), str(pos))
expect("Trading is first and the research tabs keep their order", pos == sorted(pos), str(pos))
expect("main() renders every tab",
       all(f in main_src for f in ["tab_trading(state)", "tab_week_recap(state)",
                                   "tab_weekly_monitor(state)", "tab_macro_synthesis(state)",
                                   "tab_macro_notes(state)", "tab_country_release_catalogue()"]))
expect("the Trading tab is read-only: no widget that writes anything",
       not any(c[1] in ("button", "text_input", "text_area", "download_button", "form")
               for c in out["calls"]))

# ---------------------------------------------------------------------------
# 11. Refresh from GitHub actually reaches GitHub
# ---------------------------------------------------------------------------
tmp = tempfile.mkdtemp()
loaders.CACHE_DIR = __import__("pathlib").Path(tmp)
fetches = []


def _fake_fetch(filename, timeout=10.0):
    fetches.append(filename)
    return f"fresh {len(fetches)}"


loaders.fetch_file = _fake_fetch
loaders._write_cache("X_TRADING.txt", "old copy")
r1 = loaders.load_file("X_TRADING.txt")
expect("a fresh disk cache is served without fetching", r1.source == "cache" and fetches == [])
loaders.invalidate_cache()
r2 = loaders.load_file("X_TRADING.txt")
expect("after a refresh the same file is fetched from GitHub",
       r2.source == "github" and r2.text == "fresh 1" and fetches == ["X_TRADING.txt"])
r3 = loaders.load_file("X_TRADING.txt")
expect("the newly fetched copy is then served from cache",
       r3.source == "cache" and r3.text == "fresh 1" and len(fetches) == 1)


def _failing_fetch(filename, timeout=10.0):
    raise loaders.GitHubFetchError("network error fetching x: timeout")


loaders.fetch_file = _failing_fetch
loaders.invalidate_cache()
r4 = loaders.load_file("X_TRADING.txt")
expect("a refresh that fails keeps the last good copy",
       r4.source == "cache-stale" and r4.text == "fresh 1" and "network error" in (r4.error or ""))
expect("the sidebar's refresh button invalidates the disk cache",
       "invalidate_cache()" in inspect.getsource(streamlit_app.sidebar))

print(f"\n{PASS} ok, {FAIL} fail")
sys.exit(0 if FAIL == 0 else 1)
