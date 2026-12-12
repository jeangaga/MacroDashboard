"""Presentation structure for Trading research text.

The Trading files are dense: an economic release tape is a run of paragraphs
that each open with a date, an analytical block is a run of paragraphs that
each open with a label ("Growth: ...", "Policy: ..."), and importance is
sometimes written as a flag ("****"). Rendered as plain paragraphs none of
that is visible. This module recognises the structure that is *explicitly
written* and marks it up:

* a paragraph that opens with a date  -> the date is set apart ("date chip"),
  and when the author wrote a title before a colon ("10 Nov Alpha October
  survey: ...") the title is set in bold on the same line, with the
  commentary directly below;
* a paragraph that opens with a label -> a small sub-heading (for the
  analytical labels listed in `core.config.TRADING_ANALYTICAL_LABELS`) or a
  bold lead-in;
* an importance flag that the file itself carries -> the same number of
  typographic stars.

It is a presentation layer and nothing else. It never summarises, never
reorders, never drops a word or a number, never invents a title, a year or an
importance rating, and never reads meaning into the text. Whatever it does not
recognise with confidence is rendered exactly as before, by
`core.article.to_markdown`. The words of the output, in order, are the words
of the input (a test checks this against every published Trading file).

Pure functions, no Streamlit, no network. Output is Markdown only - no HTML.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from core.article import escape_inline, guard_prose_line, is_caps_heading, to_markdown
from core.config import (
    TRADING_ANALYTICAL_LABELS,
    TRADING_FORMAT,
    TRADING_LABEL_HEADING_MIN_BODY,
)

# --- dates -------------------------------------------------------------------
# Months are matched capitalised, as the files write them, so the modal verb
# "may" or the word "march" inside a sentence is never read as a month.
_MONTH = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?"
          r"|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
          r"(?![A-Za-z])")
_WEEKDAY = r"(?:Mon|Tue(?:s)?|Wed(?:nes)?|Thu(?:rs?)?|Fri|Sat(?:ur)?|Sun)(?:day)?(?![A-Za-z])"
_DAY = r"\d{1,2}"
_TO = r"\s*[–—/-]\s*"
_DATE_CORE = (
    r"(?:"
    r"{d}{to}{d}\s+{m}"                    # 2-5 Nov
    r"|{d}\s+{m}{to}{d}\s+{m}"             # 29 Nov-5 Dec
    r"|{d}\s+{m}"                          # 10 Nov
    r"|{m}\s+{d}(?:{to}{d})?(?![\d:.,%])"  # October 8
    r"|\d{{4}}-\d{{2}}-\d{{2}}"            # 2026-12-09
    r")"
).format(d=_DAY, m=_MONTH, to=_TO)
# A year is part of the date only when the file wrote one; none is ever added.
_YEAR = r"(?:,?\s+(?:19|20)\d{2}(?![\d:.%]))?"
_DATE = r"(?:%s,?\s+)?%s%s" % (_WEEKDAY, _DATE_CORE, _YEAR)

_LEAD_DATE_RE = re.compile(r"(?P<date>%s)(?![A-Za-z0-9])" % _DATE)
# A date that opens a sentence inside a tape paragraph.
_INNER_DATE_RE = re.compile(r"(?<=[.!?])(?P<ws>\s+)(?P<date>%s)(?=\s+[A-Za-z\[(])" % _DATE)
_TIME_RE = re.compile(r"\d{1,2}:\d{2}")

# --- importance flags ---------------------------------------------------------
# An importance flag is a run of asterisks standing on its own. "**bold**" is
# Markdown emphasis and never matches: the asterisks touch the word.
_FLAG_TOKEN_RE = re.compile(r"(?<!\S)(\*{1,4})(?!\S)")
_LEAD_FLAG_RE = re.compile(r"^(\*{1,4})\s+(?=\S)")
_FLAG_CELL_RE = re.compile(r"^(\*{1,4}(?:\s*/\s*\*{1,4})*)(?:\s+(\(.*\)))?$")
STAR = "★"

_MONTH_NUMBER = {m: i + 1 for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}
_DAY_MONTH_RE = re.compile(r"(\d{1,2})\s+(%s)" % _MONTH)
_MONTH_DAY_RE = re.compile(r"(%s)\s+(\d{1,2})" % _MONTH)
_ISO_RE = re.compile(r"\d{4}-(\d{2})-(\d{2})")

TITLE_MAX = 90          # an event title longer than this is a sentence
TABLE_HEADER_CELL_MAX = 48   # a longer first-row cell is a sentence, not a column name
TITLE_MAX_WORDS = 14
LABEL_MAX = 60
LABEL_MAX_WORDS = 7
FULL_LINE_LABEL_MAX = 90
FULL_LINE_LABEL_MAX_WORDS = 12


def stars(flag):
    """Typographic stars for an importance flag, one per asterisk.

    "***" -> three stars; "** / ***" -> "two / three". The count is the
    file's; nothing here chooses or changes a rating.
    """
    return re.sub(r"\*+", lambda m: STAR * len(m.group(0)), flag)


def _star_markup(flag):
    return ":orange[%s]" % stars(flag)


@dataclass
class Event:
    """One dated paragraph, split where the author split it."""
    date: str                 # the date exactly as written ("9-10 Dec", "Tuesday 8 Dec")
    title: str = ""           # text between the date and the colon, as written
    body: str = ""            # the commentary, as written
    flags: List[str] = field(default_factory=list)   # importance flags found, in order


def parse_leading_date(text):
    """(date as written, rest of the text) when `text` opens with a date.

    Recognised forms, all seen in the published files: "10 Nov", "2-5 Nov",
    "29 Nov-5 Dec", "7 December 2026", "October 8", "Tuesday 8 Dec",
    "2026-12-09". None otherwise.
    """
    m = _LEAD_DATE_RE.match(text or "")
    if not m:
        return None
    return m.group("date"), text[m.end():]


def _month_day(date):
    """(month, day) on which a date expression starts, or None. "29 Nov-5
    Dec" -> (11, 29); "2-5 Nov" -> (11, 2). No year is read or assumed."""
    m = _ISO_RE.search(date)
    if m:
        return int(m.group(1)), int(m.group(2))
    first_day = re.match(r"\D*(\d{1,2})", date)
    m = _DAY_MONTH_RE.search(date)
    if m and first_day:
        return _MONTH_NUMBER[m.group(2)[:3].lower()], int(first_day.group(1))
    m = _MONTH_DAY_RE.search(date)
    if m:
        return _MONTH_NUMBER[m.group(1)[:3].lower()], int(m.group(2))
    return None


def _not_earlier(later, earlier):
    """True when month/day `later` falls on or after `earlier`, reading a
    December-to-January step as moving forward. Either may be None."""
    if later is None or earlier is None:
        return False
    gap = (later[0] - earlier[0]) % 12
    if gap == 0:
        return later[1] >= earlier[1]
    return gap <= 6


def _structural_colon(text, limit):
    """Index of the first colon that separates a heading from its text: at
    bracket depth 0 and followed by a space or the end of the line (the colon
    of "16:57" is followed by a digit, so a time is never split). None if
    there is none within `limit` characters."""
    depth = 0
    for i, ch in enumerate(text):
        if i > limit:
            return None
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif ch == ":" and depth == 0 and (i + 1 == len(text) or text[i + 1].isspace()):
            return i
    return None


def _valid_title(title):
    """A title is a short phrase written as one: it opens with a capital or a
    figure ("Alpha October survey", "08:40 Paris"), with no sentence break, no
    list of clauses, no link, no markup. Anything else - "9 Nov reference:
    ..." - stays in the commentary, after the date."""
    if not title or len(title) > TITLE_MAX or len(title.split()) > TITLE_MAX_WORDS:
        return False
    if not (title[0].isupper() or title[0].isdigit()):
        return False
    if re.search(r"[.!?;]\s", title) or "http" in title.lower():
        return False
    return not any(ch in title for ch in "*`|")


def _take_flags(text):
    """(text without standalone flags, flags in order). A dash left dangling
    next to a removed flag ("Title - ****") goes with it."""
    flags = [m.group(1) for m in _FLAG_TOKEN_RE.finditer(text)]
    if not flags:
        return text, []
    cleaned = _FLAG_TOKEN_RE.sub(" ", text)
    cleaned = re.sub(r"\s+[–—-]\s*$", "", cleaned.rstrip())
    cleaned = re.sub(r"^\s*[–—-]\s+", "", cleaned)
    return re.sub(r"\s{2,}", " ", cleaned).strip(), flags


def parse_event(line):
    """An `Event` when `line` is a paragraph that opens with a date; else None.

    Three shapes, from the most to the least explicit:

      "10 Nov Alpha October survey: confidence -7 ..."   date, title, commentary
      "8 Dec: survey before the decision ..."           date, commentary
      "23 Oct flash composite 52.4 from 51.3 ..."       date, commentary

    A title is taken only when the author marked where it ends (a colon within
    the first 90 characters, or a short dashed line of its own such as
    "10 Nov - Alpha Business Survey - ***"). A line that is a row of figures
    ("4 Dec 2.3456", "1 Dec 9.1234 / 8.5678") is data, not an event, and is
    left alone. Later dates in the commentary are not split out.
    """
    lead = parse_leading_date(line)
    if lead is None:
        return None
    date, rest = lead
    rest = rest.strip()
    if not rest:
        return Event(date=date)
    if rest[0] == ":":
        return Event(date=date, body=rest[1:].strip())

    dashed = re.match(r"^[–—-]\s+", rest)
    if dashed:
        rest = rest[dashed.end():]
    elif rest[0] == ",":
        rest = rest[1:].lstrip()
    if not rest:
        return Event(date=date)
    if not (rest[0].isalpha() or rest[0] in "[(" or _TIME_RE.match(rest)
            or _LEAD_FLAG_RE.match(rest)):
        return None                     # "4 Dec 2.3456": a quote row

    cut = _structural_colon(rest, TITLE_MAX + 12)
    if cut is not None:
        title, flags = _take_flags(rest[:cut].strip())
        if not title and flags:
            return Event(date=date, body=rest[cut + 1:].strip(), flags=flags)
        if _valid_title(title):
            return Event(date=date, title=title, body=rest[cut + 1:].strip(), flags=flags)
        return Event(date=date, body=rest)

    # No colon. A short line of its own is a title when the author marked it
    # as one: a dash after the date, or an importance flag closing the line.
    title, flags = _take_flags(rest)
    if (dashed or flags) and title and title[-1] not in ".;,:" and _valid_title(title):
        return Event(date=date, title=title, flags=flags)
    if flags and not title:
        return Event(date=date, flags=flags)
    return Event(date=date, body=rest)


def _label_key(label):
    key = re.split(r"[(,]", label.lower())[0]
    return re.sub(r"\s+", " ", key).strip()


def is_analytical_label(label, vocabulary=None):
    """True when `label` is one of the configured analytical categories.

    "Labour", "Labor", "Fiscal/external", "Strategic FX (1-3m)", "Economist
    forecasts, 8 Dec" and "Policy outlook" all qualify: the comparison ignores
    case, a bracketed or comma-separated qualifier, anything after a slash,
    and up to two further words.
    """
    vocab = TRADING_ANALYTICAL_LABELS if vocabulary is None else vocabulary
    known = {v.lower() for v in vocab}
    key = _label_key(label)
    if not key:
        return False
    first = re.split(r"\s*(?:/|&|\band\b)\s*", key)[0].strip()
    for candidate in (key, first):
        if candidate in known:
            return True
    words = first.split()
    return any(" ".join(words[:n]) in known
               for n in (len(words) - 1, len(words) - 2) if n >= 1)


def split_label(line):
    """(label, text after it) when `line` opens with "Label: ..."; else None.

    The label must open the paragraph, start with a capital letter, run to a
    colon within 60 characters and be a phrase (at most seven words, no
    sentence break, no link). "growth" in the middle of a sentence, a time
    ("11:57: ..."), a URL and a date never qualify.
    """
    s = line or ""
    if len(s) < 3 or not s[0].isalpha() or not s[0].isupper():
        return None
    cut = _structural_colon(s, LABEL_MAX)
    max_words = LABEL_MAX_WORDS
    if cut is None and s.endswith(":") and len(s) <= FULL_LINE_LABEL_MAX:
        # A line that is nothing but a label may run longer ("Compressed
        # archive tape (publication dates, not survey periods):").
        cut = _structural_colon(s, FULL_LINE_LABEL_MAX)
        max_words = FULL_LINE_LABEL_MAX_WORDS
        if cut != len(s) - 1:
            return None
    if cut is None or cut < 2:
        return None
    label = s[:cut].rstrip()
    if len(label.split()) > max_words or "http" in label.lower():
        return None
    if re.search(r"[.!?;]\s", label) or any(ch in label for ch in "*`|"):
        return None
    if sum(ch.isalpha() for ch in label) < 2:
        return None
    return label, s[cut + 1:].strip()


def _chip(date):
    return "`%s`" % date.replace("`", "")


def _commentary(text, shorten_links=True, after=None):
    """Commentary as Markdown.

    `after` is the date the paragraph opens with. In such a tape paragraph a
    date that opens a later sentence is set apart like the leading one - but
    only when it does not go back in time, so "9 Dec decision ... . 8 Dec futures
    priced 95%" keeps its "8 Dec" as plain text: that is the vintage of a
    figure, not the next entry of the tape. The sentence stays where it is,
    in the same paragraph; nothing is split or moved.
    """
    if not text:
        return ""
    last = _month_day(after) if after else None
    if last is None:
        return guard_prose_line(escape_inline(text, shorten_links=shorten_links))
    out = []
    pos = 0
    for m in _INNER_DATE_RE.finditer(text):
        when = _month_day(m.group("date"))
        if not _not_earlier(when, last):
            continue
        last = when
        out.append(escape_inline(text[pos:m.start()], shorten_links=shorten_links))
        out.append(m.group("ws") + _chip(m.group("date")))
        pos = m.end()
    out.append(escape_inline(text[pos:], shorten_links=shorten_links))
    return guard_prose_line("".join(out))


def event_markdown(event, shorten_links=True):
    """One event as a single Markdown paragraph: the heading line (date,
    title, stars) and, after a line break, the commentary. An event the file
    gives no title to stays on one line - the date, then its text - so a
    tape of short dated lines stays as compact as it was written."""
    head = _chip(event.date)
    if event.title:
        head += " **%s**" % escape_inline(event.title, shorten_links=shorten_links)
    for flag in event.flags:
        head += " " + _star_markup(flag)
    body = _commentary(event.body, shorten_links, after=event.date)
    if not body:
        return head
    if not event.title and not event.flags:
        return head + " " + body
    return head + "  \n" + body


def _pipe_event(line, shorten_links):
    """A headerless row "9 Dec | **** | Event | commentary" -> event Markdown.

    Only when the first cell is a date and nothing else, and exactly one of
    the next two cells is an importance flag. The cells keep their order.
    """
    if " | " not in line:
        return None
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) < 3:
        return None
    lead = parse_leading_date(cells[0])
    if lead is None or lead[1].strip():
        return None
    flagged = [k for k in (1, 2) if k < len(cells) and _FLAG_CELL_RE.match(cells[k])]
    if len(flagged) != 1:
        return None
    head = _chip(lead[0])
    tail = ""
    title_done = False
    rest = []
    for k, cell in enumerate(cells[1:], start=1):
        m = _FLAG_CELL_RE.match(cell) if k in flagged else None
        if m:
            mark = _star_markup(m.group(1))
            if m.group(2):          # a note attached to the flag stays in place
                head += " %s %s" % (mark, escape_inline(m.group(2), shorten_links=shorten_links))
            else:
                tail += " " + mark
        elif not title_done:
            title_done = True
            if any(ch in cell for ch in "*`") or not cell:
                head += " " + escape_inline(cell, shorten_links=shorten_links)
            else:
                head += " **%s**" % escape_inline(cell, shorten_links=shorten_links)
        else:
            rest.append(escape_inline(cell, shorten_links=shorten_links))
    head += tail
    body = guard_prose_line(" \\| ".join(r for r in rest if r))
    return head + "  \n" + body if body else head


def qualified_caps_heading(line):
    """True for an ALL-CAPS heading that carries a lower-case qualifier in
    brackets: "SCOREBOARD (direction, with supporting evidence)". The part
    before the bracket must be a heading by the standard rule."""
    s = (line or "").strip()
    if len(s) > 110 or not s.endswith(")") or "(" not in s:
        return False
    head = s[:s.index("(")].strip()
    return bool(head) and is_caps_heading(head)


def _label_row(line, shorten_links):
    """A headerless two-cell row "Growth ~ | evidence ..." -> the first cell
    in bold, then the second. None for anything else."""
    if " | " not in line:
        return None
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    if len(cells) != 2 or not cells[0] or not cells[1]:
        return None
    label = cells[0]
    if len(label) > TABLE_HEADER_CELL_MAX or any(ch in label for ch in "*`") \
            or "http" in label.lower() or not label[0].isalpha():
        return None
    return "**%s** \u2014 %s" % (escape_inline(label, shorten_links=shorten_links),
                                  escape_inline(cells[1], shorten_links=shorten_links))


class TradingEnricher(object):
    """The hooks `core.article.to_markdown` calls for a Trading section.

    `events`: set dates apart and split out explicit titles.
    `labels`: mark paragraph-opening labels.
    `label_headings`: let an analytical label become a sub-heading.
    Each hook returns None to leave a line to the standard renderer.
    """

    def __init__(self, events=False, labels=False, label_headings=False,
                 vocabulary=None, heading_min_body=None, shorten_links=True):
        self.events = events
        self.labels = labels
        self.label_headings = label_headings
        self.vocabulary = vocabulary
        self.heading_min_body = (TRADING_LABEL_HEADING_MIN_BODY
                                 if heading_min_body is None else heading_min_body)
        self.shorten_links = shorten_links

    def _esc(self, text):
        return escape_inline(text, shorten_links=self.shorten_links)

    def accept_table(self, rows):
        """False when a run of `a | b` rows has no real header row - its first
        row is a sentence - so that it is not shown as a table whose first
        entry masquerades as the column names."""
        return all(len(c) <= TABLE_HEADER_CELL_MAX for c in rows[0])

    def paragraph(self, line):
        """("block", [markdown lines]) for a paragraph of its own, ("inline",
        markdown) for text that stays in the normal flow, or None."""
        text = line
        flag = None
        if (self.events or self.labels) and qualified_caps_heading(text):
            return "block", ["#### " + self._esc(text)]
        if self.events:
            m = _LEAD_FLAG_RE.match(text)
            if m and len(m.group(1)) >= 2:      # a lone "*" opens a bullet
                flag, text = m.group(1), text[m.end():]
            if flag is None:
                piped = _pipe_event(text, self.shorten_links)
                if piped is not None:
                    return "block", [piped]
            event = parse_event(text)
            if event is not None:
                if flag:
                    event.flags.insert(0, flag)
                return "block", [event_markdown(event, self.shorten_links)]
            if flag:
                return "inline", "%s %s" % (_star_markup(flag), guard_prose_line(self._esc(text)))
        if self.labels:
            row = _label_row(text, self.shorten_links)
            if row is not None:
                return "inline", row
            found = split_label(text)
            if found is not None:
                label, body = found
                known = is_analytical_label(label, self.vocabulary)
                if not body:
                    if known and self.label_headings:
                        return "block", ["##### " + self._esc(label)]
                    return None
                if known and self.label_headings and len(body) >= self.heading_min_body:
                    return "block", ["##### " + self._esc(label), "",
                                     guard_prose_line(self._esc(body))]
                return "inline", "**%s:** %s" % (self._esc(label), self._esc(body))
        return None

    def bullet(self, text):
        """Markdown for a list item's text, or None. The item stays an item:
        a leading flag becomes stars, a leading date is set apart, a leading
        label is set in bold. Every other character is as written."""
        rest = text
        mark = ""
        if self.events:
            m = _LEAD_FLAG_RE.match(rest)
            if m and (len(m.group(1)) >= 2 or parse_leading_date(rest[m.end():])):
                mark = _star_markup(m.group(1)) + " "
                rest = rest[m.end():]
            lead = parse_leading_date(rest)
            if lead is not None:
                date, after = lead
                first = after.lstrip()[:1]
                if not first or first in ":[(,–—-" or first.isalpha() \
                        or _TIME_RE.match(after.lstrip()):
                    return mark + _chip(date) + _commentary(
                        after, self.shorten_links, after=date).rstrip()
        if self.labels:
            found = split_label(rest)
            if found is not None and found[1]:
                return "%s**%s:** %s" % (mark, self._esc(found[0]), self._esc(found[1]))
        if mark:
            return mark + guard_prose_line(self._esc(rest))
        return None

    def cell(self, text):
        """Markdown for a table cell that holds an importance flag, or None."""
        if not self.events:
            return None
        m = _FLAG_CELL_RE.match((text or "").strip())
        if not m:
            return None
        out = _star_markup(m.group(1))
        if m.group(2):
            out += " " + self._esc(m.group(2))
        return out


def enricher_for(role):
    """The enricher configured for a Trading reading role, or None when that
    role is rendered by the standard article renderer alone."""
    policy = TRADING_FORMAT.get(role)
    if not policy or not any(policy.values()):
        return None
    return TradingEnricher(events=policy.get("events", False),
                           labels=policy.get("labels", False),
                           label_headings=policy.get("label_headings", False))


def trading_markdown(text, role):
    """A Trading section's text as Markdown, structured for its role.

    Same converter as every other page (`to_markdown`: tables, lists, links,
    escaping), plus the event / label / importance markup for the roles
    listed in `TRADING_FORMAT`. A role that is not listed gets the standard
    rendering, unchanged.
    """
    return to_markdown(text, enrich=enricher_for(role))


# --- content accounting --------------------------------------------------------
_LINK_RE = re.compile(r"\[([^\]]*)\]\(<([^>]*)>\)")
_STAR_MARKUP_RE = re.compile(r":orange\[([%s /]+)\]" % STAR)
_FENCE_LINE_RE = re.compile(r"^\s*```.*$", re.M)
_WORD_TOKEN_RE = re.compile(r"[^\W_]+", re.UNICODE)
_NUMBER_TOKEN_RE = re.compile(r"[+\-−]?\d[\d.,]*%?")


def _unmarked(markdown):
    """The rendered Markdown with the markup this app adds taken out again:
    a shortened link is put back as its address, the star colouring and code
    fences are removed."""
    text = _LINK_RE.sub(lambda m: m.group(2), markdown or "")
    text = _STAR_MARKUP_RE.sub(lambda m: m.group(1), text)
    return _FENCE_LINE_RE.sub("", text)


def word_tokens(text):
    """Every run of letters or digits, in order."""
    return _WORD_TOKEN_RE.findall(text or "")


def number_tokens(text):
    """Every number with its sign, decimals and percent sign, in order."""
    return _NUMBER_TOKEN_RE.findall(text or "")


def account(source, markdown):
    """Compare a source text with its rendering. Returns a list of problems,
    empty when the rendering holds exactly the source's words and numbers in
    the source's order and exactly as many importance marks.

    This is what "presentation only" means, made checkable: no word dropped,
    added, duplicated or moved; no figure, sign or decimal changed; no rating
    added or removed.
    """
    from core.article import strip_markers
    src = strip_markers(source or "")
    out = _unmarked(markdown)
    problems = []
    a, b = word_tokens(src), word_tokens(out)
    if a != b:
        k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        problems.append("words differ at token %d: source %r, rendered %r"
                        % (k, a[k:k + 6], b[k:k + 6]))
    a, b = number_tokens(src), number_tokens(out)
    if a != b:
        k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        problems.append("numbers differ at %d: source %r, rendered %r"
                        % (k, a[k:k + 5], b[k:k + 5]))
    # Runs of two to four: a lone "*" at the start of a line is a bullet.
    src_marks = sorted(len(m.group(1)) for m in _FLAG_TOKEN_RE.finditer(src)
                       if len(m.group(1)) >= 2)
    out_marks = sorted(
        [len(run) for run in re.findall("%s{2,}" % STAR, out)]
        + [len(m.group(1)) for m in _FLAG_TOKEN_RE.finditer(out.replace("\\*", "*"))
           if len(m.group(1)) >= 2])
    if src_marks != out_marks:
        problems.append("importance marks: source %r, rendered %r" % (src_marks, out_marks))
    return problems
