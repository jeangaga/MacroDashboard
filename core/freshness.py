"""Research freshness and continuity for one scope.

Three research files are produced independently for a scope:

    <SCOPE>_TRADING.txt      current operational read      (on demand)
    <SCOPE>_MACRO_NOTE.txt   structural scenario           (periodic)
    <SCOPE>_WEEK.txt         finalized weekly archive      (weekly)

A Trading brief may predate the newest WEEK or Macro Note, so "the latest
research on GitHub" and "the research the Trading brief was built on" are
different questions. This module answers both, from what the files themselves
state, and keeps four kinds of date apart:

    research as-of date   when a note was produced or last updated
    coverage date         the last date the research covers (a WEEK's DATA
                          WINDOW end, a Trading note's stated catch-up)
    incorporation         whether Trading was built on a given version of a
                          source -- established only by a reference Trading
                          itself makes, never by one date preceding another
    retrieval time        when the dashboard downloaded the file; says
                          nothing about how recent the research is

`<SCOPE>_WEEK_LIVE_MACRO.txt` is an optional, rarely used source. It is
reported separately and can never worsen the status of the three files above.

Pure: no Streamlit, no network, no file access. Callers hand in what the
loader returned; `today` is always passed in, never read from the clock, so
every rule here can be tested with fixed dates.
"""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional

from core.article import is_caps_heading
from core.config import (
    CORE_RESEARCH_SOURCES,
    FRESHNESS_THRESHOLDS,
    RESEARCH_SOURCE_LABELS,
)
from core.parsers import block_data_window, extract_blocks, extract_macro_note_versions
from core.trading import METADATA_LINE_RE, ROLE_BASELINE, parse_trading_note
from utils.text import parse_release_date

KIND_TRADING = "trading"
KIND_MACRO = "macro_note"
KIND_WEEK = "frozen_week"
KIND_LIVE = "live_week"

# How a status reads at a glance. The renderer maps these to a small coloured
# dot; the words always carry the meaning on their own.
TONE_OK = "ok"
TONE_WARN = "warn"
TONE_ALERT = "alert"
TONE_NEUTRAL = "neutral"

# --- Status vocabulary ------------------------------------------------------

TRADING_CURRENT = "Current"
TRADING_AGING = "Aging"
TRADING_REFRESH = "Refresh recommended"

MACRO_RECENT = "Recent"
MACRO_AGING = "Aging"
MACRO_REVIEW = "Review recommended"

INC_INCORPORATED = "Incorporated"
INC_NEWER_RESEARCH = "Newer research available"
INC_NOT_YET = "Not yet incorporated"
INC_NEWER_COVERAGE = "Newer coverage available"
INC_UNVERIFIED = "Incorporation unverified"
INC_UNAVAILABLE = "Unavailable"

MSG_DATE_UNAVAILABLE = "Date unavailable"
MSG_NOT_CONFIGURED = "Not configured"
MSG_FILE_UNAVAILABLE = "File unavailable"
MSG_SOURCE_UNAVAILABLE = "Source unavailable"
MSG_INVALID_DATE = "Invalid research date"
MSG_EMPTY_FILE = "Empty file"
MSG_OPTIONAL_UNAVAILABLE = "Optional source not available"
MSG_NO_NEWER_LIVE = "No newer provisional window"

# Retrieval states (technical: how the copy on screen was obtained).
RET_GITHUB = "github"
RET_CACHE = "cache"
RET_STALE = "stale"
RET_MISSING = "missing"
RET_FAILED = "failed"
RET_EMPTY = "empty"
RET_NOT_CONFIGURED = "not_configured"
RET_NOT_REQUESTED = "not_requested"

RETRIEVAL_LABELS = {
    RET_GITHUB: "GitHub · Successful",
    RET_CACHE: "Local cache",
    RET_STALE: "Stale cache · GitHub unavailable",
    RET_MISSING: "File unavailable",
    RET_FAILED: "Retrieval failed",
    RET_EMPTY: "Empty file",
    RET_NOT_CONFIGURED: "Not configured",
    RET_NOT_REQUESTED: "Not requested",
}

LIMITATION_BUSINESS_DAYS = (
    "Business days are Monday to Friday; public holidays are not taken into "
    "account, in any currency."
)


# ---------------------------------------------------------------------------
# Time: Europe/Paris without a timezone database
# ---------------------------------------------------------------------------
# The app's timezone is Europe/Paris (core.config.APP_TIMEZONE). The local
# interpreter has no zoneinfo and no dependency may be added, so the EU rule
# is applied directly: summer time runs from 01:00 UTC on the last Sunday of
# March to 01:00 UTC on the last Sunday of October.

def _last_sunday(year, month):
    nxt = _dt.date(year + 1, 1, 1) if month == 12 else _dt.date(year, month + 1, 1)
    last = nxt - _dt.timedelta(days=1)
    return last - _dt.timedelta(days=(last.weekday() + 1) % 7)


def paris_utc_offset(utc):
    """Hours Paris is ahead of UTC at the naive UTC datetime `utc` (1 or 2)."""
    start = _dt.datetime.combine(_last_sunday(utc.year, 3), _dt.time(1, 0))
    end = _dt.datetime.combine(_last_sunday(utc.year, 10), _dt.time(1, 0))
    return 2 if start <= utc < end else 1


def to_paris(epoch_seconds):
    """Paris wall-clock time (naive datetime) for a POSIX timestamp."""
    utc = _dt.datetime(1970, 1, 1) + _dt.timedelta(seconds=float(epoch_seconds))
    return utc + _dt.timedelta(hours=paris_utc_offset(utc))


def paris_today(epoch_seconds):
    """Today's date in Paris at the given POSIX timestamp."""
    return to_paris(epoch_seconds).date()


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

_MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
               "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def fmt_date(d):
    """"5 Dec 2026". Locale-independent."""
    if d is None:
        return ""
    return "%d %s %d" % (d.day, _MONTH_ABBR[d.month - 1], d.year)


def fmt_stamp(epoch_seconds):
    """"12 Dec 2026, 08:42" in Paris time; "" when no time was recorded."""
    if not epoch_seconds:
        return ""
    t = to_paris(epoch_seconds)
    return "%s, %02d:%02d" % (fmt_date(t.date()), t.hour, t.minute)


def fmt_window(start, end):
    """"29 Nov – 5 Dec 2026" for a data window; the end date alone if
    the start could not be read."""
    if end is None:
        return ""
    if start is None:
        return "to %s" % fmt_date(end)
    if start.year == end.year:
        return "%d %s – %s" % (start.day, _MONTH_ABBR[start.month - 1], fmt_date(end))
    return "%s – %s" % (fmt_date(start), fmt_date(end))


def _plural(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


def _lower_first(text):
    return text[:1].lower() + text[1:] if text else text


# ---------------------------------------------------------------------------
# Reading dates written in prose
# ---------------------------------------------------------------------------

_MONTH_RE = (r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|"
             r"Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?")
_DMY_RE = re.compile(r"\b(\d{1,2})\s+" + _MONTH_RE + r"(?:,?\s+(\d{4}))?\b", re.I)
_MDY_RE = re.compile(r"\b" + _MONTH_RE + r"\s+(\d{1,2}),?\s+(\d{4})\b", re.I)
_ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_RANGE_RE = re.compile(
    r"\b(\d{1,2})(?:\s+" + _MONTH_RE + r")?(?:,?\s+(\d{4}))?"
    r"\s*(?:[-–—]|\bto\b)\s*"
    r"(\d{1,2})\s+" + _MONTH_RE + r"(?:,?\s+(\d{4}))?\b", re.I)

# A date written without its year ("29 Nov-5 Dec") takes the year that puts
# it on or just before the note that cites it. A source cannot postdate the
# note that read it by more than a few days of timezone and wording slack.
_YEAR_SLACK_DAYS = 7


def _month_number(name):
    return _MONTH_ABBR.index(name[:3].title()) + 1


def _make_date(year, month, day):
    try:
        return _dt.date(int(year), int(month), int(day))
    except (TypeError, ValueError):
        return None


def _infer_year(month, day, anchor):
    """The date `day month` nearest to, and not meaningfully after, `anchor`."""
    if anchor is None:
        return None
    limit = anchor + _dt.timedelta(days=_YEAR_SLACK_DAYS)
    for year in (anchor.year + 1, anchor.year, anchor.year - 1):
        d = _make_date(year, month, day)
        if d is not None and d <= limit:
            return d
    return None


def scan_dates(text, anchor=None):
    """Every date in `text`, in reading order -> [(position, date)].

    Understands "9 December 2026", "9 Dec 2026", "December 9, 2026" and
    "2026-12-09". A day and month with no year is read only when `anchor`
    (the date of the note making the statement) is given; without it the date
    is skipped rather than guessed.
    """
    found = []
    taken = []
    text = text or ""
    for m in _ISO_RE.finditer(text):
        d = _make_date(m.group(1), m.group(2), m.group(3))
        if d:
            found.append((m.start(), d))
            taken.append((m.start(), m.end()))
    for m in _MDY_RE.finditer(text):
        d = _make_date(m.group(3), _month_number(m.group(1)), m.group(2))
        if d:
            found.append((m.start(), d))
            taken.append((m.start(), m.end()))
    for m in _DMY_RE.finditer(text):
        if any(a <= m.start() < b for a, b in taken):
            continue
        month = _month_number(m.group(2))
        if m.group(3):
            d = _make_date(m.group(3), month, m.group(1))
        else:
            d = _infer_year(month, m.group(1), anchor)
        if d:
            found.append((m.start(), d))
    found.sort(key=lambda x: x[0])
    return found


def first_date(text, anchor=None):
    dates = scan_dates(text, anchor)
    return dates[0][1] if dates else None


def scan_ranges(text, anchor=None):
    """Date ranges in `text` -> [(position, start, end)].

    "29 Nov-5 Dec", "29 November-5 December 2026", "1-28 Nov", "4 Oct to 28
    Nov 2026". The end date carries the year (stated, or inferred from
    `anchor`); the start date is the nearest such date on or before the end.
    """
    out = []
    for m in _RANGE_RE.finditer(text or ""):
        d1, m1, y1, d2, m2, y2 = m.groups()
        month2 = _month_number(m2)
        month1 = _month_number(m1) if m1 else month2
        year = y2 or y1
        end = _make_date(year, month2, d2) if year else _infer_year(month2, d2, anchor)
        if end is None:
            continue
        start = _make_date(y1 or end.year, month1, d1)
        if start is not None and start > end and not y1:
            start = _make_date(end.year - 1, month1, d1)
        if start is None or start > end:
            continue
        out.append((m.start(), start, end))
    return out


# ---------------------------------------------------------------------------
# Ages and freshness classes
# ---------------------------------------------------------------------------

def business_days_elapsed(start, end):
    """Monday-Friday days after `start`, up to and including `end`.

    Friday -> Saturday or Sunday is 0, Friday -> Monday is 1. A note written
    on a Friday is therefore not older on Sunday than it was on Friday night.
    Public holidays are not known to the app and count as business days.
    """
    if start is None or end is None or end <= start:
        return 0
    days = (end - start).days
    weeks, rest = divmod(days, 7)
    n = weeks * 5
    for k in range(1, rest + 1):
        if (start + _dt.timedelta(days=weeks * 7 + k)).weekday() < 5:
            n += 1
    return n


def classify_trading_age(business_days, thresholds=None):
    t = thresholds or FRESHNESS_THRESHOLDS
    if business_days <= t["trading_current_max_business_days"]:
        return TRADING_CURRENT, TONE_OK
    if business_days <= t["trading_aging_max_business_days"]:
        return TRADING_AGING, TONE_WARN
    return TRADING_REFRESH, TONE_ALERT


def classify_macro_age(calendar_days, thresholds=None):
    t = thresholds or FRESHNESS_THRESHOLDS
    if calendar_days <= t["macro_note_recent_max_days"]:
        return MACRO_RECENT, TONE_OK
    if calendar_days <= t["macro_note_aging_max_days"]:
        return MACRO_AGING, TONE_WARN
    return MACRO_REVIEW, TONE_WARN


@dataclass
class Part:
    """One phrase of a status cell. `tone` None -> plain text, no indicator."""
    tone: Optional[str]
    text: str


def trading_freshness(as_of, today, catchup_through=None, thresholds=None):
    """(parts, basis_date, note) for a Trading brief.

    Aged in business days from the research date. If the note states a
    catch-up-through date that is materially older than its as-of date, the
    age is taken from the catch-up date and the status says so: a recent
    edit must not make older research coverage look current.
    """
    t = thresholds or FRESHNESS_THRESHOLDS
    if as_of is None:
        return [Part(TONE_NEUTRAL, "Age unknown")], None, ""
    if as_of > today:
        return [Part(TONE_WARN, MSG_INVALID_DATE)], None, (
            "The research date (%s) is after today (%s, Paris)."
            % (fmt_date(as_of), fmt_date(today)))
    basis = as_of
    note = ""
    lag = False
    if catchup_through is not None and catchup_through <= as_of:
        gap = business_days_elapsed(catchup_through, as_of)
        if gap >= t["catchup_gap_business_days"]:
            basis = catchup_through
            lag = True
            note = ("Dated %s but its stated catch-up runs only to %s (%s earlier): "
                    "aged from the catch-up date."
                    % (fmt_date(as_of), fmt_date(catchup_through), _plural(gap, "business day")))
    n = business_days_elapsed(basis, today)
    status, tone = classify_trading_age(n, t)
    if n == 0:
        age = "dated today" if basis == today else "no business day elapsed"
    else:
        age = "%s old" % _plural(n, "business day")
    if lag:
        text = "%s, catch-up through %s, %s" % (status, fmt_date(catchup_through), age)
    else:
        text = "%s, %s" % (status, age)
    return [Part(tone, text)], basis, note


def macro_freshness(date, today, thresholds=None):
    """Parts for a Macro Note: always the calendar age, plus its class. Age is
    not validity -- an older structural note can still be the right one."""
    if date is None:
        return [Part(TONE_NEUTRAL, "Age unknown")]
    if date > today:
        return [Part(TONE_WARN, MSG_INVALID_DATE)]
    n = (today - date).days
    status, tone = classify_macro_age(n, thresholds)
    age = "dated today" if n == 0 else "%s old" % _plural(n, "day")
    return [Part(tone, "%s, %s" % (status, age))]


def week_age_text(end, today):
    """Neutral wording: a frozen WEEK is not stale because the next one is
    not finalized yet."""
    if end is None:
        return ""
    if end > today:
        return ""
    n = (today - end).days
    return "window ended today" if n == 0 else "window ended %s ago" % _plural(n, "day")


# ---------------------------------------------------------------------------
# Files as loaded
# ---------------------------------------------------------------------------

@dataclass
class LayerFile:
    """One research file as the loader returned it (or did not)."""
    kind: str
    filename: str = ""
    text: str = ""
    source: str = ""             # loader's "github" | "cache" | "cache-stale"
    fetched_at: float = 0.0
    error: Optional[str] = None
    blob_sha: str = ""
    requested: bool = True       # False: optional file the reader did not ask for

    @property
    def has_text(self):
        return bool((self.text or "").strip())

    @property
    def state(self):
        if not self.filename:
            return RET_NOT_CONFIGURED
        if not self.requested:
            return RET_NOT_REQUESTED
        if not self.has_text:
            if self.error:
                return RET_MISSING if "404" in str(self.error) else RET_FAILED
            return RET_EMPTY
        if self.source == "github":
            return RET_GITHUB
        if self.source == "cache":
            return RET_CACHE
        return RET_STALE

    @property
    def state_label(self):
        if self.state == RET_STALE and self.error and "404" in str(self.error):
            return "Stale cache · no longer on GitHub"
        return RETRIEVAL_LABELS[self.state]

    @property
    def retrieved_text(self):
        return fmt_stamp(self.fetched_at) if self.has_text else ""


def layer_file(kind, filename, result=None, *, requested=True):
    """Build a `LayerFile` from a loader result (any object with the
    LoadResult attributes). `result` None means nothing was loaded."""
    if not filename or result is None:
        return LayerFile(kind=kind, filename=filename or "",
                         requested=requested and result is not None)
    return LayerFile(
        kind=kind, filename=filename,
        text=getattr(result, "text", "") or "",
        source=getattr(result, "source", "") or "",
        fetched_at=getattr(result, "fetched_at", 0.0) or 0.0,
        error=getattr(result, "error", None),
        blob_sha=getattr(result, "blob_sha", "") or "",
        requested=requested,
    )


# ---------------------------------------------------------------------------
# Trading: its own date, its catch-up, and the sources it cites
# ---------------------------------------------------------------------------

_HEX40_RE = re.compile(r"^[0-9a-f]{40}$")
_HEX_SHORT_RE = re.compile(r"^[0-9a-f]{7,39}$")
_BLOB_IN_TEXT_RE = re.compile(r"(?i)\b(?:blob|sha)\b\W{0,3}([0-9a-f]{40})\b")
_OTHER_FILE_RE = re.compile(r"[A-Za-z0-9_]+\.txt\b")
_MISSING_RE = re.compile(
    r"(?i)\b(404|absent|not\s+present|not\s+found|does\s+not\s+exist|"
    r"no\s+(?:\w+\s+){0,2}(?:note|file)\s+accessible)\b")
_LATEST_RE = re.compile(r"(?i)\b(latest|newest|as[- ]of\s+date)\b")
_CLAUSE_END_RE = re.compile(r";|\.(?=\s|$)")
_CATCHUP_LINE_RE = re.compile(r"(?i)^\s*(?:[-*•]\s*)?last\s+macro\s+catch-?up\s*:\s*(.+)$")
_THROUGH_RE = re.compile(r"(?i)\bthrough\b(.*)$")

SCHEME_BLOB = "git-blob"
SCHEME_DATE = "date"
SCHEME_OTHER = "other"


def classify_version_id(value):
    """(scheme, normalised id) for a source-version identifier.

    Identifiers are only ever compared within one scheme. A git blob id names
    a file's content and can be checked against the file on GitHub; a date
    can be checked against a research date; anything else (a commit id, a
    label, a hash of another kind) is reported and not compared.
    """
    v = (value or "").strip().strip(".,;")
    low = v.lower()
    for prefix in ("git-blob:", "blob:"):
        if low.startswith(prefix):
            rest = low[len(prefix):].strip()
            if _HEX40_RE.match(rest) or _HEX_SHORT_RE.match(rest):
                return SCHEME_BLOB, rest
            return SCHEME_OTHER, v
    if _HEX40_RE.match(low):
        # A bare 40-hex id may be a blob or a commit. It is used only to
        # confirm an exact match with the file's blob id, never to infer a
        # difference.
        return SCHEME_BLOB, low
    if _ISO_RE.fullmatch(v):
        return SCHEME_DATE, v
    return (SCHEME_OTHER, v) if v else ("", "")


@dataclass
class SourceRef:
    """What a Trading brief says about one of the sources it was built on."""
    kind: str
    origin: str                       # "metadata" (KEY: value) | "baseline" (section A)
    filename: str = ""
    version_id: str = ""              # as written
    version_scheme: str = ""
    cited_date: Optional[_dt.date] = None       # the block Trading names as latest
    cited_dates: List[_dt.date] = field(default_factory=list)
    window_start: Optional[_dt.date] = None
    reported_missing: bool = False
    text: str = ""                    # the statement as written, shortened


@dataclass
class TradingMeta:
    available: bool = False
    structured: bool = False
    as_of: Optional[_dt.date] = None
    as_of_text: str = ""              # as written
    as_of_label: str = ""
    catchup_through: Optional[_dt.date] = None
    catchup_text: str = ""            # as written
    research_status: str = ""         # RESEARCH_STATUS value, as written
    timezone: str = ""
    keys: Dict[str, str] = field(default_factory=dict)
    refs: Dict[str, SourceRef] = field(default_factory=dict)


def _shorten(text, limit=240):
    text = re.sub(r"\s+", " ", (text or "").strip())
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _ref_from_statement(kind, filename, statement, anchor):
    """Read one "FILE ... blob X; latest block D" statement. None if it
    carries nothing that identifies a version."""
    ref = SourceRef(kind=kind, origin="baseline", filename=filename,
                    text=_shorten("%s %s" % (filename, statement.strip(" :,"))))
    blob = _BLOB_IN_TEXT_RE.search(statement)
    if blob:
        ref.version_id = blob.group(1).lower()
        ref.version_scheme = SCHEME_BLOB
    elif _MISSING_RE.search(statement[:140]):
        ref.reported_missing = True
        return ref
    latest = _LATEST_RE.search(statement)
    if latest:
        rest = statement[latest.start():]
        if kind == KIND_MACRO:
            end = _CLAUSE_END_RE.search(rest)
            clause = rest[:end.start()] if end else rest
            ref.cited_dates = [d for _pos, d in scan_dates(clause, anchor)]
            if ref.cited_dates:
                ref.cited_date = ref.cited_dates[0]
        else:
            ranges = scan_ranges(rest, anchor)
            if ranges:
                _pos, ref.window_start, ref.cited_date = ranges[0]
            else:
                ref.cited_date = first_date(rest, anchor)
            if ref.cited_date:
                ref.cited_dates = [ref.cited_date]
    if not (ref.version_id or ref.cited_date):
        return None
    return ref


def _baseline_ref(kind, filename, lines, anchor):
    """Find the statement about `filename` in a Trading note's baseline
    section. Two layouts are in use:

        notes/USD_WEEK.txt blob 218d...; latest block 29 Nov-5 Dec; ...

        File: notes/BRL_WEEK.txt
        Latest saved data window: 29 November-5 December 2026
        GitHub blob: 48dd...
    """
    for i, ln in enumerate(lines):
        pos = ln.find(filename)
        if pos < 0:
            continue
        seg = ln[pos + len(filename):]
        nxt = _OTHER_FILE_RE.search(seg)
        if nxt:
            seg = seg[:nxt.start()]
        if not seg.strip(" .:;,-–—"):
            extra = []
            for follow in lines[i + 1:i + 9]:
                if not follow.strip() or is_caps_heading(follow) or _OTHER_FILE_RE.search(follow):
                    break
                extra.append(follow.strip().rstrip(".;"))
            seg = "; ".join(extra)
        ref = _ref_from_statement(kind, filename, seg, anchor)
        if ref is not None:
            return ref
    return None


def _metadata_ref(kind, filename, date_value, version_value):
    if not (date_value or version_value):
        return None
    ref = SourceRef(kind=kind, origin="metadata", filename=filename)
    bits = []
    if date_value:
        ref.cited_date = first_date(date_value)
        if ref.cited_date:
            ref.cited_dates = [ref.cited_date]
        bits.append(date_value)
    if version_value:
        ref.version_scheme, ref.version_id = classify_version_id(version_value)
        if ref.version_scheme == SCHEME_DATE and ref.cited_date is None:
            ref.cited_date = first_date(ref.version_id)
            ref.cited_dates = [ref.cited_date] if ref.cited_date else []
        bits.append(version_value)
    ref.text = _shorten(" / ".join(bits))
    return ref


def conventional_filename(scope, kind):
    """The file name a Trading note would cite for a source of this scope,
    whether or not the app has it configured."""
    return {
        KIND_MACRO: "%s_MACRO_NOTE.txt",
        KIND_WEEK: "%s_WEEK.txt",
        KIND_LIVE: "%s_WEEK_LIVE_MACRO.txt",
        KIND_TRADING: "%s_TRADING.txt",
    }[kind] % scope


def read_trading_metadata(note, scope):
    """`TradingMeta` for a parsed Trading note (`core.trading.TradingNote`).

    Dates come only from the note's header lines, its optional `KEY: value`
    metadata and its RESEARCH BASELINE section -- never from a date that
    happens to appear in the analysis.
    """
    meta = TradingMeta()
    if note is None or not (note.text or "").strip():
        return meta
    meta.available = True
    meta.structured = bool(note.structured)
    meta.as_of = note.as_of_date
    meta.as_of_text = note.as_of or ""
    meta.as_of_label = note.as_of_label or ""

    baseline_lines = []
    for s in note.by_role(ROLE_BASELINE):
        baseline_lines.extend((s.body or "").split("\n"))
    header_lines = list(note.header_lines or [])

    for ln in header_lines + baseline_lines:
        m = METADATA_LINE_RE.match(ln)
        if m and m.group(2) and m.group(1) not in meta.keys:
            meta.keys[m.group(1)] = m.group(2)
    meta.research_status = meta.keys.get("RESEARCH_STATUS", "")
    meta.timezone = meta.keys.get("TIMEZONE", "")

    # Catch-up coverage: the explicit key, else the labelled "Last macro
    # catch-up:" line of the baseline section. A "search date" is not coverage.
    if meta.keys.get("CATCHUP_THROUGH"):
        meta.catchup_text = meta.keys["CATCHUP_THROUGH"]
        meta.catchup_through = first_date(meta.catchup_text, meta.as_of)
    else:
        for ln in baseline_lines:
            m = _CATCHUP_LINE_RE.match(ln)
            if not m:
                continue
            value = m.group(1).strip()
            through = _THROUGH_RE.search(value)
            date = first_date(through.group(1), meta.as_of) if through else None
            if date is None:
                date = first_date(value, meta.as_of)
            if date is not None:
                meta.catchup_text = _shorten(value, 160)
                meta.catchup_through = date
            break

    keyed = {
        KIND_MACRO: ("MACRO_NOTE_AS_OF", "MACRO_NOTE_VERSION"),
        KIND_WEEK: ("WEEK_DATA_END", "WEEK_SOURCE_VERSION"),
        KIND_LIVE: ("LIVE_WEEK_DATA_END", "LIVE_WEEK_SOURCE_VERSION"),
    }
    for kind, (date_key, version_key) in keyed.items():
        filename = conventional_filename(scope, kind)
        ref = _metadata_ref(kind, filename, meta.keys.get(date_key), meta.keys.get(version_key))
        if ref is None:
            ref = _baseline_ref(kind, filename, baseline_lines, meta.as_of)
        if ref is not None:
            meta.refs[kind] = ref
    return meta


# ---------------------------------------------------------------------------
# Macro Note: which version is the latest, and what date it carries
# ---------------------------------------------------------------------------

_HEADER_SCAN_LINES = 14
_FIELD_RE = re.compile(r"^\s*([A-Za-z][A-Za-z /\-]{1,48}?)\s*:\s*(\S.*)$")

_LABEL_AS_OF = re.compile(r"(?i)^as[- ]of(?:\s+date)?$")
_LABEL_REFERENCE = re.compile(r"(?i)^(?:macro\s+)?reference\s+date$")
_LABEL_THROUGH = re.compile(
    r"(?i)^(?:updated\s+through|information\s+cut-?off|public[- ]tape\s+update|"
    r"public\s+market\s+tape\s+through|additional\s+information\s+cut-?off|"
    r"post-reference\s+developments)$")
_LABEL_LEGACY = re.compile(r"(?i)^(?:date|last\s+updated?|updated|research\s+date)$")
_LEGACY_AS_OF_ANYWHERE = re.compile(r"(?m)^\s*As of:\s*(.+?)\s*$")


def _clean_header_line(line):
    """A header line without Markdown dressing: '**As of:** 4 December 2026\\'
    -> 'As of: 4 December 2026'."""
    s = (line or "").strip()
    s = re.sub(r"^[#>\s]+", "", s)
    s = s.replace("*", "").replace("__", "")
    return s.rstrip("\\").strip()


@dataclass
class MacroVersion:
    index: int                              # position in the file (0 = top)
    block: object = None
    date: Optional[_dt.date] = None         # the version's research date
    date_label: str = ""                    # which statement it came from
    as_of: Optional[_dt.date] = None
    reference: Optional[_dt.date] = None
    through: Optional[_dt.date] = None
    legacy: Optional[_dt.date] = None
    fields: List[tuple] = field(default_factory=list)   # (label, value) as written
    window_label: str = ""
    window_start: Optional[_dt.date] = None
    window_end: Optional[_dt.date] = None

    @property
    def identity_dates(self):
        """Every date this version uses to name itself."""
        return {d for d in (self.date, self.as_of, self.reference, self.through,
                            self.legacy) if d is not None}


def macro_header_dates(text):
    """The dates a Macro Note version states about itself, from its opening
    lines. Returns a dict with as_of / reference / through / legacy dates,
    the label each was written under, and the (label, value) pairs found.

    Spellings seen in the published notes: "As of:", "As of date:",
    "**As of:** ...", "**As of: ...**", "AS OF:", "Reference date:", "Macro
    reference date:", "Updated through:", "Information cut-off:",
    "Public-tape update:", "Public market tape through:", "Post-reference
    developments: through ...", and the legacy "Date: 19 Jan 2026 (Paris)".
    Several statements may share a line, separated by "|".
    """
    out = {"as_of": None, "reference": None, "through": None, "legacy": None,
           "through_label": "", "legacy_label": "", "fields": []}
    seen = 0
    for raw in (text or "").split("\n"):
        if not raw.strip():
            continue
        seen += 1
        if seen > _HEADER_SCAN_LINES:
            break
        for piece in _clean_header_line(raw).split("|"):
            m = _FIELD_RE.match(piece.strip())
            if not m:
                continue
            label, value = m.group(1).strip(), m.group(2).strip()
            date = first_date(value)
            if date is None:
                continue
            if _LABEL_AS_OF.match(label):
                key = "as_of"
            elif _LABEL_REFERENCE.match(label):
                key = "reference"
            elif _LABEL_THROUGH.match(label):
                key = "through"
            elif _LABEL_LEGACY.match(label):
                key = "legacy"
            else:
                continue
            if out[key] is None:
                out[key] = date
                out["fields"].append((label, value))
                if key in ("through", "legacy"):
                    out[key + "_label"] = label
    return out


def describe_macro_version(block, index):
    """`MacroVersion` for one parsed version block.

    The research date is the latest of the note's own "as of" and
    "updated through / information cut-off" statements -- the date the note
    was produced or last brought up to. Failing those: its reference date,
    then a legacy "Date:" line, then the end of its data window. A version
    with none of these has no date, and none is invented for it.
    """
    text = getattr(block, "raw_text", "") or ""
    h = macro_header_dates(text)
    label = getattr(block, "data_window", None) or ""
    start = parse_release_date(getattr(block, "data_window_start", None))
    end = parse_release_date(getattr(block, "data_window_end", None))
    v = MacroVersion(index=index, block=block, as_of=h["as_of"], reference=h["reference"],
                     through=h["through"], legacy=h["legacy"], fields=h["fields"],
                     window_label=label, window_start=start, window_end=end)
    if v.as_of is None:
        # Older notes state "As of:" below the opening lines.
        m = _LEGACY_AS_OF_ANYWHERE.search(text)
        if m:
            v.as_of = parse_release_date(m.group(1))
            if v.as_of:
                v.fields.append(("As of", m.group(1)))
    if v.as_of is not None and (v.through is None or v.as_of >= v.through):
        v.date, v.date_label = v.as_of, "As of"
    elif v.through is not None:
        v.date, v.date_label = v.through, h["through_label"] or "Updated through"
    elif v.reference is not None:
        v.date, v.date_label = v.reference, "Reference date"
    elif v.legacy is not None:
        v.date, v.date_label = v.legacy, h["legacy_label"] or "Date"
    elif v.window_end is not None:
        v.date, v.date_label = v.window_end, "Data window end"
    else:
        # Last resort, and only for a note that states nothing about itself:
        # the span of the release dates inside it (as the Macro Notes tab has
        # always done). Costly on a long note, so not computed otherwise.
        _label, _start, inferred = block_data_window(block)
        if inferred is not None:
            v.window_end = inferred
            v.date, v.date_label = inferred, "Latest release date in the note"
    return v


def order_macro_versions(blocks):
    """Version blocks (in file order) -> `MacroVersion`s, newest first.

    Sorted by research date, then position in the file (the files are stored
    newest first, so the higher note wins a tie). Undated versions go last.
    This is the single ordering used by both the Macro Notes tab and the
    Research Status panel, so the two always name the same latest version.
    """
    versions = [describe_macro_version(b, i) for i, b in enumerate(blocks or [])]
    versions.sort(key=lambda v: (v.date or _dt.date.min, -v.index), reverse=True)
    return versions


def undated_above_latest(versions):
    """How many undated versions sit above the chosen latest one in the file.
    Non-zero means the ordering is uncertain: a note with no readable date
    may in fact be newer."""
    if not versions or versions[0].date is None:
        return 0
    return sum(1 for v in versions if v.date is None and v.index < versions[0].index)


# ---------------------------------------------------------------------------
# WEEK: the latest finalized data window
# ---------------------------------------------------------------------------

@dataclass
class WeekWindow:
    label: str
    start: Optional[_dt.date]
    end: Optional[_dt.date]
    index: int


def scope_blocks(blocks, scope=""):
    """The blocks that belong to `scope`. A WEEK file can hold a block filed
    under another currency's markers; it is never read as this scope's
    research. If no block carries the scope, only blocks filed under no scope
    at all are kept -- never another currency's."""
    blocks = list(blocks or [])
    if not scope:
        return blocks
    own = [b for b in blocks if getattr(b, "region", "") == scope]
    return own or [b for b in blocks if not getattr(b, "region", "")]


def foreign_block_scopes(blocks, scope=""):
    """Other scopes whose blocks sit in this scope's file (sorted, unique)."""
    blocks = list(blocks or [])
    if not scope:
        return []
    return sorted({getattr(b, "region", "") for b in blocks
                   if getattr(b, "region", "") not in ("", scope)})


def week_windows(blocks, scope=""):
    """(windows with a readable end date, count of unreadable windows) for
    the scope's blocks. Only a declared DATA WINDOW counts; nothing is
    inferred from release dates here."""
    scoped = scope_blocks(blocks, scope)
    out, unreadable = [], 0
    for i, b in enumerate(scoped):
        label = getattr(b, "data_window", None)
        if not label:
            continue
        end = parse_release_date(getattr(b, "data_window_end", None))
        start = parse_release_date(getattr(b, "data_window_start", None))
        if end is None:
            unreadable += 1
            continue
        out.append(WeekWindow(label=label, start=start, end=end, index=i))
    return out, unreadable


def latest_week_window(blocks, scope=""):
    """(latest window or None, unreadable count). Latest = furthest end date,
    wherever the block sits in the file."""
    windows, unreadable = week_windows(blocks, scope)
    if not windows:
        return None, unreadable
    best = max(windows, key=lambda w: (w.end, w.start or _dt.date.min, -w.index))
    return best, unreadable


# ---------------------------------------------------------------------------
# Incorporation
# ---------------------------------------------------------------------------

@dataclass
class CurrentVersion:
    """The version of a source that is on GitHub now."""
    available: bool = False
    blob_sha: str = ""
    date: Optional[_dt.date] = None                 # MN research date / WEEK window end
    identity_dates: set = field(default_factory=set)
    noun: str = "version"                           # "note" | "window"


@dataclass
class Incorporation:
    status: str
    tone: str
    evidence: str            # the full reasoning, for the details section
    summary: str = ""        # one short sentence, for the panel's attention line


def assess_incorporation(ref, current, trading):
    """Was the current version of a source used by the Trading brief?

    Decided only by what Trading says about its sources:

    1. it cites the exact file (git blob id equal to the file on GitHub);
    2. it names the block it used (a WEEK window end, a Macro Note date) and
       that block is still the latest -- even if the file has since changed;
    3. it names an older block than the latest one -> newer research exists;
    4. it says the file was not there -> not yet incorporated;
    5. it says nothing about the source -> unverified, or "newer coverage" if
       the source demonstrably runs past Trading's stated catch-up.

    A source dated before the Trading note is never, on that ground alone,
    reported as incorporated.
    """
    if not current.available:
        return Incorporation(INC_UNAVAILABLE, TONE_NEUTRAL,
                             "The source file is missing or could not be read.")
    if ref is None:
        ct = trading.catchup_through if trading else None
        if ct is not None and current.date is not None and current.date > ct:
            return Incorporation(
                INC_NEWER_COVERAGE, TONE_WARN,
                "This source runs to %s; Trading documents catch-up through %s and does "
                "not say which version of the file it used."
                % (fmt_date(current.date), fmt_date(ct)),
                "It runs to %s, past Trading's documented catch-up (%s)."
                % (fmt_date(current.date), fmt_date(ct)))
        return Incorporation(
            INC_UNVERIFIED, TONE_NEUTRAL,
            "Trading does not state which version of this file it used. A research "
            "date earlier than Trading's is not evidence that it was used.")
    if ref.reported_missing:
        return Incorporation(
            INC_NOT_YET, TONE_WARN,
            "Trading records that the file was not available when it was written "
            "(“%s”). It is published now." % ref.text,
            "Trading was written before this file was available.")

    same_file = None            # True / False / None = cannot be compared
    if ref.version_id and ref.version_scheme == SCHEME_BLOB and current.blob_sha:
        same_file = current.blob_sha.startswith(ref.version_id)
    short = ref.version_id[:7] if ref.version_scheme == SCHEME_BLOB else ref.version_id
    if same_file:
        return Incorporation(
            INC_INCORPORATED, TONE_OK,
            "Trading cites this exact file version (git blob %s)." % short)

    cited = ref.cited_date
    if cited is not None and current.date is not None:
        changed = (" The file has changed since Trading read it; its latest %s has not."
                   % current.noun) if same_file is False else ""
        if cited in current.identity_dates:
            return Incorporation(
                INC_INCORPORATED, TONE_OK,
                "Trading cites the %s dated %s, which is still the latest.%s"
                % (current.noun, fmt_date(cited), changed))
        newest_cited = max(ref.cited_dates or [cited])
        if current.date > newest_cited:
            return Incorporation(
                INC_NEWER_RESEARCH, TONE_WARN,
                "Trading cites the %s dated %s; the latest is now dated %s."
                % (current.noun, fmt_date(cited), fmt_date(current.date)),
                "Trading cites %s; the latest is %s."
                % (fmt_date(cited), fmt_date(current.date)))
        return Incorporation(
            INC_UNVERIFIED, TONE_NEUTRAL,
            "Trading cites a %s dated %s, which does not match the latest one on GitHub "
            "(%s). The two cannot be reconciled from the files."
            % (current.noun, fmt_date(cited), fmt_date(current.date)))

    if same_file is False:
        return Incorporation(
            INC_UNVERIFIED, TONE_NEUTRAL,
            "The identifier Trading cites (%s) does not match the current file, and "
            "Trading gives no date for the %s it used, so what changed is not known."
            % (short, current.noun))
    if ref.version_id:
        return Incorporation(
            INC_UNVERIFIED, TONE_NEUTRAL,
            "Trading cites version “%s”, an identifier that cannot be compared "
            "with the file on GitHub." % _shorten(ref.version_id, 60))
    return Incorporation(
        INC_UNVERIFIED, TONE_NEUTRAL,
        "Trading mentions this file but gives no version or date that can be checked.")


# ---------------------------------------------------------------------------
# The Research Status model
# ---------------------------------------------------------------------------

@dataclass
class Row:
    key: str
    label: str
    date_text: str
    parts: List[Part] = field(default_factory=list)


@dataclass
class LayerDetail:
    kind: str
    label: str
    filename: str = ""
    state_label: str = ""
    retrieved_text: str = ""
    version_short: str = ""
    lines: List[str] = field(default_factory=list)      # plain text, file content unescaped


@dataclass
class OptionalStatus:
    """LIVE WEEK. Never feeds `rows` or `attention`."""
    label: str = RESEARCH_SOURCE_LABELS[KIND_LIVE]
    filename: str = ""
    configured: bool = False
    requested: bool = False
    available: bool = False
    newer: bool = False
    headline: str = ""
    lines: List[str] = field(default_factory=list)
    detail: Optional[LayerDetail] = None


@dataclass
class ResearchStatus:
    scope: str
    today: _dt.date
    rows: List[Row] = field(default_factory=list)
    attention: List[str] = field(default_factory=list)
    details: List[LayerDetail] = field(default_factory=list)
    optional: OptionalStatus = field(default_factory=OptionalStatus)
    limitations: List[str] = field(default_factory=list)
    incorporation: Dict[str, Incorporation] = field(default_factory=dict)
    core_available: Dict[str, bool] = field(default_factory=dict)
    trading: TradingMeta = field(default_factory=TradingMeta)
    macro_latest: Optional[MacroVersion] = None
    week_latest: Optional[WeekWindow] = None

    @property
    def core_complete(self):
        """All three essential layers are present. LIVE WEEK is not one."""
        return all(self.core_available.get(k) for k in CORE_RESEARCH_SOURCES)

    def row(self, key):
        return next((r for r in self.rows if r.key == key), None)


def _unavailable_part(f):
    """Status phrase for a core layer that has no usable file."""
    state = f.state
    if state == RET_NOT_CONFIGURED:
        return Part(TONE_NEUTRAL, MSG_NOT_CONFIGURED)
    if state == RET_MISSING:
        return Part(TONE_NEUTRAL, MSG_FILE_UNAVAILABLE)
    if state == RET_EMPTY:
        return Part(TONE_WARN, MSG_EMPTY_FILE)
    return Part(TONE_ALERT, MSG_SOURCE_UNAVAILABLE)


def _detail(f, label):
    return LayerDetail(
        kind=f.kind, label=label, filename=f.filename, state_label=f.state_label,
        retrieved_text=f.retrieved_text,
        version_short=f.blob_sha[:7] if (f.has_text and f.blob_sha) else "")


def summarize_retrieval(files):
    """(date_text, parts) for the three core files' retrieval.

    The time shown is the oldest download among the copies on screen, so the
    row can never make a stale copy look freshly fetched. Files that are not
    configured are left out; a file GitHub does not have is reported as
    unavailable, which is not a retrieval failure.
    """
    counts = {}
    stamps = []
    for f in files:
        state = f.state
        if state == RET_NOT_CONFIGURED:
            continue
        counts[state] = counts.get(state, 0) + 1
        if f.has_text and f.fetched_at:
            stamps.append(f.fetched_at)
    date_text = fmt_stamp(min(stamps)) if stamps else "—"
    loaded = sum(counts.get(s, 0) for s in (RET_GITHUB, RET_CACHE, RET_STALE))
    if not counts:
        return date_text, [Part(TONE_NEUTRAL, "No file configured")]
    if counts.get(RET_GITHUB, 0) == loaded and loaded and len(counts) == 1:
        return date_text, [Part(TONE_OK, "Successful, %s" % _plural(loaded, "file"))]
    order = [(RET_GITHUB, "GitHub"), (RET_CACHE, "cached"), (RET_STALE, "stale cache"),
             (RET_FAILED, "retrieval failed"), (RET_EMPTY, "empty"),
             (RET_MISSING, "unavailable")]
    bits = ["%d %s" % (counts[s], word) for s, word in order if counts.get(s)]
    if counts.get(RET_FAILED):
        tone = TONE_ALERT
    elif counts.get(RET_STALE) or counts.get(RET_EMPTY):
        tone = TONE_WARN
    else:
        tone = TONE_OK if loaded else TONE_NEUTRAL
    text = " · ".join(bits)
    if counts.get(RET_STALE):
        text += " (GitHub unavailable)"
    return date_text, [Part(tone, text)]


def _live_status(scope, live, week_latest, trading, today):
    opt = OptionalStatus()
    if live is None or not live.filename:
        opt.headline = "%s: optional source, not configured for %s." % (opt.label, scope)
        return opt
    opt.configured = True
    opt.filename = live.filename
    if live.state == RET_NOT_REQUESTED:
        opt.headline = ("%s (%s): optional source, not loaded." % (opt.label, live.filename))
        return opt
    opt.requested = True
    opt.detail = _detail(live, opt.label)
    window = None
    if live.has_text:
        blocks = extract_blocks(live.text, source_file=live.filename)
        window, _unreadable = latest_week_window(blocks, scope)
    if window is None:
        why = {
            RET_MISSING: "the file is not on GitHub",
            RET_FAILED: "the file could not be retrieved",
            RET_EMPTY: "the file is empty",
        }.get(live.state, "the file has no readable data window")
        opt.headline = "%s: %s (%s)." % (opt.label, MSG_OPTIONAL_UNAVAILABLE, why)
        return opt
    opt.available = True
    frozen_end = week_latest.end if week_latest else None
    span = fmt_window(window.start, window.end)
    if frozen_end is None:
        opt.headline = "%s: provisional window %s." % (opt.label, span)
    elif window.end > frozen_end:
        opt.newer = True
        opt.headline = ("%s: provisional window %s, %s beyond the frozen WEEK."
                        % (opt.label, span, _plural((window.end - frozen_end).days, "day")))
    else:
        opt.headline = "%s: %s (its latest window ends %s)." % (
            opt.label, MSG_NO_NEWER_LIVE, fmt_date(window.end))
    ref = trading.refs.get(KIND_LIVE) if trading and trading.available else None
    if ref is not None:
        cur = CurrentVersion(available=True, blob_sha=live.blob_sha, date=window.end,
                             identity_dates={window.end}, noun="window")
        inc = assess_incorporation(ref, cur, trading)
        opt.lines.append("In Trading: %s. %s" % (inc.status, inc.evidence))
    else:
        opt.lines.append("Trading does not cite LIVE WEEK. It is not required to.")
    return opt


def build_research_status(scope, files, today, *, thresholds=None, week_blocks=None,
                          trading_note=None):
    """Assemble the Research Status for one scope.

    `files` maps a source kind ("trading", "macro_note", "frozen_week" and
    optionally "live_week") to a `LayerFile`. `today` is the current date in
    Paris. `week_blocks` and `trading_note` may carry the WEEK file's blocks
    and the Trading note as already parsed by the caller, so no file is
    parsed twice in one run.
    """
    t = thresholds or FRESHNESS_THRESHOLDS
    trading_f = files.get(KIND_TRADING) or LayerFile(KIND_TRADING)
    macro_f = files.get(KIND_MACRO) or LayerFile(KIND_MACRO)
    week_f = files.get(KIND_WEEK) or LayerFile(KIND_WEEK)
    live_f = files.get(KIND_LIVE)

    status = ResearchStatus(scope=scope, today=today)
    labels = RESEARCH_SOURCE_LABELS
    dash = "—"

    # --- Trading -----------------------------------------------------------
    meta = TradingMeta()
    if trading_f.has_text:
        note = trading_note
        if note is None:
            note = parse_trading_note(trading_f.text, scope=scope,
                                      source_file=trading_f.filename)
        meta = read_trading_metadata(note, scope)
    status.trading = meta
    status.core_available[KIND_TRADING] = meta.available
    d = _detail(trading_f, labels[KIND_TRADING])
    if meta.available:
        parts, _basis, lag_note = trading_freshness(meta.as_of, today, meta.catchup_through, t)
        date_text = fmt_date(meta.as_of) if meta.as_of else MSG_DATE_UNAVAILABLE
        status.rows.append(Row(KIND_TRADING, labels[KIND_TRADING], date_text, parts))
        if meta.as_of_text:
            d.lines.append("Research date as written: %s: %s"
                           % (meta.as_of_label or "As of", meta.as_of_text))
            if meta.as_of is None:
                d.lines.append("No calendar date could be read from that statement.")
        else:
            d.lines.append("The file states no research date in its header.")
        if meta.catchup_through:
            d.lines.append("Catch-up through %s, as written: %s"
                           % (fmt_date(meta.catchup_through), meta.catchup_text))
        else:
            d.lines.append("Catch-up-through date: not stated in the file.")
        if lag_note:
            d.lines.append(lag_note)
        if meta.research_status:
            d.lines.append("Research status as written: %s" % meta.research_status)
        if parts and parts[0].text.startswith(TRADING_REFRESH):
            status.attention.append("Trading: %s." % _lower_first(parts[0].text))
        elif parts and parts[0].text == MSG_INVALID_DATE:
            status.attention.append("Trading: its research date is in the future.")
    else:
        part = _unavailable_part(trading_f)
        if trading_f.has_text:
            part = Part(TONE_WARN, MSG_EMPTY_FILE)      # wrapper markers and nothing else
        status.rows.append(Row(KIND_TRADING, labels[KIND_TRADING], dash, [part]))
    status.details.append(d)

    # --- Macro Note --------------------------------------------------------
    d = _detail(macro_f, labels[KIND_MACRO])
    latest = None
    if macro_f.has_text:
        versions = order_macro_versions(
            extract_macro_note_versions(macro_f.text, source_file=macro_f.filename))
        latest = versions[0] if versions else None
    status.macro_latest = latest
    status.core_available[KIND_MACRO] = latest is not None
    if latest is not None:
        parts = macro_freshness(latest.date, today, t)
        if latest.date is not None:
            date_text = fmt_date(latest.date)
            d.lines.append("Latest version: note %d of %d in the file, dated by “%s”."
                           % (latest.index + 1, len(versions), latest.date_label))
        else:
            date_text = MSG_DATE_UNAVAILABLE
            d.lines.append("The latest version states no date that could be read; it is "
                           "taken as latest by its position in the file.")
        if latest.fields:
            d.lines.append("Dates as written: " + "; ".join(
                "%s: %s" % (lab, _shorten(val, 80)) for lab, val in latest.fields))
        hidden = undated_above_latest(versions)
        if hidden:
            status.limitations.append(
                "Macro Note: %s above the latest dated note in the file; "
                "the ordering uses dated notes only." % (
                    "1 version has no readable date and sits"
                    if hidden == 1 else "%d versions have no readable date and sit" % hidden))
        cur = CurrentVersion(available=True, blob_sha=macro_f.blob_sha, date=latest.date,
                             identity_dates=latest.identity_dates, noun="note")
        if meta.available:
            inc = assess_incorporation(meta.refs.get(KIND_MACRO), cur, meta)
            status.incorporation[KIND_MACRO] = inc
            parts = parts + [Part(inc.tone, inc.status)]
        status.rows.append(Row(KIND_MACRO, labels[KIND_MACRO], date_text, parts))
        if parts and parts[0].text.startswith(MACRO_REVIEW):
            status.attention.append("Macro Note: %s." % _lower_first(parts[0].text))
    else:
        part = _unavailable_part(macro_f)
        if macro_f.has_text:
            part = Part(TONE_WARN, "No note version could be read")
        status.rows.append(Row(KIND_MACRO, labels[KIND_MACRO], dash, [part]))
        if meta.available:
            status.incorporation[KIND_MACRO] = assess_incorporation(
                meta.refs.get(KIND_MACRO), CurrentVersion(available=False), meta)
    status.details.append(d)

    # --- Frozen WEEK -------------------------------------------------------
    d = _detail(week_f, labels[KIND_WEEK])
    window = None
    unreadable = 0
    if week_f.has_text:
        if week_blocks is None:
            week_blocks = extract_blocks(week_f.text, source_file=week_f.filename)
        window, unreadable = latest_week_window(week_blocks, scope)
    status.week_latest = window
    status.core_available[KIND_WEEK] = week_f.has_text
    if week_f.has_text:
        parts = []
        if window is not None:
            date_text = fmt_window(window.start, window.end)
            d.lines.append("Latest finalized DATA WINDOW, as written: %s" % window.label)
            cur = CurrentVersion(available=True, blob_sha=week_f.blob_sha, date=window.end,
                                 identity_dates={window.end}, noun="window")
        else:
            date_text = MSG_DATE_UNAVAILABLE
            d.lines.append("No DATA WINDOW with a readable end date was found in the file.")
            cur = CurrentVersion(available=True, blob_sha=week_f.blob_sha, noun="window")
        if meta.available:
            inc = assess_incorporation(meta.refs.get(KIND_WEEK), cur, meta)
            status.incorporation[KIND_WEEK] = inc
            parts.append(Part(inc.tone, inc.status))
        if window is not None and window.end > today:
            parts.append(Part(TONE_WARN, MSG_INVALID_DATE))
        elif window is not None:
            parts.append(Part(None if parts else TONE_NEUTRAL, week_age_text(window.end, today)))
        elif not parts:
            parts.append(Part(TONE_NEUTRAL, "Age unknown"))
        status.rows.append(Row(KIND_WEEK, labels[KIND_WEEK], date_text, parts))
        foreign = foreign_block_scopes(week_blocks, scope)
        if foreign:
            status.limitations.append(
                "Frozen WEEK: %s also holds research filed under %s; it is not read as %s "
                "research." % (week_f.filename, ", ".join(foreign), scope))
        if unreadable:
            status.limitations.append(
                "Frozen WEEK: %s could not be read and %s ignored when choosing the "
                "latest window." % (_plural(unreadable, "older data window"),
                                    "was" if unreadable == 1 else "were"))
        if (window is not None and meta.available and meta.catchup_through
                and meta.catchup_through > window.end):
            d.lines.append(
                "Trading's own catch-up runs to %s, past the end of this window. That is "
                "coverage of the same period by Trading's research, not use of this file."
                % fmt_date(meta.catchup_through))
    else:
        status.rows.append(Row(KIND_WEEK, labels[KIND_WEEK], dash, [_unavailable_part(week_f)]))
        if meta.available:
            status.incorporation[KIND_WEEK] = assess_incorporation(
                meta.refs.get(KIND_WEEK), CurrentVersion(available=False), meta)
    status.details.append(d)

    # --- Incorporation: evidence and attention ----------------------------
    for kind in (KIND_MACRO, KIND_WEEK):
        inc = status.incorporation.get(kind)
        if inc is None:
            continue
        detail = next(x for x in status.details if x.kind == kind)
        ref = meta.refs.get(kind)
        if ref is not None and ref.text and not ref.reported_missing:
            detail.lines.append("Trading cites (%s): %s" % (
                "metadata" if ref.origin == "metadata" else "research baseline", ref.text))
        detail.lines.append("In Trading: %s. %s" % (inc.status, inc.evidence))
        if inc.status in (INC_NEWER_RESEARCH, INC_NOT_YET, INC_NEWER_COVERAGE):
            status.attention.append("%s: %s. %s" % (labels[kind], _lower_first(inc.status),
                                                    inc.summary or inc.evidence))

    # --- Retrieval ---------------------------------------------------------
    core_files = [trading_f, macro_f, week_f]
    date_text, parts = summarize_retrieval(core_files)
    status.rows.append(Row("retrieval", "GitHub retrieval", date_text, parts))
    stale = [f.filename for f in core_files if f.state == RET_STALE]
    failed = [f.filename for f in core_files if f.state == RET_FAILED]
    if stale:
        status.attention.append(
            "GitHub could not be reached for %s: the last saved copy is shown."
            % ", ".join(stale))
    if failed:
        status.attention.append(
            "%s could not be retrieved and no saved copy exists." % ", ".join(failed))

    # --- Optional LIVE WEEK ------------------------------------------------
    status.optional = _live_status(scope, live_f, window, meta, today)

    status.limitations.append(LIMITATION_BUSINESS_DAYS)
    return status
