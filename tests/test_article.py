"""core/article.py: research text -> Markdown that renders as written.

Pure-function tests. The converter may add or escape markup; it must never
drop, reorder or rewrite content, and it must never emit HTML.
"""
import os as _os
import re
import sys

_REPO_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from core.article import (  # noqa: E402
    escape_inline,
    is_caps_heading,
    link_label,
    strip_markers,
    to_markdown,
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


def words(text):
    """Alphanumeric tokens, for 'no content lost' comparisons."""
    return re.findall(r"[A-Za-z0-9%]+", text)


# --- 1. markers --------------------------------------------------------------
expect("wrapper markers are stripped",
       strip_markers("<<USD_TRADING_BEGIN>>\nBody\n<<USD_TRADING_END>>") == "Body")
expect("triple-bracket markers are stripped",
       strip_markers("<<<EUR_WEEK_BEGIN>>>\nBody\n<<<EUR_WEEK_END>>>") == "Body")
expect("a marker-like token inside prose is kept",
       "<<NOT_A_MARKER>> inline" in strip_markers("text <<NOT_A_MARKER>> inline"))
expect("empty input -> empty output", to_markdown("") == "" and to_markdown(None) == "")

# --- 2. heading detection ----------------------------------------------------
for line in ["CENTRAL BANK TAPE", "PM FLASH", "D. RECENT MARKET DYNAMICS — 7–10 DECEMBER",
             "8–10 DEC [CATCH-UP] — ACTIVITY AND POLICY", "OPEN RESEARCH GAPS",
             "CATCH-UP — WITHIN ARCHIVE WINDOW:"]:
    expect(f"caps heading: {line!r}", is_caps_heading(line))
for line in ["Catch-up AFTER ARCHIVE CUTOFF:", "USD/JPY 160.75", "4 Dec    .6604    .6108",
             "Indicator | Previous | Latest", "GDP", "THE END.", "https://EXAMPLE.COM/A/B",
             "Growth mixed/slowing (GDPNow 3.1->1.6)", ""]:
    expect(f"not a heading: {line!r}", not is_caps_heading(line))

md = to_markdown("Intro line.\nCENTRAL BANK TAPE\nBody line.")
expect("caps heading becomes a #### heading", "\n#### CENTRAL BANK TAPE\n" in "\n" + md + "\n", md)
expect("heading is separated from the text around it",
       md.split("\n") == ["Intro line.", "", "#### CENTRAL BANK TAPE", "", "Body line."], repr(md))

md = to_markdown("# Big Title\n## Sub\n#### Deep")
expect("authored headings are kept but demoted to level 3 at most",
       md.split("\n") == ["### Big Title", "", "### Sub", "", "#### Deep"], repr(md))
expect("min_heading_level is honoured",
       to_markdown("### Regime", min_heading_level=4) == "#### Regime")

# --- 3. escaping: what Markdown / Streamlit would otherwise eat --------------
expect("dollar signs are escaped (no LaTeX)",
       escape_inline("deficit $120.3bn vs $119.4bn") == "deficit \\$120.3bn vs \\$119.4bn")
expect("tildes are escaped (no strikethrough)",
       escape_inline("DXY ~104.75 EUR/USD ~1.0852") == "DXY \\~104.75 EUR/USD \\~1.0852")
expect("angle brackets are escaped (no HTML tag)",
       escape_inline("a <b>bold</b> claim") == "a \\<b>bold\\</b> claim")
expect("a script tag is neutralised, not emitted",
       "<script" not in to_markdown("<script>alert(1)</script>").replace("\\<", ""))
expect("backticks are escaped", escape_inline("a `b` c") == "a \\`b\\` c")
expect("importance flags are escaped",
       escape_inline("**** 4 Nov: Copom holds") == "\\*\\*\\*\\* 4 Nov: Copom holds")
expect("real bold is left alone", escape_inline("**Employment** rose") == "**Employment** rose")
expect("a flagged bullet keeps its flag and its bold",
       to_markdown("* **** **Employment Situation** weak")
       == "- \\*\\*\\*\\* **Employment Situation** weak")

md = to_markdown("[CATCH-UP]: Focus survey reinforces stagflation concerns.")
expect("a '[TAG]:' line is not swallowed as a link definition", md.startswith("\\[CATCH-UP]:"), md)
expect("a leading '>' is not turned into a quote", to_markdown("> 25bp priced").startswith("\\>"))
expect("a year at line start is not turned into a list",
       to_markdown("2027. Selic expectations rise") == "2027\\. Selic expectations rise")
expect("a decimal at line start is untouched", to_markdown("4.25% is the peak") == "4.25% is the peak")

# --- 4. links ----------------------------------------------------------------
expect("link label is the domain",
       link_label("https://www.reuters.com/markets/x-2026-12-08/") == "reuters.com")
got = escape_inline("Source https://www.bcb.gov.br/content/focus/R20261204.pdf.")
expect("bare URL becomes a link to the full address; trailing dot stays text",
       got == "Source [bcb.gov.br](<https://www.bcb.gov.br/content/focus/R20261204.pdf>).", got)
got = escape_inline("see https://a.org/x ; https://b.org/y_(z)")
expect("two URLs on one line, bracket inside URL kept",
       got == "see [a.org](<https://a.org/x>) ; [b.org](<https://b.org/y_(z)>)", got)
got = escape_inline("see https://a.org/x_y", shorten_links=False)
expect("shorten_links=False shows the address itself",
       got == "see [https://a.org/x_y](<https://a.org/x_y>)", got)
expect("a '$' inside a URL is not escaped in the address",
       "(<https://a.org/q?p=$1>)" in escape_inline("https://a.org/q?p=$1"))

# --- 5. lists ----------------------------------------------------------------
md = to_markdown("Scenario distribution:\n- Base: hold.\n- Dovish: cuts.\nNext paragraph.")
expect("label line is bold, bullets are a list, text after the list is separate",
       md.split("\n") == ["**Scenario distribution:**", "", "- Base: hold.", "- Dovish: cuts.",
                          "", "Next paragraph."], repr(md))
md = to_markdown("Ranked catalysts:\n1. Fed path.\n2. BoE repricing.")
expect("numbered lines stay a numbered list",
       md.split("\n") == ["**Ranked catalysts:**", "", "1. Fed path.", "2. BoE repricing."], repr(md))
expect("bullet-dot is a list item", to_markdown("• one\n• two") == "- one\n- two")
expect("a flag-led release line is not mistaken for a bullet",
       to_markdown("**** US - CPI (Nov)").startswith("\\*\\*\\*\\* US - CPI"))

# --- 6. line breaks and paragraphs -------------------------------------------
md = to_markdown("Status: PILOT\nInitialized: 7 December 2026\nUpdated: 11 December 2026")
expect("consecutive short lines keep their line breaks",
       md == "Status: PILOT  \nInitialized: 7 December 2026  \nUpdated: 11 December 2026", repr(md))
long_line = "Inherited scenario: " + "growth slows while inflation stays sticky; " * 8
md = to_markdown("Short lead.\n" + long_line + "\nShort tail.")
expect("a long line is its own paragraph",
       md.split("\n") == ["Short lead.", "", long_line.strip(), "", "Short tail."], repr(md)[:200])
expect("indented prose is not turned into a code block",
       to_markdown("    indented line") == "indented line")
md = to_markdown("Above\n-----\nBelow")
expect("a dashed separator is a rule, not a heading underline",
       md.split("\n") == ["Above", "", "---", "", "Below"], repr(md))

# --- 7. tables ---------------------------------------------------------------
src = ("Indicator | Four weeks ago | Previous | Latest\n"
       "2027 GDP growth | 1.15% | 0.90% | 0.71%\n"
       "2027 USD/BRL | 5.40 | 5.50 | 5.50\n"
       "After the table.")
md = to_markdown(src)
expect("pipe rows with a header become a table",
       md.split("\n")[:4] == ["| Indicator | Four weeks ago | Previous | Latest |",
                              "| --- | --- | --- | --- |",
                              "| 2027 GDP growth | 1.15% | 0.90% | 0.71% |",
                              "| 2027 USD/BRL | 5.40 | 5.50 | 5.50 |"], repr(md))
expect("text after a table is not absorbed into it", md.endswith("\n\nAfter the table."))

src = ("CPI MM: 0,3% | Prior: 0,2% | Poll: 0,3%\n"
       "CPI YY: 2,9% | Prior: 3,0% | Poll: 2,9%")
md = to_markdown(src)
expect("data rows with no header are NOT promoted to a table",
       "| --- |" not in md and "CPI MM: 0,3% | Prior: 0,2% | Poll: 0,3%" in md, repr(md))

src = ("Date     USD      EUR     JPY\n"
       "4 Dec    .6604    .6108   106.19\n"
       "7 Dec    .6578    .6080   105.85")
md = to_markdown(src)
expect("whitespace-aligned columns with a header become a table",
       md.split("\n") == ["| Date | USD | EUR | JPY |", "| --- | --- | --- | --- |",
                          "| 4 Dec | .6604 | .6108 | 106.19 |",
                          "| 7 Dec | .6578 | .6080 | 105.85 |"], repr(md))
src = ("1 Dec    10.6863    11.1960\n"
       "2 Dec    10.6840    11.2280\n"
       "3 Dec    10.6770    11.2225")
md = to_markdown(src)
expect("aligned columns without a header stay preformatted",
       md.startswith("```text\n1 Dec    10.6863") and md.endswith("```"), repr(md))
src = "| A | B |\n|---|---|\n| $1 | 2 |"
md = to_markdown(src)
expect("an authored Markdown table passes through, cells escaped",
       md.split("\n") == ["| A | B |", "|---|---|", "| \\$1 | 2 |"], repr(md))

# --- 8. nothing is lost ------------------------------------------------------
SAMPLE = """<<XXX_TRADING_BEGIN>>

XXX — MACRO TRADING DESK
Status: PILOT v0.2 — incremental refresh
Last analytical update: 11 December 2026, 09:36 Paris

B. MACRO SCENARIO — 3–6 MONTHS

Regime: Domestic slowdown, restrictive policy and ~5% inflation at $5.70.

Structural assessment (saved MACRO NOTE, 5 December):
- Growth: Stagnation to weak growth.
- **** 9 Dec [CATCH-UP]: Copom unanimous hold 13.75%.

Indicator | Previous | Latest
2027 GDP growth | 0.90% | 0.71%

Source: https://www.bcb.gov.br/content/focus/focus/R20261204.pdf
1. First ranked catalyst <not a tag>.
<<XXX_TRADING_END>>
"""
md = to_markdown(SAMPLE, shorten_links=False)
src_words = words(strip_markers(SAMPLE))
md_words = words(md)
missing = [w for w in set(src_words) if md_words.count(w) < src_words.count(w)]
expect("every source token survives conversion", not missing, f"missing: {missing[:8]}")
expect("output carries no wrapper markers", "TRADING_BEGIN" not in md and "TRADING_END" not in md)
expect("output carries no raw HTML-opening bracket",
       re.search(r"(?<!\\)<(?!https?://)", md) is None, md)

print(f"\n{PASS} ok, {FAIL} fail")
sys.exit(0 if FAIL == 0 else 1)
