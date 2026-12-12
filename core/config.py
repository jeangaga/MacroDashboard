"""
Central configuration for the Macro FX Feed Dashboard.

All GitHub coordinates, file conventions, scope definitions, and marker
stems live here. Derived from a live probe of
jeangaga/mon-mini-chat-bot/main/notes/ (Apr 2026); macro-note mappings
re-checked against the repository in Dec 2026.
"""
from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# GitHub source
# ---------------------------------------------------------------------------

GITHUB_OWNER = os.getenv("MACRO_REPO_OWNER", "jeangaga")
GITHUB_REPO = os.getenv("MACRO_REPO_NAME", "mon-mini-chat-bot")
GITHUB_BRANCH = os.getenv("MACRO_REPO_BRANCH", "main")
GITHUB_NOTES_DIR = os.getenv("MACRO_REPO_NOTES_DIR", "notes")

GITHUB_TOKEN = os.getenv("GITHUB_TOKEN", "").strip() or None

# ---------------------------------------------------------------------------
# Local cache
# ---------------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = PROJECT_ROOT / "data" / "cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

CACHE_TTL_SECONDS = int(os.getenv("MACRO_CACHE_TTL", "300"))

# ---------------------------------------------------------------------------
# Scope taxonomy
# ---------------------------------------------------------------------------

REGION_SCOPES = ["USD", "EUR", "DM", "EM"]
CURRENCY_SCOPES_DM = ["AUD", "CAD", "CHF", "GBP", "JPY", "NOK", "SEK"]
CURRENCY_SCOPES_EM = ["BRL", "CNH", "INR", "KRW", "MXN", "PLN", "TRY", "TWD", "ZAR"]
PM_SCOPES = ["WEEKPM", "MACROPM", "SHORT_WEEK", "ARC"]

ALL_SCOPES = REGION_SCOPES + CURRENCY_SCOPES_DM + CURRENCY_SCOPES_EM + PM_SCOPES

SCOPE_GROUP = {
    **{s: "Region" for s in REGION_SCOPES},
    **{s: "DM currency" for s in CURRENCY_SCOPES_DM},
    **{s: "EM currency" for s in CURRENCY_SCOPES_EM},
    **{s: "PM / shared" for s in PM_SCOPES},
}

REGIONS = REGION_SCOPES

# ---------------------------------------------------------------------------
# Scope -> files map
# ---------------------------------------------------------------------------

SCOPE_FILES = {
    "USD": {"frozen_week": "USD_WEEK.txt", "live_week": "USD_WEEK_LIVE_MACRO.txt",
            "pm_style": "WEEKPM.txt", "macro_note": "USD_MACRO_NOTE.txt"},
    "EUR": {"frozen_week": "EUR_WEEK.txt", "live_week": "EUR_WEEK_LIVE_MACRO.txt",
            "pm_style": "WEEKPM.txt", "macro_note": "EUR_MACRO_NOTE.txt"},
    "DM":  {"frozen_week": "DM_WEEK.txt",  "live_week": "DM_WEEK_LIVE_MACRO.txt",
            "pm_style": "WEEKPM.txt", "macro_note": ""},
    "EM":  {"frozen_week": "EM_WEEK.txt",  "live_week": "EM_WEEK_LIVE_MACRO.txt",
            "pm_style": "WEEKPM.txt", "macro_note": ""},
    "AUD": {"frozen_week": "AUD_WEEK.txt", "live_week": "", "pm_style": "",
            "macro_note": "AUD_MACRO_NOTE.txt"},
    "CAD": {"frozen_week": "CAD_WEEK.txt", "live_week": "", "pm_style": "",
            "macro_note": "CAD_MACRO_NOTE.txt"},
    "CHF": {"frozen_week": "CHF_WEEK.txt", "live_week": "", "pm_style": "",
            "macro_note": "CHF_MACRO_NOTE.txt"},
    "GBP": {"frozen_week": "GBP_WEEK.txt", "live_week": "", "pm_style": "",
            "macro_note": "GBP_MACRO_NOTE.txt"},
    "JPY": {"frozen_week": "JPY_WEEK.txt", "live_week": "", "pm_style": "",
            "macro_note": "JPY_MACRO_NOTE.txt"},
    "NOK": {"frozen_week": "NOK_WEEK.txt", "live_week": "", "pm_style": "",
            "macro_note": "NOK_MACRO_NOTE.txt"},
    "SEK": {"frozen_week": "SEK_WEEK.txt", "live_week": "", "pm_style": "",
            "macro_note": "SEK_MACRO_NOTE.txt"},
    "BRL": {"frozen_week": "BRL_WEEK.txt", "live_week": "", "pm_style": "",
            "macro_note": "BRL_MACRO_NOTE.txt"},
    "CNH": {"frozen_week": "CNH_WEEK.txt", "live_week": "", "pm_style": "",
            "macro_note": "CNH_MACRO_NOTE.txt"},
    "INR": {"frozen_week": "INR_WEEK.txt", "live_week": "", "pm_style": "",
            "macro_note": "INR_MACRO_NOTE.txt"},
    "KRW": {"frozen_week": "KRW_WEEK.txt", "live_week": "", "pm_style": "", "macro_note": ""},
    "MXN": {"frozen_week": "MXN_WEEK.txt", "live_week": "", "pm_style": "",
            "macro_note": "MXN_MACRO_NOTE.txt"},
    "PLN": {"frozen_week": "PLN_WEEK.txt", "live_week": "", "pm_style": "", "macro_note": ""},
    "TRY": {"frozen_week": "TRY_WEEK.txt", "live_week": "", "pm_style": "", "macro_note": ""},
    "TWD": {"frozen_week": "TWD_WEEK.txt", "live_week": "", "pm_style": "", "macro_note": ""},
    "ZAR": {"frozen_week": "ZAR_WEEK.txt", "live_week": "", "pm_style": "",
            "macro_note": "ZAR_MACRO_NOTE.txt"},
    "WEEKPM":     {"frozen_week": "", "live_week": "", "pm_style": "WEEKPM.txt",     "macro_note": ""},
    "MACROPM":    {"frozen_week": "", "live_week": "", "pm_style": "MACROPM.txt",    "macro_note": ""},
    "SHORT_WEEK": {"frozen_week": "SHORT_WEEK.txt", "live_week": "", "pm_style": "", "macro_note": ""},
    "ARC":        {"frozen_week": "ARC.txt",        "live_week": "", "pm_style": "", "macro_note": ""},
}

REGION_FILES = SCOPE_FILES

# ---------------------------------------------------------------------------
# Research layers and freshness
# ---------------------------------------------------------------------------
# Three files make up the research on a scope and are produced independently:
#   trading      <SCOPE>_TRADING.txt     current operational read, on demand
#   macro_note   <SCOPE>_MACRO_NOTE.txt  structural scenario, periodic
#   frozen_week  <SCOPE>_WEEK.txt        finalized weekly archive
# The live week file is optional and rarely used: its absence, emptiness or
# age is never a research gap and never changes the status of the three above.
# The keys are the SCOPE_FILES keys, plus "trading" (see core.trading).

CORE_RESEARCH_SOURCES = ["trading", "macro_note", "frozen_week"]
OPTIONAL_RESEARCH_SOURCES = ["live_week"]

RESEARCH_SOURCE_LABELS = {
    "trading": "Trading",
    "macro_note": "Macro Note",
    "frozen_week": "Frozen WEEK",
    "live_week": "LIVE WEEK",
}

# "Today", ages and displayed retrieval times use this timezone.
APP_TIMEZONE = "Europe/Paris"

# Freshness thresholds. Read by core/freshness.py; nothing in the Streamlit
# layer hard-codes them.
#   Trading: elapsed business days (Mon-Fri, no holiday calendar) since the
#     research date. <= current_max -> Current, <= aging_max -> Aging,
#     above -> Refresh recommended.
#   Macro Note: calendar days. <= recent_max -> Recent, <= aging_max -> Aging,
#     above -> Review recommended.
#   catchup_gap_business_days: a Trading note whose stated catch-up-through
#     date is at least this many business days before its as-of date is aged
#     from the catch-up date, so a recent edit cannot hide older coverage.
FRESHNESS_THRESHOLDS = {
    "trading_current_max_business_days": 1,
    "trading_aging_max_business_days": 3,
    "macro_note_recent_max_days": 14,
    "macro_note_aging_max_days": 28,
    "catchup_gap_business_days": 2,
}

ALL_NOTE_FILES = sorted({
    f for scope_map in SCOPE_FILES.values() for f in scope_map.values() if f
})

# ---------------------------------------------------------------------------
# Markers
# ---------------------------------------------------------------------------

MARKER_PREFIX = "<<"
MARKER_SUFFIX = ">>"

BLOCK_STEMS = {
    "frozen_week": [
        "AUD_WEEK", "BRL_WEEK", "CAD_WEEK", "CHF_WEEK", "CNH_WEEK",
        "DM_WEEK", "EM_WEEK", "EUR_WEEK", "GBP_WEEK", "INR_WEEK",
        "JPY_WEEK", "KRW_WEEK", "MXN_WEEK", "NOK_WEEK", "PLN_WEEK",
        "SEK_WEEK", "SHORT_WEEK", "TRY_WEEK", "TWD_WEEK", "USD_WEEK",
        "ZAR_WEEK",
    ],
    "live_week": [
        "DM_WEEK_LIVE_MACRO", "EM_WEEK_LIVE_MACRO",
        "EUR_WEEK_LIVE_MACRO", "USD_WEEK_LIVE_MACRO",
    ],
    "pm_style": [
        "ARC", "MACROPM", "WEEKPM",
        "USD_WEEK_PM_STYLE", "EUR_WEEK_PM_STYLE",
        "DM_WEEK_PM_STYLE", "EM_WEEK_PM_STYLE",
    ],
    "macro_note": [
        "AUD_MACRO_NOTE", "BRL_MACRO_NOTE", "CNH_MACRO_NOTE",
        "EUR_MACRO_NOTE", "GBP_MACRO_NOTE", "JPY_MACRO_NOTE",
        "MXN_MACRO_NOTE", "USD_MACRO_NOTE", "US_MACRO_NOTE",
        # Added Dec 2026 after a second probe of notes/: these files exist.
        "CAD_MACRO_NOTE", "CHF_MACRO_NOTE", "INR_MACRO_NOTE",
        "NOK_MACRO_NOTE", "SEK_MACRO_NOTE", "ZAR_MACRO_NOTE",
    ],
}

# ---------------------------------------------------------------------------
# Importance flags
# ---------------------------------------------------------------------------

IMPORTANCE_LEVELS = ["*", "**", "***", "****"]
IMPORTANCE_LABELS = {"*": "Low", "**": "Medium", "***": "High", "****": "Top"}

# ---------------------------------------------------------------------------
# Themes
# ---------------------------------------------------------------------------

THEME_KEYWORDS = {
    "Inflation": [
        "CPI", "HICP", "PPI", "WPI", "PCE",
        "import prices", "export prices", "inflation expectations",
        "wages", "unit labor cost", "ULC", "core inflation",
        "headline inflation", "price index", "deflator",
    ],
    "Labor": [
        "payroll", "NFP", "unemployment", "jobless", "labor force",
        "labour force", "employment", "jobs report", "JOLTS",
        "initial claims", "continuing claims", "wage growth", "earnings",
    ],
    "Growth": [
        "GDP", "retail sales", "industrial production", "manufacturing",
        "PMI", "ISM", "durable goods", "factory orders", "services PMI",
        "composite PMI", "consumer spending", "capex", "investment",
    ],
    "Policy": [
        "FOMC", "ECB", "BoE", "BoJ", "RBA", "RBNZ", "BoC", "SNB", "Riksbank",
        "Norges", "PBoC", "LPR", "minutes", "rate decision", "policy",
        "hawkish", "dovish", "hike", "cut",
    ],
    "FX": [
        "FX", "foreign exchange", "reserves", "intervention",
        "trade balance", "current account", "TIC flows",
    ],
    "Housing": [
        "housing starts", "building permits", "home sales",
        "Case-Shiller", "mortgage", "NAHB", "construction",
    ],
}

ALL_THEMES = list(THEME_KEYWORDS.keys())

# ---------------------------------------------------------------------------
# Country detection
# ---------------------------------------------------------------------------

COUNTRY_ALIASES = {
    "US":          ["US ", "U.S.", "United States", "American"],
    "Germany":     ["Germany", "German", " DE ", "Bund"],
    "France":      ["France", "French"],
    "Italy":       ["Italy", "Italian"],
    "Spain":       ["Spain", "Spanish"],
    "UK":          ["UK ", "United Kingdom", "British", "Britain"],
    "Japan":       ["Japan", "Japanese", "BoJ"],
    "Canada":      ["Canada", "Canadian", "BoC"],
    "Australia":   ["Australia", "Australian", "RBA", "AUD"],
    "New Zealand": ["New Zealand", "RBNZ", "NZD"],
    "China":       ["China", "Chinese", "PBoC", "CNH", "CNY"],
    "Korea":       ["Korea", "Korean", "KRW"],
    "India":       ["India", "Indian", "INR", "RBI"],
    "Brazil":      ["Brazil", "Brazilian", "BRL", "BCB"],
    "Mexico":      ["Mexico", "Mexican", "MXN", "Banxico"],
    "Turkey":      ["Turkey", "Turkish", "TRY", "CBRT"],
    "Poland":      ["Poland", "Polish", "PLN", "NBP"],
    "Switzerland": ["Switzerland", "Swiss", "SNB", "CHF"],
    "Norway":      ["Norway", "Norwegian", "Norges", "NOK"],
    "Sweden":      ["Sweden", "Swedish", "Riksbank", "SEK"],
    "Eurozone":    ["Eurozone", "Euro Zone", "Euro zone", "Euro area", "Euro Area", "EA "],
    "Taiwan":      ["Taiwan", "TWD"],
    "South Africa": ["South Africa", "ZAR", "SARB"],
}

SCOPE_COUNTRIES = {
    "USD": ["US"],
    "EUR": ["Germany", "France", "Italy", "Spain", "Eurozone"],
    "DM":  ["UK", "Japan", "Canada", "Australia", "New Zealand",
            "Switzerland", "Norway", "Sweden"],
    "EM":  ["China", "Korea", "India", "Brazil", "Mexico", "Turkey",
            "Poland", "Taiwan", "South Africa"],
    "AUD": ["Australia"], "CAD": ["Canada"], "CHF": ["Switzerland"],
    "GBP": ["UK"], "JPY": ["Japan"], "NOK": ["Norway"], "SEK": ["Sweden"],
    "BRL": ["Brazil"], "CNH": ["China"], "INR": ["India"], "KRW": ["Korea"],
    "MXN": ["Mexico"], "PLN": ["Poland"], "TRY": ["Turkey"],
    "TWD": ["Taiwan"], "ZAR": ["South Africa"],
}

REGION_COUNTRIES = SCOPE_COUNTRIES

# ---------------------------------------------------------------------------
# Country -> source priority
# ---------------------------------------------------------------------------
# Frozen archive: validated, historical source of truth.
# Live archive:   *_WEEK_LIVE_MACRO.txt files - current week / provisional only.
#
# Country catalogue rule:
#   - default (frozen only) uses the country's frozen file list, with the
#     country-specific currency file taking priority over the regional
#     bucket file.
#   - "Include current live week" toggle adds the regional live file.
#   - rows from unrelated regional files (e.g. EUR_WEEK.txt for a US query)
#     never appear.

COUNTRY_SOURCE_PRIORITY = {
    # Currency block (frozen single file, live in same block)
    "US":          {"frozen": ["USD_WEEK.txt"],               "live": ["USD_WEEK_LIVE_MACRO.txt"]},

    # Euro area - all member countries pull from EUR file (no per-country file exists)
    "Eurozone":    {"frozen": ["EUR_WEEK.txt"],               "live": ["EUR_WEEK_LIVE_MACRO.txt"]},
    "Germany":     {"frozen": ["EUR_WEEK.txt"],               "live": ["EUR_WEEK_LIVE_MACRO.txt"]},
    "France":      {"frozen": ["EUR_WEEK.txt"],               "live": ["EUR_WEEK_LIVE_MACRO.txt"]},
    "Italy":       {"frozen": ["EUR_WEEK.txt"],               "live": ["EUR_WEEK_LIVE_MACRO.txt"]},
    "Spain":       {"frozen": ["EUR_WEEK.txt"],               "live": ["EUR_WEEK_LIVE_MACRO.txt"]},

    # DM - country file first, DM bucket as fallback, DM live for current week
    "UK":          {"frozen": ["GBP_WEEK.txt", "DM_WEEK.txt"], "live": ["DM_WEEK_LIVE_MACRO.txt"]},
    "Japan":       {"frozen": ["JPY_WEEK.txt", "DM_WEEK.txt"], "live": ["DM_WEEK_LIVE_MACRO.txt"]},
    "Canada":      {"frozen": ["CAD_WEEK.txt", "DM_WEEK.txt"], "live": ["DM_WEEK_LIVE_MACRO.txt"]},
    "Australia":   {"frozen": ["AUD_WEEK.txt", "DM_WEEK.txt"], "live": ["DM_WEEK_LIVE_MACRO.txt"]},
    "Switzerland": {"frozen": ["CHF_WEEK.txt", "DM_WEEK.txt"], "live": ["DM_WEEK_LIVE_MACRO.txt"]},
    "Norway":      {"frozen": ["NOK_WEEK.txt", "DM_WEEK.txt"], "live": ["DM_WEEK_LIVE_MACRO.txt"]},
    "Sweden":      {"frozen": ["SEK_WEEK.txt", "DM_WEEK.txt"], "live": ["DM_WEEK_LIVE_MACRO.txt"]},
    "New Zealand": {"frozen": ["DM_WEEK.txt"],                 "live": ["DM_WEEK_LIVE_MACRO.txt"]},

    # EM - country file first, EM bucket as fallback, EM live for current week
    "China":       {"frozen": ["CNH_WEEK.txt", "EM_WEEK.txt"], "live": ["EM_WEEK_LIVE_MACRO.txt"]},
    "Korea":       {"frozen": ["KRW_WEEK.txt", "EM_WEEK.txt"], "live": ["EM_WEEK_LIVE_MACRO.txt"]},
    "India":       {"frozen": ["INR_WEEK.txt", "EM_WEEK.txt"], "live": ["EM_WEEK_LIVE_MACRO.txt"]},
    "Brazil":      {"frozen": ["BRL_WEEK.txt", "EM_WEEK.txt"], "live": ["EM_WEEK_LIVE_MACRO.txt"]},
    "Mexico":      {"frozen": ["MXN_WEEK.txt", "EM_WEEK.txt"], "live": ["EM_WEEK_LIVE_MACRO.txt"]},
    "Turkey":      {"frozen": ["TRY_WEEK.txt", "EM_WEEK.txt"], "live": ["EM_WEEK_LIVE_MACRO.txt"]},
    "Poland":      {"frozen": ["PLN_WEEK.txt", "EM_WEEK.txt"], "live": ["EM_WEEK_LIVE_MACRO.txt"]},
    "Taiwan":      {"frozen": ["TWD_WEEK.txt", "EM_WEEK.txt"], "live": ["EM_WEEK_LIVE_MACRO.txt"]},
    "South Africa":{"frozen": ["ZAR_WEEK.txt", "EM_WEEK.txt"], "live": ["EM_WEEK_LIVE_MACRO.txt"]},
}


def sources_for_country(country, *, include_live=False):
    """Return the ordered list of source files for the given country.

    Frozen files always come first (country-specific then regional fallback).
    Live files are appended only when include_live=True. Duplicates are
    preserved in priority order.
    """
    spec = COUNTRY_SOURCE_PRIORITY.get(country)
    if not spec:
        return []
    out = []
    for f in spec.get("frozen") or []:
        if f and f not in out:
            out.append(f)
    if include_live:
        for f in spec.get("live") or []:
            if f and f not in out:
                out.append(f)
    return out


def country_source_status(filename):
    """Classify a source filename as 'frozen', 'live', or 'other' for UI labels."""
    if not filename:
        return "other"
    if filename.endswith("_WEEK_LIVE_MACRO.txt"):
        return "live"
    if filename.endswith("_WEEK.txt"):
        return "frozen"
    return "other"


# ---------------------------------------------------------------------------
# Scope -> default catalogue country
# ---------------------------------------------------------------------------
# When the sidebar scope changes, the Catalogue tab's country selector must
# reset to a representative country for the new scope. Region scopes pick a
# regional default; currency scopes fall back to their single country.

_SCOPE_DEFAULT_COUNTRY_OVERRIDES = {
    # Regional shortcut: the "Eurozone" pseudo-country pulls EUR_WEEK.txt
    # without committing to any one euro member.
    "EUR": "Eurozone",
    "DM":  "UK",
    "EM":  "China",
}


def default_catalogue_country(scope):
    """Pick a representative catalogue country for the given sidebar scope.

    Returns None when the scope has no countries (e.g. PM/shared scopes), so
    callers can leave the catalogue selection alone in that case.
    """
    if not scope:
        return None
    if scope in _SCOPE_DEFAULT_COUNTRY_OVERRIDES:
        c = _SCOPE_DEFAULT_COUNTRY_OVERRIDES[scope]
        if c in COUNTRY_SOURCE_PRIORITY:
            return c
    for c in SCOPE_COUNTRIES.get(scope, []):
        if c in COUNTRY_SOURCE_PRIORITY:
            return c
    return None


# --- Trading page: presentation of the research text --------------------------
# What the Trading page marks up in each reading section (core/event_format.py).
# It only sets apart structure the file already writes; nothing here adds,
# rates, reorders or interprets content.
#   events          set a paragraph-opening date apart; split out an explicit
#                   title ("10 Nov Alpha survey: ..."); show the file's own
#                   importance flags as stars
#   labels          mark a paragraph-opening label ("Growth: ...")
#   label_headings  let the analytical labels below become sub-headings
# Roles that are not listed (research baseline, appendices, compressed week
# note) are rendered by the standard article renderer alone.
TRADING_FORMAT = {
    "flash":    {"events": False, "labels": True, "label_headings": False},
    # Structural scenario prose: dates there are references, not a tape.
    "scenario": {"events": False, "labels": True, "label_headings": True},
    "impulse":  {"events": True,  "labels": True, "label_headings": True},
    "recent":   {"events": True,  "labels": True, "label_headings": True},
    "today":    {"events": True,  "labels": True, "label_headings": True},
    "ahead":    {"events": True,  "labels": True, "label_headings": True},
    "other":    {"events": True,  "labels": True, "label_headings": False},
}

# A label becomes a sub-heading only above a paragraph of at least this many
# characters; above a one-line remark it is set in bold on the same line, so
# a list of short remarks stays compact.
TRADING_LABEL_HEADING_MIN_BODY = 140

# Analytical categories that may become sub-headings when a paragraph opens
# with them ("Growth: ..."). From the labels actually used in the published
# Trading files (Dec 2026 audit: 140 distinct labels across 11 files) plus
# the standard macro vocabulary. Matching ignores case, a bracketed or
# comma-separated qualifier, anything after a slash and up to two further
# words - see core.event_format.is_analytical_label. Any other label is still
# set in bold; it is just not promoted to a sub-heading.
TRADING_ANALYTICAL_LABELS = [
    # macro blocks
    "Growth", "Activity", "Labour", "Labor", "Inflation", "Monetary policy",
    "Policy", "Fiscal policy", "Fiscal", "External balance", "External",
    "External accounts", "Financial conditions", "Investment", "Consumption",
    "Housing", "Credit", "Domestic macro", "Domestic", "Political", "Regime",
    # scenario
    "Structural scenario", "Inherited scenario", "Structural assessment",
    "Base case", "Base", "Alternative scenario", "Alternatives",
    "Scenario distribution", "Scenario breakers", "Main risk", "Key risk",
    "Invalidation", "Structural tension", "Red Team", "Signal tensions",
    "Central-bank reaction function",
    # impulse
    "State transition", "Scoreboard", "Compressed archive tape",
    "Professional interpretation", "Professional commentary",
    "Archive professional interpretations", "Central bank", "CB", "Fed",
    # markets
    "Market", "Rates", "Local rates", "FX", "Cross assets", "Ranked drivers",
    "Ranked catalysts", "Market snapshot", "Intraday sequence",
    # looking ahead
    "Market expectations", "Market-implied", "Expectations",
    "Economist forecasts", "FX consensus", "Positioning", "Valuation", "Carry",
    "Strategic FX", "Strategic", "Tactical", "Immediate", "Trading thesis",
    "Trading debate", "Key debate", "Catalysts", "Conditional matrix",
]
