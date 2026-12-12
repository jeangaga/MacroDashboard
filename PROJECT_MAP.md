# MacroDashboard — Project Map

Application title: **Macro Trading Desk** (V2.0 phase 1; formerly "Macro FX
Feed Dashboard"). A Streamlit dashboard over the GitHub-hosted macro-research archive
`jeangaga/mon-mini-chat-bot/notes/*.txt`. Files use marker delimiters
(`<<USD_WEEK_BEGIN>>...<<USD_WEEK_END>>`) and may contain multiple
`Data window:` sections per block.

Total: ~4,000 lines of Python across 19 modules + 8 test suites.

## High-level architecture

```
streamlit_app.py         (UI entry point - 1025 lines)
        |
        +--> core/config.py        scopes, files, themes, country priority map
        +--> core/loaders.py       cache + GitHub fetch
        |       \-- utils/github.py
        +--> core/parsers.py       marker -> Block -> Release
        |       \-- utils/text.py
        +--> core/normalize.py     release-name canonicalization + dedup
        +--> core/search.py        filter/sort/command-parse
        +--> core/render.py        Streamlit widget helpers
        |       +-- core/article.py   research text -> safe Markdown
        |       \-- core/event_format.py  Trading sections: events, labels, flags
        +--> core/trading.py       TRADING file -> TradingNote (own parser)
        +--> core/freshness.py     Research status: dates, ages, incorporation
        +--> core/theme.py         title, stylesheet (assets/style.css), header
```

V2.0 phase 1 added three things next to the existing code, without
changing the WEEK parser (`core/parsers.py`) or the research tabs' logic:

1. **Trading tab** (`tab_trading`, `core/trading.py`) — the landing page.
2. **Article rendering** (`core/article.py`, `render_research_text`) — research
   text as headings / paragraphs / lists / tables instead of monospace
   blocks, with a sidebar **Raw text (all tabs)** switch back to the stored text.
3. **Light theme** (`.streamlit/config.toml`, `assets/style.css`,
   `core/theme.py`) and a header currency picker for phones.

V2.0 phase 2 added the **Research status** panel at the top of the Trading
tab (`core/freshness.py`, `render_research_status`): how old each of the three
core research layers is, and whether the Trading brief was built on the
latest WEEK and Macro Note. It also made the Macro Notes tab and the panel
share one "latest version" function, and mapped the Macro Note files that
exist for CAD, CHF, NOK, SEK, INR and ZAR. `core/parsers.py` was not changed.

Data flow at runtime: sidebar picks scope -> tabs call `_load_many()` -> cached
GitHub fetch -> `extract_blocks()` -> `extract_releases()` -> filter / dedup /
group -> Streamlit render.

## Dependency graph (what imports what)

| Module | Imports from project | External | Side effects |
|---|---|---|---|
| `streamlit_app.py` | `core.*`, `utils.text` | streamlit, pandas | Streamlit, cache I/O, network |
| `core/config.py` | — | os, pathlib | Reads env vars; mkdir cache |
| `core/loaders.py` | `core.config`, `utils.github` | — | filesystem (cache), network |
| `core/parsers.py` | `core.config`, `utils.text` | re, dataclasses | none (pure) |
| `core/normalize.py` | `utils.text` | re, dataclasses | none (pure) |
| `core/render.py` | `core.{article, config, loaders, parsers}`, `utils.text` | streamlit | Streamlit |
| `core/article.py` | — | re | none (pure) |
| `core/trading.py` | `core.article` | re, datetime, dataclasses | none (pure) |
| `core/event_format.py` | `core.{article, config}` | re, dataclasses | none (pure) |
| `core/freshness.py` | `core.{article, config, parsers, trading}`, `utils.text` | re, datetime, dataclasses | none (pure) |
| `core/theme.py` | `core.config` | streamlit, html | reads `assets/style.css` |
| `core/search.py` | `core.{config, parsers}`, `utils.text` | pandas | none (pure) |
| `utils/github.py` | `core.config` | requests, base64 | network |
| `utils/text.py` | `core.config` | re, datetime, calendar | none (pure) |
| `tests/*` | `core.*`, `utils.*`, sometimes `streamlit_app` | — | none |

The pure modules (`core.parsers`, `core.normalize`, `core.search`,
`utils.text`) are the audit hot zone — every assertion in `tests/` exercises
them. `streamlit_app.py` is the only file with widget-state coupling.

---

## streamlit_app.py — UI entry point

Tabs, in order: **Trading**, Week Recap, Weekly Monitor, Macro Synthesis,
Macro Notes, Country Release Catalogue. The sidebar drives scope (every tab)
and view / importance / time window (research pages only — the Trading tab
reads the scope and nothing else). The sidebar also carries the **Raw text
(all tabs)** switch (`core.render.RAW_TEXT_KEY` = `sb_raw_text`) and
**Refresh from GitHub**, which calls `loaders.invalidate_cache()` and clears
`st.cache_data`.

Known quirk, unchanged: the sidebar's **Time window** value is returned in
`state` but no tab currently reads it.

### Constants

- `IMPORTANCE_LEVELS_UI` — `["*", "**", "***", "****"]` for filter widgets.
- `TIME_WINDOWS` — six labels (`All`, `Last 4 weeks`, …) used by Release
  Search and Theme Monitor.
- `_MACRO_NOTE_VIEWS` — `["Latest note only", "Previous notes", "All notes archive"]`.
- `_CMD_HELP` — Markdown table shown when user clicks `?` in the command bar.
- `_CONFIDENCE_ICON` — `{High:H, Medium:M, Low:L}` for catalogue table.
- `_CATALOGUE_THEMES` — six themes used in catalogue filter.
- `_SCOPE_RESET_KEYS` — tuple of widget keys cleared on scope change.

### Cache plumbing

- `_cached_load_file(filename, version)` — `@st.cache_data(ttl=300)` wrapper around `loaders.load_file`.
- `_cached_load_many(filenames, version)` — `@st.cache_data(ttl=300)` wrapper around `loaders.load_many`.
- `_refresh_token()` — reads `st.session_state["refresh_token"]`; bumped by sidebar Refresh button to invalidate cache.
- `_load_file(filename)` / `_load_many(filenames)` — thin wrappers passing the refresh token in.

### Sidebar / scope helpers

- `_scope_label(scope)` — formats `"USD  -  Region"` for selectbox.
- `_available_views(scope)` — returns `[(view_key, filename), …]` in priority order.
- `_view_display(view_key)` — `frozen_week → "Frozen week"` etc.
- `sidebar()` — renders the whole sidebar, returns `{scope, view, levels, themes, time_window}`. Source of truth for scope.

### Scope as a global state driver (added Apr 2026)

- `_reset_state_for_scope(new_scope, session=None)` — pure function; pops every key in `_SCOPE_RESET_KEYS`, clears `active_command`, pre-seeds `cc_country` to `default_catalogue_country(new_scope)`, advances `_prev_scope`. Injectable `session` for unit tests.
- `_handle_scope_change(scope)` — called immediately after `sidebar()`. First render: just records scope. On real change: calls `_reset_state_for_scope` then `st.rerun()` so widgets pick up new defaults.

### Command bar

- `_CMD_HELP` constant (above).
- `command_bar()` — text input + Run/Help/Clear buttons + deep-search checkbox. Returns parsed command dict (`{regions, themes, query, min_importance, _deep_search}`) or persisted `active_command`.
- `_command_summary(cmd, sidebar_state)` — single-line filter recap, e.g. `scopes=USD  |  importance>=***  |  query='CPI'`.
- `render_command_results(command_state, sidebar_state)` — when a command is active, runs the filter across `ALL_NOTE_FILES` and renders cards.

### Deployment guard (top of the file, above the project imports)

Streamlit Cloud deploys a push by updating the files under a server process
that keeps running, then re-executes this script. Modules the previous
version imported can stay in `sys.modules`: on 12 Dec 2026 the new
`core/freshness.py` was imported against the old `core.config`, and the
deployed app showed an `ImportError` on names added in the same push.

- `_project_code_stamp(root=None)` — `(path, mtime_ns, size)` of every `.py`
  file in `core/` and `utils/`.
- `_project_module_names(modules=None, root=None)` — entries of
  `sys.modules` that belong to those packages **and** were loaded from the
  project folder.
- `_should_reload_project(previous, current, loaded)` — the decision.
- `_drop_stale_project_modules()` — when the stamp differs from the one this
  process last ran with (kept on `sys`), drops the project's modules so the
  imports below read them from disk again. Nothing is dropped on a cold
  start or an unchanged run, and never under the offline test stub. Third
  party modules are never touched.

**Keep this block above every `from core…` / `from utils…` import.** A new
module-level name added to an existing module and imported in the same push
is exactly the case it exists for.

### Trading tab (added Dec 2026)

- `tab_trading(state)` — **first tab, the landing page.** Loads
  `trading_filename(scope)` (`<SCOPE>_TRADING.txt`) through the same
  `_load_file` cache as every other tab, parses it with
  `core.trading.parse_trading_note`, and renders: the note title; the
  **Research status** panel and its collapsed technical section (below);
  the compact header (`_render_trading_header`); the section links
  (`_render_trading_nav`); then, inside the keyed container `trading-brief`:
  PM Flash in a bordered keyed container (`trading-flash`) and the reading
  roles numbered from 1 in `READING_ROLES` order, each a
  `st.subheader(title, anchor=ROLE_ANCHORS[role])` followed by a caption
  (the sub-title from `section_subtitle` and the cutoff note) and the
  section bodies; unrecognised (`ROLE_OTHER`) sections open under their own
  headers; then a collapsed Compressed Week Note; the collapsed **Research
  metadata & audit** expander (`_render_trading_metadata`); and a **Raw
  source** expander (`st.code` of the stored file).
  Branches: PM scope → `st.info` (no panel, nothing loaded); no text and a
  404 → the panel for the layers that exist, then `st.info` "No Trading
  Brief has been published for X yet"; no text and another error →
  `st.warning`; stale copy → `st.warning` above the note; unstructured file →
  `st.info` + the full text. It never loads another scope's file.
- `_trading_week_file(scope)` — `(filename, LoadResult, blocks)` for the
  scope's frozen WEEK file: loaded and parsed **once** per run, shared by the
  panel and the Compressed Week Note.
- `_trading_research_status(scope, trading_file, trading_result, note, week)`
  — builds the `core.freshness.ResearchStatus`. Loads the Macro Note
  (`SCOPE_FILES[scope]["macro_note"]`) through `_load_file`; the Trading and
  WEEK results are passed in. The optional LIVE WEEK file is loaded **only**
  when the session key `rs_live_<SCOPE>` (`_LIVE_WEEK_KEY`) is true. "Today"
  is `paris_today(time.time())`.
- `_render_trading_research_status(scope, status)` — `render_research_status`
  (the open panel), then the collapsed **Optional sources & technical
  details** expander holding the LIVE WEEK checkbox (only for scopes with a
  LIVE file configured) and `render_research_details`. Expanders cannot be
  nested, so the two are siblings.
- `_latest_compressed_week_note(scope, week=None)` — `(label, body, filename)`
  of the newest section `I` in `SCOPE_FILES[scope]["frozen_week"]`, reusing
  `_recap_entries`. Used only when the Trading file has no compressed section
  of its own; the expander says which file it came from.
- `_render_trading_body(section)` — `render_trading_text(section.body,
  section.role)`, or an "empty in the source file" caption. The only caller
  of the Trading renderer in the app.
- `_trading_nav(note)` / `_render_trading_nav(note)` — `[(title, anchor)]` of
  the reading sections the brief has, shown as one Markdown line of
  `[Title](#anchor)` links in the keyed container `trading-nav`. No widget,
  no callback, no script: the browser scrolls, nothing reruns. Skipped when
  fewer than two sections exist.
- `_render_trading_header(note, summary)` — one caption with `Research as
  of` (the file's wording) and the horizon line, then one caption per caveat
  line from `core.trading.header_summary`.
- `_render_trading_metadata(note, filename, sections)` — the collapsed
  expander: every header line as written, the source-file and sidebar-filter
  notes, then the baseline / appendix sections under `####` headings.
- `_cutoff_note(role, note)` — "Market tape as of the research cutoff: ..."
  (Yesterday / Today) and "Outlook as of the research cutoff: ..." (Looking
  Ahead); empty when the file states no research date.
- `TRADING_NAV_KEY`, `TRADING_BRIEF_KEY`, `TRADING_FLASH_KEY` — the keys of
  the containers `assets/style.css` scopes the Trading styles to.
- `_header_scope_picker(container, scope)` / `_apply_header_scope()` — the
  **Currency / region** selectbox in the page header (`hdr_scope`, all of
  `ALL_SCOPES`). It is overwritten with the sidebar scope on every run, and
  its `on_change` writes `sb_group` + `sb_scope`, so the sidebar stays the
  single source of truth and `_handle_scope_change` works unchanged.

### Tab functions

- `tab_week_recap(state)` — **second tab.** Section `I` of the most recent weeks, **stacked top to bottom in decreasing date order**, each under a `### <data window>` header with `st.divider()` between them. Never columns: a compressed note is a column of prose and side-by-side layout cuts it too narrow to read. Always reads `SCOPE_FILES[scope]["frozen_week"]` (deliberately *not* the sidebar view, which can point at a macro note or PM file that has no section I).
- `_recap_entries(blocks)` — blocks paired with their compressed body, sorted end-date then start-date descending; window-less blocks sink in stable document order. `body` is `""` for a pre-A-I week.
- `_recap_week_choices(available)` — the week-count ladder (`_RECAP_WEEK_OPTIONS` = 1/2/3/4/6/8) capped at what the file actually holds, plus the exact count when it falls between rungs. `_RECAP_DEFAULT_WEEKS` = 2.
- `_recap_subsection_titles(entries)` — every `###` title across the shown weeks, in document order (newest week's order wins; titles only older weeks have get appended). Feeds the **Parts of the note to show** picker, so options track the archive instead of a hardcoded list.
- `_seed_recap_sections(session_state, key, options)` — defaults the picker to all, then on later renders prunes the stored selection to titles that still exist (streamlit rejects a default holding values no longer in `options`). A selection pruned to nothing falls back to all, so the tab can't strand the user on an empty note.
- `_escape_importance_flags(text)` / `_IMPORTANCE_FLAG_RE` — compressed notes are markdown (~28 bullets and ~28 bold pairs each), so they render as markdown, not preformatted text. But they also carry bare importance flags, and `* **** **Employment Situation**` hands markdown an unmatched emphasis run that swallows the `****`. This escapes only whitespace-delimited runs of 2–4 asterisks, leaving `**bold**` pairs and `* ` bullets untouched, then applies `core.article.escape_literals` (`$` and `~`, which Markdown would read as LaTeX / strikethrough). The rendered body also goes through `promote_list_labels`, so a bare "Regime" / "Scoreboard" line above its bullets is set in bold. The **Raw text** checkbox (`wr_raw_{scope}`) — or the sidebar switch — shows verbatim `st.code` instead.
- `tab_weekly_monitor(state)` — loads `SCOPE_FILES[scope][view]`, splits blocks by data window, deduplicates, Week selector offers *All weeks*, *Last 4 weeks* (`_WM_DEFAULT_WEEKS`, only when the file holds more than 4) and one entry per week, and **opens on Last 4 weeks** — falling back to *All weeks* for a file with 4 or fewer; sort order user-toggleable. Also carries the **Note view** selector over the A–I spine.
- `_WEEK_VIEWS` / `_WEEK_VIEW_SECTIONS` — the four note views and the section ids each renders: PM view = `I`; Full analysis = `A,B,D–H`; Release archive = `C` (release cards + grouped tape card); Full note = `A–I`. `C` is never in a section list — it renders as cards, via `_WEEK_VIEWS_WITH_RELEASES`.
- `_default_week_view(blocks)` — **Release archive, always** (changed 2026-10-24 by request; it used to pick the PM view when a week had an `I`). `blocks` is accepted but unused so the seeder and tests keep one place to ask.
- `_seed_week_view(session_state, key, default_view)` — writes the default into `session_state` (streamlit ignores `index=` once a keyed widget has a value) without stomping a manual choice; re-seeds only when the computed default itself changes. Same problem `_seed_macro_note_picker` solves for Macro Notes.
- The grouped Central Bank Tape card renders **only** in Release archive — the analysis and full-note views already render `D` in its own right, and two copies of the tape is worse than none.
- `_macro_note_versions(blocks)` — newest version first, as 5-tuples `(block, label, start, end, idx)`. The ordering is `core.freshness.order_macro_versions`, **the same function the Research status panel uses**, so the two always name the same latest note: each version is dated by its own header (`As of` in every spelling, `Updated through`, `Information cut-off`, `Reference date`, legacy `Date:`), then by its data window; undated versions go last; file order breaks ties. Until Dec 2026 only a plain `As of:` line was read, and a newer note written as `**As of:** …` or with a `Reference date:` ranked below older ones (nine of the fourteen files showed a non-newest note as "latest").
- `tab_macro_notes(state)` — file selector defaults to scope's macro-note file. View dropdown picks Latest only / Previous / All archive. Header (`File: … | Scope: … | Latest data window: … | Latest note dated … (label)`) rendered exactly once; a second caption appears only when an undated version sits above the chosen one.
- **Macro Notes presentation helpers** (display only; parsing, version detection, ordering and `raw_text` untouched):
  - `_render_macro_note_content(text)` — renders one version as a research page. When the note carries `# I. COMPRESSED NOTE`: the note’s own H1 + metadata, then **PM COMPRESSED NOTE** in a bordered container (caption “30–60 second read”), `st.divider()`, then **Full Macro Note** with the compressed part removed. Otherwise the whole note, formatted. Never `st.code`, except under the sidebar **Raw text** switch, which shows the stored version verbatim.
  - `_split_compressed_note(text)` — **pure**: `(full_note, compressed_note)`. Matches only `# I. COMPRESSED NOTE` / `## I. COMPRESSED NOTE` (whitespace/case tolerant; `###`, `# II.`, `COMPRESSED NOTES` and prose decoys do not match). Absent → `(cleaned_text, None)`; heading with empty body → `(full, "")`. The heading line is dropped from the body because the page supplies its own.
  - `_strip_macro_note_markers(text)` — drops `<<STEM_BEGIN>>` / `<<STEM_END>>` wrapper lines (2–3 brackets) for display; a marker token inside prose is left alone.
  - `_note_has_h1(text)` / `_split_note_head(full)` — a note that opens with its own `# ` title is titled by it, so the Latest view no longer stacks `### SCOPE - Macro Note` on top of `# CAD Macro Note — …`; legacy plain-text notes keep the synthetic heading. `head` = H1 + metadata before the first `## `, shown above the compressed block; `body` = the rest, shown under Full Macro Note. head + body is the whole note.
  - `_markdown_for_display(text)` — two-space hard break on every source line, because these notes put `**As of date:**` / `**Horizon:**` and each signal-board row on consecutive lines with no blank line between and Markdown would fold them into one paragraph; paragraphs in the notes are single lines (up to ~1,100 chars) so authored Markdown is unaffected. Also applies `_escape_importance_flags`.
  - Closed in Dec 2026: CAD (and CHF, NOK, SEK, INR, ZAR) are now mapped in `SCOPE_FILES` and selectable in the picker, and the newest CAD note (9 September, `**As of date:**`) is ranked latest by the shared ordering.
- `tab_release_search(sidebar_state, command_state)` — query / scopes / themes / levels / time-window / release-type / countries / deep-search. Results shown as Cards or Table.
- `tab_theme_monitor(sidebar_state)` — focused recap per theme (Inflation/Labor/…) with time-window + scope + countries filter.
- `_release_sort_key(r)` — date-or-min sort key used by catalogue.
- `tab_country_release_catalogue()` — country selector built from `COUNTRY_SOURCE_PRIORITY.keys()`. Loads only the country's allow-listed source files (frozen by default; live optional). Groups releases by `normalize_release_name` and renders a sortable dataframe; row click opens latest + previous + earlier occurrences with optional latest-vs-previous compare.

### Entry point

- `main()` — order: `sidebar()` -> `_handle_scope_change(state['scope'])` -> `apply_theme()` -> header row (`page_header` + `_header_scope_picker`) -> `Current scope: {scope}` caption -> 6 tabs: **Trading**, Week Recap, Weekly Monitor, Macro Synthesis, Macro Notes, Country Release Catalogue. `st.tabs` opens on its first tab, which is what makes Trading the landing page.
- `if __name__ == "__main__": main()`.

---

## core/

### core/config.py — configuration constants

Pure-data module. Defines every constant the rest of the app keys off.

**GitHub source** — `GITHUB_OWNER`, `GITHUB_REPO`, `GITHUB_BRANCH`,
`GITHUB_NOTES_DIR`, `GITHUB_TOKEN` (env-driven, defaults to
`jeangaga/mon-mini-chat-bot/main/notes`).

**Cache** — `PROJECT_ROOT`, `CACHE_DIR` (auto-created), `CACHE_TTL_SECONDS`.

**Scope taxonomy** — `REGION_SCOPES` (USD/EUR/DM/EM), `CURRENCY_SCOPES_DM`
(7), `CURRENCY_SCOPES_EM` (9), `PM_SCOPES` (4), `ALL_SCOPES`, `SCOPE_GROUP`,
`REGIONS` (alias).

**Scope→files** — `SCOPE_FILES` maps each scope to `{frozen_week, live_week,
pm_style, macro_note}` filenames. `REGION_FILES` is an alias. `ALL_NOTE_FILES`
is the deduped union.

**Research layers and freshness** — `CORE_RESEARCH_SOURCES`
(`trading`, `macro_note`, `frozen_week`), `OPTIONAL_RESEARCH_SOURCES`
(`live_week`), `RESEARCH_SOURCE_LABELS`, `APP_TIMEZONE` (`Europe/Paris`) and
`FRESHNESS_THRESHOLDS` (`trading_current_max_business_days` 1,
`trading_aging_max_business_days` 3, `macro_note_recent_max_days` 14,
`macro_note_aging_max_days` 28, `catchup_gap_business_days` 2). The
thresholds are read by `core/freshness.py`; nothing in the page hard-codes
them.

**Markers** — `MARKER_PREFIX = "<<"`, `MARKER_SUFFIX = ">>"`, `BLOCK_STEMS`
(known stems per kind).

**Importance** — `IMPORTANCE_LEVELS`, `IMPORTANCE_LABELS`.

**Themes** — `THEME_KEYWORDS` maps theme name → list of detection keywords,
`ALL_THEMES`.

**Countries** — `COUNTRY_ALIASES` (canonical name → aliases),
`SCOPE_COUNTRIES` (scope → countries), `REGION_COUNTRIES` (alias).

**Country source priority** — `COUNTRY_SOURCE_PRIORITY` maps each country to
`{frozen: [...], live: [...]}`. This is the allow-list that prevents a US
catalogue query from pulling EUR_WEEK rows.

**Helpers**

- `sources_for_country(country, *, include_live=False)` — ordered file list, country-specific first then regional fallback. Live appended only when toggle on.
- `country_source_status(filename)` — classifies as `frozen` / `live` / `other` for UI badging.
- `_SCOPE_DEFAULT_COUNTRY_OVERRIDES` — `{EUR: "Eurozone", DM: "UK", EM: "China"}`.
- `default_catalogue_country(scope)` — representative country for catalogue tab when scope changes. Region scopes use overrides; currency scopes pick the single mapped country; PM scopes return None.

### core/loaders.py — fetch with cache fallback

`LoadResult` dataclass: `filename, text, source ∈ {cache, github, cache-stale}, fetched_at, error, blob_sha`. `fetched_at` is when that copy was downloaded (the cache file's time for a cached copy) — never the time of the run. `blob_sha` is the git blob id of the file, `""` when there is no text.

- `git_blob_sha(data)` — `sha1(b"blob <len>\0" + data)`, the id GitHub shows for a file. Computed locally from the bytes served, so knowing which version of a file is on screen costs no extra request. This is the identifier the Trading briefs cite for the research they read.
- `_cache_path(filename)` — path under `data/cache/`, with `/` -> `__`.
- `_read_cache_entry(filename)` → `(text, mtime, blob_sha)`; `_read_cache` wraps it; `_write_cache(filename, text)` — silent on OSError. The cache is written **byte for byte** (`write_bytes`), so a cached copy has the same blob id as the download. Text-mode writes on Windows used to turn every `\r\n` into `\r\r\n`; copies written that way are repaired when read. The text handed to the app has `\n` line endings, as before.
- `load_file(filename, *, force_refresh=False)` — fresh-cache hit if age < TTL **and** the copy was downloaded in the current refresh generation; else GitHub via `utils.github.fetch_file`; on failure, returns stale cache if any, else error-only LoadResult. A missing file comes back with `error` starting `not found (404)`.
- `invalidate_cache()` — bumps `_GENERATION`, so the next load of every file goes to GitHub. Called by the sidebar's Refresh button; before it existed a refresh inside the TTL was answered from disk. A counter rather than a timestamp, because file mtimes and `time.time()` do not tick together on Windows. `_FETCHED_IN` records the generation each file was last downloaded in.
- `load_many(filenames, *, force_refresh=False)` — list comprehension over `load_file`, skipping empty filenames.
- `load_all_notes(*, force_refresh=False)` — convenience over `ALL_NOTE_FILES`.

### core/parsers.py — marker-based parsing

Two-layer parser: file → blocks → releases. **Critical regression-tested code.**

**Dataclasses**

- `Block` — `stem, source_file, raw_text, data_window, data_window_start, data_window_end`. Properties `region` (derived from stem) and `kind` (`frozen_week / live_week / pm_style / macro_note`).
- `Release` — `source_file, block_stem, region, kind, title, importance, date_str, countries, themes, raw_block`. Property `importance_rank = len(importance)`.

**Sets / regexes / commentary filters**

- `_KNOWN_SCOPES`, `_SHARED_STEMS` — recognized prefixes.
- `_PARAGRAPH_SPLIT`, `_DAY_HEADER_RE`, `_DATA_WINDOW_RE`, `_RELEASE_FIELD_RE`, `_TITLE_DASH_RE` — regexes.
- `_TITLE_SKIP_PREFIXES` — tokens that disqualify a line as a title.
- `_COMMENTARY_PREFIXES`, `_NARRATIVE_PHRASES` — strings used by the commentary-fragment guard.

**Stem helpers**

- `_all_known_stems()` — flattens `BLOCK_STEMS`.
- `_stem_to_region(stem)` — `USD_WEEK_LIVE_MACRO -> USD`, `WEEKPM -> ""`.
- `_stem_to_kind(stem)` — suffix-based.
- `_marker_regex(stem)` — `<<STEM_BEGIN>>(.*?)<<STEM_END>>` with DOTALL.
- `_stem_from_filename(filename)` — uppercase basename minus extension.

**Block extraction**

- `extract_blocks(text, source_file, *, split_weekly=True)` — finds every marker pair, optionally splits each block by inline `Data window:` headers. Falls back to a single-block extraction when the file has no markers.
- `find_data_windows(text)` — list of `(label, start_date, end_date, match_start, match_end)`.
- `split_block_by_data_window(block)` — splits a Block into per-window sub-Blocks; returns `[block]` if none found.
- `block_data_window(block)` — `(label, start_date, end_date)`. Prefers explicit header; otherwise infers from min/max release dates.

**Release extraction (the gnarly part)**

- `_is_day_header_line(line)` / `_is_day_header_paragraph(p)` / `_strip_day_header_lines(p)` — strip `MONDAY 13 APR 2026` markers.
- `_has_release_signals(text)` — true when text contains structured fields (`Importance:`, `Release Date:`) or a country-dashed title.
- `_looks_like_title_line(line)` — title heuristic. Wires the commentary guard in.
- `_looks_like_commentary_fragment(line)` — rejects narrative prose: matches `_COMMENTARY_PREFIXES`, then narrative phrases, then long-dashless prose with > 16 words.
- `_looks_like_preamble(p)` — first-paragraph title detection.
- `_best_title_line(p)`, `_first_meaningful_line(text)`, `_clean_title(title)` — title normalization.
- `extract_releases(block)` — main entry. Splits raw_text on importance flags, runs the title guard, extracts `(title, importance, date_str, countries, themes)`, returns list of `Release`.

**Weekly section spine (A–I)**

The canonical WEEK object is a lettered spine. **The letter is the parser
identifier**; the title after it is never matched on.

- `LETTER_SECTION_IDS` — `A→synthesis, B→scoreboard, C→archive, D→central_bank_tape, E→signal_tension, F→key_releases, G→red_team, H→fx_consensus, I→compressed`. `SECTION_ID_LETTERS` is the inverse; `WEEK_SECTION_LETTERS` the ordered list.
- `NARRATIVE_SECTION_IDS` — `{signal_tension, key_releases, red_team, fx_consensus, compressed}`. These sections *quote* releases, so anything parsed out of them would surface as a phantom peer card duplicating the real archive entry. Display layers exclude them from the data stream. `archive`/`synthesis`/`scoreboard` are deliberately **not** in this set — C carries the real releases.
- `_TOP_SECTION_RE` — `^#{0,6}\s*([A-I])\.\s+(.+)$`. **The markdown heading level is deliberately not part of the contract.** One real `USD_WEEK.txt` carried the same spine three ways at once — bare `A.` (99 lines), `# A.` (9) and `## A.` (9) — because the note author changed heading style partway through the archive. Both hashed weeks parsed as *zero* sections (no A, no I, and their releases mis-parsed) until the prefix was allowed. What identifies a section is the letter plus the ALL-CAPS guard, never how many hashes precede it.
- `_strip_heading_marker(line)` — drops a leading `#`…`######` so `# I. COMPRESSED WEEK NOTE` and `I. COMPRESSED WEEK NOTE` produce the same `header`. Applied wherever a header is captured for display (`split_top_level_sections`, `extract_week_sections`, `extract_week_summary`, `extract_macro_synthesis`), so expander labels never show stray hashes.
- `_top_section_letter(line)` — letter of a top-level header, else None. Requires the line to be ALL-CAPS (`_is_upper_header`) so prose beginning `A. The Fed…` and the numbered sub-headings inside a release (`1. Reuters Data`, `3. Comment - Economist Layer`) never register as spine entries. Legacy mixed-case `C. Full Release Archive` still passes via `_is_synthesis_header_line`.
- `weekly_section_of(line)` — letter first, then the unlettered ALL-CAPS name patterns. `D. CENTRAL BANK TAPE` and a bare `CENTRAL BANK TAPE` are indistinguishable to every caller.
- `extract_week_sections(block)` — **the normalising primitive.** Returns ordered `{"letter", "id", "header", "body", "lettered"}` dicts. Old notes (A–C lettered, D–G unlettered, no H/I) are mapped onto the same canonical letters, with `lettered=False` recording that it was inferred. Accepts a Block or a raw string.
- `week_section_text(block, section_id)` — one section's body, or `""`. Joins duplicates rather than dropping them.
- `extract_pm_summary(text)` / `PM_SUMMARY_FIELDS` — **pure, per release block.** Newer releases open with `PM FLASH:`, `PM READ-THROUGH:` and `PM DEBATE & KEY TAKEAWAYS:` between `Importance:` and `1. Reuters Data`. Returns `[(field, value)]` in that canonical order for the fields present with a non-empty value, `[]` otherwise. Exact markers at line start only; each value runs to the next PM field or to `1. Reuters Data` (bare or `### `-prefixed), so detailed sections — or a following release — are never captured; first occurrence wins. Values have line breaks/whitespace collapsed and the author’s internal sub-labels (`Debate:`, `Key takeaways:`, `Professional insight:`) removed; nothing is reworded.
- `split_subsections(text)` / `subsection_titles(text)` / `filter_subsections(text, titles)` — the `###` layer *inside* a section body (H and I carry these). Splits on exactly three hashes: `####` and deeper are content within a subsection, and splitting on them would flatten the note's own hierarchy. Text before the first heading is returned under an empty title so nothing is lost, and `filter_subsections` always keeps it (it belongs to no subsection, so it can't be selected against). `titles=None` means keep everything; `[]` keeps nothing.
- `has_week_section(block, section_id)` — whether the header exists at all. Deliberately distinct from "non-empty body": a `D` holding only the *No validated central-bank tape supplied for this window.* sentinel is present-but-empty, and the UI should say so rather than hide it.

`split_top_level_sections` is letter-only (A–I) and so returns just A–C for old
notes; use `extract_week_sections` when you want both formats normalised.

**Integration helpers**

- `blocks_from_load_results(results)` / `releases_from_load_results(results)` — convenience over a list of `LoadResult`.

### core/normalize.py — release-name canonicalization

Maps free-form release titles to canonical recurring-release names with theme
and confidence. **Pure, regression-tested.**

- `_RULES` — ordered list of `(compiled_regex, canonical_name, theme, confidence)` tuples. Specific rules first (e.g. `"non-farm payrolls"`), generic fallback last. Covers Inflation, Labor, Policy, Growth, External, Housing.
- `normalize_release_name(title)` — returns `(canonical_name, theme, confidence ∈ {High, Medium, Low})`.
- **PMI family** — `Chicago PMI`, `ISM Manufacturing PMI`, `ISM Services PMI`, `Manufacturing PMI Flash`, `Services PMI Flash`, `Composite PMI Flash`, `Manufacturing PMI`, `Services PMI`, `Composite PMI`, then generic `PMI`. These were one catch-all rule until it was found to be losing data: because the catalogue dedups on `(country, name, reference_period)`, a single `PMI` bucket meant only the first PMI per month survived — 41 US PMI releases displayed as 9. Rules use lookaheads so token order in the title doesn't matter (`Flash Manufacturing PMI` == `Manufacturing PMI Flash`), and every sector rule requires `PMI` so a non-PMI line can't be captured.
- `is_known(title)` — confidence in {High, Medium}.
- `release_key(release)` — stable dedup key `f"{country}|{normalized_name}|{date}|{importance}"`. Used to detect duplicate parses of the same Reuters event across files.
- `dedup_releases(releases)` — keeps first occurrence by `release_key`.
- **Catalogue dedup is narrow on purpose** (`streamlit_app._catalogue_dedup`). It collapses (a) the same `catalogue_key` seen in a *different* source file — the live and frozen parse of one event, frozen winning by ordering — and (b) an exact `release_key` repeat. It does **not** collapse two releases sharing a key *within one file*: those are different releases the normalizer can't yet tell apart (Nationwide vs Halifax house prices, New vs Existing home sales, Nationwide vs Tokyo CPI). The old key-only rule dropped 41 rows from the real archive with nothing in the UI to indicate anything was missing. A duplicate-looking row is a far better failure than a vanished release. **Frozen sources come first in `sources_for_country`, so frozen wins over live duplicates.**

### core/render.py — Streamlit widget helpers

All functions touch `st.*`.

- `render_research_text(text, *, empty="(no content)")` — **the one place research text is displayed** on the research pages. Default: `st.markdown(to_markdown(text))`, an article. With the sidebar switch on (`raw_text_mode()`, session key `RAW_TEXT_KEY`): `st.code(text)`, the stored text verbatim, as every block was shown before V2. Used by `render_block`, `render_release_card`, `render_central_bank_tape`, `render_week_summary`, `render_week_note_sections`, the Macro Synthesis expanders, the catalogue's raw blocks and the Trading sections. The catalogue export stays `st.code` (it exists to be copied).
- `render_trading_text(text, role, *, empty="(no content)")` — the same contract for one section of a Trading Brief: `st.markdown(trading_markdown(text, role))`, or `st.code(text)` in raw-text mode. Called only from `streamlit_app._render_trading_body`.
- `keyed_container(key, **kwargs)` — `st.container(key=...)` → CSS class `st-key-<key>`; a plain container on Streamlit < 1.39.
- `source_badge(result)` — formats `LoadResult` source + timestamp.
- `importance_chip(flag)` — formats importance flag with label.
- `render_block(block, *, min_importance=None, levels=None)` — block header + filtered release cards or raw code dump.
- `render_release_card(release, *, default_expanded=False, pm_summary=False)` — collapsed-by-default expander showing title, metadata, raw block. `pm_summary=True` (opted in **only** by the Weekly Monitor archive loop) adds one `st.caption` directly under the expander with the release’s three PM texts on hard-broken lines — no labels, no box, small proportional type — readable without expanding. Streamlit cannot place content inside a collapsed expander’s header, so the lines sit immediately below the expander box. A release without the fields renders exactly as before; `render_block` and `render_release_list` do not opt in.
- `render_release_list(releases, *, empty_message="...", limit=None)` — count caption + list of cards, optionally capped.
- `render_load_status(results)` — caption with loaded/stale/missing counts.
- **Research status panel** (Trading tab; presentation only — every date, age and status comes from `core/freshness.py`):
  - `render_research_status(status)` — the `Research status` expander, open by default, inside a keyed container (`RESEARCH_STATUS_KEY` = `research-status` → CSS class `st-key-research-status`; falls back to a plain container on Streamlit < 1.39). One Markdown table (`research_status_table`): a row per core layer and the retrieval row, with a small coloured dot per status phrase (`:green[●]` ok, `:orange[●]` warn, `:red[●]` alert, `:gray[●]` neutral — Streamlit colour directives, no HTML). Then the attention lines, then a caption saying the retrieval time is not a research date. **LIVE WEEK is never a row.**
  - `render_research_details(status)` — body of the collapsed section: the optional source's line, the per-file table (`research_files_table`: source, file, retrieved in Paris time, state, version id), each layer's evidence lines, and the limitations.
  - `_cell(text)` — escapes every Markdown / Streamlit-significant character, so a statement quoted from a research file is shown literally and can add no markup.

### core/article.py — research text -> safe Markdown

Pure module, no Streamlit. The research files are plain text with light,
inconsistent markup; this turns them into Markdown that `st.markdown` renders
as an article. It only **adds or escapes** markup — it never drops, reorders or
rewrites content — and it emits **no HTML**, so the result is always rendered
with Streamlit's default `unsafe_allow_html=False`.

- `to_markdown(text, *, heading_level=4, min_heading_level=3, shorten_links=True, enrich=None)` — the converter. `enrich` is an optional hook object (`paragraph(line)`, `bullet(text)`, `cell(text)`, `accept_table(rows)`) consulted before the standard treatment of a prose line, a list item, a table cell and a run of `a | b` rows; each hook returns None to leave the text alone. Only the Trading page passes one (`core.event_format.TradingEnricher`); with `enrich=None` the output is exactly what it was before the hook existed (pinned by `tests/test_article.py` and `tests/test_trading_format.py`). Strips `<<..._BEGIN/END>>` marker lines; ALL-CAPS heading lines → `####`; authored `#` headings kept but demoted to at most `min_heading_level`; `-` / `*` / `•` / `–` bullets and `1.` lists kept; `a | b | c` rows and whitespace-aligned columns → tables when the first row looks like a header (otherwise a fenced `text` block, so columns stay aligned); rule lines → `---`; short lines ending in `:` → bold lead-ins; consecutive short lines keep their line breaks (two-space hard break); long lines are paragraphs; a lone `1. Title` line → bold sub-heading; then `promote_list_labels`.
- `escape_inline(text, *, shorten_links=True)` — escapes `$`, `~`, `<`, backticks and bare `**`–`****` flags; bare URLs become `[domain](<url>)`.
- `escape_literals(text)` — for text that is **already Markdown** (compressed week notes, macro notes): escapes only `$` and `~`, skipping code spans and fenced blocks.
- `promote_list_labels(text)` — bolds a short stand-alone line that introduces a list ("Regime", "Scoreboard"); skips fenced blocks.
- `strip_markers`, `is_caps_heading`, `link_label`, `MARKER_LINE_RE` — helpers, also used by `core/trading.py`.
- `guard_prose_line(text)` — the line-start guards (link definition, accidental list / heading / code), exported for `core/event_format.py`.

Markdown pitfalls it guards against (each has a test): `$…$` → LaTeX, `~…~` → strikethrough, `<tag>` swallowed, `****` eaten as emphasis, `[TAG]:` at line start read as a link definition (the line vanishes), a paragraph glued onto the list above it, `---` under a line turning it into a heading, indented lines becoming code.

### core/trading.py — TRADING file parser

Pure module, no Streamlit, **independent of `core/parsers.py`** (the WEEK
parser is not involved and was not changed).

- `trading_filename(scope)` → `"<SCOPE>_TRADING.txt"`.
- `parse_trading_note(text, *, scope="", source_file="")` → `TradingNote(scope, source_file, title, header_lines, status, as_of, as_of_label, as_of_date, sections, structured, text)`. Never raises; an empty or prose-only file gives `structured=False` and the page shows `text` in full.
- `TradingSection(letter, title, header, role, body)`; `TradingNote.by_role(role)`.
- Section headers are `A. TITLE` lines (optionally behind `#`–`####`) whose letters ascend and whose title starts with an ALL-CAPS word — so "A. Smith said…" inside a paragraph is not a header. Unlettered ALL-CAPS headings before the spine (PM FLASH) and after it (OPEN RESEARCH GAPS, METHODOLOGY FEEDBACK, … MAINTENANCE RULES) become sections too.
- `classify_title(title)` — role from the **words in the title** (`_ROLE_RULES`), never from the letter: `flash`, `scenario`, `impulse`, `recent`, `today`, `ahead` (expectations / positioning / thesis / catalyst / looking ahead), `compressed`, `baseline`, `appendix`, else `other`. `READING_ROLES` is the on-page order; `ROLE_TITLES` the display names.
- `extract_as_of(lines)` → `(label, value_as_written, date_or_None)` from `AS_OF:` (the future metadata key), "Last analytical update:", "Initialized and updated:", "Updated:", "As of:", "Initialized:" (first match in that priority). `parse_date` reads `9 December 2026` and ISO `2026-12-09`. The value is quoted as written in the panel's details; the parsed date is the research date the Research status panel ages.
- `METADATA_KEYS` / `METADATA_LINE_RE` — the forward-compatible `KEY: value` header lines (`AS_OF`, `TIMEZONE`, `CATCHUP_THROUGH`, `MACRO_NOTE_AS_OF`, `MACRO_NOTE_VERSION`, `WEEK_DATA_END`, `WEEK_SOURCE_VERSION`, `LIVE_WEEK_DATA_END`, `LIVE_WEEK_SOURCE_VERSION`, `RESEARCH_STATUS`). Such a line is never taken for an ALL-CAPS section heading. No published file uses them yet.
- Every non-blank, non-marker source line ends up in `title`, `header_lines` or exactly one section body (pinned by `tests/test_trading.py`). A second `BEGIN/END` block in the file is kept as an "Additional content in this file" section.

- `ROLE_ANCHORS` — the in-page anchor of each reading role (`pm-flash`, `macro-scenario`, `macro-impulse`, `recent-developments`, `yesterday-today`, `looking-ahead`): fixed, unique, the same for every currency.
- `heading_parts(title)` / `section_subtitle(section)` — what a source header adds to the role's display title: the part after the dash when the first part says the same as the role title ("MACRO SCENARIO — 3–6 MONTHS" → "3–6 MONTHS"), the whole title when the source names the section differently, "" when there is nothing more. Never reworded.
- `header_summary(note)` → `HeaderSummary(horizon, caveats)`: the header's `Horizon:` / `Windows:` line and its caveat lines (`Limitations:`, `Research completion:`, `Completion gate:`, `Caveats:`, or a `Status:` line containing provisional / incomplete / partial / gap(s) / unverified / not exhaustive / not certified / not comprehensive), each exactly as written.

File format today (11 files: AUD, BRL, CNH, EUR, GBP, JPY, MXN, NOK, SEK, USD, ZAR): title line, header lines, `PM FLASH` (not in every file), `A. RESEARCH BASELINE & COVERAGE`, `B. MACRO SCENARIO`, `C. MACRO IMPULSE`, `D. RECENT MARKET DYNAMICS`, `E. YESTERDAY / TODAY`, `F. MARKET EXPECTATIONS, POSITIONING & TRADING THESIS`, `G. FORWARD CATALYST MAP`, then unlettered appendices. No file has a "Compressed Week Note" section yet.

### core/event_format.py — Trading sections: events, labels, importance

Pure module, no Streamlit, no HTML. It gives a Trading section a reading
structure by adding Markdown around text the file already contains.
**Preservation guarantee:** no word, number or importance flag is added,
dropped, changed or moved; `account(source, markdown)` checks exactly that
and is run on every real Trading file in the local cache by the tests.
**Fallback:** every hook returns None when it does not recognise a structure
with confidence, and the standard renderer then shows the line as it always
did.

- `trading_markdown(text, role)` = `to_markdown(text, enrich=enricher_for(role))`. `enricher_for(role)` reads `TRADING_FORMAT` (`core/config.py`): `flash` labels in bold only; `scenario` labels and label headings, no events; `impulse` / `recent` / `today` / `ahead` events, labels and headings; `other` events and labels; `baseline` / `appendix` / `compressed` not listed → None → the standard renderer.
- Dates — `parse_leading_date(text)` → `(date as written, rest)` or None. Forms: `10 Nov`, `2–5 Nov`, `29 Nov–5 Dec`, `October 8`, ISO, each optionally with a written year and a leading weekday. Months are capitalised English names, abbreviated or full; the day must be followed by a word boundary ("9 Decline" is not a date).
- Events — `parse_event(line)` → `Event(date, title, body, flags)` or None. The title is the text between the date and a structural colon when `_valid_title` accepts it (≤ `TITLE_MAX` 90 chars, ≤ `TITLE_MAX_WORDS` 14, opens with a capital or a figure, no sentence break, no link, no markup). A date followed by a bare figure is a quote row, not an event. `event_markdown(event)` → `` `date` **title** :orange[★★★]`` + hard break + commentary; an event with no title and no flag stays on one line. Inside the commentary, a date that opens a later sentence becomes a chip only when it is not earlier than the previous one (`_not_earlier`), so a reference to a prior release is not presented as a new event.
- Importance — `stars(flag)`; flags are standalone runs of 1–4 asterisks (`_FLAG_TOKEN_RE`) before or after the date, in a `date | **** | event | commentary` row (`_pipe_event`), at the start of a list item, or alone in a table cell (`_FLAG_CELL_RE`, incl. `** / ***` and a bracketed note). Never inferred; five or more asterisks, asterisks inside a word and Markdown bold are not flags.
- Labels — `split_label(line)` (paragraph-opening `Label: body`, ≤ `LABEL_MAX` 60 chars / 7 words; a full-line label up to 90 chars / 12 words), `is_analytical_label(label, vocabulary=None)` against `TRADING_ANALYTICAL_LABELS` (case-insensitive, exact or leading-phrase match). Known label + body ≥ `TRADING_LABEL_HEADING_MIN_BODY` → `##### Label` + paragraph; otherwise `**Label:** body`. `qualified_caps_heading(line)` → `####` for "CAPS HEADING (lower-case note)". `_label_row` renders headerless `Label | evidence` rows as `**Label** — evidence`.
- `TradingEnricher` — the hook object: `paragraph`, `bullet`, `cell`, `accept_table` (declines a run of `a | b` rows whose first row is a sentence, i.e. has no header row).
- Accounting — `word_tokens`, `number_tokens`, `account(source, markdown)` → list of problems (word sequence, number sequence, multiset of flag lengths ≥ 2).

Known limits: a title exists only where the file writes `date Title: text`; a date written in another language or without a capitalised month is not recognised; when a paragraph holds several events only sentence-opening dates are set apart; the colon or dash that separates a date from its title or text is replaced by the layout.

### core/freshness.py — research freshness and continuity

Pure module, no Streamlit, no network. Answers, for one scope, "how old is
each research layer?" and "was the Trading brief built on the latest WEEK and
Macro Note?", from what the files state. It reuses `core.trading`
(`parse_trading_note`) and `core.parsers` (`extract_blocks`,
`extract_macro_note_versions`, `block_data_window`) and adds no parsing of
WEEK content of its own.

**Three core layers, one optional source.** Trading, Macro Note and Frozen
WEEK are produced independently and are the only inputs to the panel's rows,
attention lines and `core_complete`. LIVE WEEK is optional: Trading does its
own catch-up research (the Dynamic Catch-Up Protocol), so a missing, empty or
old LIVE file is not a deficiency. `_live_status` fills only
`ResearchStatus.optional`; a test asserts the rows are byte-identical across
nine LIVE states.

**Four dates kept apart** — research as-of; coverage (WEEK data-window end,
Trading's explicit catch-up-through); incorporation; retrieval.

- Time: `paris_utc_offset`, `to_paris`, `paris_today`, `fmt_stamp` —
  Europe/Paris by the EU rule (last Sunday of March / October, 01:00 UTC);
  the interpreter has no tz database and no dependency was added.
  `fmt_date` / `fmt_window` are locale-independent.
- Prose dates: `scan_dates`, `first_date`, `scan_ranges`. A day and month
  with no year ("latest block 29 Nov–5 Dec") is resolved against the date of
  the note citing it (`_infer_year`: not after that date plus a week), and is
  skipped — not guessed — when there is no such anchor.
- Ages: `business_days_elapsed` (Mon–Fri, no holiday calendar),
  `classify_trading_age`, `classify_macro_age`, `trading_freshness` (ages
  from the catch-up date when it is `catchup_gap_business_days` or more
  before the as-of date, and says so), `macro_freshness`, `week_age_text`
  (neutral: a frozen WEEK is never classified stale).
- `LayerFile` / `layer_file(kind, filename, result, requested=True)` — a
  loader result with its retrieval `state`: `github`, `cache`, `stale`,
  `missing` (404), `failed` (network, no copy), `empty`, `not_configured`,
  `not_requested`.
- Trading: `read_trading_metadata(note, scope)` → `TradingMeta` (as-of date
  and text, catch-up-through, `KEY: value` metadata, and a `SourceRef` per
  cited source). Dates come only from the header lines, the metadata keys and
  the RESEARCH BASELINE section. `_baseline_ref` reads both layouts in use:
  `FILE blob <id>; latest block <dates>` and the labelled
  `File:` / `As-of date:` / `Latest saved data window:` / `GitHub blob:`.
  `classify_version_id` sorts identifiers into `git-blob`, `date`, `other`;
  only like is compared with like.
- Macro Note: `macro_header_dates(text)` (the opening 14 non-empty lines, all
  spellings in use, Markdown dressing stripped), `describe_macro_version`,
  `order_macro_versions(blocks)` — **the single ordering, also used by the
  Macro Notes tab** — and `undated_above_latest`.
- WEEK: `scope_blocks`, `foreign_block_scopes`, `week_windows`,
  `latest_week_window` — the furthest DATA WINDOW end, wherever the block
  sits; unreadable windows are counted and ignored; a block filed under
  another currency is never used.
- `assess_incorporation(ref, current, trading)` → `Incorporation(status,
  tone, evidence, summary)`: **Incorporated** (same git blob, or the cited
  block is still the latest), **Newer research available**, **Not yet
  incorporated**, **Newer coverage available**, **Incorporation unverified**,
  **Unavailable**. A source dated before the Trading brief is never reported
  as incorporated on that ground.
- `summarize_retrieval(files)` — the retrieval row: counts by state and the
  **oldest** download time among the copies shown.
- `build_research_status(scope, files, today, *, thresholds=None,
  week_blocks=None, trading_note=None)` → `ResearchStatus(rows, attention,
  details, optional, limitations, incorporation, core_available, trading,
  macro_latest, week_latest)`. `week_blocks` / `trading_note` take what the
  page has already parsed.

Real-file findings behind these rules (Dec 2026 audit): windows span 4 to 43
days and end on any weekday; `CHF_WEEK.txt` is not newest-first and holds one
block under `CNH_WEEK` markers; the Trading briefs cite the git blob ids of
the files they read, which match the current files for both sources in 10 of
11 briefs (NOK's brief predates `NOK_MACRO_NOTE.txt`); only BRL states an
explicit catch-up-through date; the four LIVE files are empty.

### core/theme.py — title, stylesheet, header

- `APP_TITLE` = "Macro Trading Desk", `APP_SUBTITLE` = "Global Macro Research & Investment Intelligence".
- `load_css()` — text of `assets/style.css`, or `""` if missing (the app then renders with the plain theme).
- `apply_theme()` — injects the stylesheet; `page_header(container)` — the title block.
- These are the **only two** `unsafe_allow_html=True` calls in the app, both on static strings written in this repository. Research text must never be passed through `unsafe_allow_html`; `tests/test_research_rendering.py` fails if a third call appears anywhere.

Colours and base font: `.streamlit/config.toml` (`base = "light"`, primary
`#183A61`, background `#F7F8FA`, text `#1F2937`). `assets/style.css` adds
spacing, heading hierarchy, a 92ch reading measure, URL wrapping, table
scrolling and two breakpoints (≤1200px: narrower page margins; ≤640px: phone).
It selects on `data-testid` attributes and ARIA roles — plus one keyed
container, `.st-key-research-status` (Streamlit's documented hook for styling
one container), which lets the Research status table wrap on a phone — never
Streamlit's generated class names, and never on a tag where a role exists: tabs are
`button[role=tab]` in Streamlit ≤ 1.4x and `div[data-testid=stTab][role=tab]`
on Streamlit Cloud's newer release, which also dims captions with an extra
`opacity` (reset in the stylesheet). Check the deployed app after a styling
change, not only the local one.

### core/search.py — filter/sort/command-parse

Pure module, no Streamlit.

**DataFrame**

- `releases_to_dataframe(releases)` — pandas DataFrame, sorted by `(importance_rank desc, date desc, title asc)`.

**Filter**

- `_haystack_metadata(r)` — default search blob: `title + countries + themes + region + release_type` (excludes raw_block unless deep search is on).
- `filter_releases(releases, *, query, regions, min_importance, levels, themes, countries, kinds, source_files, release_types, since, until, deep_search)` — single-pass filter with `levels` overriding `min_importance`. Drops releases whose date can't be parsed if a `since/until` is given.

**Theme / type**

- `inflation_releases(releases)` — alias for `theme_releases(releases, "Inflation")`.
- `theme_releases(releases, theme)` — filters by `THEME_KEYWORDS[theme]`, sorts by importance/date/title.
- `release_types_for(releases, scopes=None, countries=None)` — distinct canonical release names for the dropdown.

**Time window**

- `time_window_to_since(label, today=None)` — UI label → `datetime.date` or None (`All`).

**Command bar**

- `_SCOPE_ALIASES` — `US -> USD`, `UK -> GBP`, etc.
- `_resolve_scope(token, valid_scopes)` — alias resolver.
- `parse_command(cmd)` — handles `QUICK2USD`, `QUICK EUR`, and free-form `"**** inflation EM"`. Returns `{regions, min_importance, themes, query}`.

---

## utils/

### utils/github.py — GitHub fetch

- `GitHubFetchError` — raised on network/auth/404.
- `raw_url(filename)` — `raw.githubusercontent.com/<owner>/<repo>/<branch>/notes/<filename>`.
- `contents_api_url(filename)` — `api.github.com/repos/<owner>/<repo>/contents/notes/<filename>?ref=<branch>`.
- `fetch_file(filename, timeout=10.0)` — Contents API if `GITHUB_TOKEN` set (token + 5000 req/h limit), else raw.
- `_fetch_via_raw(filename, timeout)` / `_fetch_via_contents_api(filename, timeout)` — internals; the latter base64-decodes the response.
- `probe_file(filename, timeout=5.0)` — HEAD request, returns Content-Length or None.

### utils/text.py — text helpers

Importance, country, theme, date, release-type extraction. Pure module.

**Importance**

- `_IMPORTANCE_RE` — standalone `*` to `****` regex.
- `max_importance(text)` — longest run of `*` found, or None.
- `importance_rank(flag)` — `len(flag)`, 0–4.

**Countries**

- `_build_country_patterns()` — compiles per-country regex with **word boundaries** (`(?<!\w)alias(?!\w)`). This was added to fix a bug where `US` matched `BUSINESS`.
- `_COUNTRY_PATTERNS` — module-level cache.
- `detect_countries(text)` — list of countries matched anywhere.
- `country_from_title(title)` — at most one country, scanning only the first line.

**Themes**

- `detect_themes(text)` — list of themes whose keywords appear in `text`.

**Dates**

- `_DATE_PATTERNS` — four regexes for `13 Apr 2026`, `Apr 13, 2026`, `2026-04-13`, `13/04/2026`.
- `_MONTH_ABBR` — month abbr lookup.
- `first_date_string(text)` — first match, no parsing.
- `parse_release_date(text)` — `datetime.date` or None. Heuristic for US vs DD/MM order.

**Titles**

- `_PERIOD_PARENS`, `_TRAILING_DATE`, `_SEPARATORS` — regex/string patterns.
- `release_type(title)` — strips country prefix, period parens, trailing date. `"United States - PPI Final Demand (Mar)"` -> `"PPI Final Demand"`.

**Misc**

- `collapse_blank_lines(text)` — `\n\n\n+ -> \n\n`.
- `any_keyword(text, keywords)` — case-insensitive match.

---

## tests/ — regression suites

Each suite is a standalone script printing `N ok, M fail` and exiting non-zero
on failure. Run them all with `py run_tests.py` (34 suites, 1791 assertions,
currently 0 failures). Individual suites still run directly, but the twenty that
import `streamlit_app` need the stub on `PYTHONPATH` — use the runner, or
`-k <name>` to narrow it.

`test_catalogue.py` predates the `N ok, M fail` convention and self-reports
with bare asserts, so the runner shows it as `PASS (asserts, no count)`.

- **test_article.py** (57 checks) — `core.article`: marker stripping, ALL-CAPS heading detection and its false positives, escaping of `$` `~` `<` backticks and bare importance flags, URL → link with the domain as label, bullets and numbered lists, hard line breaks vs paragraphs, pipe / aligned tables (header-like first row required), and "no word of the input is lost".
- **test_trading.py** (61 checks) — `core.trading` on synthetic fixtures shaped like the live files: the full A–G spine with PM FLASH and appendices, an early template with other section names, a spine written with `##` headings and its own compressed section, prose-only / truncated / empty / marker-only / out-of-order / two-block files, `classify_title` on every title seen in the archive, the five "as of" header variants, and a no-line-lost check.
- **test_deploy_guard.py** (24 checks) — the deployment guard: untouched modules under the stub, the guard sitting above the first project import, the reload decision, the stamp following edits and new files, which modules count as the project's, and end to end with the stub's version marker hidden (modules left by an older version are dropped and re-imported from disk; an unchanged run and a cold start drop nothing; a later deployment drops them again).
- **test_freshness.py** (198 checks) — `core.freshness` on synthetic fixtures: the core / optional configuration and the Macro Note mappings; Paris time across both DST switches and midnight; prose dates and ranges with and without a year; business days (same day, previous day, Friday → Saturday / Sunday / Monday) and every class boundary; as-of vs catch-up; Macro Note ages; retrieval states and mixed summaries; Trading metadata in both baseline layouts, a brief that reports a source missing, and the future `KEY: value` block; every Macro Note date spelling; latest-version selection (Markdown vs plain, parseable-window trap, file not newest-first, ties, undated notes); latest WEEK window (not first, not last, 31 days, not a Friday, unreadable, another currency's block); fifteen incorporation cases; and the loader (blob id, byte-faithful cache, legacy line-ending repair, refresh inside the TTL, GitHub unreachable).
- **test_research_status.py** (163 checks) — the panel. Model: a complete scope; nine LIVE WEEK states leaving rows, attention, completeness and incorporation unchanged; newer WEEK, grown archive file, source published after the brief, coverage past the catch-up date, metadata keys; missing / empty / unreachable / not-configured files, unknown, future and invalid dates, stale and mixed retrieval, another currency's block. Page (through the stub): placement after the header and before PM Flash, open panel and collapsed details, exact rows, no LIVE row, no metric cards, no HTML; exactly the three core files requested, LIVE only when its box is ticked; currency switching with no contamination; missing Trading / Macro Note / WEEK; PM scope; Raw text mode; escaping of text quoted from a file; the Macro Notes tab naming the same latest note; and Refresh re-downloading all three core files through the real loader.
- **test_event_format.py** (125 checks) — `core.event_format` on synthetic fixtures: every date form and its false positives; date + title + commentary, dash and time titles, sessions, no invented title, lower-case and over-long clauses not promoted; several events in one paragraph, an earlier date as a reference, quote rows, table rows and Markdown bold left alone; bullets and tables; escaping; flags before / after the date, in piped rows, ranges, notes, list items and table cells, and what is not a flag; label splitting, the vocabulary (Labour / Labor, multi-word, custom list), heading vs bold threshold, unknown and source labels, mid-paragraph words, full-line labels, qualified caps headings, headerless label rows; the per-role policy; the accounting helpers catching a dropped word, a changed number, reordered events and a lost or invented flag; a synthetic brief accounted for under every role; and, when `data/cache` holds them, **every real Trading file, section by section** (skipped with a message otherwise).
- **test_trading_format.py** (73 checks) — the Trading reading layout through the stub: anchors and section links (order, uniqueness, placement, no widget / script), links for a brief with missing sections, an unrecognised section, an unstructured file, a missing file and currency switching; the compact header (research date and horizon as written, visible caveat lines, FX indication and disclaimers moved to the metadata section); sub-titles, no duplicated title, sub-headings when two sections share a title, the cutoff notes; events, importance, labels, tables, `$`, links and PM Flash inside the sections; section-by-section accounting of the page; the metadata expander (every header line in order, reference sections, source file); Raw source and the Raw text switch; and scope — only `_render_trading_body` calls the Trading renderer, `to_markdown` and `render_research_text` are unchanged, every Trading CSS rule is scoped to a `st-key-trading-*` container.
- **test_trading_page.py** (73 checks) — `tab_trading` through the stub with `_load_file` monkeypatched: section order and numbering, what each original header adds to its title (and the header itself in the raw source), PM Flash box, reference sections inside the collapsed metadata expander, research date vs retrieval time read from the Research status panel (and cache / stale / unknown-time variants), Raw source, the Raw text switch, independence from importance / view / time window, the compressed-note fallback and its label, missing file (message, no other currency, no warning), GitHub-unreachable with and without a saved copy, PM scope, a differently structured file, an unstructured file, currency switching and the header picker, tab order, and `invalidate_cache` (refresh reaches GitHub inside the TTL; a failed refresh keeps the last good copy).
- **test_research_rendering.py** (53 checks) — `escape_literals`, `promote_list_labels`, lone numbered titles; the theme files (light base, palette, `data-testid` selectors only, phone breakpoint); `unsafe_allow_html` appearing only twice, both in `core/theme.py`; `to_markdown` escaping HTML; `render_research_text` in article and raw mode; the sidebar switch; and that the only direct `st.code` calls left in the app are the deliberate verbatim views.
- **test_catalogue.py** (115 lines) — synthetic Australia file; verifies `normalize_release_name` groups CPI/Labour Force correctly and the catalogue picks the latest occurrence per group.
- **test_catalogue_sources.py** (227 lines, 109 checks) — `sources_for_country` priority order; `country_source_status` classification; commentary-fragment rejection (`_looks_like_commentary_fragment`); end-to-end synthetic block parsing; frozen-wins-over-live dedup.
- **test_country.py** (83 lines, 19 checks) — country-aliasing word boundaries (US doesn't match BUSINESS, BONUS); `detect_countries`; NFP rule specificity (UK HMRC Payrolls ≠ NFP, real "Non-Farm Payrolls" still matches).
- **test_dedup.py** (96 lines, 10 checks) — `release_key` matches across files for the same event, differs across dates; `dedup_releases` empty/None safety; catalogue grouping post-dedup; day-header-only blocks emit zero releases.
- **test_macro_note_display.py** (103 checks) — the Macro Notes presentation change. Pure helpers: marker stripping (2–3 brackets, prose tokens left alone), `_split_compressed_note` on `#`/`##`/whitespace/case variants and five decoys that must not split, head/body split, hard line breaks and flag escaping. End-to-end through the tab (EUR fixture): Latest shows the note’s own H1, As-of/Horizon on separate lines, PM COMPRESSED NOTE in a bordered container before Full Macro Note, `## ` sections after it, the compressed heading never repeated, no `st.code`, markers invisible, File header once; Previous/Archive keep their expanders and labels; a legacy-only file keeps the synthetic scope heading and invents no compressed block. Section 5 pins the untouched upstream calls; section 6 renders the real cached CAD (all fifteen compressed fields, via the helper) and USD (via the tab: "Latest note only" must be the note at the top of the cached file, whichever that is — it used to pin an older June note the tab wrongly ranked first) when present.
- **test_macro_notes.py** (203 lines, 27 checks) — `_macro_note_versions` 5-tuple shape and newest-first sort (by data-window end for notes that state no date of their own); window-less blocks sink to bottom; end-to-end marker-file parsing; Weekly Monitor `index=0` "All weeks" default; Macro Notes scope-aware default; header rendered exactly once in `tab_macro_notes`.
- **test_normalize.py** (48 lines, 17 checks) — `normalize_release_name` on a battery of titles: generic CPI, institutional CPI variants, U Mich, NY Fed, trimmed mean, HICP, PCE, PPI, import prices, low-confidence fallback.
- **test_scope_reset.py** (232 lines, 92 checks) — `default_catalogue_country` per scope; `_SCOPE_RESET_KEYS` coverage (clears tab-local, preserves sidebar/global); `_reset_state_for_scope` clears, preserves, pre-seeds catalogue; PM scopes don't seed `cc_country`; `main()` wires `_handle_scope_change` before `st.tabs()`; `_handle_scope_change` short-circuits on unchanged scope.
- **test_pmi_catalogue.py** (44 checks) — the PMI family and catalogue data loss. Fifteen real archive titles mapping to their distinct canonical names (all staying Growth/High so the "known releases only" filter can't hide them); the generic `PMI` / `ISM` fallbacks surviving; the five July-2026 US PMI releases getting five distinct catalogue keys; and `_catalogue_dedup` keeping both of two same-file releases that still share a key, while still collapsing a cross-file live/frozen pair (frozen winning), an exact duplicate event, and never collapsing period-less releases.
- **test_pm_summary.py** (44 checks) — PM summaries under release headers. Extraction: all three / none / partial / multiline (value on the next line, `### 1. Reuters Data` stop), sub-labels removed, numbers kept, a later `PM FLASH:` inside the commentary ignored, two concatenated releases not bleeding, and every real latest-week EUR release yielding its own distinct summary. Rendering: header label and collapsed state unchanged, full block inside the expander (article by default, verbatim `st.code` under Raw text), exactly one caption placed after it with the three texts in order and no labels, default off, legacy and partial releases, expanded state, the real EUR archive (10 cards → 10 summaries, each directly under its card), and the PM view untouched.
- **test_week_recap.py** (64 checks) — the Week Recap tab. Includes the subsection picker: titles collected in document order, all parts shown by default, narrowing to one part keeping it and dropping the rest across every week, an empty selection explaining itself, a week missing the selected part saying so, and `_seed_recap_sections` pruning stale titles / falling back to all. `_recap_entries` ordering (newest first, window-less last, empty/None safe); `_recap_week_choices` capping; end-to-end render at 1/2/3/5 weeks asserting weeks stay **stacked** (no `columns()` call with an int spec at any count), the divider count is `n-1`, and order stays decreasing; both render modes (markdown by default, `st.code` under **Raw text**); `_escape_importance_flags` unit cases including the real-world `* **** **Employment Situation**` line; the skipped-week caption; a file with no section I; and that Week Recap is wired in as the first tab.
- **test_week_sections_ai.py** (107 checks) — includes the markdown-prefix regression: bare / `#` / `##` / `###` / `####` all mapping by letter, a note mixing heading levels still yielding all nine sections, headers stripped of their marker, and hashed *numbered* sub-headings (`### 1. Reuters Data`) still staying out of the spine. the A–I lettered spine. Letter-is-the-identifier (including retitled sections and prose that merely starts with a letter); nine sections in document order; C bounded at D; D present when it holds only the no-tape sentinel; F under-filled below its "5" title; `###` subsections staying inside H and I; releases tagged by originating section; the compressed note's quoted release not becoming a phantom card; and the full backward-compat path mapping old unlettered headers onto D–G with `lettered=False`.
- **test_weekly_defaults.py** (14 checks) — Weekly Monitor first-load defaults: a 6-week file offers *All weeks / Last 4 weeks / per-week* and opens on index 1 with exactly the four newest windows rendered, Note view opens on Release archive even though every week has an `I` (cards rendered, no compressed panels), manual picks on the shifted indices still work (0 = all six, 2 = the single newest), and a 3-week file has no *Last 4 weeks* option and opens on *All weeks*.
- **test_weekly_views.py** (32 checks) — end-to-end render of `tab_weekly_monitor` under all four note views using the offline stub, with `_load_file` monkeypatched to a fixture. Asserts each view renders without raising and shows exactly the sections it promises: PM = I only, Full analysis = A,B,D–H with no cards, Archive = cards + one tape card, Full note = sections + cards with the tape *not* duplicated. Also that an old note under PM view explains itself instead of rendering blank.
- **test_weekly.py** (148 lines, 16 checks) — `find_data_windows` finds both windows in a multi-week file; `extract_blocks` splits into one Block per window; sub-blocks get correct windows; weekly releases extracted (no day-header rows); `block_data_window` infers from dates when no explicit window; `split_block_by_data_window` no-op without markers; streamlit_app imports.

---

## Files not part of the runtime

- `run_tests.py` (root) — offline test runner. Discovers `tests/test_*.py`, runs
  each as a subprocess (isolated module state; a suite's `sys.exit()` can't kill
  the runner), parses the trailing `N ok, M fail`, prints one summary and the
  tail of anything that failed. Flags: `-k <substr>`, `-v`, `--real-streamlit`.
  Handles two environment problems so suites don't have to: it puts
  `tests/_stubs` on `PYTHONPATH`, and it prepends conda's `Library\bin` to
  `PATH` when `import ssl` is broken (which otherwise breaks `requests`, and so
  `utils.github`).
- `tests/_stubs/streamlit.py` — offline stand-in for streamlit, ~380 lines.
  Implements `cache_data` (bare + parameterised + `.clear()`), `session_state`
  (dict with attribute access), `rerun`, `stop`, `set_page_config`,
  `column_config`, layout containers (`columns`/`tabs`/`expander`/… as context
  managers), and widgets that return their declared default or a test-seeded
  value. Unmodelled calls resolve to recorded no-ops via a PEP-562 module
  `__getattr__`, so new `st.*` calls in app code never break the run.
  Test-control surface: `reset()`, `calls()`, `rendered_text()`,
  `set_widget_value()`, `set_dataframe_selection()`, `rerun_count()`.

  **Two deliberate divergences from real streamlit:** `rerun()` records and
  returns instead of raising (callers continue past it), and widgets have no
  re-run loop, so they never "remember" an interaction unless seeded.

  **Placement is load-bearing.** The file is in `tests/_stubs/`, never the repo
  root, and only `run_tests.py` puts that directory on the path. Streamlit Cloud
  therefore always imports the real package even though this file ships in the
  uploaded repo. Moving it up a level would shadow streamlit in production.
- `smoke_test.py` (root) — older standalone smoke test that pre-dates `tests/`. Builds synthetic DM/EUR weekly files, exercises `extract_blocks`, `extract_releases`, `filter_releases`, `parse_command`, theme detection, country extraction. Still works but largely superseded by `tests/`.
- `README.md` — run instructions and smoke-test invocation.
- `requirements.txt` — pinned deps.
- `.streamlit/config.toml` — Streamlit theme/server config.
- `data/cache/` — runtime-populated GitHub cache (gitignored).
- `CLAUDE.md` — permanent workflow rules for Claude Code sessions: GitHub
  `main` is the single source of truth, this folder is its Git working copy,
  and every validated change is committed and pushed (see also the
  *Development and synchronization workflow* section of `README.md`).
- `.gitignore` — keeps secrets, the note cache, Python caches, virtual
  environments, logs and local backups out of the public repository.

---

## Notes for the auditor

1. **Pure vs. impure split.** Anything under `core/` and `utils/text.py` is pure and synchronously tested. `streamlit_app.py` and `core/render.py` are the only Streamlit-coupled modules. `core/loaders.py` and `utils/github.py` are the only network/filesystem modules.

2. **Source priority is enforced in two places.** (a) `sources_for_country` builds the allow-list with frozen-first ordering. (b) `dedup_releases` keeps the first occurrence by `release_key`. Together they guarantee frozen wins over live for duplicate events.

3. **Scope is global state.** `_handle_scope_change` is the only correct way to drop tab-local widget state when the user flips scope. Any new tab-local widget key must be added to `_SCOPE_RESET_KEYS`.

4. **Title parsing is the riskiest area.** `_looks_like_title_line` + `_looks_like_commentary_fragment` are the gates that decide what becomes a `Release`. Regressions here surface as commentary fragments showing up as releases in the catalogue. The `tests/test_catalogue_sources.py` and `tests/test_country.py` suites lock these.

5. **Dates are best-effort.** `parse_release_date` uses heuristics for `dd/mm` vs `mm/dd`. Anything that can't be parsed sorts to `date.min` and is dropped from `since/until` filtering rather than silently misplaced.

6. **OneDrive truncation pattern.** The repo lives on OneDrive; in-process `Edit`/`Write` operations have intermittently truncated files mid-content during this build. If review finds an obviously incomplete function, check whether the file is truncated on disk before assuming a logic bug.
