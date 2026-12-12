"""The Research status panel: the model for one scope, then the Trading page.

Part 1 builds the status with `core.freshness.build_research_status` from
synthetic files and checks every row, the incorporation statuses, the missing
and inconsistent cases, and that the optional LIVE WEEK file can never change
the assessment of the three core files.

Part 2 renders the Trading tab through the offline streamlit stub: where the
panel sits, what it shows, what is and is not downloaded, currency switching,
and agreement with the Macro Notes tab on which note is the latest.

Every fixture here is synthetic. No published research text is used.
"""
import calendar
import datetime as _dt
import inspect
import os as _os
import re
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

from core import freshness as fr  # noqa: E402
from core import loaders  # noqa: E402
from core import render as render_mod  # noqa: E402
from core.config import PM_SCOPES, SCOPE_FILES  # noqa: E402
from core.loaders import LoadResult, git_blob_sha  # noqa: E402
from core.parsers import extract_blocks, extract_macro_note_versions  # noqa: E402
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


D = _dt.date
SAT = D(2026, 12, 12)                                        # "today" in most cases
FETCHED = float(calendar.timegm((2026, 12, 12, 7, 42, 0)))   # 08:42 in Paris
EARLIER = float(calendar.timegm((2026, 12, 12, 7, 30, 0)))   # 08:30 in Paris
DASH = "—"


# ---------------------------------------------------------------------------
# Synthetic research files
# ---------------------------------------------------------------------------
def sha(text):
    return git_blob_sha(text.encode("utf-8"))


def week_file(scope, *windows, stem=None):
    stem = stem or f"{scope}_WEEK"
    return "\n".join(
        f"<<{stem}_BEGIN>>\nDATA WINDOW: {w}\n\nA. {scope} WEEK - MACRO SYNTHESIS\n\n"
        f"{scope}-WEEK-PROSE {w}\n\nI. COMPRESSED WEEK NOTE\n\n### Regime\n{scope}-WEEK-COMPRESSED {w}\n"
        f"<<{stem}_END>>\n" for w in windows)


def macro_file(scope, *versions):
    """versions: (header lines, body token), newest first as the files are."""
    return "\n".join(
        f"<<{scope}_MACRO_NOTE_BEGIN>>\n{header}\n\n{body}\n<<{scope}_MACRO_NOTE_END>>\n"
        for header, body in versions)


def trading_file(scope, as_of_line, baseline, header_extra=""):
    return (
        f"<<{scope}_TRADING_BEGIN>>\n{scope} — MACRO TRADING DESK\n{as_of_line}\n{header_extra}\n"
        f"PM FLASH\n{scope}-FLASH-TEXT flash prose.\n\n"
        f"A. RESEARCH BASELINE & COVERAGE\n{baseline}\n\n"
        f"B. MACRO SCENARIO — 3–6 MONTHS\n{scope}-SCENARIO-TEXT scenario prose.\n\n"
        f"G. FORWARD CATALYST MAP — PARIS TIME\n{scope}-CATALYST-TEXT catalyst prose.\n"
        f"<<{scope}_TRADING_END>>\n")


USD_WEEK = week_file("USD", "29 Nov 2026 to 5 Dec 2026", "22 Nov 2026 to 28 Nov 2026")
USD_MACRO = macro_file(
    "USD",
    ("# **USD Macro Note — Synthetic**\n\n**As of:** 4 December 2026\\\n\n"
     "**Core impulse window:** 1–28 November 2026\\", "USD-NEWEST-NOTE-BODY"),
    ("USD Macro Note\nAs of: 30 June 2026\nData window: 1 June 2026 to 26 June 2026", "USD-OLDER-NOTE-BODY"))
USD_TRADING = trading_file(
    "USD", "Initialized / last analytical update: 9 December 2026, 07:35 Paris desk cutoff.",
    f"Files read: notes/USD_MACRO_NOTE.txt blob {sha(USD_MACRO)}; latest block 4 Dec, impulse 1–28 Nov. "
    f"notes/USD_WEEK.txt blob {sha(USD_WEEK)}; latest block 29 Nov–5 Dec; preceding 22–28 Nov.")
USD_LIVE_NEWER = week_file("USD", "6 Dec 2026 to 11 Dec 2026", stem="USD_WEEK_LIVE_MACRO")
USD_LIVE_OLDER = week_file("USD", "22 Nov 2026 to 28 Nov 2026", stem="USD_WEEK_LIVE_MACRO")


def result(name, text, source="github", fetched_at=FETCHED, error=None):
    return LoadResult(filename=name, text=text, source=source, fetched_at=fetched_at, error=error,
                      blob_sha=sha(text) if text else "")


def missing(name):
    return LoadResult(filename=name, text="", source="cache-stale", fetched_at=0.0,
                      error=f"not found (404): {name}")


def unreachable(name):
    return LoadResult(filename=name, text="", source="cache-stale", fetched_at=0.0,
                      error=f"network error fetching {name}: timeout")


def build(scope="USD", trading=USD_TRADING, macro=USD_MACRO, week=USD_WEEK, live="unset",
          today=SAT, macro_name="default", **kw):
    """Research status from file texts (None = the file is not on GitHub) or
    ready-made LoadResults."""
    def as_result(name, value):
        if isinstance(value, LoadResult):
            return value
        return missing(name) if value is None else result(name, value)

    t_name, w_name = f"{scope}_TRADING.txt", f"{scope}_WEEK.txt"
    m_name = f"{scope}_MACRO_NOTE.txt" if macro_name == "default" else macro_name
    files = {
        fr.KIND_TRADING: fr.layer_file(fr.KIND_TRADING, t_name, as_result(t_name, trading)),
        fr.KIND_MACRO: fr.layer_file(fr.KIND_MACRO, m_name, as_result(m_name, macro) if m_name else None),
        fr.KIND_WEEK: fr.layer_file(fr.KIND_WEEK, w_name, as_result(w_name, week)),
    }
    l_name = f"{scope}_WEEK_LIVE_MACRO.txt"
    if live == "unset":
        pass                                              # no LIVE file given at all
    elif live == "not_configured":
        files[fr.KIND_LIVE] = fr.layer_file(fr.KIND_LIVE, "", None)
    elif live == "not_requested":
        files[fr.KIND_LIVE] = fr.layer_file(fr.KIND_LIVE, l_name, None, requested=False)
    else:
        files[fr.KIND_LIVE] = fr.layer_file(fr.KIND_LIVE, l_name, as_result(l_name, live))
    return fr.build_research_status(scope, files, today, **kw)


def texts(row):
    return [p.text for p in row.parts]


def snapshot(status):
    """Everything the main panel shows, plus the completeness verdict."""
    return ([(r.key, r.date_text, [(p.tone, p.text) for p in r.parts]) for r in status.rows],
            list(status.attention), status.core_complete,
            {k: v.status for k, v in status.incorporation.items()})


# ===========================================================================
# PART 1 -- the model
# ===========================================================================

# ---------------------------------------------------------------------------
# 1. A scope with all three core files
# ---------------------------------------------------------------------------
s = build()
expect("four rows: the three core layers, then retrieval",
       [r.key for r in s.rows] == ["trading", "macro_note", "frozen_week", "retrieval"])
expect("row labels", [r.label for r in s.rows] == ["Trading", "Macro Note", "Frozen WEEK", "GitHub retrieval"])
expect("Trading: research date and business-day age",
       s.row("trading").date_text == "9 Dec 2026" and texts(s.row("trading")) == ["Aging, 2 business days old"],
       str(texts(s.row("trading"))))
expect("Macro Note: the newest note's date, its age, and incorporation",
       s.row("macro_note").date_text == "4 Dec 2026"
       and texts(s.row("macro_note")) == ["Recent, 8 days old", "Incorporated"], str(texts(s.row("macro_note"))))
expect("Frozen WEEK: latest window, incorporation, neutral age",
       s.row("frozen_week").date_text == "29 Nov – 5 Dec 2026"
       and texts(s.row("frozen_week")) == ["Incorporated", "window ended 7 days ago"],
       str(texts(s.row("frozen_week"))))
expect("a frozen WEEK is never given a stale / warning class for its age",
       [p.tone for p in s.row("frozen_week").parts] == [fr.TONE_OK, None])
expect("retrieval: actual download time in Paris, and the count",
       s.row("retrieval").date_text == "12 Dec 2026, 08:42"
       and texts(s.row("retrieval")) == ["Successful, 3 files"])
expect("all three core layers present", s.core_complete and s.core_available
       == {"trading": True, "macro_note": True, "frozen_week": True})
expect("nothing needs attention", s.attention == [], str(s.attention))
expect("the Macro Note used is the newest one, not an older plain-text version",
       "USD-NEWEST-NOTE-BODY" in s.macro_latest.block.raw_text and s.macro_latest.index == 0)
expect("LIVE WEEK is never a row of the panel",
       not any("LIVE" in r.label.upper() or r.key == "live_week" for r in s.rows))
expect("the business-day limitation is always stated", fr.LIMITATION_BUSINESS_DAYS in s.limitations)

details = {d.kind: d for d in s.details}
expect("technical details: one entry per core file, with file name, state, time and version",
       [d.kind for d in s.details] == ["trading", "macro_note", "frozen_week"]
       and details["frozen_week"].filename == "USD_WEEK.txt"
       and details["frozen_week"].state_label == "GitHub · Successful"
       and details["frozen_week"].retrieved_text == "12 Dec 2026, 08:42"
       and details["frozen_week"].version_short == sha(USD_WEEK)[:7])
expect("technical details: the Trading date as written, and that no catch-up date is stated",
       any("Research date as written" in ln and "9 December 2026, 07:35" in ln for ln in details["trading"].lines)
       and "Catch-up-through date: not stated in the file." in details["trading"].lines)
expect("technical details: incorporation evidence quotes what Trading cites",
       any(ln.startswith("Trading cites (research baseline): USD_WEEK.txt blob") for ln in details["frozen_week"].lines)
       and any(ln.startswith("In Trading: Incorporated. Trading cites this exact file version")
               for ln in details["frozen_week"].lines))
expect("technical details: which statement dated the Macro Note",
       any("note 1 of 2 in the file" in ln and "As of" in ln for ln in details["macro_note"].lines))

# The research date is never replaced by the retrieval date, or by today.
late = build(trading=result("USD_TRADING.txt", USD_TRADING, fetched_at=FETCHED),
             today=D(2026, 12, 18))
expect("a file downloaded today is not recent research because of that",
       late.row("trading").date_text == "9 Dec 2026"
       and texts(late.row("trading")) == ["Refresh recommended, 7 business days old"]
       and late.row("trading").parts[0].tone == fr.TONE_ALERT, str(texts(late.row("trading"))))
expect("... and the panel says so", late.attention[0] == "Trading: refresh recommended, 7 business days old.")
expect("age depends on today's date in Paris, not on the file",
       texts(build(today=D(2026, 12, 9)).row("trading")) == ["Current, dated today"]
       and texts(build(today=D(2026, 12, 10)).row("trading")) == ["Current, 1 business day old"]
       and texts(build(today=D(2026, 12, 14)).row("trading")) == ["Aging, 3 business days old"]
       and texts(build(today=D(2026, 12, 15)).row("trading")) == ["Refresh recommended, 4 business days old"])
custom = dict(fr.FRESHNESS_THRESHOLDS, trading_current_max_business_days=2)
expect("thresholds are configuration, not constants of the model",
       texts(build(thresholds=custom).row("trading")) == ["Current, 2 business days old"])


# ---------------------------------------------------------------------------
# 2. The optional LIVE WEEK file never changes the core assessment
# ---------------------------------------------------------------------------
base = snapshot(s)
LIVE_CASES = {
    "not configured": "not_configured",
    "not requested": "not_requested",
    "missing on GitHub": None,
    "empty": result("USD_WEEK_LIVE_MACRO.txt", "\n\n"),
    "retrieval failed": unreachable("USD_WEEK_LIVE_MACRO.txt"),
    "stale copy": result("USD_WEEK_LIVE_MACRO.txt", USD_LIVE_OLDER, source="cache-stale",
                         fetched_at=EARLIER, error="network error"),
    "older window": USD_LIVE_OLDER,
    "newer window": USD_LIVE_NEWER,
    "unreadable window": week_file("USD", "early spring to late spring", stem="USD_WEEK_LIVE_MACRO"),
}
live_status = {}
for name, live in LIVE_CASES.items():
    st_live = build(live=live)
    live_status[name] = st_live
    expect(f"LIVE WEEK {name}: core rows, attention, completeness and incorporation unchanged",
           snapshot(st_live) == base)
    expect(f"LIVE WEEK {name}: still no LIVE row", [r.key for r in st_live.rows] == [r.key for r in s.rows])

o = live_status["not configured"].optional
expect("LIVE not configured: a neutral line, nothing more",
       not o.configured and o.headline == "LIVE WEEK: optional source, not configured for USD." and o.detail is None)
o = live_status["not requested"].optional
expect("LIVE not requested: named, not loaded",
       o.configured and not o.requested and "optional source, not loaded" in o.headline and o.detail is None)
o = live_status["missing on GitHub"].optional
expect("LIVE missing: 'Optional source not available', no warning",
       o.requested and not o.available
       and o.headline == "LIVE WEEK: Optional source not available (the file is not on GitHub).")
expect("LIVE empty: neutral", "Optional source not available (the file is empty)"
       in live_status["empty"].optional.headline)
expect("LIVE retrieval failed: neutral, and the core retrieval row is not downgraded",
       "Optional source not available (the file could not be retrieved)"
       in live_status["retrieval failed"].optional.headline
       and texts(live_status["retrieval failed"].row("retrieval")) == ["Successful, 3 files"])
expect("LIVE unreadable: neutral",
       "Optional source not available (the file has no readable data window)"
       in live_status["unreadable window"].optional.headline)
o = live_status["older window"].optional
expect("LIVE older than the frozen WEEK: 'No newer provisional window'",
       o.available and not o.newer
       and o.headline == "LIVE WEEK: No newer provisional window (its latest window ends 28 Nov 2026).")
o = live_status["newer window"].optional
expect("LIVE newer than the frozen WEEK: reported in the optional section only",
       o.available and o.newer
       and o.headline == "LIVE WEEK: provisional window 6 Dec – 11 Dec 2026, 6 days beyond the frozen WEEK.",
       o.headline)
expect("Trading is not required to cite LIVE WEEK",
       o.lines == ["Trading does not cite LIVE WEEK. It is not required to."])
expect("a loaded LIVE file gets its own line in the technical file list, not in the core list",
       o.detail is not None and o.detail.filename == "USD_WEEK_LIVE_MACRO.txt"
       and [d.kind for d in live_status["newer window"].details] == ["trading", "macro_note", "frozen_week"])
expect("the stale LIVE copy does not add a stale-cache attention line",
       live_status["stale copy"].attention == [])


# ---------------------------------------------------------------------------
# 3. Incorporation, as the panel reports it
# ---------------------------------------------------------------------------
# Trading read an older WEEK file; a newer window has been finalized since.
OLD_WEEK = week_file("EUR", "22 Nov 2026 to 28 Nov 2026")
NEW_WEEK = week_file("EUR", "29 Nov 2026 to 5 Dec 2026", "22 Nov 2026 to 28 Nov 2026")
EUR_MACRO = macro_file("EUR", ("EUR Macro Note\nReference date: 28 November 2026 | "
                               "Information cut-off: 5 December 2026", "EUR-NOTE-BODY"))
EUR_TRADING = trading_file(
    "EUR", "Last analytical update: 8 December 2026, 18:00 Paris desk cutoff.",
    f"notes/EUR_WEEK.txt blob {sha(OLD_WEEK)}; latest block 22–28 Nov; preceding 15–21 Nov.")
e = build("EUR", EUR_TRADING, EUR_MACRO, NEW_WEEK)
expect("a WEEK finalized after Trading read the file: Newer research available",
       texts(e.row("frozen_week")) == ["Newer research available", "window ended 7 days ago"]
       and e.row("frozen_week").parts[0].tone == fr.TONE_WARN, str(texts(e.row("frozen_week"))))
expect("... flagged under the table, with both dates",
       "Frozen WEEK: newer research available. Trading cites 28 Nov 2026; the latest is 5 Dec 2026."
       in e.attention, str(e.attention))
expect("a Macro Note that Trading does not cite, dated before Trading: unverified, never 'Incorporated'",
       e.row("macro_note").date_text == "5 Dec 2026"
       and texts(e.row("macro_note")) == ["Recent, 7 days old", "Incorporation unverified"]
       and e.row("macro_note").parts[1].tone == fr.TONE_NEUTRAL, str(texts(e.row("macro_note"))))
expect("unverified incorporation is not raised as a warning line",
       not any(a.startswith("Macro Note") for a in e.attention))

# The archive file was appended to, but the block Trading used is still the latest.
GROWN_WEEK = NEW_WEEK + "\nTrailing editorial note added later.\n"
E2_TRADING = trading_file(
    "EUR", "Last analytical update: 8 December 2026, 18:00 Paris desk cutoff.",
    f"notes/EUR_WEEK.txt blob {sha(NEW_WEEK)}; latest block 29 Nov–5 Dec.")
e2 = build("EUR", E2_TRADING, EUR_MACRO, GROWN_WEEK)
expect("the archive file changed but its latest window did not: still Incorporated",
       texts(e2.row("frozen_week"))[0] == "Incorporated"
       and any("The file has changed since Trading read it" in ln
               for ln in {d.kind: d for d in e2.details}["frozen_week"].lines))

# Trading says the Macro Note did not exist; it has been published since.
NOK_TRADING = trading_file(
    "NOK", "Last analytical update: 9 December 2026, Paris morning",
    "notes/NOK_MACRO_NOTE.txt: returned 404 when this brief was prepared, so no version was read.\n"
    f"notes/NOK_WEEK.txt blob {sha(week_file('NOK', '29 Nov 2026 to 5 Dec 2026'))}; latest 29 Nov–5 Dec.")
n = build("NOK", NOK_TRADING,
          macro_file("NOK", ("NOK Macro Note\nAs of: 28 November 2026 | Updated through: 5 December 2026", "NOK-BODY")),
          week_file("NOK", "29 Nov 2026 to 5 Dec 2026"))
expect("a Macro Note published after Trading was written: Not yet incorporated",
       texts(n.row("macro_note")) == ["Recent, 7 days old", "Not yet incorporated"]
       and n.attention == ["Macro Note: not yet incorporated. Trading was written before this file was available."],
       str(n.attention))
expect("... while the WEEK it did read is Incorporated", texts(n.row("frozen_week"))[0] == "Incorporated")

# Explicit catch-up date, and a WEEK that Trading does not cite running past it.
CATCHUP_TRADING = trading_file(
    "USD", "Last analytical update: 11 December 2026, 09:36 Paris",
    "Sources reviewed on the desk.\nLast macro catch-up: 3 December, releases through 2 December; sweep not certified.")
c = build(trading=CATCHUP_TRADING)
expect("coverage date is kept apart from the as-of date",
       c.trading.as_of == D(2026, 12, 11) and c.trading.catchup_through == D(2026, 12, 2))
expect("catch-up materially older than the as-of date is displayed, and ages the brief",
       c.row("trading").date_text == "11 Dec 2026"
       and texts(c.row("trading")) == ["Refresh recommended, catch-up through 2 Dec 2026, 7 business days old"],
       str(texts(c.row("trading"))))
expect("a source running past Trading's documented catch-up: Newer coverage available",
       texts(c.row("frozen_week"))[0] == "Newer coverage available"
       and texts(c.row("macro_note"))[1] == "Newer coverage available"
       and "Frozen WEEK: newer coverage available. It runs to 5 Dec 2026, past Trading's documented "
           "catch-up (2 Dec 2026)." in c.attention, str(c.attention))

# Forward-compatible metadata keys.
META_TRADING = trading_file(
    "USD", "AS_OF: 2026-12-11 08:00",
    "Baseline prose.",
    header_extra=(f"TIMEZONE: Europe/Paris\nCATCHUP_THROUGH: 2026-12-10\nMACRO_NOTE_AS_OF: 2026-12-04\n"
                  f"MACRO_NOTE_VERSION: git-blob:{sha(USD_MACRO)}\nWEEK_DATA_END: 2026-12-05\n"
                  f"WEEK_SOURCE_VERSION: commit:0123abc\nRESEARCH_STATUS: PARTIAL\n"))
k = build(trading=META_TRADING)
expect("metadata keys: research date and catch-up date",
       k.row("trading").date_text == "11 Dec 2026" and k.trading.catchup_through == D(2026, 12, 10)
       and texts(k.row("trading")) == ["Current, no business day elapsed"], str(texts(k.row("trading"))))
expect("metadata keys: Macro Note incorporated by its blob id",
       texts(k.row("macro_note"))[1] == "Incorporated")
expect("metadata keys: WEEK incorporated by its data end; the commit id is not compared with a blob id",
       texts(k.row("frozen_week"))[0] == "Incorporated"
       and any("Trading cites (metadata)" in ln for ln in {d.kind: d for d in k.details}["frozen_week"].lines))
expect("metadata keys: RESEARCH_STATUS is shown as written",
       "Research status as written: PARTIAL" in {d.kind: d for d in k.details}["trading"].lines)
expect("Trading's own catch-up beyond the WEEK window is described as coverage, not as use of the file",
       any("coverage of the same period by Trading's research, not use of this file" in ln
           for ln in {d.kind: d for d in k.details}["frozen_week"].lines))


# ---------------------------------------------------------------------------
# 4. Missing or inconsistent files and dates
# ---------------------------------------------------------------------------
x = build(trading=None)
expect("no Trading file: said so, with no date and no class",
       x.row("trading").date_text == DASH and texts(x.row("trading")) == ["File unavailable"]
       and x.row("trading").parts[0].tone == fr.TONE_NEUTRAL)
expect("no Trading file: the other core layers are still reported",
       x.row("macro_note").date_text == "4 Dec 2026" and texts(x.row("macro_note")) == ["Recent, 8 days old"]
       and x.row("frozen_week").date_text == "29 Nov – 5 Dec 2026"
       and texts(x.row("frozen_week")) == ["window ended 7 days ago"])
expect("no Trading file: no incorporation status is made up",
       x.incorporation == {} and not x.core_complete)
expect("no Trading file: retrieval counts it as unavailable, not as a failure",
       texts(x.row("retrieval")) == ["2 GitHub · 1 unavailable"] and x.row("retrieval").parts[0].tone == fr.TONE_OK)

x = build(trading=unreachable("USD_TRADING.txt"))
expect("Trading could not be retrieved and there is no copy: Source unavailable",
       texts(x.row("trading")) == ["Source unavailable"] and x.row("trading").parts[0].tone == fr.TONE_ALERT
       and "USD_TRADING.txt could not be retrieved and no saved copy exists." in x.attention
       and x.row("retrieval").parts[0].tone == fr.TONE_ALERT)

x = build(trading="<<USD_TRADING_BEGIN>>\n\n<<USD_TRADING_END>>\n")
expect("a Trading file with nothing in it: Empty file", texts(x.row("trading")) == ["Empty file"])

x = build(macro_name="", macro=None)
expect("no Macro Note configured for the scope: Not configured",
       x.row("macro_note").date_text == DASH and texts(x.row("macro_note")) == ["Not configured"]
       and x.incorporation["macro_note"].status == fr.INC_UNAVAILABLE and not x.core_complete)
expect("... and it is left out of the retrieval count", texts(x.row("retrieval")) == ["Successful, 2 files"])

x = build(macro=None)
expect("Macro Note file not on GitHub: File unavailable", texts(x.row("macro_note")) == ["File unavailable"])
x = build(macro=result("USD_MACRO_NOTE.txt", "  \n"))
expect("Macro Note file empty: Empty file", texts(x.row("macro_note")) == ["Empty file"])

x = build(week=None)
expect("WEEK file not on GitHub: File unavailable, and never another scope's file",
       x.row("frozen_week").date_text == DASH and texts(x.row("frozen_week")) == ["File unavailable"]
       and x.incorporation["frozen_week"].status == fr.INC_UNAVAILABLE)

x = build(trading=trading_file("USD", "Last analytical update: Not yet performed", "Baseline."))
expect("a Trading file with no readable date: 'Date unavailable', never today's date",
       x.row("trading").date_text == "Date unavailable" and texts(x.row("trading")) == ["Age unknown"]
       and "12 Dec" not in x.row("trading").date_text)
x = build(trading=trading_file("USD", "Last analytical update: 20 December 2026", "Baseline."))
expect("a research date after today: Invalid research date",
       texts(x.row("trading")) == ["Invalid research date"]
       and "Trading: its research date is in the future." in x.attention)
x = build(week=week_file("USD", "13 Dec 2026 to 19 Dec 2026"))
expect("a WEEK window ending after today: Invalid research date",
       "Invalid research date" in texts(x.row("frozen_week")))
x = build(macro=macro_file("USD", ("USD Macro Note with no date line", "On 25 December 2026 a meeting.")))
expect("a Macro Note that states no date: 'Date unavailable', nothing read from its body",
       x.row("macro_note").date_text == "Date unavailable" and texts(x.row("macro_note"))[0] == "Age unknown")
x = build(week=week_file("USD", "early spring to late spring"))
expect("a WEEK file with no readable window: 'Date unavailable'",
       x.row("frozen_week").date_text == "Date unavailable")

x = build(macro=macro_file("USD", ("USD Macro Note\nAs of: 3 November 2026", "USD-OLD-NOTE")))
expect("an old Macro Note: review recommended with its age, and still assessed for incorporation",
       texts(x.row("macro_note"))[0] == "Review recommended, 39 days old"
       and "Macro Note: review recommended, 39 days old." in x.attention)

x = build(week=result("USD_WEEK.txt", USD_WEEK, source="cache-stale", fetched_at=EARLIER,
                      error="network error fetching USD_WEEK.txt: timeout"))
expect("GitHub unreachable for one core file: the saved copy is used and flagged",
       texts(x.row("retrieval")) == ["2 GitHub · 1 stale cache (GitHub unavailable)"]
       and x.row("retrieval").date_text == "12 Dec 2026, 08:30"
       and "GitHub could not be reached for USD_WEEK.txt: the last saved copy is shown." in x.attention
       and texts(x.row("frozen_week"))[0] == "Incorporated")
x = build(macro=result("USD_MACRO_NOTE.txt", USD_MACRO, source="cache", fetched_at=EARLIER))
expect("mixed retrieval: '2 GitHub · 1 cached', with the oldest download time",
       texts(x.row("retrieval")) == ["2 GitHub · 1 cached"] and x.row("retrieval").date_text == "12 Dec 2026, 08:30")

# Another currency's block inside this scope's WEEK file.
CHF_WEEK = week_file("CHF", "23 May 2026 to 22 June 2026") + week_file("CNH", "29 Nov 2026 to 5 Dec 2026")
x = build("CHF", None, None, CHF_WEEK)
expect("a block filed under another currency is not shown as this scope's latest WEEK",
       x.row("frozen_week").date_text == "23 May – 22 Jun 2026", x.row("frozen_week").date_text)
expect("... and the panel says the file holds it",
       any("CHF_WEEK.txt also holds research filed under CNH" in ln for ln in x.limitations))

UNDATED_TOP = macro_file("USD", ("USD Macro Note draft with no date", "USD-UNDATED"),
                         ("USD Macro Note\nAs of: 4 December 2026", "USD-DATED"))
x = build(macro=UNDATED_TOP)
expect("an undated note above the latest dated one: the uncertainty is disclosed",
       x.row("macro_note").date_text == "4 Dec 2026"
       and any(ln.startswith("Macro Note: 1 version has no readable date") for ln in x.limitations))


# ===========================================================================
# PART 2 -- the Trading page
# ===========================================================================
FILES = {}       # filename -> LoadResult
LOADS = []       # every file name the page asked the loader for, in order
streamlit_app.paris_today = lambda _now: SAT
_REAL_LOAD_FILE = streamlit_app._load_file


def _fake_load_file(filename):
    LOADS.append(filename)
    return FILES.get(filename) or missing(filename)


streamlit_app._load_file = _fake_load_file


def put(name, text, **kw):
    FILES[name] = result(name, text, **kw)


def render(scope, raw_text=False, live=False):
    st.reset()
    del LOADS[:]
    st.session_state["sb_raw_text"] = raw_text
    if live:
        st.session_state["rs_live_%s" % scope] = True
    streamlit_app.tab_trading({"scope": scope, "view": "frozen_week",
                               "levels": ["***", "****"], "time_window": "All"})
    calls = st.calls()
    text_of = lambda c: str(c[2][0]) if c[2] else ""   # noqa: E731
    return {
        "calls": calls,
        "contexts": st.call_contexts(),
        "markdown": [text_of(c) for c in calls if c[1] == "markdown"],
        "captions": [text_of(c) for c in calls if c[1] == "caption"],
        "expanders": [(text_of(c), c[3].get("expanded")) for c in calls if c[1] == "expander"],
        "checkboxes": [c for c in calls if c[1] == "checkbox"],
        "code": [text_of(c) for c in calls if c[1] == "code"],
        "info": [text_of(c) for c in calls if c[1] == "info"],
        "sequence": [(c[1], text_of(c)) for c in calls],
        "all_text": "\n".join(text_of(c) for c in calls),
        "loads": list(LOADS),
    }


def table(out):
    return next((m for m in out["markdown"] if m.startswith("| Research status |")), "")


def rows(out):
    """Label -> (date cell, status cell) for the panel's table."""
    found = {}
    for line in table(out).split("\n")[2:]:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) == 3:
            found[cells[0].strip("*")] = (cells[1], cells[2])
    return found


def files_table(out):
    return next((m for m in out["markdown"] if m.startswith("| Source | File |")), "")


def position(out, method, startswith):
    return next((i for i, (m, t) in enumerate(out["sequence"]) if m == method and t.startswith(startswith)), -1)


def box_of(out, method, startswith):
    i = position(out, method, startswith)
    return out["contexts"][i] if i >= 0 else None


PANEL, DETAILS = "Research status", "Optional sources & technical details"
GREEN, ORANGE, RED = ":green[●] ", ":orange[●] ", ":red[●] "

put("USD_TRADING.txt", USD_TRADING)
put("USD_MACRO_NOTE.txt", USD_MACRO)
put("USD_WEEK.txt", USD_WEEK)
put("EUR_TRADING.txt", EUR_TRADING)
put("EUR_MACRO_NOTE.txt", EUR_MACRO)
put("EUR_WEEK.txt", NEW_WEEK)

# ---------------------------------------------------------------------------
# 5. Placement and content
# ---------------------------------------------------------------------------
out = render("USD")
i_header = position(out, "header", "USD - Trading Brief")
i_panel = position(out, "expander", PANEL)
i_details = position(out, "expander", DETAILS)
i_flash = position(out, "markdown", "### PM Flash")
expect("the panel comes after the asset header and before PM Flash",
       0 <= i_header < i_panel < i_details < i_flash, f"{i_header} {i_panel} {i_details} {i_flash}")
expect("only the note's own title sits between the header and the panel",
       [m for m, _t in out["sequence"][i_header + 1:i_panel]] == ["caption", "container"]
       and out["sequence"][i_header + 1][1] == "USD — MACRO TRADING DESK")
expect("the panel sits in a keyed container, so the stylesheet can let it wrap on a phone",
       out["calls"][i_panel - 1][3].get("key") == render_mod.RESEARCH_STATUS_KEY == "research-status"
       and ".st-key-research-status" in open(_os.path.join(_REPO_ROOT, "assets", "style.css"),
                                             encoding="utf-8").read())
expect("the panel is open by default and can be collapsed", (PANEL, True) in out["expanders"])
expect("optional sources and technical details are collapsed by default", (DETAILS, False) in out["expanders"])
expect("the status table is inside the panel", box_of(out, "markdown", "| Research status |") == PANEL)
expect("the per-file table is inside the collapsed section", box_of(out, "markdown", "| Source | File |") == DETAILS)
expect("PM Flash is still in its own box, outside the panel",
       box_of(out, "markdown", "### PM Flash") == "<container>")

r = rows(out)
expect("three core rows and the retrieval row, in order",
       list(r) == ["Trading", "Macro Note", "Frozen WEEK", "GitHub retrieval"], str(list(r)))
expect("the table header", table(out).split("\n")[0] == "| Research status | Date | Status |")
expect("Trading row", r["Trading"] == ("9 Dec 2026", ORANGE + "Aging, 2 business days old"), str(r["Trading"]))
expect("Macro Note row",
       r["Macro Note"] == ("4 Dec 2026", GREEN + "Recent, 8 days old · " + GREEN + "Incorporated"),
       str(r["Macro Note"]))
expect("Frozen WEEK row",
       r["Frozen WEEK"] == ("29 Nov – 5 Dec 2026", GREEN + "Incorporated · window ended 7 days ago"),
       str(r["Frozen WEEK"]))
expect("GitHub retrieval row",
       r["GitHub retrieval"] == ("12 Dec 2026, 08:42", GREEN + "Successful, 3 files"), str(r["GitHub retrieval"]))
expect("LIVE WEEK is not a row of the main panel", "LIVE" not in table(out).upper())
expect("the panel explains that the retrieval time is not a research date",
       any("says nothing about how" in c and box == PANEL
           for (m, c), box in zip(out["sequence"], out["contexts"]) if m == "caption"))
expect("no large metric cards", not any(c[1] == "metric" for c in out["calls"]))
expect("nothing in the panel is rendered as HTML",
       not any(c[3].get("unsafe_allow_html") for c in out["calls"]))

ft = files_table(out)
expect("technical section: one line per core file with its retrieval time, state and version",
       all(f"| `{n}` | 12 Dec 2026, 08:42 | GitHub · Successful | `{sha(t)[:7]}` |" in ft
           for n, t in [("USD_TRADING.txt", USD_TRADING), ("USD_MACRO_NOTE.txt", USD_MACRO),
                        ("USD_WEEK.txt", USD_WEEK)]), ft)
expect("technical section: incorporation evidence",
       any("In Trading: Incorporated. Trading cites this exact file version" in m for m in out["markdown"]))
expect("technical section: limitations", "**Limitations**" in out["markdown"]
       and any("public holidays are not taken into account" in m for m in out["markdown"]))
expect("the old three-fact header row is gone (no duplicate retrieval metadata)",
       not any(c in out["captions"] for c in ("Research as of", "Source file", "Retrieved from GitHub")))
expect("the brief itself is unchanged below the panel",
       [m for m in out["markdown"] if m.startswith("### ")]
       == ["### PM Flash", "### 1. Macro Scenario", "### 2. Looking Ahead"]
       and "USD-SCENARIO-TEXT" in out["all_text"])
expect("the raw source is still the file exactly as stored",
       out["code"][-1] == USD_TRADING and any(t.startswith("Raw source  -  USD_TRADING.txt") for t, _e in out["expanders"]))


# ---------------------------------------------------------------------------
# 6. What is downloaded
# ---------------------------------------------------------------------------
expect("the three core files are requested, each once, and nothing else",
       sorted(out["loads"]) == ["USD_MACRO_NOTE.txt", "USD_TRADING.txt", "USD_WEEK.txt"], str(out["loads"]))
expect("LIVE WEEK is not downloaded unless asked for", "USD_WEEK_LIVE_MACRO.txt" not in out["loads"])
expect("the optional section offers to load it, inside the collapsed section",
       len(out["checkboxes"]) == 1 and out["checkboxes"][0][3].get("key") == "rs_live_USD"
       and "USD_WEEK_LIVE_MACRO.txt" in str(out["checkboxes"][0][2][0])
       and box_of(out, "checkbox", "Load the optional LIVE WEEK file") == DETAILS)
expect("the optional section says it was not loaded",
       any("LIVE WEEK (USD\\_WEEK\\_LIVE\\_MACRO.txt): optional source, not loaded." in c for c in out["captions"]),
       str([c for c in out["captions"] if "LIVE" in c]))

live_missing = render("USD", live=True)
expect("ticking the box downloads LIVE WEEK, once",
       live_missing["loads"].count("USD_WEEK_LIVE_MACRO.txt") == 1 and len(live_missing["loads"]) == 4)
expect("a missing LIVE WEEK file changes nothing in the main panel", table(live_missing) == table(out))
expect("... and is described neutrally, as an info line and not a warning",
       any("LIVE WEEK: Optional source not available (the file is not on GitHub)." in c
           for c in live_missing["captions"])
       and not any(c[1] in ("warning", "error") for c in live_missing["calls"]))

put("USD_WEEK_LIVE_MACRO.txt", "\n")
live_empty = render("USD", live=True)
expect("an empty LIVE WEEK file changes nothing in the main panel",
       table(live_empty) == table(out)
       and any("Optional source not available (the file is empty)" in c for c in live_empty["captions"]))
put("USD_WEEK_LIVE_MACRO.txt", USD_LIVE_NEWER)
live_new = render("USD", live=True)
expect("a newer provisional LIVE window is shown in the optional section only",
       table(live_new) == table(out)
       and any("LIVE WEEK: provisional window 6 Dec – 11 Dec 2026, 6 days beyond the frozen WEEK." in c
               for c in live_new["captions"])
       and "| LIVE WEEK | `USD_WEEK_LIVE_MACRO.txt` |" in files_table(live_new), files_table(live_new))
put("USD_WEEK_LIVE_MACRO.txt", USD_LIVE_OLDER)
live_old = render("USD", live=True)
expect("an older LIVE window: 'No newer provisional window', no warning",
       table(live_old) == table(out)
       and any("LIVE WEEK: No newer provisional window" in c for c in live_old["captions"])
       and not any(c[1] in ("warning", "error") for c in live_old["calls"]))
del FILES["USD_WEEK_LIVE_MACRO.txt"]

gbp_scope = next(sc for sc, cfg in SCOPE_FILES.items()
                 if sc not in PM_SCOPES and not cfg.get("live_week") and cfg.get("macro_note"))
no_live = render(gbp_scope)
expect("a scope with no LIVE WEEK configured: no control, a neutral line, no download",
       no_live["checkboxes"] == []
       and any(f"LIVE WEEK: optional source, not configured for {gbp_scope}." in c for c in no_live["captions"])
       and not any("LIVE" in n for n in no_live["loads"]), str(no_live["loads"]))


# ---------------------------------------------------------------------------
# 7. Currency switching, and no contamination between currencies
# ---------------------------------------------------------------------------
eur = render("EUR")
re_ = rows(eur)
expect("switching currency rebuilds the panel from that currency's files",
       sorted(eur["loads"]) == ["EUR_MACRO_NOTE.txt", "EUR_TRADING.txt", "EUR_WEEK.txt"]
       and re_["Trading"] == ("8 Dec 2026", ORANGE + "Aging, 3 business days old"), str(re_.get("Trading")))
expect("EUR: newer WEEK than the one Trading cites",
       re_["Frozen WEEK"] == ("29 Nov – 5 Dec 2026",
                              ORANGE + "Newer research available · window ended 7 days ago"),
       str(re_.get("Frozen WEEK")))
expect("EUR: incorporation of the Macro Note is unverified, in neutral grey",
       re_["Macro Note"] == ("5 Dec 2026", GREEN + "Recent, 7 days old · :gray[●] Incorporation unverified"),
       str(re_.get("Macro Note")))
expect("EUR: the attention line sits in the panel",
       any(c.startswith(ORANGE + "Frozen WEEK: newer research available.") for c in eur["captions"]))
expect("no USD research or file name on the EUR page", "USD" not in eur["all_text"], )
expect("no EUR research or file name on the USD page", "EUR" not in render("USD")["all_text"])
expect("the LIVE WEEK switch is per currency",
       eur["checkboxes"][0][3].get("key") == "rs_live_EUR")

# A currency whose own files are absent is never filled from another currency.
jpy = render("JPY")
rj = rows(jpy)
expect("a currency with no files at all: every core layer says so",
       rj["Trading"] == (DASH, ":gray[●] File unavailable")
       and rj["Macro Note"] == (DASH, ":gray[●] File unavailable")
       and rj["Frozen WEEK"] == (DASH, ":gray[●] File unavailable")
       and rj["GitHub retrieval"] == (DASH, ":gray[●] 3 unavailable"), str(rj))
expect("... and only its own files were asked for", all(n.startswith("JPY_") for n in jpy["loads"]), str(jpy["loads"]))


# ---------------------------------------------------------------------------
# 8. Missing layers on the page
# ---------------------------------------------------------------------------
put("CAD_MACRO_NOTE.txt", macro_file("CAD", ("# CAD Macro Note\n\n**As of date:** 9 September 2026", "CAD-BODY")))
put("CAD_WEEK.txt", week_file("CAD", "15 Nov 2026 to 21 Nov 2026"))
cad = render("CAD")
rc = rows(cad)
expect("missing Trading file: the panel is still shown for the other core layers",
       rc["Trading"] == (DASH, ":gray[●] File unavailable")
       and rc["Macro Note"] == ("9 Sep 2026", ORANGE + "Review recommended, 94 days old")
       and rc["Frozen WEEK"] == ("15 Nov – 21 Nov 2026", ":gray[●] window ended 21 days ago")
       and rc["GitHub retrieval"][1] == GREEN + "2 GitHub · 1 unavailable", str(rc))
expect("missing Trading file: no incorporation status appears", "ncorporat" not in table(cad))
expect("missing Trading file: the panel is followed by the existing availability message",
       len(cad["info"]) == 1 and "No Trading Brief has been published for **CAD** yet" in cad["info"][0]
       and position(cad, "expander", DETAILS) < position(cad, "info", "No Trading Brief"))
expect("missing Trading file: no brief, no raw view, nothing invented",
       not any(m.startswith("### ") for m in cad["markdown"]) and cad["code"] == [])

krw_scope = next(sc for sc, cfg in SCOPE_FILES.items()
                 if sc not in PM_SCOPES and not cfg.get("macro_note") and cfg.get("frozen_week"))
put(f"{krw_scope}_TRADING.txt", trading_file(krw_scope, "Last analytical update: 11 December 2026", "Baseline."))
put(f"{krw_scope}_WEEK.txt", week_file(krw_scope, "29 Nov 2026 to 5 Dec 2026"))
krw = render(krw_scope)
rk = rows(krw)
expect("a scope with no Macro Note configured: 'Not configured', and no request for one",
       rk["Macro Note"] == (DASH, ":gray[●] Not configured")
       and not any("MACRO_NOTE" in n for n in krw["loads"])
       and rk["GitHub retrieval"][1] == GREEN + "Successful, 2 files", str(rk))
expect("... its Frozen WEEK is unverified, since Trading cites nothing",
       rk["Frozen WEEK"][1].startswith(":gray[●] Incorporation unverified"), rk["Frozen WEEK"][1])

del FILES["EUR_WEEK.txt"]
no_week = render("EUR")
expect("missing WEEK file: File unavailable, and the brief still renders",
       rows(no_week)["Frozen WEEK"] == (DASH, ":gray[●] File unavailable")
       and "EUR-SCENARIO-TEXT" in no_week["all_text"])
put("EUR_WEEK.txt", NEW_WEEK)

pm = render(PM_SCOPES[0])
expect("PM / shared scope: no panel and nothing downloaded",
       table(pm) == "" and pm["expanders"] == [] and pm["loads"] == [] and len(pm["info"]) == 1)


# ---------------------------------------------------------------------------
# 9. Raw text mode, and text quoted from a research file
# ---------------------------------------------------------------------------
raw = render("USD", raw_text=True)
expect("Raw text mode: the panel is identical", table(raw) == table(out) and files_table(raw) == files_table(out))
expect("Raw text mode: the brief is shown as stored", "USD-SCENARIO-TEXT" in "\n".join(raw["code"]))
expect("Raw text mode: the raw source view is unchanged", raw["code"][-1] == USD_TRADING)

HOSTILE = trading_file(
    "USD", "Last analytical update: 9 December 2026",
    f"notes/USD_WEEK.txt blob {sha(USD_WEEK)}; latest block 29 Nov–5 Dec; aside <script>alert(1)</script> "
    "costs $5 | see [here](http://example.invalid) and *this* `too`.")
put("USD_TRADING.txt", HOSTILE)
hostile = render("USD")
quoted = next((m for m in hostile["markdown"] if "Trading cites (research baseline): USD\\_WEEK.txt" in m), "")
expect("text quoted from a research file is escaped, never markup",
       "\\<script>" in quoted and "<script>" not in quoted.replace("\\<script>", "")
       and "\\$5" in quoted and "\\|" in quoted and "\\[here\\]" in quoted
       and "\\*this\\*" in quoted and "\\`too\\`" in quoted, quoted)
expect("... and still no HTML rendering anywhere on the page",
       not any(c[3].get("unsafe_allow_html") for c in hostile["calls"]))
expect("the table cell escape leaves plain words alone",
       render_mod._cell("Aging, 2 business days old") == "Aging, 2 business days old"
       and render_mod._cell("a\nb  c") == "a b c")
put("USD_TRADING.txt", USD_TRADING)


# ---------------------------------------------------------------------------
# 10. Research status and the Macro Notes tab name the same latest note
# ---------------------------------------------------------------------------
blocks = extract_macro_note_versions(USD_MACRO, source_file="USD_MACRO_NOTE.txt")
tab_versions = streamlit_app._macro_note_versions(blocks)
panel_latest = build().macro_latest
expect("Macro Notes tab and Research status choose the same latest version",
       tab_versions[0][0].raw_text == panel_latest.block.raw_text
       and "USD-NEWEST-NOTE-BODY" in tab_versions[0][0].raw_text)
expect("the Macro Notes tab keeps its (block, label, start, end, index) tuples",
       all(len(t) == 5 for t in tab_versions) and [t[4] for t in tab_versions] == [0, 1])
expect("both use one ordering function",
       "order_macro_versions(" in inspect.getsource(streamlit_app._macro_note_versions)
       and "order_macro_versions(" in inspect.getsource(fr.build_research_status))
for name, text in [("USD", USD_MACRO), ("EUR", EUR_MACRO), ("undated-on-top", UNDATED_TOP)]:
    bl = extract_macro_note_versions(text, source_file="USD_MACRO_NOTE.txt")
    expect(f"same latest note in both places: {name}",
           streamlit_app._macro_note_versions(bl)[0][0] is fr.order_macro_versions(bl)[0].block)

OPTS = [(sc, SCOPE_FILES[sc]["macro_note"]) for sc in streamlit_app.ALL_SCOPES
        if SCOPE_FILES[sc].get("macro_note")]
st.reset()
st.set_widget_value("mn_select", [i for i, (sc, _f) in enumerate(OPTS) if sc == "USD"][0])
st.set_widget_value("mn_view_mode", streamlit_app._MACRO_NOTE_VIEWS[0])
streamlit_app.tab_macro_notes({"scope": "USD", "view": "macro_note", "levels": [], "themes": [],
                               "time_window": "All"})
mn_calls = st.calls()
mn_md = "\n".join(str(c[2][0]) for c in mn_calls if c[1] == "markdown" and c[2])
mn_captions = [str(c[2][0]) for c in mn_calls if c[1] == "caption" and c[2]]
expect("Macro Notes tab, 'Latest note only': shows the note the panel dates",
       "USD-NEWEST-NOTE-BODY" in mn_md and "USD-OLDER-NOTE-BODY" not in mn_md)
expect("Macro Notes tab states the same date as the panel's Macro Note row",
       any("Latest note dated 4 Dec 2026 (As of)" in c for c in mn_captions)
       and rows(out)["Macro Note"][0] == "4 Dec 2026", str(mn_captions[:3]))
expect("every currency with a Macro Note file can be picked in the Macro Notes tab",
       {sc for sc, _f in OPTS} >= {"CAD", "CHF", "NOK", "SEK", "INR", "ZAR", "USD", "EUR"})


# ---------------------------------------------------------------------------
# 11. Refresh: all three core files, through the real loader
# ---------------------------------------------------------------------------
tab_src = (inspect.getsource(streamlit_app._trading_research_status)
           + inspect.getsource(streamlit_app._trading_week_file)
           + inspect.getsource(streamlit_app.tab_trading))
expect("the Trading page loads every file through the shared cached loader",
       "_load_file(" in tab_src and " load_file(" not in tab_src and "fetch_file" not in tab_src)
sidebar_src = inspect.getsource(streamlit_app.sidebar)
expect("'Refresh from GitHub' invalidates the disk cache and the in-memory cache",
       "invalidate_cache()" in sidebar_src and "st.cache_data.clear()" in sidebar_src)

_tmp = tempfile.mkdtemp()
_saved = (loaders.CACHE_DIR, loaders.fetch_file)
loaders.CACHE_DIR = __import__("pathlib").Path(_tmp)
SERVED = {"USD_TRADING.txt": USD_TRADING, "USD_MACRO_NOTE.txt": USD_MACRO, "USD_WEEK.txt": USD_WEEK}
FETCHES = []


def _fake_fetch(filename):
    FETCHES.append(filename)
    if filename not in SERVED:
        raise loaders.GitHubFetchError(f"not found (404): {filename}")
    return SERVED[filename]


loaders.fetch_file = _fake_fetch
streamlit_app._load_file = _REAL_LOAD_FILE
try:
    loaders.invalidate_cache()
    first = render("USD")
    expect("first run: the three core files are downloaded, once each, and LIVE WEEK is not",
           sorted(FETCHES) == ["USD_MACRO_NOTE.txt", "USD_TRADING.txt", "USD_WEEK.txt"], str(FETCHES))
    expect("first run: retrieval row reports three downloads",
           rows(first)["GitHub retrieval"][1] == GREEN + "Successful, 3 files"
           and rows(first)["Frozen WEEK"][1].startswith(GREEN + "Incorporated"), str(rows(first)))
    del FETCHES[:]
    second = render("USD")
    expect("second run inside the cache window: no network request at all", FETCHES == [], str(FETCHES))
    expect("... the retrieval row says the copies are cached, and research dates are unchanged",
           rows(second)["GitHub retrieval"][1] == GREEN + "3 cached"
           and rows(second)["Trading"] == rows(first)["Trading"]
           and rows(second)["Frozen WEEK"] == rows(first)["Frozen WEEK"], str(rows(second)["GitHub retrieval"]))
    # The clock is real in this section, so the value cannot be pinned: the
    # cell must be a Paris timestamp. That a cached copy reports its download
    # time, not the time of the run, is checked in tests/test_freshness.py.
    expect("... and the retrieval cell is a download timestamp",
           re.match(r"^\d{1,2} [A-Z][a-z]{2} \d{4}, \d{2}:\d{2}$", rows(second)["GitHub retrieval"][0])
           is not None, rows(second)["GitHub retrieval"][0])
    SERVED["USD_WEEK.txt"] = week_file("USD", "6 Dec 2026 to 12 Dec 2026", "29 Nov 2026 to 5 Dec 2026")
    loaders.invalidate_cache()
    st.cache_data.clear()
    third = render("USD")
    expect("after Refresh, inside the cache window: all three core files are downloaded again",
           sorted(FETCHES) == ["USD_MACRO_NOTE.txt", "USD_TRADING.txt", "USD_WEEK.txt"], str(FETCHES))
    expect("... and a WEEK finalized in the meantime is picked up and flagged",
           rows(third)["Frozen WEEK"] == ("6 Dec – 12 Dec 2026",
                                          ORANGE + "Newer research available · window ended today"),
           str(rows(third)["Frozen WEEK"]))
    del FETCHES[:]
    del SERVED["USD_MACRO_NOTE.txt"]

    def _down(filename):
        FETCHES.append(filename)
        raise loaders.GitHubFetchError(f"network error fetching {filename}: timeout")

    loaders.fetch_file = _down
    loaders.invalidate_cache()
    st.cache_data.clear()
    fourth = render("USD")
    expect("GitHub unreachable on refresh: the saved copies are shown and flagged as stale",
           rows(fourth)["GitHub retrieval"][1] == ORANGE + "3 stale cache (GitHub unavailable)"
           and rows(fourth)["Trading"][0] == "9 Dec 2026"
           and any("GitHub could not be reached for" in c for c in fourth["captions"]),
           str(rows(fourth)["GitHub retrieval"]))
finally:
    loaders.CACHE_DIR, loaders.fetch_file = _saved
    streamlit_app._load_file = _fake_load_file


print(f"\n{PASS} ok, {FAIL} fail")
sys.exit(0 if FAIL == 0 else 1)
