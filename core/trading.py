"""Parser for the per-currency Trading Brief files (`<CCY>_TRADING.txt`).

A Trading file is the current, operational reading of one currency: the
structural scenario, the 4-6 week impulse, the last few sessions, yesterday /
today, and what comes next. It is one rolling note, not an archive, and it is
deliberately separate from the WEEK parser in `core/parsers.py` -- nothing
here is used by, or changes, the existing research pages.

Shape seen in the live files (Dec 2026), which the parser tolerates rather
than requires:

    <<USD_TRADING_BEGIN>>
    USD -- MACRO TRADING DESK                     title
    Status: ...                                   header lines
    Initialized / last analytical update: ...
    PM FLASH                                      unlettered heading + text
    A. RESEARCH BASELINE & COVERAGE               lettered spine A..G
    B. MACRO SCENARIO -- 3-6 MONTHS
    C. MACRO IMPULSE -- ROLLING 4-6 WEEKS
    D. RECENT MARKET DYNAMICS -- 3-5 SESSIONS
    E. YESTERDAY / TODAY -- MARKET TAPE
    F. MARKET EXPECTATIONS, POSITIONING & TRADING THESIS
    G. FORWARD CATALYST MAP
    OPEN RESEARCH GAPS                            unlettered appendices
    METHODOLOGY FEEDBACK
    <<USD_TRADING_END>>

Files differ: some have no PM FLASH, section titles carry different suffixes,
the appendix names vary, and an early template (`SEK_MACROTRADING.txt`) uses
other section names altogether. So sections are classified by the words in
their title, never by letter or position, and anything unrecognised is kept
and shown under its own title. If no lettered section is found at all the
note is reported as unstructured and the page falls back to the full text.

Read-only and pure: no network, no Streamlit, no rewriting of content.
"""
from __future__ import annotations

import datetime as _dt
import re
from dataclasses import dataclass, field
from typing import List, Optional

from core.article import MARKER_LINE_RE, is_caps_heading, strip_markers

# Reading roles, in the order the Trading page presents them.
ROLE_FLASH = "flash"            # PM FLASH: the desk's own short read
ROLE_SCENARIO = "scenario"      # 1  Macro Scenario
ROLE_IMPULSE = "impulse"        # 2  Macro Impulse (4-6 weeks)
ROLE_RECENT = "recent"          # 3  Recent Developments (3-5 days)
ROLE_TODAY = "today"            # 4  Yesterday / Today
ROLE_AHEAD = "ahead"            # 5  Looking Ahead
ROLE_COMPRESSED = "compressed"  # 6  Compressed Week Note
ROLE_BASELINE = "baseline"      # reference: research baseline & coverage
ROLE_APPENDIX = "appendix"      # reference: open gaps, methodology, rules
ROLE_OTHER = "other"            # anything not recognised -- still shown

READING_ROLES = [ROLE_SCENARIO, ROLE_IMPULSE, ROLE_RECENT, ROLE_TODAY, ROLE_AHEAD]

ROLE_TITLES = {
    ROLE_FLASH: "PM Flash",
    ROLE_SCENARIO: "Macro Scenario",
    ROLE_IMPULSE: "Macro Impulse",
    ROLE_RECENT: "Recent Developments",
    ROLE_TODAY: "Yesterday / Today",
    ROLE_AHEAD: "Looking Ahead",
    ROLE_COMPRESSED: "Compressed Week Note",
}

# In-page anchors of the reading sections (the Trading page's section links).
# Fixed names, independent of the currency and of the section numbering, so a
# link always lands on the section of the brief that is on screen.
ROLE_ANCHORS = {
    ROLE_FLASH: "pm-flash",
    ROLE_SCENARIO: "macro-scenario",
    ROLE_IMPULSE: "macro-impulse",
    ROLE_RECENT: "recent-developments",
    ROLE_TODAY: "yesterday-today",
    ROLE_AHEAD: "looking-ahead",
}

# Title keywords -> role. First match wins, so the order matters: "MARKET
# EXPECTATIONS, POSITIONING & TRADING THESIS" must reach "ahead" before the
# generic "MARKET" of "RECENT MARKET DYNAMICS" is considered.
_ROLE_RULES = [
    (ROLE_COMPRESSED, ("COMPRESSED",)),
    (ROLE_FLASH, ("PM FLASH", "DESK FLASH")),
    (ROLE_BASELINE, ("RESEARCH BASELINE", "BASELINE & COVERAGE", "BASELINE AND COVERAGE")),
    (ROLE_SCENARIO, ("MACRO SCENARIO", "FUNDAMENTAL SCENARIO", "STRUCTURAL SCENARIO")),
    (ROLE_IMPULSE, ("MACRO IMPULSE", "IMPULSE")),
    (ROLE_TODAY, ("YESTERDAY", "TODAY")),
    (ROLE_AHEAD, ("EXPECTATIONS", "POSITIONING", "TRADING THESIS", "CATALYST",
                  "LOOKING AHEAD", "UPCOMING", "FORWARD", "OUTLOOK")),
    (ROLE_RECENT, ("RECENT", "MARKET DYNAMICS", "MARKET INTELLIGENCE", "LAST 3", "3-5", "3–5")),
    (ROLE_APPENDIX, ("RESEARCH GAPS", "OPEN GAPS", "METHODOLOGY", "MAINTENANCE RULES")),
]

# "B. MACRO SCENARIO -- 3-6 MONTHS", optionally written as a Markdown heading.
_LETTER_HEADER_RE = re.compile(r"^[ \t]*(?:#{1,4}[ \t]*)?([A-Z])\.[ \t]+(\S.*?)[ \t]*$")
_FIRST_WORD_RE = re.compile(r"[^\W\d_]+", re.UNICODE)

_MONTHS = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_DATE_RE = re.compile(r"\b(\d{1,2})\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})\b")
_ISO_DATE_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")

# Optional machine-readable header lines ("AS_OF: 2026-12-11 08:30"). No
# published file carries them yet: this is the proposed standard for future
# Trading notes, read when present and never required. core/freshness.py
# interprets the values; here they only need to stay header lines instead of
# being mistaken for ALL-CAPS section headings.
METADATA_KEYS = (
    "AS_OF", "TIMEZONE", "CATCHUP_THROUGH",
    "MACRO_NOTE_AS_OF", "MACRO_NOTE_VERSION",
    "WEEK_DATA_END", "WEEK_SOURCE_VERSION",
    "LIVE_WEEK_DATA_END", "LIVE_WEEK_SOURCE_VERSION",
    "RESEARCH_STATUS",
)
METADATA_LINE_RE = re.compile(
    r"^[ \t]*(%s)[ \t]*:[ \t]*(.*?)[ \t]*$" % "|".join(METADATA_KEYS))

# Header lines that carry the research date, most specific first. Each entry
# is (label shown to the reader, pattern); group 1 is the value as written.
_AS_OF_PATTERNS = [
    ("As of", re.compile(r"^\s*AS_OF\s*:\s*(.+)")),
    ("Last analytical update", re.compile(r"last\s+analytical\s+update\s*:\s*(.+)", re.I)),
    ("Updated", re.compile(r"\binitiali[sz]ed\s+and\s+updated\s*:\s*(.+)", re.I)),
    ("Updated", re.compile(r"\b(?:last\s+)?updated?\s*:\s*(.+)", re.I)),
    ("As of", re.compile(r"\bas[- ]of(?:\s+date)?\s*:\s*(.+)", re.I)),
    ("Initialized", re.compile(r"\binitiali[sz](?:ed|ation)\s*:\s*(.+)", re.I)),
]
_STATUS_RE = re.compile(r"^\s*status\s*:\s*(.+?)\s*$", re.I)


@dataclass
class TradingSection:
    letter: str          # "B", or "" for an unlettered section
    title: str           # title as written, without the letter
    header: str          # the full header line as written
    role: str
    body: str


@dataclass
class TradingNote:
    scope: str = ""
    source_file: str = ""
    title: str = ""                       # first line of the note, as written
    header_lines: List[str] = field(default_factory=list)   # lines under the title
    status: Optional[str] = None
    as_of: Optional[str] = None           # research date, as written in the file
    as_of_label: Optional[str] = None     # which header line it came from
    as_of_date: Optional[_dt.date] = None
    sections: List[TradingSection] = field(default_factory=list)
    structured: bool = False              # False -> page shows the full text
    text: str = ""                        # the note without wrapper markers

    def by_role(self, role):
        return [s for s in self.sections if s.role == role]


@dataclass
class HeaderSummary:
    """What stays visible above the brief; the full header is always kept."""
    horizon: str = ""                                  # the horizon line, as written
    caveats: List[str] = field(default_factory=list)   # reliability lines, as written


_TITLE_DASH_RE = re.compile(r"\s+[\u2013\u2014-]{1,2}\s+")
_HORIZON_LINE_RE = re.compile(
    r"^\s*(?:(?:structural|research|investment)\s+)?(?:horizons?|windows?)\s*:", re.I)
_CAVEAT_LINE_RE = re.compile(
    r"^\s*(?:limitations?|caveats?|research\s+completion|completion\s+gate)\s*:", re.I)
_CAVEAT_WORD_RE = re.compile(
    r"\b(?:provisional|incomplete|partial|gaps?|unverified|not\s+exhaustive|"
    r"not\s+certified|not\s+comprehensive)\b", re.I)


def heading_parts(title):
    """("MACRO SCENARIO", "3-6 MONTHS") for "MACRO SCENARIO -- 3-6 MONTHS".

    Split at the first spaced dash. The second part is "" when the title has
    none. Both parts are as written.
    """
    parts = _TITLE_DASH_RE.split(title or "", maxsplit=1)
    return parts[0].strip(), (parts[1].strip() if len(parts) > 1 else "")


def _title_words(text):
    return {w.upper() for w in re.findall(r"[^\W\d_]+", text or "", re.UNICODE)}


def section_subtitle(section):
    """What to print under a reading section's display title.

    The page titles a section by its role ("1. Macro Scenario"). Printing the
    source header under it ("B. MACRO SCENARIO -- 3-6 MONTHS") says the same
    thing twice, so only what the source header adds is returned: the part
    after the dash ("3-6 MONTHS") when the first part is the role title in
    other letters, the whole title when it says something else ("RECENT
    MARKET DYNAMICS -- 3-5 SESSIONS" under "Recent Developments"), and ""
    when it adds nothing. Never invented, never reworded.
    """
    title = (section.title or "").strip()
    main, extra = heading_parts(title)
    if _title_words(main) == _title_words(ROLE_TITLES.get(section.role, "")):
        return extra
    return title


def header_summary(note):
    """The header lines that stay visible above the brief.

    The research date is `note.as_of`. Next to it: the horizon line, and the
    lines in which the file itself states a limit on its reliability or
    completeness - a "Limitations:" / "Research completion:" line, or a
    "Status:" line that says provisional, partial, incomplete or gaps. A
    caveat is never hidden for the sake of a shorter header. Every header
    line, these included, is also shown verbatim in the metadata section.
    """
    out = HeaderSummary()
    for ln in note.header_lines:
        if not out.horizon and _HORIZON_LINE_RE.match(ln):
            out.horizon = ln
        elif _CAVEAT_LINE_RE.match(ln):
            out.caveats.append(ln)
        elif _STATUS_RE.match(ln) and _CAVEAT_WORD_RE.search(ln):
            out.caveats.append(ln)
    return out


def trading_filename(scope):
    """The Trading file for a scope. Existence is decided by GitHub, not here."""
    return "%s_TRADING.txt" % scope if scope else ""


def classify_title(title):
    """Reading role for a section title, by keyword. Unknown -> ROLE_OTHER."""
    t = (title or "").upper()
    for role, words in _ROLE_RULES:
        if any(w in t for w in words):
            return role
    return ROLE_OTHER


def _looks_like_section_title(title):
    """A lettered header's title opens with an ALL-CAPS word of 3+ letters.

    "MACRO SCENARIO -- 3-6 MONTHS" and "FORWARD CATALYST MAP -- Paris time"
    qualify; "Smith said the bank..." (a sentence that happens to follow an
    initial) does not.
    """
    m = _FIRST_WORD_RE.match(title or "")
    if not m:
        return False
    word = m.group(0)
    return len(word) >= 3 and word.upper() == word


def _first_block(text):
    """(block, remainder) -- the first <<..BEGIN>>..<<..END>> block of the file
    and whatever else the file holds, both without marker lines.

    Trading files are one rolling block. If a file ever carries more, the
    extra content is returned separately so the page can still show it.
    """
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    begin = end = None
    for i, ln in enumerate(lines):
        if MARKER_LINE_RE.match(ln):
            if "_BEGIN" in ln and begin is None:
                begin = i
            elif "_END" in ln and begin is not None:
                end = i
                break
    if begin is None:
        return strip_markers(text or ""), ""
    stop = end if end is not None else len(lines)
    block = "\n".join(lines[begin + 1:stop]).strip("\n")
    rest = "\n".join(lines[:begin] + lines[stop + 1:])
    return block, strip_markers(rest).strip()


def extract_as_of(lines):
    """(label, value, date) for the research date in the note's header lines.

    The value is returned as the author wrote it ("9 December 2026, 07:35 Paris
    desk cutoff"); `date` is the calendar date inside it when one can be read,
    else None. This is the date of the analysis -- never the time the file was
    downloaded.
    """
    for label, pattern in _AS_OF_PATTERNS:
        for ln in lines:
            m = pattern.search(ln)
            if not m:
                continue
            value = m.group(1).strip()
            # One header line can hold several statements; keep the first.
            cut = re.search(r"\.\s+(?=[A-Z])", value)
            if cut:
                value = value[:cut.start()]
            value = value.rstrip(" .;")
            if value:
                return label, value, parse_date(value)
    return None, None, None


def parse_date(text):
    """First "9 December 2026" / "9 Dec 2026" / "2026-12-09" date in `text`,
    or None. Whichever form appears first in the text wins."""
    found = []
    for m in _DATE_RE.finditer(text or ""):
        month = _MONTHS.get(m.group(2)[:3].lower())
        if not month:
            continue
        try:
            found.append((m.start(), _dt.date(int(m.group(3)), month, int(m.group(1)))))
            break
        except ValueError:
            continue
    for m in _ISO_DATE_RE.finditer(text or ""):
        try:
            found.append((m.start(), _dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))))
            break
        except ValueError:
            continue
    return min(found)[1] if found else None


def _split_caps_blocks(lines):
    """Split lines at ALL-CAPS heading lines -> [(heading or "", [body lines])]."""
    blocks = [("", [])]
    for ln in lines:
        if is_caps_heading(ln) and not METADATA_LINE_RE.match(ln):
            blocks.append((ln.strip(), []))
        else:
            blocks[-1][1].append(ln)
    return blocks


def _body(lines):
    return "\n".join(lines).strip("\n")


def parse_trading_note(text, *, scope="", source_file=""):
    """Parse a Trading file into a `TradingNote`. Never raises on odd input.

    Every non-marker line of the file ends up in exactly one place: the title,
    the header lines, or a section body. Nothing is dropped, summarised or
    reordered inside a section.
    """
    block, rest = _first_block(text)
    note = TradingNote(scope=scope, source_file=source_file, text=block)
    if not block.strip():
        return note

    lines = block.split("\n")

    # Lettered spine. Letters must ascend, which keeps an "A." or "C." inside
    # a later section's prose from being read as a new section.
    heads = []
    last = ""
    for i, ln in enumerate(lines):
        m = _LETTER_HEADER_RE.match(ln)
        if not m or len(ln.strip()) > 130:
            continue
        letter, title = m.group(1), m.group(2)
        if letter <= last or not _looks_like_section_title(title):
            continue
        heads.append((i, letter, title, ln.strip()))
        last = letter

    preamble = lines[:heads[0][0]] if heads else lines

    # Title = first non-empty line; header lines run to the first ALL-CAPS
    # heading (e.g. PM FLASH), which opens an unlettered section of its own.
    idx = next((i for i, ln in enumerate(preamble) if ln.strip()), None)
    pre_sections = []
    if idx is not None:
        note.title = preamble[idx].strip()
        blocks = _split_caps_blocks(preamble[idx + 1:])
        note.header_lines = [ln.strip() for ln in blocks[0][1] if ln.strip()]
        for heading, body_lines in blocks[1:]:
            pre_sections.append(TradingSection(
                letter="", title=heading, header=heading,
                role=classify_title(heading), body=_body(body_lines)))

    for ln in note.header_lines:
        m = _STATUS_RE.match(ln)
        if m:
            note.status = m.group(1)
            break
    note.as_of_label, note.as_of, note.as_of_date = extract_as_of(note.header_lines)

    if not heads:
        # No spine: the page renders `note.text` in full. Sections found in
        # the preamble are still exposed, but `structured` stays False.
        note.sections = pre_sections
        return note

    note.structured = True
    sections = list(pre_sections)
    for n, (i, letter, title, header) in enumerate(heads):
        stop = heads[n + 1][0] if n + 1 < len(heads) else len(lines)
        body_lines = lines[i + 1:stop]
        tail = []
        if n == len(heads) - 1:
            # Unlettered appendices after the last lettered section (OPEN
            # RESEARCH GAPS, METHODOLOGY FEEDBACK, ...MAINTENANCE RULES).
            cut = next((k for k, ln in enumerate(body_lines)
                        if is_caps_heading(ln)
                        and classify_title(ln) == ROLE_APPENDIX), None)
            if cut is not None:
                body_lines, tail = body_lines[:cut], body_lines[cut:]
        sections.append(TradingSection(
            letter=letter, title=title, header=header,
            role=classify_title(title), body=_body(body_lines)))
        if tail:
            current = None
            for ln in tail:
                if is_caps_heading(ln) and classify_title(ln) == ROLE_APPENDIX:
                    current = TradingSection(letter="", title=ln.strip(), header=ln.strip(),
                                             role=ROLE_APPENDIX, body="")
                    sections.append(current)
                else:
                    current.body = (current.body + "\n" + ln) if current.body else ln
            for s in sections:
                if s.role == ROLE_APPENDIX:
                    s.body = s.body.strip("\n")

    if rest:
        sections.append(TradingSection(
            letter="", title="Additional content in this file",
            header="Additional content in this file", role=ROLE_OTHER, body=rest))
    note.sections = sections
    return note
