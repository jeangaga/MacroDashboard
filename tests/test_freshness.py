"""core/freshness.py -- the pure logic behind the Trading tab's Research status.

Covers the four kinds of date the panel keeps apart (research as-of, coverage,
source incorporation, retrieval), the freshness classes, the reading of the
three core research files, and the rule that the optional LIVE WEEK file can
never change the assessment of the core ones.

Every fixture here is synthetic. No published research text is used.
"""
import calendar
import datetime as _dt
import os as _os
import sys
import tempfile

_REPO_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from core import freshness as fr  # noqa: E402
from core import loaders  # noqa: E402
from core.config import (  # noqa: E402
    BLOCK_STEMS, CORE_RESEARCH_SOURCES, FRESHNESS_THRESHOLDS, OPTIONAL_RESEARCH_SOURCES,
    SCOPE_FILES,
)
from core.loaders import LoadResult  # noqa: E402
from core.parsers import Block, extract_blocks, extract_macro_note_versions  # noqa: E402
from core.trading import parse_trading_note  # noqa: E402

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


D = _dt.date


def epoch(y, mo, d, h=0, mi=0):
    """POSIX timestamp of a UTC wall-clock time."""
    return float(calendar.timegm((y, mo, d, h, mi, 0)))


BLOB_A = "a" * 40
BLOB_B = "b" * 40
BLOB_C = "c" * 40


# ---------------------------------------------------------------------------
# 1. Configuration: three core layers, one optional source, thresholds
# ---------------------------------------------------------------------------
expect("core layers are Trading, Macro Note and Frozen WEEK",
       CORE_RESEARCH_SOURCES == ["trading", "macro_note", "frozen_week"])
expect("LIVE WEEK is optional, and not a core layer",
       OPTIONAL_RESEARCH_SOURCES == ["live_week"] and "live_week" not in CORE_RESEARCH_SOURCES)
expect("thresholds live in the configuration",
       FRESHNESS_THRESHOLDS["trading_current_max_business_days"] == 1
       and FRESHNESS_THRESHOLDS["trading_aging_max_business_days"] == 3
       and FRESHNESS_THRESHOLDS["macro_note_recent_max_days"] == 14
       and FRESHNESS_THRESHOLDS["macro_note_aging_max_days"] == 28)
for ccy in ("CAD", "CHF", "NOK", "SEK", "INR", "ZAR"):
    expect(f"{ccy}: Macro Note mapped to its own file",
           SCOPE_FILES[ccy].get("macro_note") == f"{ccy}_MACRO_NOTE.txt"
           and f"{ccy}_MACRO_NOTE" in BLOCK_STEMS["macro_note"])
expect("no scope is mapped to another currency's Macro Note",
       all(cfg["macro_note"].startswith(scope + "_")
           for scope, cfg in SCOPE_FILES.items() if cfg.get("macro_note")),
       str({s: c.get("macro_note") for s, c in SCOPE_FILES.items()}))


# ---------------------------------------------------------------------------
# 2. Europe/Paris time
# ---------------------------------------------------------------------------
expect("winter: Paris is UTC+1", fr.paris_utc_offset(_dt.datetime(2026, 12, 12, 8, 0)) == 1)
expect("summer: Paris is UTC+2", fr.paris_utc_offset(_dt.datetime(2026, 7, 1, 8, 0)) == 2)
expect("summer time starts at 01:00 UTC on the last Sunday of March",
       fr.paris_utc_offset(_dt.datetime(2026, 3, 29, 0, 59)) == 1
       and fr.paris_utc_offset(_dt.datetime(2026, 3, 29, 1, 0)) == 2)
expect("summer time ends at 01:00 UTC on the last Sunday of October",
       fr.paris_utc_offset(_dt.datetime(2026, 10, 25, 0, 59)) == 2
       and fr.paris_utc_offset(_dt.datetime(2026, 10, 25, 1, 0)) == 1)
expect("today in Paris: 23:30 UTC in winter is already tomorrow",
       fr.paris_today(epoch(2026, 12, 11, 23, 30)) == D(2026, 12, 12))
expect("today in Paris: 22:59 UTC in winter is still today",
       fr.paris_today(epoch(2026, 12, 11, 22, 59)) == D(2026, 12, 11))
expect("today in Paris: 22:30 UTC in summer is already tomorrow",
       fr.paris_today(epoch(2026, 7, 1, 22, 30)) == D(2026, 7, 2))
expect("a timestamp is shown in Paris time", fr.fmt_stamp(epoch(2026, 12, 10, 14, 42)) == "10 Dec 2026, 15:42")
expect("no timestamp -> no text (never the time of rendering)",
       fr.fmt_stamp(0) == "" and fr.fmt_stamp(None) == "")
expect("dates are written the same in every locale", fr.fmt_date(D(2026, 12, 5)) == "5 Dec 2026")
expect("a window in one year", fr.fmt_window(D(2026, 11, 29), D(2026, 12, 5)) == "29 Nov – 5 Dec 2026")
expect("a window across two years",
       fr.fmt_window(D(2026, 12, 27), D(2027, 1, 2)) == "27 Dec 2026 – 2 Jan 2027")
expect("a window whose start could not be read", fr.fmt_window(None, D(2026, 12, 5)) == "to 5 Dec 2026")


# ---------------------------------------------------------------------------
# 3. Dates written in prose
# ---------------------------------------------------------------------------
expect("day month year", fr.first_date("9 December 2026, 07:35 Paris") == D(2026, 12, 9))
expect("abbreviated month", fr.first_date("updated 9 Dec 2026") == D(2026, 12, 9))
expect("month day, year", fr.first_date("Date: February 9, 2026") == D(2026, 2, 9))
expect("ISO", fr.first_date("AS_OF: 2026-12-09 07:35") == D(2026, 12, 9))
expect("an impossible date is not a date", fr.first_date("31 February 2026") is None)
expect("a date with no year is not guessed without an anchor", fr.first_date("latest block 4 Dec") is None)
expect("a date with no year takes the year of the note citing it",
       fr.first_date("latest block 4 Dec", D(2026, 12, 9)) == D(2026, 12, 4))
expect("... including across a year end",
       fr.first_date("latest block 29 Dec", D(2027, 1, 4)) == D(2026, 12, 29))
expect("dates come back in reading order",
       [d for _p, d in fr.scan_dates("ref 28 Nov, cutoff 5 Dec 2026", D(2026, 12, 9))]
       == [D(2026, 11, 28), D(2026, 12, 5)])
expect("a range with abbreviated months and no year",
       fr.scan_ranges("latest block 29 Nov–5 Dec; older", D(2026, 12, 9))[0][1:]
       == (D(2026, 11, 29), D(2026, 12, 5)))
expect("a range inside one month",
       fr.scan_ranges("impulse 1–28 Nov", D(2026, 12, 9))[0][1:] == (D(2026, 11, 1), D(2026, 11, 28)))
expect("a range written out in full",
       fr.scan_ranges("29 November–5 December 2026")[0][1:] == (D(2026, 11, 29), D(2026, 12, 5)))
expect("a range written with 'to'",
       fr.scan_ranges("4 Oct to 28 Nov 2026")[0][1:] == (D(2026, 10, 4), D(2026, 11, 28)))
expect("a range across a year end",
       fr.scan_ranges("latest 28 Dec–3 Jan", D(2027, 1, 6))[0][1:] == (D(2026, 12, 28), D(2027, 1, 3)))
expect("a range with no year and no anchor is skipped", fr.scan_ranges("29 Nov–5 Dec") == [])


# ---------------------------------------------------------------------------
# 4. Business days and the Trading freshness classes
# ---------------------------------------------------------------------------
FRI = D(2026, 12, 11)
bd = fr.business_days_elapsed
expect("12 Dec 2026 is a Saturday (the fixtures rely on it)", D(2026, 12, 12).weekday() == 5)
expect("same day: 0", bd(FRI, FRI) == 0)
expect("previous business day: 1", bd(D(2026, 12, 9), D(2026, 12, 10)) == 1)
expect("Friday -> Saturday: 0", bd(FRI, D(2026, 12, 12)) == 0)
expect("Friday -> Sunday: 0", bd(FRI, D(2026, 12, 13)) == 0)
expect("Friday -> Monday: 1", bd(FRI, D(2026, 12, 14)) == 1)
expect("Friday -> Tuesday: 2", bd(FRI, D(2026, 12, 15)) == 2)
expect("Saturday -> Monday: 1", bd(D(2026, 12, 12), D(2026, 12, 14)) == 1)
expect("a full week: 5", bd(D(2026, 12, 7), D(2026, 12, 14)) == 5)
expect("three weeks and a day: 16", bd(D(2026, 11, 19), D(2026, 12, 11)) == 16)
expect("an end before the start is 0, not negative", bd(FRI, D(2026, 12, 1)) == 0)
expect("unknown dates are 0", bd(None, FRI) == 0 and bd(FRI, None) == 0)

cls = fr.classify_trading_age
expect("0 business days: Current", cls(0) == (fr.TRADING_CURRENT, fr.TONE_OK))
expect("1 business day: Current (boundary)", cls(1) == (fr.TRADING_CURRENT, fr.TONE_OK))
expect("2 business days: Aging (boundary)", cls(2) == (fr.TRADING_AGING, fr.TONE_WARN))
expect("3 business days: Aging (boundary)", cls(3) == (fr.TRADING_AGING, fr.TONE_WARN))
expect("4 business days: Refresh recommended (boundary)", cls(4) == (fr.TRADING_REFRESH, fr.TONE_ALERT))
expect("thresholds are read from the configuration passed in",
       cls(2, dict(FRESHNESS_THRESHOLDS, trading_current_max_business_days=2))[0] == fr.TRADING_CURRENT)


def tf(as_of, today, catchup=None):
    parts, basis, note = fr.trading_freshness(as_of, today, catchup)
    return parts[0].text, parts[0].tone, basis, note


expect("dated today", tf(FRI, FRI)[:2] == ("Current, dated today", fr.TONE_OK))
expect("Friday note read on Saturday",
       tf(FRI, D(2026, 12, 12))[0] == "Current, no business day elapsed")
expect("Friday note read on Sunday", tf(FRI, D(2026, 12, 13))[0] == "Current, no business day elapsed")
expect("Friday note read on Monday", tf(FRI, D(2026, 12, 14))[0] == "Current, 1 business day old")
expect("Friday note read on Tuesday", tf(FRI, D(2026, 12, 15))[:2] == ("Aging, 2 business days old", fr.TONE_WARN))
expect("Friday note read on Wednesday", tf(FRI, D(2026, 12, 16))[0] == "Aging, 3 business days old")
expect("Friday note read on Thursday",
       tf(FRI, D(2026, 12, 17))[:2] == ("Refresh recommended, 4 business days old", fr.TONE_ALERT))
expect("no research date: age unknown, no class invented",
       tf(None, FRI)[:3] == ("Age unknown", fr.TONE_NEUTRAL, None))
expect("a research date in the future is reported as invalid",
       tf(D(2026, 12, 20), FRI)[0] == fr.MSG_INVALID_DATE and "after today" in tf(D(2026, 12, 20), FRI)[3])

# Research as-of date vs catch-up-through date.
text, tone, basis, note = tf(FRI, D(2026, 12, 12), D(2026, 12, 10))
expect("catch-up one business day before the as-of date: aged from the as-of date",
       text == "Current, no business day elapsed" and basis == FRI and note == "")
text, tone, basis, note = tf(FRI, D(2026, 12, 12), D(2026, 12, 7))
expect("catch-up materially older than the as-of date: aged from the catch-up date",
       basis == D(2026, 12, 7)
       and text == "Refresh recommended, catch-up through 7 Dec 2026, 4 business days old"
       and tone == fr.TONE_ALERT, text)
expect("... and the distinction is explained",
       "Dated 11 Dec 2026" in note and "7 Dec 2026" in note and "4 business days earlier" in note, note)
expect("a catch-up date after the as-of date is not used to age the note",
       tf(D(2026, 12, 9), FRI, D(2026, 12, 10))[2] == D(2026, 12, 9))


# ---------------------------------------------------------------------------
# 5. Macro Note age, and the neutral WEEK wording
# ---------------------------------------------------------------------------
def mf(date, today=FRI):
    p = fr.macro_freshness(date, today)[0]
    return p.text, p.tone


expect("macro note dated today", mf(FRI) == ("Recent, dated today", fr.TONE_OK))
expect("1 day", mf(D(2026, 12, 10)) == ("Recent, 1 day old", fr.TONE_OK))
expect("14 days: Recent (boundary)", mf(FRI - _dt.timedelta(days=14)) == ("Recent, 14 days old", fr.TONE_OK))
expect("15 days: Aging (boundary)", mf(FRI - _dt.timedelta(days=15)) == ("Aging, 15 days old", fr.TONE_WARN))
expect("28 days: Aging (boundary)", mf(FRI - _dt.timedelta(days=28)) == ("Aging, 28 days old", fr.TONE_WARN))
expect("29 days: Review recommended, never 'invalid' or an alert",
       mf(FRI - _dt.timedelta(days=29)) == ("Review recommended, 29 days old", fr.TONE_WARN))
expect("the calendar age is always shown", all("old" in mf(FRI - _dt.timedelta(days=n))[0] for n in (3, 20, 200)))
expect("macro note with no date: age unknown", mf(None) == ("Age unknown", fr.TONE_NEUTRAL))
expect("macro note dated in the future: invalid", mf(D(2027, 1, 1))[0] == fr.MSG_INVALID_DATE)
expect("a frozen WEEK is described, not classified",
       fr.week_age_text(D(2026, 12, 5), D(2026, 12, 12)) == "window ended 7 days ago"
       and fr.week_age_text(D(2026, 12, 5), D(2026, 12, 5)) == "window ended today"
       and fr.week_age_text(D(2026, 4, 24), D(2026, 12, 12)) == "window ended 232 days ago")


# ---------------------------------------------------------------------------
# 6. Files as loaded: retrieval state is not research freshness
# ---------------------------------------------------------------------------
def lf(kind, name, text="x", source="github", fetched_at=epoch(2026, 12, 12, 7, 42), error=None,
       blob="", requested=True):
    return fr.layer_file(kind, name, LoadResult(filename=name, text=text, source=source,
                                                fetched_at=fetched_at, error=error, blob_sha=blob),
                         requested=requested)


expect("downloaded now", lf("trading", "A.txt").state == fr.RET_GITHUB)
expect("served from the local cache", lf("trading", "A.txt", source="cache").state == fr.RET_CACHE)
expect("last good copy while GitHub is unreachable",
       lf("trading", "A.txt", source="cache-stale", error="network error").state == fr.RET_STALE
       and lf("trading", "A.txt", source="cache-stale", error="network error").state_label
       == "Stale cache · GitHub unavailable")
expect("a saved copy of a file GitHub no longer has says so",
       lf("trading", "A.txt", source="cache-stale", error="not found (404): A.txt").state_label
       == "Stale cache · no longer on GitHub")
expect("not on GitHub: file unavailable",
       lf("trading", "A.txt", text="", source="cache-stale", fetched_at=0.0,
          error="not found (404): A.txt").state == fr.RET_MISSING)
expect("network failure with no saved copy: retrieval failed",
       lf("trading", "A.txt", text="", source="cache-stale", fetched_at=0.0,
          error="network error fetching A.txt: timeout").state == fr.RET_FAILED)
expect("an empty file is empty, not missing", lf("trading", "A.txt", text=" \n").state == fr.RET_EMPTY)
expect("no file name: not configured", fr.layer_file("macro_note", "", None).state == fr.RET_NOT_CONFIGURED)
expect("an optional file that was not asked for: not requested",
       fr.layer_file("live_week", "L.txt", None, requested=False).state == fr.RET_NOT_REQUESTED)
expect("the retrieval time is the loader's, in Paris time",
       lf("trading", "A.txt").retrieved_text == "12 Dec 2026, 08:42")
expect("no text, no retrieval time",
       lf("trading", "A.txt", text="", error="not found (404)").retrieved_text == "")


def ret(*files):
    date_text, parts = fr.summarize_retrieval(list(files))
    return date_text, parts[0].text, parts[0].tone


T1, T0 = epoch(2026, 12, 12, 7, 42), epoch(2026, 12, 12, 7, 30)
g = lambda n, **kw: lf("trading", n, **kw)   # noqa: E731
expect("three files from GitHub",
       ret(g("a"), g("b"), g("c")) == ("12 Dec 2026, 08:42", "Successful, 3 files", fr.TONE_OK))
expect("mixed: two downloaded, one cached -- and the oldest time is the one shown",
       ret(g("a"), g("b"), g("c", source="cache", fetched_at=T0))
       == ("12 Dec 2026, 08:30", "2 GitHub · 1 cached", fr.TONE_OK))
expect("a stale copy is flagged",
       ret(g("a"), g("b"), g("c", source="cache-stale", error="network error", fetched_at=T0))[1:]
       == ("2 GitHub · 1 stale cache (GitHub unavailable)", fr.TONE_WARN))
expect("a failed retrieval is an alert",
       ret(g("a"), g("b"), g("c", text="", error="network error", fetched_at=0.0))[1:]
       == ("2 GitHub · 1 retrieval failed", fr.TONE_ALERT))
expect("a file GitHub does not have is unavailable, not a failure",
       ret(g("a"), g("b"), g("c", text="", error="not found (404)", fetched_at=0.0))[1:]
       == ("2 GitHub · 1 unavailable", fr.TONE_OK))
expect("a layer with no file configured is left out of the count",
       ret(g("a"), fr.layer_file("macro_note", "", None), g("c"))[1] == "Successful, 2 files")
expect("no retrieval time recorded: a dash, never the current time",
       ret(g("a", fetched_at=0.0))[0] == "—")


# ---------------------------------------------------------------------------
# 7. Trading: its research date, its catch-up, the sources it cites
# ---------------------------------------------------------------------------
PROSE_BRIEF = f"""<<USD_TRADING_BEGIN>>
USD — MACRO TRADING DESK
Status: synthetic fixture
Initialized / last analytical update: 9 December 2026, 07:35 Paris desk cutoff.

PM FLASH
Flash text. The decision of 16 December 2026 is the next event.

A. RESEARCH BASELINE & COVERAGE
Files read: notes/USD_MACRO_NOTE.txt blob {BLOB_A}; latest block 4 Dec, impulse 1–28 Nov, more through 4 Dec. notes/USD_WEEK.txt blob {BLOB_B}; latest block 29 Nov–5 Dec; preceding 22–28 Nov, 15–21 Nov.
Search date: 9 December 2026.

B. MACRO SCENARIO — 3–6 MONTHS
Scenario text written around 1 January 2027.
<<USD_TRADING_END>>
"""


def meta_of(text, scope="USD"):
    note = parse_trading_note(text, scope=scope, source_file=f"{scope}_TRADING.txt")
    return fr.read_trading_metadata(note, scope)


m = meta_of(PROSE_BRIEF)
expect("trading: research date from the header line", m.as_of == D(2026, 12, 9), str(m.as_of))
expect("trading: the date is kept as written too", "9 December 2026, 07:35 Paris desk cutoff" in m.as_of_text)
expect("trading: no catch-up-through date is invented (a search date is not coverage)",
       m.catchup_through is None and m.catchup_text == "")
mr, wr = m.refs.get("macro_note"), m.refs.get("frozen_week")
expect("trading cites the Macro Note file version",
       mr is not None and mr.version_id == BLOB_A and mr.version_scheme == fr.SCHEME_BLOB
       and mr.origin == "baseline")
expect("trading cites the Macro Note block it used, year inferred",
       mr.cited_date == D(2026, 12, 4), str(mr.cited_date))
expect("... with every date of that statement kept, none later than the block's own",
       set(mr.cited_dates) == {D(2026, 12, 4), D(2026, 11, 28)}, str(mr.cited_dates))
expect("trading cites the WEEK file version and its latest window",
       wr is not None and wr.version_id == BLOB_B and wr.cited_date == D(2026, 12, 5)
       and wr.window_start == D(2026, 11, 29), str(wr))
expect("a preceding window is not mistaken for the latest one", wr.cited_dates == [D(2026, 12, 5)])
expect("LIVE WEEK is not cited, and that is not an error", "live_week" not in m.refs)

BODY_DATES_ONLY = """<<JPY_TRADING_BEGIN>>
JPY — MACRO TRADING DESK

PM FLASH
Flash text dated 9 December 2026.

B. MACRO SCENARIO — 3–6 MONTHS
The meeting of 18 December 2026 matters.
<<JPY_TRADING_END>>
"""
m2 = meta_of(BODY_DATES_ONLY, "JPY")
expect("trading: a date in the body is never taken as the research date",
       m2.available and m2.as_of is None and m2.as_of_text == "")

NOT_PERFORMED = PROSE_BRIEF.replace("9 December 2026, 07:35 Paris desk cutoff.", "Not yet performed")
m3 = meta_of(NOT_PERFORMED)
expect("trading: an as-of statement with no date gives no date",
       m3.as_of is None and m3.as_of_text == "Not yet performed")

LABELLED_BRIEF = f"""<<BRL_TRADING_BEGIN>>
BRL — MACRO TRADING DESK
Last analytical update: 11 December 2026, 09:36 Paris (latest market close 10 December)

PM FLASH
Flash text.

A. RESEARCH BASELINE & COVERAGE
File: notes/BRL_MACRO_NOTE.txt
As-of date: 5 December 2026
Primary impulse window: 1–28 November 2026
GitHub blob: {BLOB_A}

File: notes/BRL_WEEK.txt
Latest saved data window: 29 November–5 December 2026
GitHub blob: {BLOB_B}

Last macro catch-up: 11 December, targeted releases through 10 December; full sweep not certified.

B. MACRO SCENARIO — 3–6 MONTHS
Scenario text.
<<BRL_TRADING_END>>
"""
m4 = meta_of(LABELLED_BRIEF, "BRL")
expect("labelled layout: research date", m4.as_of == D(2026, 12, 11), str(m4.as_of))
expect("labelled layout: explicit catch-up-through date, year from the note's date",
       m4.catchup_through == D(2026, 12, 10) and "through 10 December" in m4.catchup_text,
       str(m4.catchup_through))
expect("labelled layout: Macro Note version and date",
       m4.refs["macro_note"].version_id == BLOB_A and m4.refs["macro_note"].cited_date == D(2026, 12, 5),
       str(m4.refs.get("macro_note")))
expect("labelled layout: WEEK version and window",
       m4.refs["frozen_week"].version_id == BLOB_B and m4.refs["frozen_week"].cited_date == D(2026, 12, 5)
       and m4.refs["frozen_week"].window_start == D(2026, 11, 29), str(m4.refs.get("frozen_week")))

MISSING_SOURCE = f"""<<NOK_TRADING_BEGIN>>
NOK — MACRO TRADING DESK
Last analytical update: 9 December 2026, Paris morning

A. RESEARCH BASELINE & COVERAGE
notes/NOK_MACRO_NOTE.txt: returned 404 when this brief was prepared, so no version was read.
notes/NOK_WEEK.txt blob {BLOB_B}, 500000 characters. Latest 29 Nov–5 Dec; preceding 22–28 Nov.

B. MACRO SCENARIO — 3–6 MONTHS
Scenario text.
<<NOK_TRADING_END>>
"""
m5 = meta_of(MISSING_SOURCE, "NOK")
expect("trading records that a source file was missing when it was written",
       m5.refs["macro_note"].reported_missing and m5.refs["macro_note"].version_id == "")
expect("... without affecting what it says about the other source",
       not m5.refs["frozen_week"].reported_missing and m5.refs["frozen_week"].cited_date == D(2026, 12, 5))

# The forward-compatible metadata block (proposed standard; not in use yet).
META_BRIEF = f"""<<USD_TRADING_BEGIN>>
USD — MACRO TRADING DESK
AS_OF: 2026-12-09 07:35
TIMEZONE: Europe/Paris
CATCHUP_THROUGH: 2026-12-08
MACRO_NOTE_AS_OF: 2026-12-04
MACRO_NOTE_VERSION: git-blob:{BLOB_A}
WEEK_DATA_END: 2026-12-05
WEEK_SOURCE_VERSION: 2026-12-05
LIVE_WEEK_DATA_END: 2026-12-08
RESEARCH_STATUS: PARTIAL

PM FLASH
Flash text.

A. RESEARCH BASELINE & COVERAGE
Baseline prose with no file statement.

B. MACRO SCENARIO — 3–6 MONTHS
Scenario text.
<<USD_TRADING_END>>
"""
m6 = meta_of(META_BRIEF)
note6 = parse_trading_note(META_BRIEF, scope="USD", source_file="USD_TRADING.txt")
expect("metadata keys do not break the note's structure",
       note6.structured and [s.role for s in note6.sections][:3] == ["flash", "baseline", "scenario"],
       str([s.role for s in note6.sections]))
expect("AS_OF key gives the research date", m6.as_of == D(2026, 12, 9), str(m6.as_of))
expect("CATCHUP_THROUGH key", m6.catchup_through == D(2026, 12, 8))
expect("TIMEZONE and RESEARCH_STATUS are kept as written",
       m6.timezone == "Europe/Paris" and m6.research_status == "PARTIAL")
expect("MACRO_NOTE_AS_OF / MACRO_NOTE_VERSION",
       m6.refs["macro_note"].origin == "metadata" and m6.refs["macro_note"].cited_date == D(2026, 12, 4)
       and m6.refs["macro_note"].version_scheme == fr.SCHEME_BLOB
       and m6.refs["macro_note"].version_id == BLOB_A)
expect("WEEK_DATA_END / WEEK_SOURCE_VERSION (a date is a date, not a blob id)",
       m6.refs["frozen_week"].cited_date == D(2026, 12, 5)
       and m6.refs["frozen_week"].version_scheme == fr.SCHEME_DATE)
expect("optional LIVE_WEEK_DATA_END is read when present",
       m6.refs["live_week"].cited_date == D(2026, 12, 8))

cv = fr.classify_version_id
expect("version id: git-blob prefix", cv("git-blob:" + BLOB_A) == (fr.SCHEME_BLOB, BLOB_A))
expect("version id: short blob", cv("blob:abc1234") == (fr.SCHEME_BLOB, "abc1234"))
expect("version id: bare 40-hex", cv(BLOB_A.upper()) == (fr.SCHEME_BLOB, BLOB_A))
expect("version id: a date", cv("2026-12-05") == (fr.SCHEME_DATE, "2026-12-05"))
expect("version id: a commit id is another scheme", cv("commit:abc1234") == (fr.SCHEME_OTHER, "commit:abc1234"))
expect("version id: a label is another scheme", cv("v3") == (fr.SCHEME_OTHER, "v3"))
expect("version id: nothing", cv("") == ("", ""))


# ---------------------------------------------------------------------------
# 8. Macro Note: the date a version states, in every spelling in use
# ---------------------------------------------------------------------------
def mblock(text, dw=None, dws=None, dwe=None):
    return Block(stem="USD_MACRO_NOTE", source_file="USD_MACRO_NOTE.txt", raw_text=text,
                 data_window=dw, data_window_start=dws, data_window_end=dwe)


def mv(text, **kw):
    return fr.describe_macro_version(mblock(text, **kw), 0)


SPELLINGS = [
    ("As of: 3 November 2026", D(2026, 11, 3), "As of"),
    ("**As of:** 4 December 2026\\", D(2026, 12, 4), "As of"),
    ("**As of: 4 December 2026**", D(2026, 12, 4), "As of"),
    ("**As of date:** 9 September 2026", D(2026, 9, 9), "As of"),
    ("AS OF: 2 July 2026", D(2026, 7, 2), "As of"),
    ("> As of: 2 July 2026", D(2026, 7, 2), "As of"),
    ("Reference date: 28 November 2026", D(2026, 11, 28), "Reference date"),
    ("Reference date: 28 November 2026\nPublic-tape update: 5 December 2026", D(2026, 12, 5), "Public-tape update"),
    ("Reference date: 28 November 2026\nPublic market tape through: 4 December 2026",
     D(2026, 12, 4), "Public market tape through"),
    ("Reference date: 28 November 2026 | Information cut-off: 5 December 2026",
     D(2026, 12, 5), "Information cut-off"),
    ("Reference date: 28 November 2026\nPost-reference developments: through 4 December 2026",
     D(2026, 12, 4), "Post-reference developments"),
    ("As of: 28 November 2026 | Updated through: 5 December 2026", D(2026, 12, 5), "Updated through"),
    ("**As of date:** 4 December 2026\n**Macro reference date:** 28 November 2026", D(2026, 12, 4), "As of"),
    ("Date: 19 Jan 2026 (Paris)", D(2026, 1, 19), "Date"),
    ("Date: February 9, 2026", D(2026, 2, 9), "Date"),
]
for header, want_date, want_label in SPELLINGS:
    v = mv("# Synthetic Macro Note\n\n" + header + "\n\nBody.\n")
    expect("macro note date: %r" % header.replace("\n", " / "),
           v.date == want_date and v.date_label == want_label, "%s / %s" % (v.date, v.date_label))

v = mv("Title\nAs of: 28 November 2026 | Updated through: 5 December 2026\nBody")
expect("every date a note uses to name itself is kept",
       v.identity_dates == {D(2026, 11, 28), D(2026, 12, 5)} and v.as_of == D(2026, 11, 28)
       and v.through == D(2026, 12, 5))
expect("the statements are kept as written, for display",
       ("As of", "28 November 2026") in v.fields and ("Updated through", "5 December 2026") in v.fields)

v = mv("Title\n" + "\n".join("Line %d of preamble." % i for i in range(20)) + "\nAs of: 6 March 2026\nBody")
expect("an 'As of:' line below the opening lines is still found", v.date == D(2026, 3, 6))

v = mv("Title\n\nOn 25 December 2026 the committee meets. Growth slowed after 1 November 2026.\n")
expect("a date in the body is never taken as the note's date", v.date is None and v.date_label == "")

v = mv("Title\n\nBody.", dw="1 June 2026 to 26 June 2026", dws="1 June 2026", dwe="26 June 2026")
expect("with no statement of its own, a note is dated by its data window",
       v.date == D(2026, 6, 26) and v.date_label == "Data window end")

v = mv("Title\nAs of: 4 December 2026\nBody",
       dw="1 June 2026 to 20 December 2026", dws="1 June 2026", dwe="20 December 2026")
expect("an explicit as-of date has priority over the data window",
       v.date == D(2026, 12, 4) and v.window_end == D(2026, 12, 20))


# ---------------------------------------------------------------------------
# 9. Macro Note: which version is the latest
# ---------------------------------------------------------------------------
def order(*blocks):
    return fr.order_macro_versions(list(blocks))


new_md = mblock("# **Synthetic Note**\n\n**As of:** 4 December 2026\\\n\nNEWEST")
old_plain = mblock("Synthetic Note\nAs of: 30 June 2026\nOLDER",
                   dw="1 June 2026 to 26 June 2026", dws="1 June 2026", dwe="26 June 2026")
vs = order(new_md, old_plain)
expect("a note dated in Markdown is not ranked below an older plain-text note",
       vs[0].block is new_md and vs[0].date == D(2026, 12, 4), str([v.date for v in vs]))

ref_note = mblock("Note\nReference date: 28 November 2026 | Information cut-off: 5 December 2026\nNEW")
window_note = mblock("Note\nAs of: 3 November 2026\nOLD",
                     dw="1 Oct 2026 to 30 Nov 2026", dws="1 Oct 2026", dwe="30 Nov 2026")
vs = order(ref_note, window_note)
expect("an older version does not win because its data window is easier to parse",
       vs[0].block is ref_note and vs[0].date == D(2026, 12, 5))

vs = order(old_plain, new_md)
expect("the file's order is not assumed: the newer note wins from further down",
       vs[0].block is new_md and vs[0].index == 1)

twin_a, twin_b = mblock("A\nAs of: 4 December 2026"), mblock("B\nAs of: 4 December 2026")
expect("equal dates: the note higher in the file wins", order(twin_a, twin_b)[0].block is twin_a)

undated = mblock("Note with no date at all\n\nProse.")
vs = order(undated, new_md, old_plain)
expect("an undated note goes last", [v.block for v in vs] == [new_md, old_plain, undated])
expect("... and the uncertainty is counted when it sits above the latest dated note",
       fr.undated_above_latest(vs) == 1)
expect("no uncertainty when the undated note is below", fr.undated_above_latest(order(new_md, undated)) == 0)
vs = order(undated, mblock("Another undated note"))
expect("no dated note at all: the top of the file, with no date invented",
       vs[0].block is undated and vs[0].date is None and fr.undated_above_latest(vs) == 0)
expect("no versions", order() == [])

TWO_VERSION_FILE = """<<USD_MACRO_NOTE_BEGIN>>
# **USD Macro Note — Synthetic**

**As of:** 4 December 2026\\

**Core impulse window:** 1–28 November 2026\\

NEWEST-NOTE-BODY
<<USD_MACRO_NOTE_END>>

<<USD_MACRO_NOTE_BEGIN>>
USD Macro Note
As of: 30 June 2026
Data window: 1 June 2026 to 26 June 2026

OLDER-NOTE-BODY
<<USD_MACRO_NOTE_END>>
"""
vs = fr.order_macro_versions(extract_macro_note_versions(TWO_VERSION_FILE, source_file="USD_MACRO_NOTE.txt"))
expect("a parsed file: two versions, the newest first",
       len(vs) == 2 and "NEWEST-NOTE-BODY" in vs[0].block.raw_text and vs[0].date == D(2026, 12, 4),
       str([(v.date, v.index) for v in vs]))


# ---------------------------------------------------------------------------
# 10. Frozen WEEK: the latest finalized window
# ---------------------------------------------------------------------------
def week_text(stem, *windows):
    return "\n".join(
        f"<<{stem}_BEGIN>>\nDATA WINDOW: {w}\n\nA. {stem} - MACRO SYNTHESIS\n\nProse.\n<<{stem}_END>>\n"
        for w in windows)


wb = extract_blocks(week_text("USD_WEEK", "29 Nov 2026 to 5 Dec 2026", "22 Nov 2026 to 28 Nov 2026"),
                    source_file="USD_WEEK.txt")
w, bad = fr.latest_week_window(wb, "USD")
expect("latest window of a newest-first file",
       (w.start, w.end, bad) == (D(2026, 11, 29), D(2026, 12, 5), 0), str(w))

wb = extract_blocks(week_text("CHF_WEEK", "2 May 2026 to 8 May 2026", "23 May 2026 to 22 June 2026",
                              "9 May 2026 to 15 May 2026"), source_file="CHF_WEEK.txt")
w, bad = fr.latest_week_window(wb, "CHF")
expect("the last block is not assumed to be the latest, nor the first",
       w.end == D(2026, 6, 22) and w.index == 1, str(w))
expect("a window need not be seven days long", (w.end - w.start).days == 30)
expect("a window need not end on a Friday", w.end.weekday() == 0)

wb = extract_blocks(week_text("TRY_WEEK", "13 Apr 2026 to 24 Apr 2026", "early spring to late spring"),
                    source_file="TRY_WEEK.txt")
w, bad = fr.latest_week_window(wb, "TRY")
expect("an unreadable window is counted and ignored, not guessed",
       w.end == D(2026, 4, 24) and bad == 1, f"{w} bad={bad}")

mixed = extract_blocks(
    week_text("CHF_WEEK", "23 May 2026 to 22 June 2026") + week_text("CNH_WEEK", "29 Nov 2026 to 5 Dec 2026"),
    source_file="CHF_WEEK.txt")
w, bad = fr.latest_week_window(mixed, "CHF")
expect("a block filed under another currency is never read as this scope's research",
       w.end == D(2026, 6, 22), str(w))
expect("... and its presence is reported", fr.foreign_block_scopes(mixed, "CHF") == ["CNH"])
only_other = extract_blocks(week_text("CNH_WEEK", "29 Nov 2026 to 5 Dec 2026"), source_file="CHF_WEEK.txt")
expect("a file holding only another currency's blocks yields no window for this scope",
       fr.latest_week_window(only_other, "CHF") == (None, 0))
expect("no blocks: no window", fr.latest_week_window([], "USD") == (None, 0))


# ---------------------------------------------------------------------------
# 11. Incorporation: decided by what Trading says, never by chronology
# ---------------------------------------------------------------------------
def ref(kind="frozen_week", blob="", date=None, dates=None, missing=False, scheme=None, origin="baseline"):
    return fr.SourceRef(kind=kind, origin=origin, filename="X.txt", version_id=blob,
                        version_scheme=scheme if scheme is not None else (fr.SCHEME_BLOB if blob else ""),
                        cited_date=date, cited_dates=dates or ([date] if date else []),
                        reported_missing=missing, text="X.txt statement")


def cur(blob=BLOB_A, date=D(2026, 12, 5), ids=None, noun="window", available=True):
    return fr.CurrentVersion(available=available, blob_sha=blob, date=date,
                             identity_dates=ids if ids is not None else ({date} if date else set()),
                             noun=noun)


def trading(as_of=D(2026, 12, 9), catchup=None):
    return fr.TradingMeta(available=True, structured=True, as_of=as_of, catchup_through=catchup)


inc = fr.assess_incorporation
r = inc(ref(blob=BLOB_A, date=D(2026, 12, 5)), cur(), trading())
expect("explicit reference to the exact file version: Incorporated",
       r.status == fr.INC_INCORPORATED and r.tone == fr.TONE_OK and "aaaaaaa" in r.evidence)

r = inc(ref(blob=BLOB_B, date=D(2026, 12, 5)), cur(), trading())
expect("the archive file changed but the cited block is still the latest: Incorporated",
       r.status == fr.INC_INCORPORATED and "has changed since Trading read it" in r.evidence, r.evidence)

r = inc(ref(blob=BLOB_B, date=D(2026, 11, 28)), cur(), trading())
expect("an older block is cited than the latest: Newer research available",
       r.status == fr.INC_NEWER_RESEARCH and r.tone == fr.TONE_WARN
       and "28 Nov 2026" in r.evidence and "5 Dec 2026" in r.evidence, r.evidence)

r = inc(None, cur(date=D(2026, 12, 5)), trading(as_of=D(2026, 12, 9)))
expect("no reference: a source dated before Trading is NOT reported as incorporated",
       r.status == fr.INC_UNVERIFIED and r.tone == fr.TONE_NEUTRAL, r.status)
expect("... and the reason is stated", "not evidence that it was used" in r.evidence)

r = inc(None, cur(date=D(2026, 12, 5)), trading(catchup=D(2026, 12, 2)))
expect("no reference, source runs past Trading's stated catch-up: Newer coverage available",
       r.status == fr.INC_NEWER_COVERAGE and "2 Dec 2026" in r.evidence, r.evidence)
r = inc(None, cur(date=D(2026, 12, 5)), trading(catchup=D(2026, 12, 8)))
expect("no reference, catch-up runs past the source: still unverified, not incorporated",
       r.status == fr.INC_UNVERIFIED)

r = inc(ref(kind="macro_note", missing=True), cur(noun="note"), trading())
expect("Trading says the file was missing and it exists now: Not yet incorporated",
       r.status == fr.INC_NOT_YET and r.tone == fr.TONE_WARN)

r = inc(ref(blob=BLOB_A, date=D(2026, 12, 5)), cur(available=False), trading())
expect("the source file is missing: Unavailable", r.status == fr.INC_UNAVAILABLE)

r = inc(ref(blob=BLOB_B), cur(), trading())
expect("another file version and no date: unverified, not 'newer'",
       r.status == fr.INC_UNVERIFIED and "what changed is not known" in r.evidence, r.evidence)

r = inc(ref(blob="commit:abc1234", scheme=fr.SCHEME_OTHER), cur(), trading())
expect("an identifier of another scheme is not compared with a blob id",
       r.status == fr.INC_UNVERIFIED and "cannot be compared" in r.evidence, r.evidence)

r = inc(ref(blob="2026-12-05", scheme=fr.SCHEME_DATE, date=D(2026, 12, 5), origin="metadata"), cur(), trading())
expect("a date identifier is compared with the research date only",
       r.status == fr.INC_INCORPORATED and "git blob" not in r.evidence, r.evidence)
r = inc(ref(blob="2026-11-28", scheme=fr.SCHEME_DATE, date=D(2026, 11, 28), origin="metadata"), cur(), trading())
expect("an older date identifier: Newer research available", r.status == fr.INC_NEWER_RESEARCH)

note_cur = cur(noun="note", date=D(2026, 12, 5), ids={D(2026, 11, 28), D(2026, 12, 5)})
r = inc(ref(kind="macro_note", blob=BLOB_B, date=D(2026, 11, 28), dates=[D(2026, 11, 28), D(2026, 12, 4)]),
        note_cur, trading())
expect("a note cited by its reference date is recognised as the same note",
       r.status == fr.INC_INCORPORATED, r.status)

r = inc(ref(blob=BLOB_B, date=D(2026, 12, 12)), cur(date=D(2026, 12, 5)), trading())
expect("a cited date that matches nothing on GitHub: unverified", r.status == fr.INC_UNVERIFIED)

r = inc(ref(), cur(), trading())
expect("a mention with neither version nor date: unverified", r.status == fr.INC_UNVERIFIED)
expect("every status used is one of the six defined",
       {fr.INC_INCORPORATED, fr.INC_NEWER_RESEARCH, fr.INC_NOT_YET, fr.INC_NEWER_COVERAGE,
        fr.INC_UNVERIFIED, fr.INC_UNAVAILABLE}
       == {"Incorporated", "Newer research available", "Not yet incorporated",
           "Newer coverage available", "Incorporation unverified", "Unavailable"})


# ---------------------------------------------------------------------------
# 12. The loader: file version id, byte-faithful cache, refresh
# ---------------------------------------------------------------------------
expect("git blob id of an empty file", loaders.git_blob_sha(b"") == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391")
expect("git blob id of known content",
       loaders.git_blob_sha(b"hello\n") == "ce013625030ba8dba906f756967f9e9ca394464a")

_tmp = tempfile.mkdtemp()
_saved = (loaders.CACHE_DIR, loaders.fetch_file)
loaders.CACHE_DIR = __import__("pathlib").Path(_tmp)
CRLF_TEXT = "line one\r\nline two — café\r\n"
_served = {"text": CRLF_TEXT, "calls": 0, "fail": False}


def _fake_fetch(filename):
    _served["calls"] += 1
    if _served["fail"]:
        raise loaders.GitHubFetchError("network error fetching %s: timeout" % filename)
    return _served["text"]


loaders.fetch_file = _fake_fetch
try:
    loaders.invalidate_cache()
    r1 = loaders.load_file("Y_WEEK.txt")
    want_sha = loaders.git_blob_sha(CRLF_TEXT.encode("utf-8"))
    expect("a download carries the file's blob id", r1.source == "github" and r1.blob_sha == want_sha)
    on_disk = open(_os.path.join(_tmp, "Y_WEEK.txt"), "rb").read()
    expect("the cache holds the file byte for byte", on_disk == CRLF_TEXT.encode("utf-8"), repr(on_disk))
    r2 = loaders.load_file("Y_WEEK.txt")
    expect("a cached copy carries the same blob id as the download",
           r2.source == "cache" and r2.blob_sha == want_sha and _served["calls"] == 1)
    expect("a cached copy is handed over with plain line endings, as before",
           r2.text == "line one\nline two — café\n")
    expect("the retrieval time of a cached copy is when it was downloaded, not now",
           abs(r2.fetched_at - r1.fetched_at) < 120 and r2.fetched_at <= __import__("time").time())

    # A copy written by the older loader on Windows: every line ending doubled.
    with open(_os.path.join(_tmp, "Z_WEEK.txt"), "wb") as fh:
        fh.write(CRLF_TEXT.encode("utf-8").replace(b"\r\n", b"\r\r\n"))
    legacy = loaders._read_cache_entry("Z_WEEK.txt")
    expect("a legacy cache copy with doubled line endings is repaired on the way in",
           legacy[0] == "line one\nline two — café\n" and legacy[2] == want_sha)

    # Refresh inside the cache window must reach GitHub.
    _served["text"] = "new content\n"
    loaders.invalidate_cache()
    r3 = loaders.load_file("Y_WEEK.txt")
    expect("a refresh inside the 5-minute cache window reaches GitHub",
           r3.source == "github" and r3.text == "new content\n" and _served["calls"] == 2
           and r3.blob_sha == loaders.git_blob_sha(b"new content\n"))
    r4 = loaders.load_file("Y_WEEK.txt")
    expect("... once: the next run is served from the cache again",
           r4.source == "cache" and _served["calls"] == 2)

    # GitHub unreachable after a refresh: the last good copy, flagged.
    _served["fail"] = True
    loaders.invalidate_cache()
    r5 = loaders.load_file("Y_WEEK.txt")
    expect("GitHub unreachable: the last good copy is served as stale, with its blob id",
           r5.source == "cache-stale" and r5.text == "new content\n" and bool(r5.error)
           and r5.blob_sha == r3.blob_sha)
    r6 = loaders.load_file("NEVER_SEEN.txt")
    expect("GitHub unreachable and no copy: nothing is invented",
           r6.text == "" and r6.blob_sha == "" and r6.fetched_at == 0.0 and bool(r6.error))
    stale_f = fr.layer_file("frozen_week", "Y_WEEK.txt", r5)
    failed_f = fr.layer_file("frozen_week", "NEVER_SEEN.txt", r6)
    expect("the loader's results map onto the retrieval states",
           stale_f.state == fr.RET_STALE and failed_f.state == fr.RET_FAILED)
finally:
    loaders.CACHE_DIR, loaders.fetch_file = _saved


print(f"\n{PASS} ok, {FAIL} fail")
sys.exit(0 if FAIL == 0 else 1)
