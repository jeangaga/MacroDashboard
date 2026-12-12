"""Research text -> safe Markdown ("article" rendering).

The research files are plain text with a light, inconsistent structure:
ALL-CAPS headings, `- ` bullets, `a | b | c` rows, whitespace-aligned tables,
bare URLs, importance flags (`****`) and long one-line paragraphs. Shown through
`st.code` they read like a log file; passed straight to `st.markdown` they are
mangled (`$120bn vs $119bn` becomes LaTeX, `~104.75 ... ~1.08` becomes
strikethrough, `****` swallows the text after it, consecutive lines fold into
one paragraph).

`to_markdown` converts that text into Markdown that renders as written:

* content is never summarised, reordered or dropped -- only markup is added or
  escaped, and the caller can always show the raw source next to it;
* nothing here emits HTML. The result is meant for `st.markdown` with its
  default `unsafe_allow_html=False`, so markup embedded in a research file is
  displayed as text and never executed.

Pure functions, no Streamlit import: unit-testable offline.
"""
from __future__ import annotations

import re
from urllib.parse import urlparse

# A structural wrapper marker on its own line: <<USD_TRADING_BEGIN>>,
# <<<EUR_WEEK_END>>>. Parser scaffolding, never research content.
MARKER_LINE_RE = re.compile(r"^[ \t]*<{2,3}[A-Z0-9_]+_(?:BEGIN|END)>{2,3}[ \t]*$")

# A standalone run of 2-4 asterisks is an importance flag, not emphasis.
_FLAG_RE = re.compile(r"(?<!\S)(\*{2,4})(?!\S)")
_URL_RE = re.compile(r"https?://[^\s<>\"']+")
_RULE_RE = re.compile(r"^[ \t]*([-=_*])\1{2,}[ \t]*$")
_BULLET_RE = re.compile(r"^(\s*)([-•–]|\*)\s+(\S.*)$")
_ORDERED_RE = re.compile(r"^(\s*)(\d{1,3})([.)])\s+(\S.*)$")
_NUMERIC_LEAD_RE = re.compile(r"^(\d+)([.)])(\s)")
_MD_HEADING_RE = re.compile(r"^\s*(#{1,6})\s+(\S.*)$")
_FENCE_RE = re.compile(r"^\s*(```|~~~)")
_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)+\|?\s*$")
_WORD_RE = re.compile(r"[^\W\d_]{3,}", re.UNICODE)

# A text line longer than this is a paragraph in its own right; shorter
# consecutive lines (metadata, "label: value" rows) stay together.
_PARAGRAPH_LEN = 240
_LABEL_LEN = 90


def strip_markers(text):
    """Drop <<STEM_BEGIN>> / <<STEM_END>> wrapper lines."""
    if not text:
        return ""
    lines = [ln for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
             if not MARKER_LINE_RE.match(ln)]
    return "\n".join(lines).strip("\n")


def is_caps_heading(line):
    """True for a short ALL-CAPS line used as a heading in the research files.

    "CENTRAL BANK TAPE", "PM FLASH", "D. RECENT MARKET DYNAMICS - 7-10 DECEMBER",
    "8-10 DEC [CATCH-UP] - ACTIVITY AND POLICY". Table rows, URLs, sentences and
    quote lines ("USD/JPY 160.75") are rejected. A wrong call only changes how
    a line is styled, never whether it is shown.
    """
    s = (line or "").strip()
    if not s or len(s) > 110:
        return False
    if s[-1] in ".,;":
        return False
    if "|" in s or "http" in s.lower() or re.search(r"\s{2,}", s):
        return False
    letters = [c for c in s if c.isalpha()]
    if len(letters) < 4 or any(c.islower() for c in letters):
        return False
    digits = sum(c.isdigit() for c in s)
    if digits > len(letters) * 0.5:
        return False
    words = _WORD_RE.findall(s)
    return bool(words) and (len(words) >= 2 or len(letters) >= 6)


def link_label(url):
    """Short display label for a source link: the site's domain."""
    try:
        host = urlparse(url).netloc
    except ValueError:
        host = ""
    host = host.split("@")[-1].split(":")[0]
    if host.lower().startswith("www."):
        host = host[4:]
    return host or "link"


def _escape_plain(text):
    """Escape the characters Markdown / Streamlit would otherwise interpret."""
    if not text:
        return text
    # `$...$` is LaTeX in st.markdown; `~...~` is strikethrough; `<x>` would be
    # read as an HTML tag and dropped; a backtick opens inline code.
    text = (text.replace("$", "\\$").replace("~", "\\~")
                .replace("<", "\\<").replace("`", "\\`"))
    return _FLAG_RE.sub(lambda m: "\\" + "\\".join(m.group(1)), text)


_LIST_ITEM_RE = re.compile(r"^\s*(?:[-*\u2022\u2013]\s+|\d{1,3}[.)]\s+)\S")
_LABEL_BAD_START_RE = re.compile(r"^\s*(?:[#>|`*\u2022\u2013-]|\d{1,3}[.)]\s)")


def promote_list_labels(text):
    """Bold a short stand-alone line that introduces a list.

    Notes label their lists with a bare line ("Regime", "Scoreboard",
    "Major Release Tape") and nothing marks it as a label, so it renders as
    one more paragraph. A line qualifies when it stands between blank lines
    (or opens the text), is at most 48 characters, carries no markup and no
    closing punctuation, and the next content line is a list item. The words
    are untouched; only "**" is added around them.
    """
    if not text:
        return text
    lines = text.split("\n")
    fenced = False
    for i, line in enumerate(lines):
        label = line.strip()
        if label.startswith("```"):
            fenced = not fenced
            continue
        if fenced:
            continue                    # preformatted text is left exactly as is
        if not label or len(label) > 48 or _LABEL_BAD_START_RE.match(line):
            continue
        if label[-1] in ".:;,!?" or "**" in label or "http" in label.lower():
            continue
        if i > 0 and lines[i - 1].strip():
            continue
        k = i + 1
        while k < len(lines) and not lines[k].strip():
            k += 1
        if k >= len(lines) or k > i + 2 or not _LIST_ITEM_RE.match(lines[k]):
            continue
        lead = line[:len(line) - len(line.lstrip())]
        lines[i] = "%s**%s**" % (lead, label)
        if k == i + 1:
            lines[i] += "\n"          # a list needs a blank line above it
    return "\n".join(lines)


_CODE_SPAN_RE = re.compile(r"(`+[^`\n]*`+)")


def escape_literals(text):
    """Escape only `$` and `~`, leaving every other character alone.

    For text that is already Markdown (the compressed week notes, the macro
    notes): its own headings, bold and bullets must keep working, but a pair
    of `$` would be typeset as LaTeX ("$105bn versus $108bn") and a pair of
    `~` struck through ("Growth: ~ ... Labor: ~").
    """
    if not text or ("$" not in text and "~" not in text):
        return text
    out = []
    fenced = False
    for line in text.split("\n"):
        if line.lstrip().startswith("```"):
            fenced = not fenced
            out.append(line)
            continue
        if fenced:
            out.append(line)        # code is shown verbatim; a backslash would print
            continue
        parts = _CODE_SPAN_RE.split(line)
        out.append("".join(
            part if k % 2 else part.replace("$", "\\$").replace("~", "\\~")
            for k, part in enumerate(parts)
        ))
    return "\n".join(out)


def escape_inline(text, *, shorten_links=True):
    """Escape one line of research text, turning bare URLs into links.

    With `shorten_links`, a URL is shown as its domain and links to the full
    address (the raw source view keeps the address in full).
    """
    if not text:
        return ""
    out = []
    pos = 0
    for m in _URL_RE.finditer(text):
        url = m.group(0)
        trail = ""
        while url and url[-1] in ".,;:!?)]'\"":
            # Keep a closing bracket that belongs to the URL itself.
            if url[-1] == ")" and url.count("(") >= url.count(")"):
                break
            trail = url[-1] + trail
            url = url[:-1]
        out.append(_escape_plain(text[pos:m.start()]))
        if url:
            label = link_label(url) if shorten_links else _escape_plain(url)
            out.append("[%s](<%s>)" % (label, url))
        out.append(_escape_plain(trail))
        pos = m.end()
    out.append(_escape_plain(text[pos:]))
    return "".join(out)


def _split_cells(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def _header_like(cells):
    """A table's first row is a header when most of its cells carry no digit.

    "Indicator | Four weeks ago | Previous | Latest" is a header;
    "CPI MM: 0,3% | Prior: 0,2% | Poll: 0,3%" is data and must not be promoted
    to one.
    """
    with_digit = sum(1 for c in cells if any(ch.isdigit() for ch in c))
    return with_digit * 2 < len(cells)


def _pipe_table(lines, i):
    """Rows of `a | b | c` at index i: a header-like row plus 1+ data rows,
    all with the same cell count. Returns (rows, next_index) or (None, i)."""
    rows = []
    j = i
    while j < len(lines):
        ln = lines[j]
        if "|" not in ln or not ln.strip():
            break
        cells = _split_cells(ln)
        if len(cells) < 2 or (rows and len(cells) != len(rows[0])):
            break
        rows.append(cells)
        j += 1
    if len(rows) < 2 or not _header_like(rows[0]):
        return None, i
    return rows, j


def _aligned_block(lines, i):
    """Whitespace-aligned columns at index i (3+ lines, 3+ cells, same count).

    Returns (rows, next_index, is_table). `is_table` is False when the first
    row is data rather than a header: the caller then keeps the block
    preformatted so the alignment survives.
    """
    rows = []
    j = i
    while j < len(lines):
        ln = lines[j].strip()
        if not ln or _BULLET_RE.match(lines[j]) or "|" in ln:
            break
        cells = re.split(r"\s{2,}", ln)
        if len(cells) < 3 or (rows and len(cells) != len(rows[0])):
            break
        rows.append(cells)
        j += 1
    if len(rows) < 3 or not any(any(ch.isdigit() for ch in "".join(r)) for r in rows[1:]):
        return None, i, False
    return rows, j, _header_like(rows[0])


def _is_numbered_title(lines, i, match):
    """True when the numbered line at `i` is a short title on its own.

    "1. Reuters Data" / "3. Comment - Economist Layer": short, no closing
    punctuation, no asterisks, and neither neighbour is another numbered line
    (which would make it a real list).
    """
    text = match.group(4).strip()
    if len(text) > 60 or text[-1] in ".;:,?!" or "*" in text or "http" in text.lower():
        return False
    for step in (-1, 1):
        k = i + step
        while 0 <= k < len(lines) and not lines[k].strip():
            k += step
        if 0 <= k < len(lines) and _ORDERED_RE.match(lines[k]):
            return False
    return True


def _guard(body):
    """Stop Markdown reading the start of a prose line as structure.

    A leading `>` (quote), `#` (heading), `+ ` (list), `2027. ` (numbered
    list) or `[TAG]: ` (link definition, which would make the whole line
    disappear) is escaped so the line prints as written.
    """
    if not body:
        return body
    if body[0] in ">#" or body.startswith("+ ") or re.match(r"\[[^\]]*\]:", body):
        body = "\\" + body
    return _NUMERIC_LEAD_RE.sub(r"\1\\\2\3", body)


# Public name for callers outside this module (core.event_format).
guard_prose_line = _guard


def _emit_table(rows, shorten_links, enrich=None):
    def cell(c):
        if enrich is not None:
            marked = enrich.cell(c)
            if marked is not None:
                return marked
        return escape_inline(c, shorten_links=shorten_links).replace("|", "\\|") or " "

    out = ["| " + " | ".join(cell(c) for c in rows[0]) + " |",
           "|" + "|".join(" --- " for _ in rows[0]) + "|"]
    for r in rows[1:]:
        out.append("| " + " | ".join(cell(c) for c in r) + " |")
    return out


def to_markdown(text, *, heading_level=4, min_heading_level=3, shorten_links=True,
                enrich=None):
    """Convert research text to Markdown that renders as it was written.

    * ALL-CAPS heading lines become `####` headings (`heading_level`).
    * Markdown headings already in the text are kept, demoted to at most
      `min_heading_level` so a note's own `# Title` cannot outrank the page.
    * `- ` / `* ` / bullet-dot lines stay list items; `1. ` lines stay numbered.
    * `a | b | c` rows and whitespace-aligned columns become tables.
    * Short lines ending in ":" are set in bold as lead-ins; so are a short
      bare line that introduces a list and a lone "1. Title" line.
    * Consecutive short lines keep their line breaks; long lines are paragraphs.
    * URLs become links; `$`, `~`, `<`, backticks and importance flags are
      escaped so they print literally.

    `enrich` is an optional object with `paragraph(line)`, `bullet(text)`,
    `cell(text)` and `accept_table(rows)` hooks (see `core.event_format.TradingEnricher`). It is given
    each prose line, list item and table cell before the standard treatment
    and returns None to leave it alone. Without it - the default, and what
    every page except Trading uses - the output is exactly what it always was.
    """
    cleaned = strip_markers(text or "").expandtabs(4)
    if not cleaned.strip():
        return ""
    lines = cleaned.split("\n")
    out = []
    prev = "blank"   # blank | text | para | list | table | heading | rule | code
    rows_declined_until = 0   # end of a run of `a | b` rows the hook declined as a table

    def gap():
        if out and out[-1] != "":
            out.append("")

    i = 0
    while i < len(lines):
        raw = lines[i]
        line = raw.rstrip()

        if not line.strip():
            gap()
            prev = "blank"
            i += 1
            continue

        # Fenced code block: pass through untouched.
        if _FENCE_RE.match(line):
            fence = _FENCE_RE.match(line).group(1)
            gap()
            out.append(line.strip())
            i += 1
            while i < len(lines):
                out.append(lines[i].rstrip())
                closed = lines[i].strip().startswith(fence)
                i += 1
                if closed:
                    break
            else:
                out.append(fence)
            out.append("")
            prev = "code"
            continue

        if _RULE_RE.match(line):
            gap()
            out.extend(["---", ""])
            prev = "rule"
            i += 1
            continue

        m = _MD_HEADING_RE.match(line)
        if m:
            level = max(len(m.group(1)), min_heading_level)
            gap()
            out.extend(["#" * level + " " + escape_inline(m.group(2), shorten_links=shorten_links), ""])
            prev = "heading"
            i += 1
            continue

        # An authored Markdown table (header row followed by |---|---|).
        if "|" in line and i + 1 < len(lines) and _TABLE_SEP_RE.match(lines[i + 1]):
            gap()
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                if _TABLE_SEP_RE.match(lines[i]):
                    out.append(lines[i].strip())
                else:
                    cells = _split_cells(lines[i])
                    marked = [enrich.cell(c) if enrich is not None else None for c in cells]
                    out.append("| " + " | ".join(
                        (mk if mk is not None else escape_inline(c, shorten_links=shorten_links)) or " "
                        for c, mk in zip(cells, marked)) + " |")
                i += 1
            out.append("")
            prev = "table"
            continue

        rows, j = (None, i) if i < rows_declined_until else _pipe_table(lines, i)
        if rows is not None and enrich is not None and not enrich.accept_table(rows):
            rows = None                 # the hook renders these rows itself,
            rows_declined_until = j     # every one of them, not just the first
        if rows is not None:
            gap()
            out.extend(_emit_table(rows, shorten_links, enrich))
            out.append("")
            prev = "table"
            i = j
            continue

        rows, j, is_table = _aligned_block(lines, i)
        if rows is not None:
            gap()
            if is_table:
                out.extend(_emit_table(rows, shorten_links, enrich))
            else:
                # Columns without a header row: keep them preformatted so the
                # alignment the author typed is what the reader sees.
                out.append("```text")
                out.extend(ln.rstrip() for ln in lines[i:j])
                out.append("```")
            out.append("")
            prev = "table"
            i = j
            continue

        m = _BULLET_RE.match(line)
        if m:
            if prev != "list":
                gap()
            indent = " " * min(len(m.group(1)), 6)
            item = enrich.bullet(m.group(3)) if enrich is not None else None
            if item is None:
                item = _guard(escape_inline(m.group(3), shorten_links=shorten_links))
            out.append(indent + "- " + item)
            prev = "list"
            i += 1
            continue

        m = _ORDERED_RE.match(line)
        if m and _is_numbered_title(lines, i, m):
            # "1. Reuters Data" standing alone above its text is a sub-heading
            # of a release, not the first item of a one-item list.
            gap()
            out.extend(["**%s%s %s**" % (m.group(2), m.group(3),
                                         escape_inline(m.group(4), shorten_links=shorten_links)), ""])
            prev = "heading"
            i += 1
            continue
        if m:
            if prev != "list":
                gap()
            indent = " " * min(len(m.group(1)), 6)
            out.append("%s%s%s %s" % (indent, m.group(2), m.group(3),
                                      _guard(escape_inline(m.group(4), shorten_links=shorten_links))))
            prev = "list"
            i += 1
            continue

        stripped = line.strip()

        if is_caps_heading(stripped):
            gap()
            out.extend(["#" * heading_level + " " + escape_inline(stripped, shorten_links=shorten_links), ""])
            prev = "heading"
            i += 1
            continue

        enriched = enrich.paragraph(stripped) if enrich is not None else None
        if enriched is not None and enriched[0] == "block":
            # A paragraph of its own: a dated event, or a label sub-heading
            # followed by its text.
            gap()
            out.extend(enriched[1])
            out.append("")
            prev = "para"
            i += 1
            continue

        if enriched is not None:
            body = enriched[1]
        else:
            body = _guard(escape_inline(stripped, shorten_links=shorten_links))

        if len(stripped) > _PARAGRAPH_LEN:
            gap()
            out.extend([body, ""])
            prev = "para"
            i += 1
            continue

        if (enriched is None and stripped.endswith(":") and len(stripped) <= _LABEL_LEN
                and "*" not in stripped and "http" not in stripped.lower()):
            body = "**" + body + "**"

        if prev == "text":
            out[-1] = out[-1] + "  "     # hard line break after the previous line
        else:
            gap()
        out.append(body)
        prev = "text"
        i += 1

    while out and out[-1] == "":
        out.pop()
    return promote_list_labels("\n".join(out))
