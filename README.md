# Macro Trading Desk

*Global Macro Research & Investment Intelligence* (formerly "Macro FX Feed
Dashboard").

A read-only research terminal over the GitHub-hosted macro archive at
`jeangaga/mon-mini-chat-bot/notes/`. Six tabs: a per-currency **Trading**
brief as the landing page, then the research pages (Week Recap, Weekly
Monitor, Macro Synthesis, Macro Notes, Country Release Catalogue). The app
displays research files; it does not generate analysis and makes no LLM
calls.

## Research files

Each currency or region has three **core** research files in `notes/`, and
one optional one:

| File | Layer | Role | Where it is shown |
|---|---|---|---|
| `CCY_TRADING.txt` | core | Current operational read, written on demand | Trading |
| `CCY_MACRO_NOTE.txt` | core | Structural 3-6 month scenario, updated periodically | Macro Notes |
| `CCY_WEEK.txt` | core | Finalized weekly research and release history (A-I spine) | Week Recap, Weekly Monitor, Macro Synthesis, Catalogue |
| `CCY_WEEK_LIVE_MACRO.txt` | optional | Provisional, in-progress week; rarely used | Weekly Monitor (Live week) |

The Trading file does not replace the others: it is the entry point, and the
research pages hold the detail and the history behind it.

The three core files are produced independently. The Trading workflow has
its own Dynamic Catch-Up Protocol: when the finalized WEEK does not yet
cover the latest tradable developments, the Trading brief does that research
itself. **Trading research therefore does not depend on LIVE WEEK**, and a
missing, empty or old LIVE WEEK file is never treated as a gap. Because the
files move separately, a Trading brief can also predate the newest WEEK or
Macro Note - which is what the *Research status* panel on the Trading tab
reports (see *Research status* below).

## What it does

- Parses the marker-delimited files in `notes/` (e.g. `<<AUD_WEEK_BEGIN>> ... <<AUD_WEEK_END>>`).
- Extracts individual release paragraphs and tags them with importance (*, **, ***, ****),
  detected countries, and theme (Inflation / Labor / Growth / Policy / FX / Housing).
- Lets you browse by scope + view, filter by importance/theme/country, or run a
  keyword search across the whole archive.
- Caches fetched files locally; if GitHub is unreachable you still get the stale copy.

## Tabs

1. **Trading** - the landing page. Reads `notes/<SCOPE>_TRADING.txt` and lays
   it out for a quick read:

   - header: currency / region and the note's own title;
   - **Research status**, a compact panel (open by default, collapsible):
     one row each for Trading, Macro Note and Frozen WEEK with the research
     date and a status, and a last row for the GitHub retrieval. Under it,
     collapsed, **Optional sources & technical details**. See *Research
     status* below;
   - two or three lines of the note's own header: the research date and the
     horizon as written, and any line in which the file states a limit on
     its own reliability;
   - **section links** (PM Flash · Macro Scenario · ...), only for the
     sections this brief has;
   - **PM Flash**, when the file has one;
   - **1. Macro Scenario**, **2. Macro Impulse**, **3. Recent Developments**,
     **4. Yesterday / Today**, **5. Looking Ahead** - numbered from the
     sections actually present. Dated events, analytical labels and the
     file's own importance flags are set apart; see *Trading brief
     formatting* below;
   - **Compressed Week Note**, collapsed: the Trading file's own if it has
     one, otherwise the newest section `I` of the scope's WEEK file, labelled
     with the file it came from;
   - **Research metadata & audit**, collapsed: the file's header exactly as
     written and the reference sections (research baseline, open gaps,
     methodology, maintenance rules);
   - **Raw source**: the stored file, verbatim.

   Sections are recognised by the words in their title, not by letter or
   position, so a file with a different spine still renders. A section the
   layout does not recognise is shown under its own title rather than
   dropped; a file with no section headers is shown in full as written.
   Nothing is invented: a missing section is simply absent.

   A scope with no Trading file still gets the Research status panel for
   the layers it does have, then a short availability message and a pointer
   to the research tabs - never another currency's brief. The page depends on
   the scope only; the sidebar's View, Importance and Time window controls
   belong to the research pages and do not change it.
2. **Week Recap** - section `I` (compressed week note) for
   the most recent weeks, **stacked newest-first**, one below the other with a
   divider between them, so you read back through time by scrolling down. Two
   weeks by default; switch to 1, 3, 4, 6 or 8. Reads the scope's frozen WEEK
   file. Weeks with no `I` are counted in a caption rather than silently
   dropped. A **Raw text** checkbox switches from rendered markdown to the
   verbatim stored text (the sidebar switch does the same for every tab).

   **Parts of the note to show** lists the note's own `###` subsections
   (Regime / Scoreboard / Major Release Tape / Minor Tape / Central Bank /
   Signal Tension / Key Releases / Red Team / FX Consensus). All are selected
   by default; narrowing to one reads that part across several weeks in a
   column — e.g. just the Scoreboard for the last four weeks. Options come
   from the notes actually on screen, so they follow the archive rather than a
   hardcoded list, and a week missing a selected part says so instead of
   rendering blank.
3. **Weekly Monitor** - pick a scope (region or currency) and a view
   (Frozen week / Live week / PM style / Macro note), then a **Note view** over
   the A-I spine (PM / Full analysis / Release archive / Full note). An
   importance filter can reduce the view to *** and **** releases only.
4. **Macro Synthesis** - cross-week view of section `A` prose and the section
   `B` signal scoreboard.
5. **Macro Notes** - browse all `*_MACRO_NOTE.txt` files, rendered as a
   research page rather than a text box: the note’s own title and
   As-of / Horizon lines; then, when the note ends with `# I. COMPRESSED
   NOTE`, that PM digest first in a bordered box (“30–60 second read”), a
   divider, and the full note below it with the compressed part not
   repeated. `<<..._BEGIN>>` / `<<..._END>>` wrapper markers are hidden.
   Legacy plain-text notes render the same way with their line breaks
   kept. The Latest / Previous / Archive views, version ordering, expanders
   and labels are unchanged.
6. **Country Release Catalogue** - per-country recurring releases, grouped by
   normalized name, with latest-vs-previous compare and a text export.

The scope can be changed from the sidebar or from the **Currency / region**
picker in the page header; the two always agree. The header picker exists
because the sidebar is collapsed on a phone.

## Reading view and raw text

Research text is shown as an article: headings, paragraphs, bullet and
numbered lists, tables and links, in a proportional font. The conversion
(`core/article.py`) only adds or escapes markup - it never drops, reorders or
rewrites content - and it emits no HTML. Characters that Markdown would
otherwise interpret (`$` pairs as LaTeX, `~` as strikethrough, `<tag>`,
bare `****` importance flags) are escaped so they print as written.

**Raw text (all tabs)** in the sidebar switches every research block back to
the stored text in a monospace box, exactly as the app showed it before. The
catalogue's text export is always monospace, since it exists to be copied.

## Trading brief formatting

The Trading files are dense plain text. The page gives them a reading
structure - and changes nothing else. `core/event_format.py` (pure, no
Streamlit) adds Markdown around what the file already says; it never
summarises, rewrites, reorders, drops or invents text, makes no judgement
about importance or direction, and emits no HTML. A test accounts for every
word, every number and every importance flag of every section, in order
(`tests/test_event_format.py`), including on every real Trading file in the
local cache.

**Rule of thumb: when a structure is not recognised with confidence, the
line is shown exactly as the standard renderer shows it.**

### Dated events

A paragraph or list item that *opens* with a date is an event.

| The file writes | Shown as |
|---|---|
| `10 Nov Alpha October survey: confidence -7 ...` | date chip, **title**, then the commentary on the next line |
| `12 Nov — Institute expectations: trimmed mean ...` | the same (the dash is punctuation) |
| `9 Dec Asia session: ...`, `9 Dec 17:20 CET market refresh: ...` | date chip, **session / time title**, commentary |
| `9 Dec: Bank holds ...`, `23 Oct flash composite 52.4 ...` | date chip, then the text on the same line - no title is invented |
| `Tuesday 8 Dec: ...`, `2–5 Nov: ...`, `29 Nov–5 Dec: ...`, `October 8 ...`, `9 December 2026 ...`, `2026-12-09 ...` | the whole date expression is the chip |
| several dated sentences in one paragraph (a compressed tape) | each sentence-opening date becomes a chip; the sentences stay where they are |
| `- 12 Nov CPI 0.31% ...` | the list item keeps its bullet; the date becomes a chip |

A **title** is only what the file writes between the date and a colon, and
only when it reads as one: at most 14 words / 90 characters, opening with a
capital or a figure, no sentence break, no link. `9 Nov reference: ...` keeps
"reference:" in the text.

Not events, left as written: a date inside a sentence ("revised on 9 Dec"),
a row of quotes (`1 Dec 1.2345`, `4 Dec 2.3456 (fixing)`), a table row, a
later date that is *earlier* than the event's own (a reference to a previous
release), a paragraph that opens with Markdown bold. The year is never added:
a date is shown with a year only when the file wrote one. Dates are upper-cased
by the stylesheet only; the text on the page is the file's.

Events are formatted in Macro Impulse, Recent Developments, Yesterday /
Today, Looking Ahead and in sections the layout does not recognise. They are
**not** formatted in the Macro Scenario (structural prose, where "Previous 3
Nov scenario" is not an event), in PM Flash, or in the reference sections.

### Importance

`*` to `****` become one to four stars, **only** where the file wrote them:
before or after the date of an event, in a `date | **** | event | commentary`
row, at the start of a list item, or alone in a table cell. A range
(`** / ***`) and a note next to the flag are kept. No event without a flag
ever gets stars, and Markdown bold is never read as a flag. Today only the
BRL and MXN briefs carry flags.

### Analytical labels

A paragraph that opens with a short label and a colon (`Growth: ...`,
`Positioning: ...`) gets the label marked. A label in
`TRADING_ANALYTICAL_LABELS` (`core/config.py` - Growth, Labour / Labor,
Inflation, Monetary policy, Fiscal, External, Financial conditions, Base
case, Alternatives, Invalidation, Red Team, State transition, Scoreboard,
Positioning, ...) becomes a small sub-heading when its paragraph is at least
`TRADING_LABEL_HEADING_MIN_BODY` characters long (140); any other label, or a
short one, is set in bold at the start of its line. A label is recognised
only at the start of a paragraph - the same word later in a sentence is
prose. The body text is never touched. PM Flash gets bold labels only, never
headings.

`CAPS HEADING (with a lower-case note)` is a heading. Rows written
`Growth ~ | evidence` with no header row are shown as label lines rather
than as a table whose first entry poses as the column names. The app adds no
signal, colour or arrow to a scoreboard: the marks shown are the file's.

### Section titles, links and header

- One title per section (`2. Macro Impulse`). The source header is not
  repeated under it; what it adds is kept as a sub-title, as written
  (`ROLLING 4–6 WEEKS`). When two source sections share a title (Looking
  Ahead holds expectations and the catalyst map) each keeps its own title as
  a sub-heading. A section the layout does not recognise keeps its header.
- The section links are ordinary in-page links to the headings' anchors
  (`#macro-impulse`): a click scrolls the browser and nothing reruns. Anchors
  are fixed per role (`ROLE_ANCHORS` in `core/trading.py`), so they are the
  same for every currency and always point at the brief on screen.
- Above the brief: `Research as of` (the file's own wording), the horizon
  line, and every header line that states a caveat - `Limitations:`,
  `Research completion:`, `Completion gate:`, `Caveats:`, or a `Status:`
  line containing words such as provisional, incomplete, partial, gaps,
  unverified. Everything else in the header (initialisation time, the FX
  indication, disclaimers) is in **Research metadata & audit**, in full. An
  FX indication is never promoted to the top of the page: it is a quote
  recorded at the research cutoff, not a live price.
- Yesterday / Today carries "Market tape as of the research cutoff: <date>"
  and Looking Ahead "Outlook as of the research cutoff: <date>", both using
  the file's own research date and shown only when it states one. The app
  does not mark catalysts as past and does not look up outcomes.

### What depends on the research prompt

Everything above works on the files as they are written today. Three things
would get better only if the Trading prompt changed, and the app does not
fake them in the meantime: titles for events written without one (most
compressed-tape lines), importance flags outside BRL and MXN, and a
row-per-indicator scoreboard where the file writes one sentence.

## Research status

The panel at the top of the Trading tab answers two questions that the
research files cannot answer on their own page: *how old is each layer?* and
*was the Trading brief built on the latest WEEK and Macro Note?* It is
computed by `core/freshness.py` from what the files themselves state. The app
writes nothing, calls no model, and never edits a research file.

```
Research status    Date                  Status
Trading            9 Dec 2026            Aging, 2 business days old
Macro Note         4 Dec 2026            Recent, 8 days old - Incorporated
Frozen WEEK        29 Nov - 5 Dec 2026   Incorporated - window ended 7 days ago
GitHub retrieval   12 Dec 2026, 08:42    Successful, 3 files
```

### Four different dates

| Date | Meaning | Where it comes from |
|---|---|---|
| Research as-of | When the analysis was written | Trading: its header line. Macro Note: the latest version's own date. WEEK: the end of the latest finalized DATA WINDOW |
| Coverage | How far the information runs | WEEK: the DATA WINDOW end. Trading: an explicit catch-up-through statement, when the file has one |
| Incorporation | Whether Trading used the current WEEK / Macro Note | Only what Trading says about its sources (below) |
| Retrieval | When the app downloaded the file | The loader's timestamp, shown in Paris time |

They are never substituted for one another. In particular a file downloaded
a minute ago is not recent research, and an unknown research date is shown
as `Date unavailable`, never as today.

### How each date is read

- **Trading** - the header line of the note (`Last analytical update:`,
  `Initialized / last analytical update:`, `Updated:`, `As of:` ... or the
  future `AS_OF:` key). A date that merely appears in the analysis is never
  used. The catch-up date is read only from an explicit statement
  (`Last macro catch-up: ... through <date>` in the research baseline, or
  `CATCHUP_THROUGH:`); most current files state none, and the panel says so.
- **Macro Note** - the files hold several versions. Each is dated by its own
  opening lines, in every spelling in use: `As of:`, `As of date:`,
  `**As of:** ...`, `AS OF:`, `Reference date:`, `Macro reference date:`,
  `Updated through:`, `Information cut-off:`, `Public-tape update:`,
  `Public market tape through:`, `Post-reference developments: through ...`,
  and the legacy `Date:`. The version's date is the later of its "as of" and
  "updated through" statements; failing those its reference date, then a
  legacy date, then the end of its data window. The newest date wins; the
  file's own order (newest on top) only breaks ties, and a version with no
  readable date goes last. **The Macro Notes tab uses the same function**, so
  both always show the same latest note. If an undated version sits above
  the chosen one, the panel says the ordering is uncertain.
- **Frozen WEEK** - the DATA WINDOW with the latest end date, wherever its
  block sits in the file. Nothing is assumed about the window: not seven
  days, not a Friday end, not newest-first order. A block filed under another
  currency's markers inside the file is never read as this scope's research
  (the panel notes its presence).

### Freshness classes

Thresholds are in `core/config.py` (`FRESHNESS_THRESHOLDS`), not in the page.

| Layer | Class | Rule |
|---|---|---|
| Trading | Current | 0-1 business days since the research date |
| Trading | Aging | 2-3 business days |
| Trading | Refresh recommended | 4 or more business days |
| Macro Note | Recent | 0-14 calendar days |
| Macro Note | Aging | 15-28 days |
| Macro Note | Review recommended | more than 28 days (age is not invalidity) |
| Frozen WEEK | - | never classified; the panel states when the window ended |

"Today" is the date in Europe/Paris. Business days are Monday to Friday, so
a Friday brief is not older on Sunday than on Friday night, and is one
business day old on Monday. If the brief states a catch-up date two or more
business days before its as-of date, it is aged from the catch-up date and
the row shows both.

### Incorporation

A WEEK or Macro Note dated before the Trading brief is **not** thereby
reported as used. The status comes only from what Trading says about its
sources - today, the `RESEARCH BASELINE` section, where each brief cites the
files it read (`USD_WEEK.txt blob <id>; latest block 29 Nov-5 Dec`), and in
future the metadata keys below.

| Status | When |
|---|---|
| Incorporated | Trading cites the exact file version now on GitHub (git blob id), or names the block it used and that block is still the latest - even if the archive file has since changed elsewhere |
| Newer research available | Trading names an older block than the latest one |
| Not yet incorporated | Trading records that the file did not exist, and it does now |
| Newer coverage available | Trading cites nothing for the source, and the source runs past Trading's stated catch-up date |
| Incorporation unverified | Trading cites nothing that can be checked |
| Unavailable | The source file is missing |

Identifiers are compared only within one scheme: a git blob id with the
file's blob id (computed locally from the bytes GitHub served, no extra
request), a date with a research date. A commit id, label or other hash is
shown and not compared. Uncertainty is reported as such rather than as a
green status.

### Retrieval

The last row summarises the three core files: `Successful, 3 files`,
`2 GitHub - 1 cached`, `... stale cache (GitHub unavailable)`,
`... retrieval failed`, `... unavailable` (the file is not on GitHub). The
time is the oldest download among the copies on screen, in Paris time. Per
file details - name, time, state, version id - are in the collapsed section.
**Refresh from GitHub** reloads all three.

### Optional LIVE WEEK

LIVE WEEK never appears as a row, never changes a core status and is never
counted as missing. It is not even downloaded by the Trading tab unless the
box *Load the optional LIVE WEEK file* in the collapsed section is ticked
(scopes with a LIVE file configured: USD, EUR, DM, EM). When loaded, the
section says either that it carries a provisional window beyond the frozen
WEEK, `No newer provisional window`, or `Optional source not available`.
The Weekly Monitor's *Live week* view is unchanged.

### Forward-compatible metadata (not required, not yet in the files)

A Trading file may carry explicit `KEY: value` lines; when present they take
precedence over the prose of the research baseline. Files without them keep
working exactly as now.

```
AS_OF: 2026-12-11 08:00
TIMEZONE: Europe/Paris
CATCHUP_THROUGH: 2026-12-10
MACRO_NOTE_AS_OF: 2026-12-04
MACRO_NOTE_VERSION: git-blob:<40 hex>
WEEK_DATA_END: 2026-12-05
WEEK_SOURCE_VERSION: git-blob:<40 hex>
RESEARCH_STATUS: COMPLETE | PARTIAL
LIVE_WEEK_DATA_END / LIVE_WEEK_SOURCE_VERSION   (only if LIVE WEEK was used)
```

### Limitations

- No holiday calendar: a public holiday counts as a business day.
- Dates are read from statements, not inferred. A file that states its date
  in a wording not listed above shows `Date unavailable` until the wording is
  added to `core/freshness.py` or `core/trading.py`.
- Most Trading files state no catch-up-through date, so coverage can only be
  shown for the ones that do.
- Incorporation rests on the Trading brief's own account of its sources. A
  brief that cites nothing can only be `Incorporation unverified`.

## Look and layout

- Light theme by default: `.streamlit/config.toml` (navy `#183A61` on
  `#F7F8FA`, text `#1F2937`).
- `assets/style.css` adds spacing, heading hierarchy, a readable line length,
  wrapping for long URLs and a phone breakpoint. It selects on Streamlit's
  `data-testid` attributes and ARIA roles, plus keyed containers
  (`.st-key-research-status`, the Research status panel, so its table can
  wrap on a phone; `.st-key-trading-nav`, `.st-key-trading-brief` and
  `.st-key-trading-flash` for the Trading brief) - never on generated class
  names. If a selector ever stops matching, the app falls back to the plain
  themed Streamlit look and keeps working.
- The Trading brief has its own type scale, scoped to its container so the
  research tabs are unchanged: section title 21px with a rule above, label
  sub-heading 16.5px, text 15px at 1.6 line height in a 104-character
  column, date chips 12px. In its tables figures never break across lines
  and long commentary cells wrap.
- `core/theme.py` injects the stylesheet and the page header. These two static
  strings are the only use of `unsafe_allow_html` in the app; research text
  never goes through it (enforced by `tests/test_research_rendering.py`).
- Phones: the sidebar starts collapsed, the header picker and the tabs stay
  on screen, tables scroll inside their own box, and nothing makes the page
  scroll sideways. Checked at 1440, 1024, 390 and 360 px.
- Streamlit Cloud runs a newer Streamlit than `requirements.txt`'s minimum,
  and its markup differs in places (tabs are `div[role=tab]` there, `button`
  before; captions carry an extra opacity). After a styling change, look at
  the deployed app as well as the local one.

## Scopes

- **Regions (4):** USD, EUR, DM, EM
- **DM currencies (7):** AUD, CAD, CHF, GBP, JPY, NOK, SEK
- **EM currencies (9):** BRL, CNH, INR, KRW, MXN, PLN, TRY, TWD, ZAR
- **PM / shared (4):** WEEKPM, MACROPM, SHORT_WEEK, ARC

Macro Note files are mapped for USD, EUR, AUD, CAD, CHF, GBP, JPY, NOK, SEK,
BRL, CNH, INR, MXN and ZAR - every scope whose `CCY_MACRO_NOTE.txt` exists in
the research repository. DM, EM, KRW, PLN, TRY and TWD have none; the panel
shows `Not configured` for them.

## Command bar shortcuts

Typed into the box at the top of the page:

| Command | Effect |
|---|---|
| `QUICK EUR` | regions=[EUR], min_importance=*** |
| `QUICK2AUD` | regions=[AUD], min_importance=**** |
| `CPI AUD` | query="CPI", regions=[AUD] |
| `**** inflation EM` | min_importance=****, themes=[Inflation], regions=[EM] |
| `labor US` | query="labor", regions=[USD] (via US alias) |

Unknown tokens flow into the free-text query.

## Install and run

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

Then open the URL Streamlit prints (usually http://localhost:8501).

## Configuration

All defaults live in `core/config.py`. Environment variables can override:

| Var | Default | Use |
|---|---|---|
| `MACRO_REPO_OWNER` | `jeangaga` | GitHub owner |
| `MACRO_REPO_NAME` | `mon-mini-chat-bot` | Repo name |
| `MACRO_REPO_BRANCH` | `main` | Branch |
| `MACRO_REPO_NOTES_DIR` | `notes` | Subfolder containing `*.txt` |
| `GITHUB_TOKEN` | (unset) | Set for private repos; auth via Contents API |
| `MACRO_CACHE_TTL` | `300` (seconds) | How long a cached file is "fresh" |

## Cache

Fetched files are written to `data/cache/`, byte for byte, so the version
id of a cached copy (its git blob id) is the same as the file's on GitHub.
If GitHub is unreachable, the app falls back to the cached copy and marks it
`stale cache` in the UI. Click **Refresh from GitHub** in the sidebar to bust
the cache: the next load of every file goes to GitHub even inside the
freshness window, and if GitHub cannot be reached the saved copy is kept.
The time shown for a file is always when that copy was downloaded, never the
time the page was drawn.

## WEEK note format (A-I)

A WEEK block is a lettered spine. **The letter is the parser identifier** —
the wording after it is not matched on, so a section can be retitled freely.

```
<<ZAR_WEEK_BEGIN>>
DATA WINDOW: [start] to [end]

A. ZAR WEEK - MACRO SYNTHESIS
B. ZAR MACRO SIGNAL SCOREBOARD
C. FULL RELEASE ARCHIVE            <- ends at D
D. CENTRAL BANK TAPE               <- always present
E. SIGNAL TENSION CHECK
F. 5 KEY RELEASES TO DIG INTO      <- five is a maximum, not a quota
G. RED TEAM QUESTIONS
H. CURRENCY MARKET-CONSENSUS SCAN  <- historical, as of the DATA WINDOW
I. COMPRESSED WEEK NOTE            <- PM digest, 30-60 seconds
<<ZAR_WEEK_END>>
```

- **A–H are the authoritative week object. I is a compressed derivative.**
  The dashboard renders I verbatim and never regenerates it from A–H, and
  never refreshes H against current market consensus — H is frozen as of that
  note's DATA WINDOW.
- `D` is always emitted. When there's no tape it carries the sentinel
  `No validated central-bank tape supplied for this window.` — the section
  still exists and the UI says so rather than hiding it.
- `H` and `I` contain `###` subsections (`### Bottom line`, `### Regime`, …).
  These are subsections of their parent letter, never top-level sections.
- `I` is embedded in the same `<<..._WEEK_BEGIN>>` block. There is no separate
  `<<..._WEEK_PM_BEGIN>>` marker.
- `DATA WINDOW` is authoritative; a WEEK note may span several calendar weeks.
- Same spine for every scope: USD, EUR, GBP, JPY, CAD, AUD, NZD, CHF, SEK,
  NOK, MXN, BRL, ZAR, CNH, …

### Backward compatibility

Older notes letter only A–C and leave `CENTRAL BANK TAPE`, `SIGNAL TENSION
CHECK`, `N KEY RELEASES TO DIG INTO` and `RED TEAM QUESTIONS` unlettered, with
no H or I at all. Those files keep working untouched: `extract_week_sections`
maps the unlettered headers onto the letters they would carry today (D/E/F/G),
so callers address sections by id without knowing which format produced the
file. Old files are never rewritten.

Numbered headings *inside* a release block (`1. Reuters Data`,
`3. Comment - Economist Layer`) are not top-level sections — digits can't match
`[A-I]`, and a header must additionally be ALL-CAPS to count as a spine entry.

**Heading level is ignored.** A section header may be written bare (`A. ...`)
or as a markdown heading (`# A. ...`, `## A. ...`); all forms parse the same
and the marker is stripped for display. A single real `USD_WEEK.txt` has
carried all three at once, so the number of leading hashes is not something the
parser depends on.

### Note views (Weekly Monitor)

| View | Renders |
|---|---|
| PM view | `I` only |
| Full analysis | `A`, `B`, `D`–`H` |
| Release archive | `C`, as release cards + the grouped tape card. Under each card the release’s `PM FLASH` / `PM READ-THROUGH` / `PM DEBATE & KEY TAKEAWAYS` texts show as three compact lines (no labels) without expanding; releases without those fields look as before |
| Full note | `A`–`I` |

The tab opens on **Release archive** for the **last 4 weeks** (the Week
selector offers *All weeks*, *Last 4 weeks*, then one entry per week; a file
with 4 weeks or fewer opens on *All weeks*). The compressed note is one Note
view switch away, and has its own Week Recap tab.

## Parser notes

- A file is split into blocks by `<<STEM_BEGIN>> ... <<STEM_END>>` markers.
  Files without markers are treated as a single implicit block.
- Within a block, release-sized paragraphs are those that contain at least
  one importance flag (`*`, `**`, `***`, or `****`). Paragraphs without flags
  are preserved in the full-block view on the Weekly Monitor tab but are
  not indexed for search.
- The raw block text is always preserved. Metadata (title, date, country,
  theme) is best-effort and never mutates the raw text.
- If you add a new currency file, edit `SCOPE_FILES`, `BLOCK_STEMS`, and
  (optionally) `SCOPE_COUNTRIES` in `core/config.py`.

## Tests

```bash
py run_tests.py
```

Runs all 34 suites in `tests/` offline and prints one summary
(currently **1791 assertions, 0 failures** on a machine whose `data/cache`
holds research files; a few checks read those and are skipped, with a
message, where the cache is empty). Exits non-zero if anything
fails, and prints the tail of each failing suite's output.

| Flag | Effect |
|---|---|
| `-k catalogue` | only suites whose filename contains the string |
| `-v` | stream each suite's full output |
| `--real-streamlit` | import the installed streamlit instead of the stub |

Run this before every push — Streamlit Cloud deploys straight from
`main`, so a local pass is the only check that happens before a change
goes live. See *Development and synchronization workflow* below.

### Why there's a streamlit stub

Twenty suites import `streamlit_app`, which needs `st.cache_data`,
`st.rerun` and row-selection `st.dataframe`. Any streamlit older than
~1.30 can't import it at all, so those suites were unrunnable on an old
local interpreter.

`tests/_stubs/streamlit.py` is an offline stand-in: it renders nothing,
records every display call, and returns each widget's declared default.
`run_tests.py` prepends `tests/_stubs` to `PYTHONPATH` for the test
subprocesses only.

**The stub can never affect the deployed app.** It sits in `tests/_stubs/`,
not the repo root, and nothing in the app adds that directory to
`sys.path` — Streamlit Cloud always imports the real package. Don't move
the file up a level.

The runner also repairs conda's unimportable `ssl` (Windows anaconda keeps
its OpenSSL DLLs in `Library\bin`, which is only on PATH inside an
activated conda shell) by prepending those directories for the subprocesses.

Tests can drive the stub:

```python
import streamlit as st
st.set_widget_value("cc_country", "Australia")   # simulate a selection
st.set_dataframe_selection("cc_table", [0])      # simulate a row click
st.rendered_text("caption")                      # what would have been drawn
st.reset()                                       # clear between cases
```

## Smoke test

```bash
py smoke_test.py
```

Older standalone test that pre-dates `tests/`, largely superseded by it.
Runs offline against a synthetic DM+EUR sample. Verifies parsing, release
extraction, country/theme tagging, importance filtering, and command
parsing. No network needed.

## Development and synchronization workflow

**GitHub is the single source of truth**:
`https://github.com/jeangaga/MacroDashboard` , branch `main`. The local
application folder is a Git working copy of that repository (remote
`origin`), used to develop, run and test the app. Files are never copied
into GitHub by hand; every change travels through Git.

Each development task follows the same cycle:

| Step | What happens |
|---|---|
| Before | `git status`, `git fetch origin`, `git pull --ff-only origin main` — work always starts from the latest GitHub version, and existing local changes are never discarded silently |
| During | edit in the working copy, update `README.md` / `PROJECT_MAP.md` when needed, run `py run_tests.py`, review `git diff` |
| After | stage only the relevant files, commit with a descriptive message, `git push origin main`, then confirm `git rev-parse HEAD origin/main` prints one SHA |

A task is done only when the change is tested, committed, pushed and the
local and remote `main` are identical. A push to `main` redeploys the
Streamlit Cloud app.

To bring another machine (or a fresh folder) up to date:

```bash
git clone https://github.com/jeangaga/MacroDashboard.git
# or, in an existing working copy
git pull --ff-only origin main
```

Not published (`.gitignore`): secrets and credentials (`.env`,
`.streamlit/secrets.toml`, tokens, keys), the `data/cache/` note cache,
local databases, virtual environments, Python caches, logs, temporary
files and backups. These stay on the local disk.

Never used without explicit authorization: `git reset --hard`,
`git clean -fd`, force-push, or anything that rewrites GitHub history.

The full rules, as applied by Claude Code in every session, are in
`CLAUDE.md`.

## Architecture

```
streamlit_app.py       Entry point - sidebar, header, the six tabs
core/
  config.py            GitHub coords, scope/file map, markers, themes
  loaders.py           GitHub fetch + local cache fallback, refresh
  parsers.py           WEEK files: marker splitting + release extraction
  trading.py           TRADING files: section parser (separate from parsers.py)
  freshness.py         Research status: dates, ages, incorporation (pure)
  article.py           Research text -> safe Markdown (no HTML)
  theme.py             Title, stylesheet injection, page header
  search.py            Filter + inflation preset + QUICK command parser
  render.py            Streamlit render helpers (cards, blocks, badges,
                       render_research_text: article or raw, Research
                       status panel)
assets/style.css       Spacing, typography, responsive rules
.streamlit/config.toml Light theme colours
utils/
  github.py            Raw + Contents-API fetch
  text.py              Importance / date / country / theme detection
data/cache/            Local cache of fetched files
```

## Limitations and future work

- Trading Briefs exist only for the currencies whose `CCY_TRADING.txt` has
  been published in the research repository; the rest show an availability
  message. Nothing in the app needs to change when a new file appears.
- The current Trading files carry no "Compressed Week Note" section of their
  own, so that part of the page is taken from the WEEK file and labelled so.
- While a newly selected scope is loading, Streamlit shows the previous page
  greyed out for a moment before replacing it.
- The article view formats what it can recognise (headings, lists, tables,
  links). Unusual layouts fall back to plain paragraphs or a preformatted
  block; the Raw text switch always shows the stored text.
- Research status: see its own *Limitations* list above (no holiday
  calendar; dates and incorporation only as far as the files state them).
- Not in this phase (planned later): cross-asset and equity-index pages,
  trading signals or recommendations, cross-currency ranking, portfolio
  tools, charts and market data.
- Date parsing is best-effort; sorting "by date" falls back to string
  compare when the parse fails.
- No semantic search yet - this is keyword + metadata only.
- No country dashboard or timeline charts (planned for v2).
- No PDF tab - saved PDFs aren't in the repo yet. Add `notes/pdf/` in
  GitHub and a minimal PDF library tab can be wired up quickly.

