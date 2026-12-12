# MacroDashboard — permanent instructions for Claude Code

These rules apply to every session working on this application, including after
a conversation restart or context reset.

## Source of truth

- **GitHub is the single source of truth:** `https://github.com/jeangaga/MacroDashboard.git`,
  remote `origin`, branch `main`.
- This folder is the synchronized Git working copy of that repository. It is
  also where the app is run and tested locally. Keep it in place.
- **A push to `main` is a deployment.** Streamlit Cloud serves the app from
  `main` (entry point `streamlit_app.py`), so only validated work is pushed.
- The user never copies files into GitHub by hand. Git history replaces manual
  version management: no duplicate application folders, no numbered copies of
  source files (`parsers_v2.py`, `streamlit_app_old.py`, ...).

## Before starting any modification

1. Confirm the repository, remote and branch: `git remote -v`, `git branch --show-current`
   (expect `origin` -> the URL above, branch `main`).
2. `git status` — look for uncommitted local changes.
3. `git fetch origin` — get the latest GitHub state.
4. Check divergence: `git status -sb` / `git log --oneline main..origin/main` and `origin/main..main`.
5. Synchronize with a safe fast-forward: `git pull --ff-only origin main`.
   If it cannot fast-forward, stop and work out why before changing anything.
6. Read the latest version of the files the task touches.

Never start from an outdated local codebase. Never silently discard local
modifications: if uncommitted work is present, identify what it is and either
commit it, keep it, or ask.

## During development

1. Edit files directly in this working directory.
2. Preserve all functionality unrelated to the request.
3. Update documentation when behaviour, structure or workflow changes —
   `README.md` and `PROJECT_MAP.md` in particular.
4. Validate: syntax check the changed files and run the tests covering the
   change with `py run_tests.py -k <name>` (the full offline suite is
   `py run_tests.py`; it must end with `0 fail` before a push).
5. Review `git diff` before committing.

OneDrive note: this folder is synced by OneDrive and file writes have
occasionally been truncated mid-content. After editing a large file, check that
it is complete (e.g. `py -m py_compile <file>`) before committing.

## After development

1. Stage only the files that belong to the change (`git add <paths>` — never
   `git add -A` blindly).
2. Check the staged diff for secrets (see Security).
3. Commit with a clear, descriptive message.
4. `git push origin main`.
5. Verify the push: `git fetch origin` then `git rev-parse HEAD origin/main`
   must print the same SHA, and `git status -sb` must show no ahead/behind.
6. The updated files stay on local disk — nothing more to do.

Normal, validated application updates are committed and pushed to `main`
directly, without asking for approval each time.

If a push is rejected or a conflict is detected, investigate and resolve it
safely (fetch, inspect both sides, merge or rebase the local commits). Do not
bypass repository protection rules.

## Definition of done

A task is finished only when all of these hold; otherwise report the blocker
explicitly:

- the requested modification is implemented;
- the relevant tests and validation checks pass;
- the updated files are on local disk;
- the commit exists;
- the commit is pushed to GitHub;
- local `main` and `origin/main` are verified identical.

## Application rules that must survive every change

- The app is **read-only over the research repository**
  (`jeangaga/mon-mini-chat-bot`, `notes/`). Never modify, regenerate or delete
  research files there. No LLM calls and no generated analysis inside the app.
- **Do not change `core/parsers.py` behaviour** (the WEEK A–I parser) unless a
  demonstrated bug requires it. The Trading files have their own parser,
  `core/trading.py`.
- **Research text is never rendered as HTML.** It goes through
  `core/article.py` (Markdown only) and `core.render.render_research_text`.
  `unsafe_allow_html=True` is allowed only in `core/theme.py`, for the static
  stylesheet and header; a test enforces this.
- Every research block must keep a **raw-text view** (the sidebar's "Raw text
  (all tabs)" switch, and "Raw source" on the Trading page).
- Never show one currency's research under another currency, and never fill a
  missing section with invented content: say it is missing.
- **Research status (Trading tab, `core/freshness.py`).** Each scope has three
  core research layers - `CCY_TRADING.txt`, `CCY_MACRO_NOTE.txt`,
  `CCY_WEEK.txt` - and one optional source, `CCY_WEEK_LIVE_MACRO.txt`.
  - LIVE WEEK is optional. Trading research does not depend on it (Trading
    has its own Dynamic Catch-Up Protocol). A missing, empty, unconfigured or
    old LIVE file must never appear as a row of the main panel, never raise a
    warning, and never change a core status, the completeness of the core
    layers or the retrieval row. The Trading tab downloads it only when its
    box is ticked.
  - Four dates stay separate: research as-of, coverage, incorporation,
    retrieval. A recently downloaded file is never recent research; an
    unknown date is `Date unavailable`, never today.
  - `Incorporated` requires an explicit reference in the Trading file (the
    git blob id or the block it names, or the metadata keys). A WEEK or Macro
    Note dated before the Trading brief is not thereby incorporated: report
    `Incorporation unverified` rather than a false green status.
  - Dates are read from the files' own statements (header lines, metadata
    keys, RESEARCH BASELINE, DATA WINDOW) - never from a date that happens to
    appear in the analysis.
  - The Macro Notes tab and the panel must use the same ordering function
    (`order_macro_versions`), so both show the same latest note.
  - Thresholds and the core / optional lists live in `core/config.py`
    (`FRESHNESS_THRESHOLDS`, `CORE_RESEARCH_SOURCES`,
    `OPTIONAL_RESEARCH_SOURCES`), not in the rendering code.
  - The app never writes metadata into the research repository. The
    `AS_OF:` / `CATCHUP_THROUGH:` / `..._VERSION:` keys are read if a file
    has them and are not required.
- **Trading brief formatting (`core/event_format.py`, Trading tab only).**
  The formatter adds Markdown around what a Trading file already says and
  nothing else.
  - It never summarises, rewrites, reorders, drops or invents text: no
    invented event title, no invented year, no inferred importance, signal,
    colour or direction, no "elapsed" marking of catalysts, no outcomes.
    `account(source, markdown)` must report nothing for every section of
    every real Trading file; `tests/test_event_format.py` runs it on the
    local cache. Do not relax that check to make a formatting idea pass.
  - When a structure is not recognised with confidence, return None and let
    the standard renderer show the line. Prefer an unformatted line to a
    wrong one; do not grow the date or title grammar into a language parser.
  - Stars come only from the file's own `*`..`****` flags. Markdown bold is
    not a flag.
  - Labels are recognised only at the start of a paragraph; the vocabulary
    and the per-role policy live in `core/config.py`
    (`TRADING_ANALYTICAL_LABELS`, `TRADING_FORMAT`,
    `TRADING_LABEL_HEADING_MIN_BODY`), not in the rendering code.
  - Events are not formatted in the Macro Scenario, PM Flash or the
    reference sections.
  - The five research tabs must not change: `to_markdown(..., enrich=None)`
    keeps its exact output, `render_trading_text` is called only by
    `_render_trading_body`, and every Trading CSS rule is scoped to a
    `st-key-trading-*` container (all three are tested).
  - Section links are plain Markdown links to `st.subheader(..., anchor=...)`
    anchors from `ROLE_ANCHORS`. No JavaScript, no components, no widgets.
  - Header lines that state a caveat stay visible above the brief; the rest
    of the header goes to "Research metadata & audit" in full, never dropped.
    A quote recorded in the header is never shown as a live price.
  - Changing the MACRO TRADING prompt or any research file is out of scope
    for the app.
- Tests that read real research from `data/cache` must be written against
  the file's own content, not against one snapshot of it: the research
  changes every week.
- Visual changes: check 1440, 1024, 390 and 360 px in the browser (no
  page-level horizontal scroll) before pushing. Styling lives in
  `.streamlit/config.toml` and `assets/style.css`; select on `data-testid`
  attributes and ARIA roles, or on the `st-key-<key>` class of a keyed
  container - never on Streamlit's generated class names.
- **Deployment guard.** The block at the top of `streamlit_app.py`
  (`_drop_stale_project_modules`) must stay above every project import.
  Streamlit Cloud keeps the server process across a push; without the guard a
  new module can be imported against an old one still in memory, which took
  the deployed app down on 12 Dec 2026. After every push, open the deployed
  app and confirm it renders - passing tests do not cover this.
- Tests use synthetic fixtures. Do not copy real research text into this
  public repository.

## Security (the repository is public)

- Never commit API keys, credentials, `.env` files, Streamlit secrets
  (`.streamlit/secrets.toml`), authentication tokens, personal or confidential
  financial data, local databases, caches, virtual environments, Python caches,
  temporary files, logs or local backups. `.gitignore` covers these — keep it
  up to date when a new kind of local file appears.
- `GITHUB_TOKEN` and the other settings are read from environment variables
  (`core/config.py`); never hard-code a value.
- Before every commit, inspect `git diff --cached` for secrets.
- Ignoring a file must not remove it from disk: local configuration the app
  needs stays where it is.
- If a secret or confidential file is found tracked on GitHub, report it
  immediately.

## Forbidden without the user's explicit authorization

- `git reset --hard`, `git clean -fd` (or any variant that discards work).
- `git push --force` / `--force-with-lease`, or anything else that rewrites
  GitHub history.
- Deleting or overwriting existing work without first checking the differences.

## Local environment

- Git identity for this repository is set locally (`git config user.name` /
  `user.email`) to the GitHub account and its `users.noreply.github.com`
  address, so the personal e-mail address is not published in commits.
- Multi-line commit messages: write the message to a temporary file outside
  the repository and use `git commit -F <file>`. Windows PowerShell 5.1 breaks
  `git commit -m` when the message contains double quotes.
- Python: `py` (anaconda, Python 3.8). Tests run offline through a streamlit
  stub in `tests/_stubs/` — see `README.md`.
- Run the app locally: `streamlit run streamlit_app.py`.
- Code structure and module responsibilities: `PROJECT_MAP.md`.
