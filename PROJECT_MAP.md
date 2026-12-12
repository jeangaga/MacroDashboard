# MacroDashboard — Project Map

A Streamlit dashboard over the GitHub-hosted macro-research archive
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
```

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
| `core/render.py` | `core.{config, loaders, parsers}`, `utils.text` | streamlit | Streamlit |
| `core/search.py` | `core.{config, parsers}`, `utils.text` | pandas | none (pure) |
| `utils/github.py` | `core.config` | requests, base64 | network |
| `utils/text.py` | `core.config` | re, datetime, calendar | none (pure) |
| `tests/*` | `core.*`, `utils.*`, sometimes `streamlit_app` | — | none |

The pure modules (`core.parsers`, `core.normalize`, `core.search`,
`utils.text`) are the audit hot zone — every assertion in `tests/` exercises
them. `streamlit_app.py` is the only file with widget-state coupling.

---

## streamlit_app.py — UI entry point

Tabs: Weekly Monitor, Macro Notes, Release Search, Theme Monitor, Country
Release Catalogue. Sidebar drives scope/view/importance/themes/time-window.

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

### Tab functions

- `tab_week_recap(state)` — **first tab.** Section `I` of the most recent weeks, **stacked top to bottom in decreasing date order**, each under a `### <data window>` header with `st.divider()` between them. Never columns: a compressed note is a column of prose and side-by-side layout cuts it too narrow to read. Always reads `SCOPE_FILES[scope]["frozen_week"]` (deliberately *not* the sidebar view, which can point at a macro note or PM file that has no section I).
- `_recap_entries(blocks)` — blocks paired with their compressed body, sorted end-date then start-date descending; window-less blocks sink in stable document order. `body` is `""` for a pre-A-I week.
- `_recap_week_choices(available)` — the week-count ladder (`_RECAP_WEEK_OPTIONS` = 1/2/3/4/6/8) capped at what the file actually holds, plus the exact count when it falls between rungs. `_RECAP_DEFAULT_WEEKS` = 2.
- `_recap_subsection_titles(entries)` — every `###` title across the shown weeks, in document order (newest week's order wins; titles only older weeks have get appended). Feeds the **Parts of the note to show** picker, so options track the archive instead of a hardcoded list.
- `_seed_recap_sections(session_state, key, options)` — defaults the picker to all, then on later renders prunes the stored selection to titles that still exist (streamlit rejects a default holding values no longer in `options`). A selection pruned to nothing falls back to all, so the tab can't strand the user on an empty note.
- `_escape_importance_flags(text)` / `_IMPORTANCE_FLAG_RE` — compressed notes are markdown (~28 bullets and ~28 bold pairs each), so they render as markdown, not preformatted text. But they also carry bare importance flags, and `* **** **Employment Situation**` hands markdown an unmatched emphasis run that swallows the `****`. This escapes only whitespace-delimited runs of 2–4 asterisks, leaving `**bold**` pairs and `* ` bullets untouched. The **Raw text** checkbox (`wr_raw_{scope}`) switches to verbatim `st.code` instead.
- `tab_weekly_monitor(state)` — loads `SCOPE_FILES[scope][view]`, splits blocks by data window, deduplicates, Week selector offers *All weeks*, *Last 4 weeks* (`_WM_DEFAULT_WEEKS`, only when the file holds more than 4) and one entry per week, and **opens on Last 4 weeks** — falling back to *All weeks* for a file with 4 or fewer; sort order user-toggleable. Also carries the **Note view** selector over the A–I spine.
- `_WEEK_VIEWS` / `_WEEK_VIEW_SECTIONS` — the four note views and the section ids each renders: PM view = `I`; Full analysis = `A,B,D–H`; Release archive = `C` (release cards + grouped tape card); Full note = `A–I`. `C` is never in a section list — it renders as cards, via `_WEEK_VIEWS_WITH_RELEASES`.
- `_default_week_view(blocks)` — **Release archive, always** (changed 2026-10-24 by request; it used to pick the PM view when a week had an `I`). `blocks` is accepted but unused so the seeder and tests keep one place to ask.
- `_seed_week_view(session_state, key, default_view)` — writes the default into `session_state` (streamlit ignores `index=` once a keyed widget has a value) without stomping a manual choice; re-seeds only when the computed default itself changes. Same problem `_seed_macro_note_picker` solves for Macro Notes.
- The grouped Central Bank Tape card renders **only** in Release archive — the analysis and full-note views already render `D` in its own right, and two copies of the tape is worse than none.
- `_macro_note_versions(blocks)` — sorts note blocks by end-date desc, start-date desc, stable index. Window-less blocks sink to bottom. Returns 5-tuples `(block, label, start, end, idx)`.
- `tab_macro_notes(state)` — file selector defaults to scope's macro-note file. View dropdown picks Latest only / Previous / All archive. Header (`File: … | Scope: … | Latest data window: …`) rendered exactly once.
- **Macro Notes presentation helpers** (display only; parsing, version detection, ordering and `raw_text` untouched):
  - `_render_macro_note_content(text)` — renders one version as a research page. When the note carries `# I. COMPRESSED NOTE`: the note’s own H1 + metadata, then **PM COMPRESSED NOTE** in a bordered container (caption “30–60 second read”), `st.divider()`, then **Full Macro Note** with the compressed part removed. Otherwise the whole note, formatted. Never `st.code`.
  - `_split_compressed_note(text)` — **pure**: `(full_note, compressed_note)`. Matches only `# I. COMPRESSED NOTE` / `## I. COMPRESSED NOTE` (whitespace/case tolerant; `###`, `# II.`, `COMPRESSED NOTES` and prose decoys do not match). Absent → `(cleaned_text, None)`; heading with empty body → `(full, "")`. The heading line is dropped from the body because the page supplies its own.
  - `_strip_macro_note_markers(text)` — drops `<<STEM_BEGIN>>` / `<<STEM_END>>` wrapper lines (2–3 brackets) for display; a marker token inside prose is left alone.
  - `_note_has_h1(text)` / `_split_note_head(full)` — a note that opens with its own `# ` title is titled by it, so the Latest view no longer stacks `### SCOPE - Macro Note` on top of `# CAD Macro Note — …`; legacy plain-text notes keep the synthetic heading. `head` = H1 + metadata before the first `## `, shown above the compressed block; `body` = the rest, shown under Full Macro Note. head + body is the whole note.
  - `_markdown_for_display(text)` — two-space hard break on every source line, because these notes put `**As of date:**` / `**Horizon:**` and each signal-board row on consecutive lines with no blank line between and Markdown would fold them into one paragraph; paragraphs in the notes are single lines (up to ~1,100 chars) so authored Markdown is unaffected. Also applies `_escape_importance_flags`.
  - Config gap, deliberately not touched: `SCOPE_FILES["CAD"]["macro_note"]` is `""`, so CAD is not selectable in the picker even though `CAD_MACRO_NOTE.txt` (the reference format) parses fine. Also, the newest CAD note has no parseable top-level `Data window:` line, so the unchanged `_macro_note_versions` ordering ranks the dated 27 May note as “latest” and the 9 September note lands in Previous/Archive.
- `tab_release_search(sidebar_state, command_state)` — query / scopes / themes / levels / time-window / release-type / countries / deep-search. Results shown as Cards or Table.
- `tab_theme_monitor(sidebar_state)` — focused recap per theme (Inflation/Labor/…) with time-window + scope + countries filter.
- `_release_sort_key(r)` — date-or-min sort key used by catalogue.
- `tab_country_release_catalogue()` — country selector built from `COUNTRY_SOURCE_PRIORITY.keys()`. Loads only the country's allow-listed source files (frozen by default; live optional). Groups releases by `normalize_release_name` and renders a sortable dataframe; row click opens latest + previous + earlier occurrences with optional latest-vs-previous compare.

### Entry point

- `main()` — order: `sidebar()` -> `_handle_scope_change(state['scope'])` -> title -> `Current scope: {scope}` caption -> 5 tabs: **Week Recap**, Weekly Monitor, Macro Synthesis, Macro Notes, Country Release Catalogue.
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

`LoadResult` dataclass: `filename, text, source ∈ {cache, github, cache-stale}, fetched_at, error`.

- `_cache_path(filename)` — path under `data/cache/`, with `/` -> `__`.
- `_read_cache(filename)` / `_write_cache(filename, text)` — silent on OSError.
- `load_file(filename, *, force_refresh=False)` — fresh-cache hit if age < TTL; else GitHub via `utils.github.fetch_file`; on failure, returns stale cache if any, else error-only LoadResult.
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

- `source_badge(result)` — formats `LoadResult` source + timestamp.
- `importance_chip(flag)` — formats importance flag with label.
- `render_block(block, *, min_importance=None, levels=None)` — block header + filtered release cards or raw code dump.
- `render_release_card(release, *, default_expanded=False, pm_summary=False)` — collapsed-by-default expander showing title, metadata, raw block. `pm_summary=True` (opted in **only** by the Weekly Monitor archive loop) adds one `st.caption` directly under the expander with the release’s three PM texts on hard-broken lines — no labels, no box, small proportional type — readable without expanding. Streamlit cannot place content inside a collapsed expander’s header, so the lines sit immediately below the expander box. A release without the fields renders exactly as before; `render_block` and `render_release_list` do not opt in.
- `render_release_list(releases, *, empty_message="...", limit=None)` — count caption + list of cards, optionally capped.
- `render_load_status(results)` — caption with loaded/stale/missing counts.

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
on failure. Run them all with `py run_tests.py` (25 suites, 951 assertions,
currently 0 failures). Individual suites still run directly, but the nine that
import `streamlit_app` need the stub on `PYTHONPATH` — use the runner, or
`-k <name>` to narrow it.

`test_catalogue.py` predates the `N ok, M fail` convention and self-reports
with bare asserts, so the runner shows it as `PASS (asserts, no count)`.

- **test_catalogue.py** (115 lines) — synthetic Australia file; verifies `normalize_release_name` groups CPI/Labour Force correctly and the catalogue picks the latest occurrence per group.
- **test_catalogue_sources.py** (227 lines, 109 checks) — `sources_for_country` priority order; `country_source_status` classification; commentary-fragment rejection (`_looks_like_commentary_fragment`); end-to-end synthetic block parsing; frozen-wins-over-live dedup.
- **test_country.py** (83 lines, 19 checks) — country-aliasing word boundaries (US doesn't match BUSINESS, BONUS); `detect_countries`; NFP rule specificity (UK HMRC Payrolls ≠ NFP, real "Non-Farm Payrolls" still matches).
- **test_dedup.py** (96 lines, 10 checks) — `release_key` matches across files for the same event, differs across dates; `dedup_releases` empty/None safety; catalogue grouping post-dedup; day-header-only blocks emit zero releases.
- **test_macro_note_display.py** (101 checks) — the Macro Notes presentation change. Pure helpers: marker stripping (2–3 brackets, prose tokens left alone), `_split_compressed_note` on `#`/`##`/whitespace/case variants and five decoys that must not split, head/body split, hard line breaks and flag escaping. End-to-end through the tab (EUR fixture, since CAD has no macro_note configured): Latest shows the note’s own H1, As-of/Horizon on separate lines, PM COMPRESSED NOTE in a bordered container before Full Macro Note, `## ` sections after it, the compressed heading never repeated, no `st.code`, markers invisible, File header once; Previous/Archive keep their expanders and labels; a legacy-only file keeps the synthetic scope heading and invents no compressed block. Section 5 pins the untouched upstream calls; section 6 renders the real cached CAD (all fifteen compressed fields, via the helper) and USD (seven legacy versions, via the tab) when present.
- **test_macro_notes.py** (203 lines, 27 checks) — `_macro_note_versions` 5-tuple shape and end-date-desc sort; window-less blocks sink to bottom; end-to-end marker-file parsing; Weekly Monitor `index=0` "All weeks" default; Macro Notes scope-aware default; header rendered exactly once in `tab_macro_notes`.
- **test_normalize.py** (48 lines, 17 checks) — `normalize_release_name` on a battery of titles: generic CPI, institutional CPI variants, U Mich, NY Fed, trimmed mean, HICP, PCE, PPI, import prices, low-confidence fallback.
- **test_scope_reset.py** (232 lines, 92 checks) — `default_catalogue_country` per scope; `_SCOPE_RESET_KEYS` coverage (clears tab-local, preserves sidebar/global); `_reset_state_for_scope` clears, preserves, pre-seeds catalogue; PM scopes don't seed `cc_country`; `main()` wires `_handle_scope_change` before `st.tabs()`; `_handle_scope_change` short-circuits on unchanged scope.
- **test_pmi_catalogue.py** (44 checks) — the PMI family and catalogue data loss. Fifteen real archive titles mapping to their distinct canonical names (all staying Growth/High so the "known releases only" filter can't hide them); the generic `PMI` / `ISM` fallbacks surviving; the five July-2026 US PMI releases getting five distinct catalogue keys; and `_catalogue_dedup` keeping both of two same-file releases that still share a key, while still collapsing a cross-file live/frozen pair (frozen winning), an exact duplicate event, and never collapsing period-less releases.
- **test_pm_summary.py** (41 checks) — PM summaries under release headers. Extraction: all three / none / partial / multiline (value on the next line, `### 1. Reuters Data` stop), sub-labels removed, numbers kept, a later `PM FLASH:` inside the commentary ignored, two concatenated releases not bleeding, and every real latest-week EUR release yielding its own distinct summary. Rendering: header label and collapsed state unchanged, full raw block still inside the expander, exactly one caption placed after it with the three texts in order and no labels, default off, legacy and partial releases, expanded state, the real EUR archive (10 cards → 10 summaries, each directly under its card), and the PM view untouched.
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
