"""The Trading tab's reading layout (V2.0 phase 3), through the offline stub.

Covers what tests/test_trading_page.py does not: the section links, the
compact header and its visible caveats, sub-titles, the cutoff notes, the
structured rendering of a section (dated events, labels, importance), the
collapsed "Research metadata & audit" section, and the guarantee that none of
it reaches the five research tabs. Fixtures are synthetic.
"""
import datetime as _dt
import inspect
import os as _os
import re
import sys

_REPO_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import streamlit as st  # noqa: E402

if not getattr(st, "__version__", "").endswith("test-stub"):
    print("  SKIP - needs the offline streamlit stub; run via `py run_tests.py`")
    print("\n0 ok, 0 fail")
    sys.exit(0)

from core import render as render_mod  # noqa: E402
from core import trading  # noqa: E402
from core.article import to_markdown  # noqa: E402
from core.event_format import account, trading_markdown  # noqa: E402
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


LONG = "Q2 GDP +0.7% q/q against a +0.4% survey, +2.2% y/y, per head up; domestic demand +0.9%. " * 3

AUD = """<<AUD_TRADING_BEGIN>>

AUD — MACRO TRADING DESK
Status: REFRESH v1.1 — intraday update; two data gaps remain
Initialized: 9 December 2026, 08:10 CET. Last analytical update: 9 December 2026, 17:20 CET desk cutoff.
Latest FX indication: AUD/USD 1.2345 at 17:05 CET on 9 Dec (indicative only).
Horizon: 3–6 months; impulse November–9 December; sessions 3–9 December.
No portfolio positions are assumed here.

PM FLASH
Policy on hold at 3.10%. Main asymmetry: an earlier cut is possible.

A. RESEARCH BASELINE & COVERAGE
AUD-BASELINE-TEXT WEEK file SHA 0000000.

B. MACRO SCENARIO — 3–6 MONTHS
Earlier 5 Nov structural scenario: steady growth and a firm investment base.

Growth: """ + LONG + """

Labour: September +12.5k revised, October +8.0k vs +15k.

C. MACRO IMPULSE — ROLLING 4–6 WEEKS
State transition: Oct stability → Nov softening → early Dec divergence.

Compressed archive tape (publication dates, not survey periods):
23 Oct flash composite 52.4 from 50.9; final Oct 52.1. 28 Oct CPI Q3 core 0.6% q/q.

CATCH-UP — WITHIN ARCHIVE WINDOW
10 Nov Alpha October survey: confidence -7, conditions +3. Source https://example.invalid/survey .

9 Dec **** Alpha CPI, 13:00 Paris: consensus 0.3% m/m.

D. RECENT MARKET DYNAMICS — 3–5 SESSIONS
Date    USD    EUR
4 Dec   .7101  .6502
7 Dec   .7093  .6498
8 Dec   .7088  .6490

Costs $5 per unit; ~3% carry.

E. YESTERDAY / TODAY — MARKET TAPE
8 Dec: survey before the decision. Rates rallied.

9 Dec Asia session: Alpha Bank raised 25bp to 2%.

F. MARKET EXPECTATIONS, POSITIONING & TRADING THESIS
Positioning: net long +12,345 contracts.

G. FORWARD CATALYST MAP — PARIS TIME
10 Dec 14:30 Beta Nov CPI, high; poll not available.

OPEN RESEARCH GAPS
AUD-GAPS-TEXT
METHODOLOGY FEEDBACK
AUD-METHOD-TEXT

<<AUD_TRADING_END>>
"""

# No PM Flash, no Macro Impulse, one section the layout does not know.
BRL = """<<BRL_TRADING_BEGIN>>
BRL — MACRO TRADING DESK
Status: FINAL v2.0
Initialized / last analytical update: 10 December 2026, 10:15 Paris.

B. MACRO SCENARIO — 3–6 MONTHS
BRL-SCENARIO-TEXT

G. FORWARD CATALYST MAP — NEXT FIVE TRADING DAYS
Date | Catalyst | Importance | Key question
11 Dec | Alpha CPI | **** | Core pass-through?
14 Dec | Survey | *** | Further deterioration?

H. LOCAL CURVE NOTES
- **** 4 Nov: Alpha Bank pauses easing at 9.25%.
- plain bullet.
<<BRL_TRADING_END>>
"""

PROSE = "JPY desk note\n\nJPY-PROSE-TEXT with no sections at all.\n"

FILES = {}
streamlit_app.paris_today = lambda _now: _dt.date(2026, 12, 10)


def _fake_load_file(filename):
    if filename in FILES:
        return FILES[filename]
    return LoadResult(filename=filename, text="", source="cache-stale",
                      fetched_at=0.0, error=f"not found (404): {filename}")


streamlit_app._load_file = _fake_load_file


def put(filename, text):
    FILES[filename] = LoadResult(filename=filename, text=text, source="github",
                                 fetched_at=1796913720.0, error=None)


def render(scope, raw_text=False):
    st.reset()
    st.session_state["sb_raw_text"] = raw_text
    streamlit_app.tab_trading({"scope": scope, "view": "frozen_week",
                               "levels": ["***", "****"], "time_window": "All"})
    calls = st.calls()
    text_of = lambda c: str(c[2][0]) if c[2] else ""   # noqa: E731
    return {
        "calls": calls,
        "contexts": st.call_contexts(),
        "seq": [(c[1], text_of(c)) for c in calls],
        "markdown": [text_of(c) for c in calls if c[1] == "markdown"],
        "captions": [text_of(c) for c in calls if c[1] == "caption"],
        "subheaders": [(text_of(c), c[3].get("anchor")) for c in calls if c[1] == "subheader"],
        "expanders": [(text_of(c), c[3].get("expanded")) for c in calls if c[1] == "expander"],
        "containers": [c[3].get("key") for c in calls if c[1] == "container"],
        "code": [text_of(c) for c in calls if c[1] == "code"],
        "info": [text_of(c) for c in calls if c[1] == "info"],
        "all_text": "\n".join(text_of(c) for c in calls),
    }


def index(out, method, startswith):
    for i, (m, text) in enumerate(out["seq"]):
        if m == method and text.startswith(startswith):
            return i
    return -1


def box_of(out, needle):
    for (m, text), box in zip(out["seq"], out["contexts"]):
        if m in ("markdown", "code", "caption") and needle in text:
            return box
    return None


def nav_line(out):
    return next((m for m in out["markdown"] if m.startswith("[") and "](#" in m), "")


METADATA = "Research metadata & audit"

# ---------------------------------------------------------------------------
# 1. Section links
# ---------------------------------------------------------------------------
put("AUD_TRADING.txt", AUD)
out = render("AUD")

expect("the six reading sections carry stable anchors",
       out["subheaders"] == [("PM Flash", "pm-flash"), ("1. Macro Scenario", "macro-scenario"),
                             ("2. Macro Impulse", "macro-impulse"),
                             ("3. Recent Developments", "recent-developments"),
                             ("4. Yesterday / Today", "yesterday-today"),
                             ("5. Looking Ahead", "looking-ahead")], str(out["subheaders"]))
expect("the section links name every section, in order, by its anchor",
       nav_line(out) == "[PM Flash](#pm-flash) · [Macro Scenario](#macro-scenario) · "
                        "[Macro Impulse](#macro-impulse) · [Recent Developments](#recent-developments) · "
                        "[Yesterday / Today](#yesterday-today) · [Looking Ahead](#looking-ahead)", nav_line(out))
links = re.findall(r"\(#([a-z-]+)\)", nav_line(out))
expect("every link points at a heading that is on the page, and anchors are unique",
       links == [a for _t, a in out["subheaders"]] and len(set(links)) == len(links))
i_panel = index(out, "expander", "Optional sources & technical details")
i_nav = index(out, "markdown", "[PM Flash](#pm-flash)")
i_flash = index(out, "subheader", "PM Flash")
expect("the links sit after Research status and before PM Flash", 0 <= i_panel < i_nav < i_flash,
       f"{i_panel} {i_nav} {i_flash}")
expect("the links, the brief and PM Flash each have their own styling hook",
       all(k in out["containers"] for k in ("trading-nav", "trading-brief", "trading-flash")),
       str(out["containers"]))
expect("the links are plain Markdown: no button, no callback, no script",
       not any(c[1] in ("button", "link_button", "html", "page_link") for c in out["calls"])
       and "components" not in inspect.getsource(streamlit_app._render_trading_nav)
       and "unsafe_allow_html" not in inspect.getsource(streamlit_app.tab_trading))
expect("anchors come from one table, one per reading role",
       set(trading.ROLE_ANCHORS) == {trading.ROLE_FLASH} | set(trading.READING_ROLES)
       and len(set(trading.ROLE_ANCHORS.values())) == len(trading.ROLE_ANCHORS)
       and all(re.match(r"^[a-z][a-z-]*$", a) for a in trading.ROLE_ANCHORS.values()))

put("BRL_TRADING.txt", BRL)
brl = render("BRL")
expect("missing sections: links only to the sections this brief has",
       nav_line(brl) == "[Macro Scenario](#macro-scenario) · [Looking Ahead](#looking-ahead)", nav_line(brl))
expect("missing sections: numbered from 1, no empty section invented",
       brl["subheaders"] == [("1. Macro Scenario", "macro-scenario"), ("2. Looking Ahead", "looking-ahead"),
                             ("H. LOCAL CURVE NOTES", None)], str(brl["subheaders"]))
expect("an unrecognised section keeps its own header, is shown open, and is still formatted",
       box_of(brl, "Alpha Bank pauses easing") == "<container>"
       and any("- :orange[★★★★] `4 Nov`: Alpha Bank pauses easing at 9.25%." in m for m in brl["markdown"]))
expect("switching currency: the links follow the brief on screen",
       nav_line(render("AUD")) == nav_line(out) and nav_line(render("BRL")) == nav_line(brl)
       and "AUD" not in render("BRL")["all_text"].replace("AUD_", ""))

put("JPY_TRADING.txt", PROSE)
jpy = render("JPY")
expect("unstructured file: no links, no anchors, the note in full",
       nav_line(jpy) == "" and jpy["subheaders"] == [] and "JPY-PROSE-TEXT" in jpy["all_text"])
cad = render("CAD")
expect("no Trading file: no links, no sections, no metadata section",
       nav_line(cad) == "" and cad["subheaders"] == []
       and METADATA not in [t for t, _e in cad["expanders"]] and len(cad["info"]) == 1)

# ---------------------------------------------------------------------------
# 2. Compact header
# ---------------------------------------------------------------------------
top = out["seq"][:i_nav]
top_text = "\n".join(t for _m, t in top)
expect("visible: the research date as written and the horizon line as written",
       any(c.startswith("**Research as of:** 9 December 2026, 17:20 CET desk cutoff")
           and "Horizon: 3–6 months; impulse November–9 December; sessions 3–9 December." in c
           for c in out["captions"]), str(out["captions"][:4]))
expect("visible: a status line that states a limit on the research",
       "Status: REFRESH v1.1 — intraday update; two data gaps remain" in out["captions"])
expect("moved out of the way: the FX indication line and the portfolio disclaimer",
       "Latest FX indication" not in top_text and "No portfolio positions" not in top_text)
expect("the FX indication is never shown as a live quote", "1.2345" not in top_text)
expect("a status line that states no caveat is not repeated above the brief",
       not any(c.startswith("Status: FINAL") for c in brl["captions"]))
summary = trading.header_summary(trading.parse_trading_note(AUD, scope="AUD"))
expect("header_summary: horizon and caveats are lines of the file, unchanged",
       summary.horizon == "Horizon: 3–6 months; impulse November–9 December; sessions 3–9 December."
       and summary.caveats == ["Status: REFRESH v1.1 — intraday update; two data gaps remain"], str(summary))
for line in ["Horizon: 3–6 months.", "Structural horizon: 3–6 months.", "Research horizons: structural 3–6 months.",
             "Windows: structural 3–6 months; impulse 4–6 weeks."]:
    note = trading.parse_trading_note(AUD.replace(
        "Horizon: 3–6 months; impulse November–9 December; sessions 3–9 December.", line), scope="AUD")
    expect(f"the horizon line, however the file names it: {line[:24]}",
           trading.header_summary(note).horizon == line, repr(trading.header_summary(note).horizon))
expect("no horizon line in the header: none shown, none invented",
       trading.header_summary(trading.parse_trading_note(BRL, scope="BRL")).horizon == "")
for line in ["Limitations: quotes are indicative.", "Research completion: partial; two releases not retrieved.",
             "Completion gate: not certified.", "Status: INITIALIZATION v1.0 — provisional pre-decision state"]:
    note = trading.parse_trading_note(AUD.replace(
        "Status: REFRESH v1.1 — intraday update; two data gaps remain", line), scope="AUD")
    expect(f"a caveat line stays visible: {line[:34]}", trading.header_summary(note).caveats == [line],
           str(trading.header_summary(note).caveats))

# ---------------------------------------------------------------------------
# 3. Section hierarchy
# ---------------------------------------------------------------------------
first = [c.split("  \n")[0] for c in out["captions"]]
expect("a sub-title carries only what the source header adds to the section title",
       all(t in first for t in ["3–6 MONTHS", "ROLLING 4–6 WEEKS",
                                "RECENT MARKET DYNAMICS — 3–5 SESSIONS", "MARKET TAPE"]), str(first))
expect("no section title is printed twice",
       not any(c.startswith(("B. MACRO SCENARIO", "C. MACRO IMPULSE", "E. YESTERDAY")) for c in out["captions"])
       and not any(m.startswith("### ") for m in out["markdown"]))
expect("two source sections under one title keep their own titles as sub-headings",
       "#### MARKET EXPECTATIONS, POSITIONING & TRADING THESIS" in out["markdown"]
       and "#### FORWARD CATALYST MAP — PARIS TIME" in out["markdown"])
for title, role, want in [
    # the title repeats the section's name: only the rest is shown
    ("MACRO SCENARIO — 3–6 MONTHS", trading.ROLE_SCENARIO, "3–6 MONTHS"),
    ("MACRO IMPULSE — ROLLING 4–6 WEEKS", trading.ROLE_IMPULSE, "ROLLING 4–6 WEEKS"),
    ("YESTERDAY / TODAY — MARKET TAPE", trading.ROLE_TODAY, "MARKET TAPE"),
    # nothing more than the name: no sub-title
    ("MACRO SCENARIO", trading.ROLE_SCENARIO, ""),
    # the source names the section differently: its whole title is kept
    ("RECENT MARKET DYNAMICS — LAST 3–5 TRADING DAYS", trading.ROLE_RECENT,
     "RECENT MARKET DYNAMICS — LAST 3–5 TRADING DAYS"),
    ("FORWARD CATALYST MAP — PARIS TIME", trading.ROLE_AHEAD, "FORWARD CATALYST MAP — PARIS TIME"),
]:
    sec = trading.parse_trading_note(
        "<<Z_TRADING_BEGIN>>\nZ — DESK\n\nB. %s\nbody\n<<Z_TRADING_END>>\n" % title, scope="Z").sections[0]
    expect(f"section_subtitle({title!r})", sec.role == role and trading.section_subtitle(sec) == want,
           repr((sec.role, trading.section_subtitle(sec))))
expect("Yesterday / Today says which day its tape is from, reusing the research date",
       "Market tape as of the research cutoff: 9 December 2026, 17:20 CET desk cutoff" in out["all_text"])
expect("Looking Ahead is labelled as the outlook at the cutoff, with no outcomes implied",
       any("Outlook as of the research cutoff: 9 December 2026, 17:20 CET desk cutoff." in c
           and "their outcomes are not shown here" in c for c in out["captions"]))
expect("no research date in the file: no cutoff note, and no date invented",
       "research cutoff" not in jpy["all_text"]
       and "research cutoff" not in render("JPY")["all_text"])

# ---------------------------------------------------------------------------
# 4. Structured rendering inside the sections
# ---------------------------------------------------------------------------
body = "\n\n".join(out["markdown"])
expect("Macro Impulse: a dated event with a title",
       "`10 Nov` **Alpha October survey**  \nconfidence -7, conditions +3." in body)
expect("Macro Impulse: the file's own importance flag, as stars",
       "`9 Dec` **Alpha CPI, 13:00 Paris** :orange[★★★★]  \nconsensus 0.3% m/m." in body)
expect("Macro Impulse: the compressed tape keeps its sentences, dates set apart",
       "`23 Oct` flash composite 52.4 from 50.9; final Oct 52.1. `28 Oct` CPI Q3 core 0.6% q/q." in body)
expect("Macro Impulse: an explicit label is promoted; a caps heading is a heading",
       "##### Compressed archive tape (publication dates, not survey periods)" in body
       and "#### CATCH-UP — WITHIN ARCHIVE WINDOW" in body and "**State transition:**" in body)
expect("Macro Scenario: analytical labels; dates stay prose",
       "##### Growth\n\n" + LONG.strip() in body and "**Labour:** September +12.5k revised" in body
       and "**Earlier 5 Nov structural scenario:**" in body and "`5 Nov`" not in body)
expect("PM Flash: the full text, as written",
       "Policy on hold at 3.10%. Main asymmetry: an earlier cut is possible." in out["markdown"])
flash_md = next(m for m, box in zip(out["markdown"], [b for (mm, _t), b in zip(out["seq"], out["contexts"]) if mm == "markdown"])
                if "Policy on hold" in m)
expect("PM Flash: nothing dropped, no heading, no event structure",
       account("Policy on hold at 3.10%. Main asymmetry: an earlier cut is possible.", flash_md) == []
       and "#" not in flash_md and "`" not in flash_md)
expect("Yesterday / Today: session lines",
       "`8 Dec` survey before the decision. Rates rallied." in body
       and "`9 Dec` **Asia session**  \nAlpha Bank raised 25bp to 2%." in body)
expect("Looking Ahead: a catalyst with a time keeps its text; no title is invented",
       "`10 Dec` 14:30 Beta Nov CPI, high; poll not available." in body)
expect("tables are still tables, and quote rows are not events",
       "| Date | USD | EUR |\n| --- | --- | --- |\n| 4 Dec | .7101 | .6502 |" in body)
expect("a flag in a table cell becomes stars (BRL)",
       any("| 11 Dec | Alpha CPI | :orange[★★★★] | Core pass-through? |" in m for m in brl["markdown"]))
expect("currency amounts are literal text, never a formula", "Costs \\$5 per unit; \\~3% carry." in body)
expect("source links are kept, pointing at the address the file gives",
       "[example.invalid](<https://example.invalid/survey>)" in body)
expect("no importance appears where the file wrote none",
       body.count("★") == 4 and "★" not in "\n".join(jpy["markdown"]))

# Everything the sections say is on the page: section by section accounting.
note = trading.parse_trading_note(AUD, scope="AUD")
problems = []
for s in note.sections:
    rendered = trading_markdown(s.body or "", s.role)
    problems += account(s.body or "", rendered)
    if rendered and rendered not in out["markdown"]:
        problems.append("not on the page: " + s.header)
expect("every section of the brief is on the page, every word and number accounted for", problems == [],
       str(problems[:3]))

# ---------------------------------------------------------------------------
# 5. Research metadata & audit
# ---------------------------------------------------------------------------
expect("one collapsed metadata section, after the brief and before the raw source",
       (METADATA, False) in out["expanders"]
       and [t for t, _e in out["expanders"]][-2:] == [METADATA, "Raw source  -  AUD_TRADING.txt"],
       str(out["expanders"]))
header_md = next((m for m in out["markdown"] if m.startswith("Status: REFRESH v1.1")), "")
note_lines = trading.parse_trading_note(AUD, scope="AUD").header_lines
expect("it holds every header line of the file, in order, as written",
       len(note_lines) == 5 and header_md == "  \n".join(note_lines)
       and box_of(out, "Latest FX indication") == METADATA, header_md[:200])
expect("... including the lines that are no longer above the brief",
       "Latest FX indication: AUD/USD 1.2345 at 17:05 CET on 9 Dec" in header_md
       and "No portfolio positions are assumed here." in header_md and "Initialized: 9 December 2026" in header_md)
expect("it holds the baseline and appendix sections under their own headers",
       all("#### " + h in out["markdown"] for h in ["A. RESEARCH BASELINE & COVERAGE", "OPEN RESEARCH GAPS",
                                                     "METHODOLOGY FEEDBACK"])
       and all(box_of(out, t) == METADATA for t in ["AUD-BASELINE-TEXT", "AUD-GAPS-TEXT", "AUD-METHOD-TEXT"]))
expect("reference sections are rendered by the standard renderer",
       to_markdown("AUD-BASELINE-TEXT WEEK file SHA 0000000.") in out["markdown"])
expect("it names the source file and points to Research status for versions",
       any("Source file: `AUD_TRADING.txt`" in c and "Research status" in c for c in out["captions"])
       and box_of(out, "Source file: `AUD_TRADING.txt`") == METADATA)
expect("the note about the sidebar filters is kept",
       any("apply to the research pages, not to this brief" in c for c in out["captions"]))
expect("an unstructured file still has its header in the metadata section",
       (METADATA, False) in jpy["expanders"])

# ---------------------------------------------------------------------------
# 6. Raw views
# ---------------------------------------------------------------------------
expect("Raw source is the file exactly as stored", out["code"] == [AUD])
raw = render("AUD", raw_text=True)
expect("Raw text on: same sections, same anchors, same links",
       raw["subheaders"] == out["subheaders"] and nav_line(raw) == nav_line(out)
       and raw["expanders"] == out["expanders"])
sections = {s.header: s.body for s in note.sections}
expect("Raw text on: each section body is the stored text, verbatim, with no structure added",
       all(b in raw["code"] for b in sections.values() if (b or "").strip())
       and not any("`10 Nov`" in m or "#####" in m or "★" in m for m in raw["markdown"]))
expect("Raw text on: the raw source is still last", raw["code"][-1] == AUD)

# ---------------------------------------------------------------------------
# 7. Scope: the Trading page only
# ---------------------------------------------------------------------------
app_src = inspect.getsource(streamlit_app)
uses = [name for name, fn in inspect.getmembers(streamlit_app, inspect.isfunction)
        if fn.__module__ == "streamlit_app" and "render_trading_text" in inspect.getsource(fn)]
expect("only the Trading page's section helper calls the Trading renderer",
       uses == ["_render_trading_body"], str(uses))
expect("the event engine is imported by the renderer and nowhere else in the app",
       "event_format" not in app_src and "trading_markdown" in inspect.getsource(render_mod.render_trading_text))
sample = "10 Nov Alpha October survey: confidence -7.\n\nGrowth: " + LONG + "\n\n9 Dec **** Alpha CPI: 0.3%."
expect("the standard renderer's output is what it was: no chips, no label headings, flags escaped",
       to_markdown(sample) == "10 Nov Alpha October survey: confidence -7.\n\nGrowth: " + LONG.strip()
       + "\n\n9 Dec \\*\\*\\*\\* Alpha CPI: 0.3%.", to_markdown(sample))
st.reset()
st.session_state["sb_raw_text"] = False
render_mod.render_research_text(sample)
expect("render_research_text (the five research tabs) does not use the Trading structure",
       [str(c[2][0]) for c in st.calls() if c[1] == "markdown"] == [to_markdown(sample)])
css = open(_os.path.join(_REPO_ROOT, "assets", "style.css"), encoding="utf-8").read()
start = css.index("/* --- Trading brief")
end = css.index("/* --- Small laptops and tablets")
rules = re.findall(r"(?m)^([^{}/\n][^{}]*)\{", re.sub(r"(?s)/\*.*?\*/", "", css[start:end]))
expect("every Trading style rule is scoped to a Trading container",
       rules != [] and all(all(".st-key-trading-" in part for part in r.split(",")) for r in rules),
       str([r for r in rules if not all(".st-key-trading-" in p for p in r.split(","))][:3]))
expect("Trading styles select on keyed containers and data-testid, not generated class names",
       not re.search(r"\.(st-emotion|css-)[\w-]+", css) and "emotion-cache" not in css)

print(f"\n{PASS} ok, {FAIL} fail")
sys.exit(0 if FAIL == 0 else 1)
