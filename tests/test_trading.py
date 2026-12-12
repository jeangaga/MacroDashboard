"""core/trading.py: parsing the per-currency Trading Brief files.

Synthetic fixtures modelled on the shapes seen in the live files: the full
A-G spine with a PM FLASH, a spine without one, an early template with other
section names, and notes with little or no structure. The parser must classify
by title, keep every line, and never raise.
"""
import datetime as dt
import os as _os
import sys

_REPO_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from core.article import MARKER_LINE_RE  # noqa: E402
from core.trading import (  # noqa: E402
    READING_ROLES,
    ROLE_AHEAD,
    ROLE_APPENDIX,
    ROLE_BASELINE,
    ROLE_COMPRESSED,
    ROLE_FLASH,
    ROLE_IMPULSE,
    ROLE_OTHER,
    ROLE_RECENT,
    ROLE_SCENARIO,
    ROLE_TODAY,
    classify_title,
    extract_as_of,
    parse_date,
    parse_trading_note,
    trading_filename,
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


def lost_lines(text, note):
    """Non-blank, non-marker source lines that the parsed note no longer holds."""
    src = [ln.strip() for ln in text.split("\n") if ln.strip() and not MARKER_LINE_RE.match(ln)]
    kept = {note.title} | set(note.header_lines)
    for s in note.sections:
        kept.add(s.header)
        kept.update(ln.strip() for ln in s.body.split("\n") if ln.strip())
    return [ln for ln in src if ln not in kept]


COMPLETE = """<<USD_TRADING_BEGIN>>

USD — MACRO TRADING DESK
Status: INITIALIZATION v1.0 — provisional pre-FOMC state
Initialized / last analytical update: 9 December 2026, 07:35 Paris desk cutoff.
Structural horizon: 3–6 months; impulse 1 Nov–8 Dec.

PM FLASH
Investment-supported, job-light expansion. Research scenario, not an order.

A. RESEARCH BASELINE & COVERAGE
Repository main, notes/.
Coverage ledger (search 9 Dec):

B. MACRO SCENARIO — 3–6 MONTHS
Inherited scenario: Q3 GDP 4.3% SAAR.
A. Smith of Example Bank disagrees with the baseline.

C. MACRO IMPULSE — ROLLING 4–6 WEEKS
State transition: strong GDP -> sticky inflation.
CENTRAL BANK TAPE
Official October statement and minutes.

D. RECENT MARKET DYNAMICS — LAST 3–5 TRADING DAYS
Reported snapshots: DXY ~104.75.

E. YESTERDAY / TODAY — MARKET TAPE
8 Dec: stable strong USD.

F. MARKET EXPECTATIONS, POSITIONING & TRADING THESIS
Policy: December +25bp near fully priced.

G. FORWARD CATALYST MAP — Paris time
10 Dec 14:30 CPI.

OPEN RESEARCH GAPS
1 Immediate after-event: FOMC decision.
METHODOLOGY FEEDBACK
Use timestamped quotes.

<<USD_TRADING_END>>
"""

note = parse_trading_note(COMPLETE, scope="USD", source_file="USD_TRADING.txt")

# --- 1. complete file --------------------------------------------------------
expect("complete file is structured", note.structured)
expect("title is the first line, as written", note.title == "USD — MACRO TRADING DESK", note.title)
expect("header lines kept verbatim, in order",
       [ln.split(":")[0] for ln in note.header_lines]
       == ["Status", "Initialized / last analytical update", "Structural horizon"],
       str(note.header_lines))
expect("status read from the header", note.status.startswith("INITIALIZATION v1.0"), note.status)
expect("research date is taken as written",
       note.as_of == "9 December 2026, 07:35 Paris desk cutoff", repr(note.as_of))
expect("research date label names the header line", note.as_of_label == "Last analytical update")
expect("research date parsed to a calendar date", note.as_of_date == dt.date(2026, 12, 9))

got = [(s.letter, s.role) for s in note.sections]
want = [("", ROLE_FLASH), ("A", ROLE_BASELINE), ("B", ROLE_SCENARIO), ("C", ROLE_IMPULSE),
        ("D", ROLE_RECENT), ("E", ROLE_TODAY), ("F", ROLE_AHEAD), ("G", ROLE_AHEAD),
        ("", ROLE_APPENDIX), ("", ROLE_APPENDIX)]
expect("sections and roles, in document order", got == want, str(got))
expect("PM FLASH body captured",
       note.by_role(ROLE_FLASH)[0].body.startswith("Investment-supported"))
expect("header and title kept separately",
       note.by_role(ROLE_SCENARIO)[0].header == "B. MACRO SCENARIO — 3–6 MONTHS"
       and note.by_role(ROLE_SCENARIO)[0].title == "MACRO SCENARIO — 3–6 MONTHS")
expect("an 'A. Smith' sentence inside B does not start a new section",
       "A. Smith of Example Bank" in note.by_role(ROLE_SCENARIO)[0].body)
expect("a caps sub-heading stays inside its parent section",
       "CENTRAL BANK TAPE" in note.by_role(ROLE_IMPULSE)[0].body
       and "Official October statement" in note.by_role(ROLE_IMPULSE)[0].body)
expect("Looking Ahead gathers F and G",
       [s.letter for s in note.by_role(ROLE_AHEAD)] == ["F", "G"])
expect("a mixed-case title suffix is accepted ('Paris time')",
       note.by_role(ROLE_AHEAD)[1].title.endswith("Paris time"))
expect("appendices are split off the last section",
       [s.title for s in note.by_role(ROLE_APPENDIX)] == ["OPEN RESEARCH GAPS", "METHODOLOGY FEEDBACK"]
       and "OPEN RESEARCH GAPS" not in note.by_role(ROLE_AHEAD)[1].body)
expect("appendix bodies captured",
       note.by_role(ROLE_APPENDIX)[0].body == "1 Immediate after-event: FOMC decision."
       and note.by_role(ROLE_APPENDIX)[1].body == "Use timestamped quotes.")
expect("every reading role is present", all(note.by_role(r) for r in READING_ROLES))
expect("markers are not content", "TRADING_BEGIN" not in note.text and "TRADING_END" not in note.text)
expect("no source line is lost", lost_lines(COMPLETE, note) == [], str(lost_lines(COMPLETE, note)))

# --- 2. differently structured file (early template) -------------------------
TEMPLATE = """<<SEK_MACROTRADING_BEGIN>>

SEK — MACRO TRADING DESK
Status: INITIALIZED — provisional design
State initialized: 7 December 2026
Last analytical update: Not yet performed

A. RESEARCH BASELINE & COVERAGE

MACRO NOTE
File: notes/SEK_MACRO_NOTE.txt

B. MACRO CATCH-UP

No catch-up research integrated yet.

C. CENTRAL-BANK CATCH-UP

No catch-up research integrated yet.

D. MARKET INTELLIGENCE

No live market research integrated yet.

E. MARKET EXPECTATIONS, POSITIONING & VALUATION

No current market pricing verified yet.

F. TRADING THESIS & ONGOING DEBATES

No new assessment recorded yet.

G. UPCOMING CATALYSTS & OPEN QUESTIONS

- Complete targeted catch-up.

PROVISIONAL MAINTENANCE RULES
- Saved research is the starting point.

<<SEK_MACROTRADING_END>>
"""
alt = parse_trading_note(TEMPLATE, scope="SEK", source_file="SEK_MACROTRADING.txt")
expect("template file is structured", alt.structured)
expect("template: no PM FLASH, and none invented", alt.by_role(ROLE_FLASH) == [])
expect("template: roles come from titles, not letters",
       [(s.letter, s.role) for s in alt.sections]
       == [("A", ROLE_BASELINE), ("B", ROLE_OTHER), ("C", ROLE_OTHER), ("D", ROLE_RECENT),
           ("E", ROLE_AHEAD), ("F", ROLE_AHEAD), ("G", ROLE_AHEAD), ("", ROLE_APPENDIX)],
       str([(s.letter, s.role) for s in alt.sections]))
expect("template: unrecognised sections are kept with their own titles",
       [s.title for s in alt.by_role(ROLE_OTHER)] == ["MACRO CATCH-UP", "CENTRAL-BANK CATCH-UP"])
expect("template: no scenario or impulse section, and none invented",
       alt.by_role(ROLE_SCENARIO) == [] and alt.by_role(ROLE_IMPULSE) == [])
expect("template: research date kept as written even when it is not a date",
       alt.as_of == "Not yet performed" and alt.as_of_date is None, repr(alt.as_of))
expect("template: no source line is lost", lost_lines(TEMPLATE, alt) == [], str(lost_lines(TEMPLATE, alt)))

# --- 3. spine without PM FLASH; compressed section; Markdown headings ---------
VARIANT = """<<BRL_TRADING_BEGIN>>
BRL — MACRO TRADING DESK
State initialized: 7 December 2026
Last analytical update: 11 December 2026, 09:36 Paris / 05:36 Brasilia (latest market close 10 December)

## A. RESEARCH BASELINE & COVERAGE
MACRO NOTE
## B. MACRO SCENARIO — 3–6 MONTHS
Regime: Domestic slowdown.
## H. COMPRESSED WEEK NOTE
### Regime
Stagflation risk.
<<BRL_TRADING_END>>
"""
var = parse_trading_note(VARIANT, scope="BRL", source_file="BRL_TRADING.txt")
expect("variant: Markdown-heading section headers are recognised",
       [(s.letter, s.role) for s in var.sections]
       == [("A", ROLE_BASELINE), ("B", ROLE_SCENARIO), ("H", ROLE_COMPRESSED)],
       str([(s.letter, s.role) for s in var.sections]))
expect("variant: a compressed section in the Trading file is recognised",
       var.by_role(ROLE_COMPRESSED)[0].body == "### Regime\nStagflation risk.")
expect("variant: 'Last analytical update' wins over 'State initialized'",
       var.as_of.startswith("11 December 2026, 09:36 Paris") and var.as_of_date == dt.date(2026, 12, 11),
       repr(var.as_of))

# --- 4. malformed / partial files --------------------------------------------
PROSE = "USD desk note\n\nNo sections here, just a paragraph about the dollar.\nAnd a second line."
bad = parse_trading_note(PROSE, scope="USD", source_file="USD_TRADING.txt")
expect("prose-only file: not structured", not bad.structured)
expect("prose-only file: full text preserved for the fallback",
       bad.text == PROSE and bad.title == "USD desk note")
expect("prose-only file: no research date, none invented", bad.as_of is None and bad.as_of_date is None)

PARTIAL = "<<EUR_TRADING_BEGIN>>\nEUR — MACRO TRADING DESK\n\nB. MACRO SCENARIO\nLow growth.\n"
part = parse_trading_note(PARTIAL, scope="EUR", source_file="EUR_TRADING.txt")
expect("truncated file (no END marker): parsed, structured",
       part.structured and [s.role for s in part.sections] == [ROLE_SCENARIO])
expect("truncated file: body kept", part.sections[0].body == "Low growth.")

for label, text in [("empty string", ""), ("None", None), ("markers only",
                    "<<USD_TRADING_BEGIN>>\n\n<<USD_TRADING_END>>\n"), ("whitespace", "  \n \n")]:
    n = parse_trading_note(text, scope="USD", source_file="USD_TRADING.txt")
    expect(f"{label}: no exception, empty unstructured note",
           not n.structured and n.sections == [] and n.title == "" and not n.text.strip())

OUT_OF_ORDER = "T\n\nC. MACRO IMPULSE\nimpulse\nB. MACRO SCENARIO\nscenario\nD. RECENT MARKET DYNAMICS\nrecent\n"
ooo = parse_trading_note(OUT_OF_ORDER)
expect("letters must ascend: an out-of-order header stays inside the section before it",
       [s.letter for s in ooo.sections] == ["C", "D"]
       and "B. MACRO SCENARIO" in ooo.sections[0].body and "scenario" in ooo.sections[0].body)

TWO_BLOCKS = ("<<USD_TRADING_BEGIN>>\nUSD desk\nB. MACRO SCENARIO\ncurrent\n<<USD_TRADING_END>>\n"
              "<<USD_TRADING_BEGIN>>\nOlder desk\nB. MACRO SCENARIO\nolder\n<<USD_TRADING_END>>\n")
two = parse_trading_note(TWO_BLOCKS)
expect("a second block in the file is kept, not dropped",
       two.by_role(ROLE_SCENARIO)[0].body == "current"
       and two.sections[-1].role == ROLE_OTHER and "older" in two.sections[-1].body)

# --- 5. helpers --------------------------------------------------------------
expect("trading_filename", trading_filename("ZAR") == "ZAR_TRADING.txt" and trading_filename("") == "")
for title, role in [
    ("MACRO SCENARIO — 3–6 MONTHS", ROLE_SCENARIO),
    ("MACRO IMPULSE — 1 NOV–11 DEC", ROLE_IMPULSE),
    ("RECENT MARKET DYNAMICS — 4–11 DEC", ROLE_RECENT),
    ("YESTERDAY / TODAY", ROLE_TODAY),
    ("EXPECTATIONS, POSITIONING & TRADING THESIS", ROLE_AHEAD),
    ("FORWARD CATALYST MAP — 11–18 DEC (Paris CET)", ROLE_AHEAD),
    ("OPEN RESEARCH GAPS AND NEXT REFRESH", ROLE_APPENDIX),
    ("METHODOLOGY FEEDBACK — MXN PILOT", ROLE_APPENDIX),
    ("PILOT MAINTENANCE RULES", ROLE_APPENDIX),
    ("COMPRESSED WEEK NOTE", ROLE_COMPRESSED),
    ("PM FLASH", ROLE_FLASH),
    ("SOMETHING ELSE ENTIRELY", ROLE_OTHER),
]:
    expect(f"classify_title({title!r}) -> {role}", classify_title(title) == role, classify_title(title))

for line, label, value in [
    ("Initialized: 9 December 2026, 07:33 CET. Last analytical update: 9 December 2026, 16:57 CET (15:57 UTC) desk cutoff.",
     "Last analytical update", "9 December 2026, 16:57 CET (15:57 UTC) desk cutoff"),
    ("Initialized / last analytical update: 9 December 2026, 07:26 Paris (06:26 UTC). No evidence after this cutoff used.",
     "Last analytical update", "9 December 2026, 07:26 Paris (06:26 UTC)"),
    ("Initialization: 9 December 2026. Last analytical update: 11 December 2026 09:41 CET.",
     "Last analytical update", "11 December 2026 09:41 CET"),
    ("Initialized and updated: 9 December 2026, European morning (Paris); before today's budget vote.",
     "Updated", "9 December 2026, European morning (Paris); before today's budget vote"),
    ("State initialized: 7 December 2026", "Initialized", "7 December 2026"),
]:
    got = extract_as_of([line])
    expect(f"as-of from {line[:44]!r}...", got[0] == label and got[1] == value, str(got[:2]))
expect("no date line -> (None, None, None)",
       extract_as_of(["Status: PILOT", "Horizon: 3-6 months"]) == (None, None, None))
expect("parse_date reads long and short month names",
       parse_date("11 December 2026 09:41 CET") == dt.date(2026, 12, 11)
       and parse_date("as of 4 Dec 2026") == dt.date(2026, 12, 4))
expect("parse_date rejects an impossible date and plain prose",
       parse_date("31 February 2026") is None and parse_date("Not yet performed") is None)

print(f"\n{PASS} ok, {FAIL} fail")
sys.exit(0 if FAIL == 0 else 1)
