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

Each currency or region has up to four complementary files in `notes/`:

| File | Role | Where it is shown |
|---|---|---|
| `CCY_TRADING.txt` | Current investment assessment, the quick daily read | Trading |
| `CCY_WEEK.txt` | Finalized weekly research and release history (A-I spine) | Week Recap, Weekly Monitor, Macro Synthesis, Catalogue |
| `CCY_WEEK_LIVE_MACRO.txt` | The week still in progress | Weekly Monitor (Live week) |
| `CCY_MACRO_NOTE.txt` | Slower structural view | Macro Notes |

The Trading file does not replace the others: it is the entry point, and the
research pages hold the detail and the history behind it.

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

   - header: currency / region, the note's own title, then three separate
     facts - **Research as of** (the date the note itself states, as written),
     **Source file**, and **Retrieved from GitHub** (when the app downloaded
     the file, in UTC, and whether it came from GitHub or the local cache);
   - **PM Flash**, when the file has one;
   - **1. Macro Scenario**, **2. Macro Impulse**, **3. Recent Developments**,
     **4. Yesterday / Today**, **5. Looking Ahead** - numbered from the
     sections actually present, each under its original header;
   - **Compressed Week Note**, collapsed: the Trading file's own if it has
     one, otherwise the newest section `I` of the scope's WEEK file, labelled
     with the file it came from;
   - reference sections (research baseline, open gaps, methodology,
     maintenance rules), collapsed;
   - **Raw source**: the stored file, verbatim.

   Sections are recognised by the words in their title, not by letter or
   position, so a file with a different spine still renders. A section the
   layout does not recognise is shown under its own title rather than
   dropped; a file with no section headers is shown in full as written.
   Nothing is invented: a missing section is simply absent.

   A scope with no Trading file gets a short availability message and a
   pointer to the research tabs - never another currency's brief. The page
   depends on the scope only; the sidebar's View, Importance and Time window
   controls belong to the research pages and do not change it.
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

## Look and layout

- Light theme by default: `.streamlit/config.toml` (navy `#183A61` on
  `#F7F8FA`, text `#1F2937`).
- `assets/style.css` adds spacing, heading hierarchy, a readable line length,
  wrapping for long URLs and a phone breakpoint. It uses Streamlit's
  `data-testid` attributes only; if a selector ever stops matching, the app
  falls back to the plain themed Streamlit look and keeps working.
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

Fetched files are written to `data/cache/`. If GitHub is unreachable,
the app falls back to the cached copy and marks it `stale cache` in the
UI. Click **Refresh from GitHub** in the sidebar to bust the cache: the next
load of every file goes to GitHub even inside the freshness window, and if
GitHub cannot be reached the saved copy is kept.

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

Runs all 29 suites in `tests/` offline and prints one summary
(currently **1193 assertions, 0 failures**). Exits non-zero if anything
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

Eleven suites import `streamlit_app`, which needs `st.cache_data`,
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
  article.py           Research text -> safe Markdown (no HTML)
  theme.py             Title, stylesheet injection, page header
  search.py            Filter + inflation preset + QUICK command parser
  render.py            Streamlit render helpers (cards, blocks, badges,
                       render_research_text: article or raw)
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
- Not in this phase (planned later): cross-asset and equity-index pages,
  trading signals or recommendations, freshness scoring, cross-currency
  ranking, portfolio tools, charts and market data.
- Date parsing is best-effort; sorting "by date" falls back to string
  compare when the parse fails.
- No semantic search yet - this is keyword + metadata only.
- No country dashboard or timeline charts (planned for v2).
- No PDF tab - saved PDFs aren't in the repo yet. Add `notes/pdf/` in
  GitHub and a minimal PDF library tab can be wired up quickly.

