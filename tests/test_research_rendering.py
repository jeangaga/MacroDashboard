"""Article rendering of research text, the "Raw text" switch, and the theme.

The research pages used to print every block in a monospace box. They now go
through one helper, `core.render.render_research_text`: an article by default,
the stored text verbatim when the sidebar's "Raw text" switch is on.
"""
import inspect
import io
import os as _os
import re
import sys

_REPO_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import streamlit as st  # noqa: E402

from core.article import escape_literals, promote_list_labels, to_markdown  # noqa: E402

PASS = 0
FAIL = 0
def expect(label, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ok - {label}")
    else:
        FAIL += 1
        print(f"  FAIL - {label}  {detail}")


# ---------------------------------------------------------------------------
# 1. escape_literals: text that is already Markdown
# ---------------------------------------------------------------------------
expect("'$' pairs are escaped (no LaTeX)",
       escape_literals("deficit $105bn versus $108bn") == "deficit \\$105bn versus \\$108bn")
expect("'~' is escaped (no strikethrough)", escape_literals("~4.3% then ~3%") == "\\~4.3% then \\~3%")
expect("authored Markdown is left alone",
       escape_literals("## Title\n- **Growth:** up\n1. item") == "## Title\n- **Growth:** up\n1. item")
expect("code spans are not touched", escape_literals("cost `$5` or $6") == "cost `$5` or \\$6")
expect("fenced blocks are not touched",
       escape_literals("```text\n$1 ~2\n```\n$3") == "```text\n$1 ~2\n```\n\\$3")
expect("empty / None pass through", escape_literals("") == "" and escape_literals(None) is None)

# ---------------------------------------------------------------------------
# 2. promote_list_labels
# ---------------------------------------------------------------------------
NOTE = "Regime\n\n- Regime: expansion.\n- Change: none.\n\nScoreboard\n\n- Growth: ~\n\nA closing sentence."
got = promote_list_labels(NOTE)
expect("a bare line introducing a list becomes a bold label",
       got.startswith("**Regime**\n\n- Regime: expansion.") and "\n\n**Scoreboard**\n\n- Growth: ~" in got, got)
expect("ordinary prose is not promoted", got.endswith("\n\nA closing sentence."))
expect("only '**' is added: the words are unchanged", got.replace("**", "") == NOTE)
expect("a label directly above its list gets the blank line Markdown needs",
       promote_list_labels("Tape\n- one\n- two") == "**Tape**\n\n- one\n- two")
for label, text in [
    ("a heading", "### Regime\n\n- a"),
    ("a list item", "- Regime\n\n- a"),
    ("a line ending in a colon", "Regime:\n\n- a"),
    ("a sentence", "This is the regime.\n\n- a"),
    ("a long line", ("word " * 12).strip() + "\n\n- a"),
    ("a line that follows other text", "intro\nRegime\n\n- a"),
    ("a line not followed by a list", "Regime\n\nprose"),
    ("a line already carrying bold", "**Regime** now\n\n- a"),
    ("a line two blank lines above the list", "Regime\n\n\n\n- a"),
]:
    expect(f"not promoted: {label}", promote_list_labels(text) == text, promote_list_labels(text))
expect("lines inside a fenced block are never promoted",
       promote_list_labels("```text\nRegime\n\n- a\n```") == "```text\nRegime\n\n- a\n```")
expect("to_markdown applies it", to_markdown("Regime\n\n- Regime: expansion.") == "**Regime**\n\n- Regime: expansion.")

# A lone numbered title is a sub-heading, not a one-item list.
card = to_markdown("1. Reuters Data\n\nHeadline: 1.7% | Prior: -1.9%\n\n2. Professional Market Commentary\n\nProse here.")
expect("lone numbered titles become bold sub-headings",
       "**1. Reuters Data**" in card and "**2. Professional Market Commentary**" in card, card)
real_list = to_markdown("1. First point.\n2. Second point.\n3. Third point.")
expect("a real numbered list stays a list", real_list == "1. First point.\n2. Second point.\n3. Third point.", real_list)

# ---------------------------------------------------------------------------
# 3. Theme files (static checks; no Streamlit needed)
# ---------------------------------------------------------------------------
from core import theme  # noqa: E402

cfg = io.open(_os.path.join(_REPO_ROOT, ".streamlit", "config.toml"), encoding="utf-8").read()
expect("light theme is the default", re.search(r'(?m)^base\s*=\s*"light"', cfg) is not None)
expect("theme palette: navy primary, light background, dark text",
       '"#183A61"' in cfg and '"#F7F8FA"' in cfg and '"#1F2937"' in cfg)
css = theme.load_css()
expect("stylesheet is present and loaded", len(css) > 500 and theme.CSS_PATH.name == "style.css")
expect("stylesheet uses the brief's palette",
       all(c in css for c in ("#183A61", "#1F2937", "#64748B", "#E2E8F0", "#F7F8FA", "#FFFFFF")))
expect("stylesheet targets stable test ids, not generated class names",
       "data-testid" in css and "st-emotion" not in css and not re.search(r"\.css-[a-z0-9]{5,}", css))
expect("stylesheet has a phone breakpoint", "@media (max-width: 640px)" in css)
# Tabs are <button role="tab"> in Streamlit <= 1.4x and <div role="tab"> on
# Streamlit Cloud's newer release; a tag-specific selector silently misses one.
expect("tabs are styled by role, not by tag",
       '[role="tab"]' in css and not re.search(r'\b(?:button|div)\[role="tab', css))
expect("captions use the secondary colour at full opacity (no double dimming)",
       re.search(r'\[data-testid="stCaptionContainer"\]\s*\{[^}]*color:\s*var\(--mtd-muted\);[^}]*opacity:\s*1;', css)
       is not None)
expect("long text wraps and tables scroll in their own box",
       "overflow-wrap: anywhere" in css and "overflow-x: auto" in css)
expect("stylesheet cannot close its own <style> tag", "</style" not in css.lower())
expect("title and subtitle",
       theme.APP_TITLE == "Macro Trading Desk"
       and theme.APP_SUBTITLE == "Global Macro Research & Investment Intelligence")
expect("header HTML is static and escaped",
       theme.header_html() == ('<div class="mtd-header"><div class="mtd-title">Macro Trading Desk</div>'
                               '<div class="mtd-subtitle">Global Macro Research &amp; Investment '
                               'Intelligence</div></div>'))

# Research text must never reach unsafe_allow_html: the only two uses are the
# stylesheet and the static header, both in core/theme.py.
offenders = []
for folder in ("", "core", "utils"):
    base = _os.path.join(_REPO_ROOT, folder)
    for name in sorted(_os.listdir(base)):
        if name.endswith(".py"):
            src = io.open(_os.path.join(base, name), encoding="utf-8").read()
            n = len(re.findall(r"unsafe_allow_html\s*=\s*True", src))
            if n:
                offenders.append((_os.path.join(folder, name).replace("\\", "/"), n))
expect("unsafe_allow_html appears only in core/theme.py (stylesheet + header)",
       offenders == [("core/theme.py", 2)], str(offenders))
_html = to_markdown("<script>alert(1)</script>\n<b>x</b> <img src=x onerror=y>\nsee https://example.com/a?b=1")
expect("to_markdown never emits an HTML tag: every '<' is escaped or opens a link target",
       not re.search(r"(?<!\\)<(?!https?://)", _html) and "\\<script>alert(1)\\</script>" in _html, _html)

# ---------------------------------------------------------------------------
# 4. Rendering through the stub
# ---------------------------------------------------------------------------
if not getattr(st, "__version__", "").endswith("test-stub"):
    print("  SKIP - render checks need the offline streamlit stub; run via `py run_tests.py`")
    print(f"\n{PASS} ok, {FAIL} fail")
    sys.exit(0 if FAIL == 0 else 1)

from core.render import RAW_TEXT_KEY, raw_text_mode, render_research_text  # noqa: E402
import streamlit_app  # noqa: E402

BLOCK = "CENTRAL BANK TAPE\nFed held at $4.25.\n- Dots: two cuts\n- Dissent: one\n"


def shown(text, raw, **kw):
    st.reset()
    st.session_state[RAW_TEXT_KEY] = raw
    render_research_text(text, **kw)
    calls = st.calls()
    return [(c[1], str(c[2][0]) if c[2] else "", c[3]) for c in calls]


art = shown(BLOCK, False)
expect("default: one st.markdown call carrying the article", [c[0] for c in art] == ["markdown"])
expect("default: the article is to_markdown(text), nothing else", art[0][1] == to_markdown(BLOCK))
expect("default: research text is never passed with unsafe_allow_html",
       not art[0][2].get("unsafe_allow_html"))
raw = shown(BLOCK, True)
expect("Raw text on: one st.code call with the stored text, byte for byte",
       [c[0] for c in raw] == ["code"] and raw[0][1] == BLOCK)
expect("Raw text on: plain text language, wrapped lines",
       raw[0][2].get("language") == "text" and raw[0][2].get("wrap_lines") is True)
expect("empty text, article view: a caption placeholder",
       shown("", False, empty="(section is empty)") == [("caption", "(section is empty)", {})])
expect("empty text, raw view: the placeholder in the code block",
       shown(None, True, empty="(section is empty)")[0][:2] == ("code", "(section is empty)"))
st.session_state.pop(RAW_TEXT_KEY, None)
expect("raw_text_mode defaults to off", raw_text_mode() is False)

# The sidebar exposes the switch, off by default, under the shared key.
st.reset()
st.session_state.clear()
state = streamlit_app.sidebar()
toggles = [c for c in st.calls() if c[1] == "toggle"]
expect("sidebar has one Raw text switch, off by default, on the shared key",
       len(toggles) == 1 and toggles[0][2][0] == "Raw text (all tabs)"
       and toggles[0][3].get("key") == RAW_TEXT_KEY and toggles[0][3].get("value") is False,
       str(toggles))
expect("sidebar still returns the same four state fields",
       sorted(state) == ["levels", "scope", "time_window", "view"])
expect("sidebar title is the new application name",
       any(c[1] == "title" and c[2][0] == "Macro Trading Desk" for c in st.calls()))

# Every research body on the existing pages goes through the helper; the only
# direct st.code calls left are deliberate verbatim views.
app_src = inspect.getsource(streamlit_app)
direct = re.findall(r"st\.code\(([a-z_.]+)", app_src)
expect("streamlit_app: direct st.code only for raw source, raw recap (x2), raw note and export",
       sorted(direct) == ["body", "body", "export_text", "result.text", "text"], str(sorted(direct)))
import core.render as render_mod  # noqa: E402
expect("core.render: st.code only in the two text helpers (raw-text mode)",
       inspect.getsource(render_mod).count("st.code(") == 2
       and "st.code(" in inspect.getsource(render_research_text)
       and "st.code(" in inspect.getsource(render_mod.render_trading_text))

main_src = inspect.getsource(streamlit_app.main)
expect("main() applies the theme before rendering the header",
       0 < main_src.find("apply_theme()") < main_src.find("page_header(") < main_src.find("st.tabs("))

# The Macro Notes tab: article by default, stored text with the switch on.
NOTE_TEXT = "# EUR Macro Note\n\n**As of date:** 5 Jun 2026\n\n## GROWTH\n\nBody at $2bn.\n"
st.reset()
st.session_state[RAW_TEXT_KEY] = False
streamlit_app._render_macro_note_content(NOTE_TEXT)
expect("macro note, default: Markdown article, no code block",
       not [c for c in st.calls() if c[1] == "code"]
       and any("Body at \\$2bn." in str(c[2][0]) for c in st.calls() if c[1] == "markdown"))
st.reset()
st.session_state[RAW_TEXT_KEY] = True
streamlit_app._render_macro_note_content(NOTE_TEXT)
expect("macro note, Raw text on: the stored version verbatim",
       [str(c[2][0]) for c in st.calls() if c[1] == "code"] == [NOTE_TEXT]
       and not [c for c in st.calls() if c[1] == "markdown"])
st.session_state.pop(RAW_TEXT_KEY, None)

print(f"\n{PASS} ok, {FAIL} fail")
sys.exit(0 if FAIL == 0 else 1)
