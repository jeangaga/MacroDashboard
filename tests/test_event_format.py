"""core/event_format.py - the Trading page's presentation structure.

Pure functions, synthetic fixtures. Four groups:

1. dated events - which lines are events, what becomes the date, the title
   and the commentary, and which lines are left alone;
2. importance flags - only the file's own `*`..`****`, never Markdown bold;
3. analytical labels - paragraph-opening only, configurable vocabulary;
4. content accounting - the transformation adds markup and nothing else. Run
   on the fixtures here and, when the local cache holds them, on every real
   `*_TRADING.txt` (read from data/cache, which is git-ignored: no research
   text is stored in this repository).
"""
import glob
import io
import os as _os
import sys

_REPO_ROOT = _os.path.abspath(_os.path.join(_os.path.dirname(__file__), ".."))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from core import config  # noqa: E402
from core.article import to_markdown  # noqa: E402
from core.event_format import (  # noqa: E402
    STAR,
    TradingEnricher,
    account,
    enricher_for,
    is_analytical_label,
    number_tokens,
    parse_event,
    parse_leading_date,
    split_label,
    stars,
    trading_markdown,
    word_tokens,
)
from core.trading import parse_trading_note  # noqa: E402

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


def md(text, role="impulse"):
    return trading_markdown(text, role)


def same(text, role="impulse"):
    """The Trading rendering equals the standard article rendering."""
    return md(text, role) == to_markdown(text)


# ---------------------------------------------------------------------------
# 1. Dated events
# ---------------------------------------------------------------------------
for src, date, rest in [
    ("10 Nov Alpha survey", "10 Nov", " Alpha survey"),
    ("2–5 Nov: PMIs", "2–5 Nov", ": PMIs"),
    ("29 Nov–5 Dec: range", "29 Nov–5 Dec", ": range"),
    ("Tuesday 8 Dec: survey", "Tuesday 8 Dec", ": survey"),
    ("October 8 minutes", "October 8", " minutes"),
    ("9 December 2026 minutes", "9 December 2026", " minutes"),
    ("2026-12-09 minutes", "2026-12-09", " minutes"),
]:
    got = parse_leading_date(src)
    expect(f"leading date recognised: {src!r}", got == (date, rest), str(got))

for src in ["Growth slowed on 9 Dec.", "The 9 Dec decision", "9 Decline in output", "12 months of data",
            "9 dec lower-case month", "Q3 GDP +0.3%", "", "2026 outlook"]:
    expect(f"not a leading date: {src!r}", parse_leading_date(src) is None, str(parse_leading_date(src)))

e = parse_event("10 Nov Alpha October survey: confidence -7, conditions +3. Source example.invalid.")
expect("date + title + colon + commentary",
       e is not None and e.date == "10 Nov" and e.title == "Alpha October survey"
       and e.body == "confidence -7, conditions +3. Source example.invalid." and e.flags == [], str(e))
expect("... rendered as chip, bold title, line break, commentary",
       md("10 Nov Alpha October survey: confidence -7, conditions +3.")
       == "`10 Nov` **Alpha October survey**  \nconfidence -7, conditions +3.")
expect("a dash between date and title is punctuation, not title text",
       md("12 Nov — Alpha Institute expectations: trimmed mean 4.1%.")
       == "`12 Nov` **Alpha Institute expectations**  \ntrimmed mean 4.1%.")
expect("a title may open with a time",
       md("9 Dec 17:20 CET market refresh: pair indicated 1.2345 at 14:10 UTC.")
       == "`9 Dec` **17:20 CET market refresh**  \npair indicated 1.2345 at 14:10 UTC.")
expect("a session label is a title",
       md("9 Dec Asia session: Alpha Bank raised 25bp to 2%.").startswith("`9 Dec` **Asia session**  \n"))
expect("date + colon + text: no title is invented, the event stays on one line",
       md("9 Dec: Alpha Bank holds at 3.10%; statement unchanged.")
       == "`9 Dec` Alpha Bank holds at 3.10%; statement unchanged.")
expect("date + text with no colon: no title is invented",
       md("23 Oct flash composite 52.4 from 50.9; final Oct 52.1.")
       == "`23 Oct` flash composite 52.4 from 50.9; final Oct 52.1.")
expect("a lower-case phrase before the colon is not promoted to a title",
       md("9 Nov reference: PAIR 9.1234, OTHER 8.5678.") == "`9 Nov` reference: PAIR 9.1234, OTHER 8.5678.")
expect("a long clause before the colon is not a title",
       "**" not in md("9 Dec Alpha CPI came in well above every forecast in the survey and the "
                      "currency rallied on the release: details follow."))
expect("a clause with a sentence break is not a title",
       "**" not in md("9 Dec Alpha CPI strong. Rates sold off: details follow."))
expect("a weekday before the date belongs to the date",
       md("Tuesday 8 Dec: survey before the decision.") == "`Tuesday 8 Dec` survey before the decision.")
expect("a date range is one date", md("2–5 Nov: manufacturing 51.2.") == "`2–5 Nov` manufacturing 51.2.")
expect("a written year is kept; none is ever added",
       md("9 December 2026 Alpha Bank minutes: two dissents.").startswith("`9 December 2026` ")
       and "2026" not in md("9 Dec Alpha Bank minutes: two dissents."))
expect("month-first and ISO dates are recognised as written",
       md("October 8 Alpha Bank minutes: two dissents.").startswith("`October 8` **Alpha Bank minutes**")
       and md("2026-12-09 Alpha Bank minutes: two dissents.").startswith("`2026-12-09` "))

# Several events in one paragraph: the order and the sentences are untouched.
tape = ("23 Oct flash composite 52.4 from 50.9; final Oct 52.1. 28 Oct CPI Q3 core 0.6% q/q. "
        "2–5 Nov factory index 51.2.")
expect("several dated sentences in one paragraph: each date set apart, order preserved",
       md(tape) == "`23 Oct` flash composite 52.4 from 50.9; final Oct 52.1. `28 Oct` CPI Q3 core "
                   "0.6% q/q. `2–5 Nov` factory index 51.2.", md(tape))
expect("a month name inside a sentence is not a date ('final Oct 52.1')", md(tape).count("`") == 6)
expect("an earlier date later in the paragraph is a reference, not a new event",
       md("9 Dec futures priced 80% for +25bp. 8 Dec futures had priced 70%.")
       == "`9 Dec` futures priced 80% for +25bp. 8 Dec futures had priced 70%.")
expect("two sessions of the same day in one paragraph",
       md("9 Dec Asia session: quiet. 9 Dec Europe session: pair 1.2345.")
       == "`9 Dec` **Asia session**  \nquiet. `9 Dec` Europe session: pair 1.2345.")

# What is not an event.
for src in ["1 Dec 1.2345", "4 Dec 2.3456 (official fixing)", "Dec 2 1.5001; Dec 3 1.5009",
            "Growth was revised on 9 Dec after the release.", "The 9 Dec decision was unanimous.",
            "9 Dec | Alpha CPI | 0.3% | 0.2%", "Revised from the 3 Nov estimate; see the 9 Dec release."]:
    expect(f"left as written: {src!r}", same(src) and "`" not in md(src), md(src))
expect("a paragraph that opens with Markdown bold is not an event",
       same("**Bold lead** then text with a date 9 Dec inside."))
expect("emphasis inside the commentary is kept as written",
       md("9 Dec Alpha CPI was *much* stronger: details.") == "`9 Dec` Alpha CPI was *much* stronger: details.")

# Bullets stay bullets.
bullets = ("- 12 Nov CPI 0.31% m/m vs 0.28% consensus.\n- plain bullet with no date.\n"
           "- 4 Dec 2.3456 fixing\n")
expect("a dated list item keeps its bullet; undated and quote items are untouched",
       md(bullets) == "- `12 Nov` CPI 0.31% m/m vs 0.28% consensus.\n- plain bullet with no date.\n"
                      "- 4 Dec 2.3456 fixing", md(bullets))

# Tables are tables.
aligned = "Date    USD    EUR\n4 Dec   .7101  .6502\n7 Dec   .7093  .6498\n8 Dec   .7088  .6490\n"
expect("a table of dated quotes is the same table as on any other page", same(aligned, "recent")
       and md(aligned, "recent").startswith("| Date | USD | EUR |"))

# Hostile or odd input.
expect("markup characters in an event are escaped, never interpreted",
       md("9 Dec Alpha <b>CPI</b>: costs $5 | see `x`.")
       == "`9 Dec` **Alpha \\<b>CPI\\</b>**  \ncosts \\$5 | see \\`x\\`.",
       md("9 Dec Alpha <b>CPI</b>: costs $5 | see `x`."))
expect("empty and whitespace-only text", md("") == "" and md("  \n \n") == "")
expect("a line that holds only a date is set apart as a date; nothing is added to it",
       md("9 Dec") == "`9 Dec`" and parse_event("9 Dec").title == "" and parse_event("9 Dec").body == ""
       and md("Tuesday 8 Dec\n" + "Survey before the decision; rates rallied into the close. " * 3)
       .startswith("`Tuesday 8 Dec`\n\nSurvey before the decision"))

# ---------------------------------------------------------------------------
# 2. Importance flags
# ---------------------------------------------------------------------------
expect("stars(): one star per asterisk, 1 to 4",
       [stars(f) for f in ("*", "**", "***", "****")] == [STAR, STAR * 2, STAR * 3, STAR * 4])
expect("a flag after the date",
       md("9 Dec **** Alpha CPI, 13:00 Paris: consensus 0.3% m/m.")
       == "`9 Dec` **Alpha CPI, 13:00 Paris** :orange[★★★★]  \nconsensus 0.3% m/m.")
expect("a flag before the date",
       md("**** 9 Dec: Alpha CPI prints 0.3% m/m.") == "`9 Dec` :orange[★★★★]  \nAlpha CPI prints 0.3% m/m.")
expect("a headerless row 'date | flag | event | commentary'",
       md("9 Dec | **** | Alpha CPI, 13:00 Paris | Higher core would challenge the hold.")
       == "`9 Dec` **Alpha CPI, 13:00 Paris** :orange[★★★★]  \nHigher core would challenge the hold.")
expect("a flag written as a range keeps both ends",
       ":orange[★★ / ★★★]" in md("11 Dec | ** / *** | Positioning report | Refresh separately."))
expect("a note written next to the flag stays next to it",
       md("17 Dec | **** (beyond window, anchor) | Alpha Bank decision | Hold expected.")
       == "`17 Dec` :orange[★★★★] (beyond window, anchor) **Alpha Bank decision**  \nHold expected.")
flagged = "- **** 4 Nov: Alpha Bank pauses easing.\n- *** 10 Nov: minutes repeat the guidance.\n"
expect("flagged list items: stars, then the date, the text as written",
       md(flagged) == "- :orange[★★★★] `4 Nov`: Alpha Bank pauses easing.\n"
                      "- :orange[★★★] `10 Nov`: minutes repeat the guidance.", md(flagged))
piped = ("Date | Catalyst | Importance | Key question\n11 Dec | Alpha CPI | **** | Core pass-through?\n"
         "14 Dec | Survey | *** | Further deterioration?\n")
expect("a flag in a table cell becomes stars; the table is otherwise unchanged",
       md(piped, "ahead") == "| Date | Catalyst | Importance | Key question |\n| --- | --- | --- | --- |\n"
                             "| 11 Dec | Alpha CPI | :orange[★★★★] | Core pass-through? |\n"
                             "| 14 Dec | Survey | :orange[★★★] | Further deterioration? |", md(piped, "ahead"))
expect("no importance is ever added to an unflagged event",
       STAR not in md("9 Dec Alpha CPI: 0.3% m/m.\n\n10 Nov Alpha survey: weak.\n\n- 12 Nov CPI 0.31%."))
expect("Markdown bold is not an importance flag",
       STAR not in md("**Bold lead** then text.") and STAR not in md("9 Dec **Alpha CPI** printed 0.3%."))
expect("asterisks inside a word or a formula are not flags",
       STAR not in md("9 Dec Alpha CPI: 2*3 and a**b stay as written."))
expect("more than four asterisks is not an importance flag",
       STAR not in md("9 Dec ***** Alpha CPI: 0.3% m/m."))

# ---------------------------------------------------------------------------
# 3. Analytical labels
# ---------------------------------------------------------------------------
LONG = "Q2 GDP +0.7% q/q against a +0.4% survey, +2.2% y/y, per head up. " * 4
expect("split_label: label and body", split_label("Growth: Q3 GDP +0.7%.") == ("Growth", "Q3 GDP +0.7%."))
expect("split_label: a time or ratio colon is not a label", split_label("At 13:00 Paris the data") is None
       and split_label("Ratio 3:1 in favour") is None)
expect("split_label: a URL is not a label", split_label("https://example.invalid/a: b") is None)
expect("split_label: a sentence is not a label",
       split_label("The committee met. Then: nothing changed in the statement at all.") is None)

for label in ["Growth", "Labour", "Labor", "Inflation", "Monetary policy", "Fiscal policy",
              "External balance", "Financial conditions", "Structural scenario", "Alternatives",
              "Invalidation", "Red Team", "State transition", "Positioning", "Market"]:
    expect(f"known analytical label: {label}", is_analytical_label(label))
expect("labels match whatever the capitals", is_analytical_label("MONETARY POLICY") and is_analytical_label("growth"))
for label in ["Source", "Note", "Alpha Bank guidance", "Unknown heading", ""]:
    expect(f"not an analytical label: {label!r}", not is_analytical_label(label))
expect("the label list is configuration, not code",
       "Growth" in config.TRADING_ANALYTICAL_LABELS and is_analytical_label("Liquidity", ["Liquidity"])
       and not is_analytical_label("Growth", ["Liquidity"]))

expect("a known label with a full paragraph becomes a sub-heading; the body is the text as written",
       md("Growth: " + LONG) == "##### Growth\n\n" + LONG.strip())
expect("Labour and Labor are both recognised, each kept as spelled",
       md("Labour: " + LONG).startswith("##### Labour\n") and md("Labor: " + LONG).startswith("##### Labor\n"))
expect("a multi-word label", md("Monetary policy: " + LONG).startswith("##### Monetary policy\n"))
expect("a known label with a short body stays one line, label in bold",
       md("Growth: Q2 GDP +0.7% q/q against a +0.4% survey.") == "**Growth:** Q2 GDP +0.7% q/q against a +0.4% survey.")
expect("an unknown label is set in bold and never becomes a heading",
       md("Alpha Bank guidance: " + LONG).startswith("**Alpha Bank guidance:** ")
       and "#####" not in md("Alpha Bank guidance: " + LONG))
expect("a source label is not a heading", md("Source: example.invalid") == "**Source:** example.invalid")
expect("a label word in the middle of a paragraph is not a label",
       same("Demand held up. Growth: this colon is mid-prose and stays as written."))
expect("only the paragraph-opening occurrence is marked",
       md("Growth: " + "weak. Growth: weak again. " * 8).count("#####") == 1)
expect("a known label alone on its line becomes a sub-heading",
       md("Compressed archive tape (publication dates, not survey periods):\n23 Oct flash 52.4.")
       .startswith("##### Compressed archive tape (publication dates, not survey periods)"))
expect("an unknown label alone on its line keeps the standard bold lead-in",
       md("Unknown label line:") == to_markdown("Unknown label line:") == "**Unknown label line:**")
expect("a capitals heading with a lower-case qualifier is a heading",
       md("SCOREBOARD (direction, with supporting evidence)")
       == "#### SCOREBOARD (direction, with supporting evidence)")
score = ("SCOREBOARD (direction, with supporting evidence)\n"
         "Growth ~ | Investment improved while consumption stayed soft overall.\n"
         "Labor - | Hiring slowed in two sectors.\n"
         "Inflation ~ / upside tail | Core prices eased again.\n")
expect("headerless 'label | evidence' rows are label lines, not a table with a false header",
       md(score) == "#### SCOREBOARD (direction, with supporting evidence)\n\n"
                    "**Growth \\~** — Investment improved while consumption stayed soft overall.  \n"
                    "**Labor -** — Hiring slowed in two sectors.  \n"
                    "**Inflation \\~ / upside tail** — Core prices eased again.", md(score))
expect("... and no signal or colour is added to them", ":green[" not in md(score) and ":red[" not in md(score)
       and STAR not in md(score))
two_col = "Scenario | Description\nBase | Restrictive hold into early 2027.\nAlternative | Faster easing.\n"
expect("a two-column table with a real header row is still a table",
       md(two_col).startswith("| Scenario | Description |\n| --- | --- |"))

# Role policy.
both = "10 Nov Alpha October survey: confidence -7.\n\nLabour: " + LONG
expect("scenario: labels and headings, dates left as prose",
       md(both, "scenario").startswith("10 Nov Alpha October survey: confidence -7.")
       and "##### Labour" in md(both, "scenario"))
expect("PM Flash: labels in bold only - no headings, no event structure",
       md(both, "flash").startswith("10 Nov Alpha October survey") and "**Labour:**" in md(both, "flash")
       and "#" not in md(both, "flash"))
for role in ("baseline", "appendix", "compressed", "no-such-role"):
    expect(f"{role}: the standard article renderer, nothing else",
           enricher_for(role) is None and md(both, role) == to_markdown(both))
expect("impulse, recent, today, ahead: events, labels and headings",
       all(enricher_for(r).events and enricher_for(r).labels and enricher_for(r).label_headings
           for r in ("impulse", "recent", "today", "ahead")))
expect("unrecognised sections: events and labels, no headings",
       enricher_for("other").events and enricher_for("other").labels and not enricher_for("other").label_headings)
expect("an enricher with everything off changes nothing",
       to_markdown(both, enrich=TradingEnricher()) == to_markdown(both))

# ---------------------------------------------------------------------------
# 4. Content accounting
# ---------------------------------------------------------------------------
expect("word_tokens / number_tokens read text, not markup",
       word_tokens("`9 Dec` **Alpha CPI**  \n0.3% m/m") == word_tokens("9 Dec Alpha CPI: 0.3% m/m")
       == ["9", "Dec", "Alpha", "CPI", "0", "3", "m", "m"]
       and number_tokens("`9 Dec` 0.3% vs 3.10%") == ["9", "0.3%", "3.10%"],
       str(number_tokens("`9 Dec` 0.3% vs 3.10%")))
expect("account() reports a dropped word", account("9 Dec Alpha CPI: strong print.", "`9 Dec` **Alpha CPI**  \nstrong.") != [])
expect("account() reports a changed number", account("9 Dec: 0.3% m/m.", "`9 Dec` 0.4% m/m.") != [])
expect("account() reports reordered events",
       account("9 Dec: first.\n\n10 Dec: second.", "`10 Dec` second.\n\n`9 Dec` first.") != [])
expect("account() reports a lost or invented importance flag",
       account("9 Dec **** Alpha CPI: x.", "`9 Dec` **Alpha CPI**  \nx.") != []
       and account("9 Dec Alpha CPI: x.", "`9 Dec` **Alpha CPI** :orange[★★★]  \nx.") != [])
expect("account() accepts a faithful rendering", account("9 Dec **** Alpha CPI: x.", md("9 Dec **** Alpha CPI: x.")) == [])

SYNTHETIC = "\n\n".join([
    "State transition: Oct stability → Nov softening → early Dec divergence.",
    "Scoreboard: growth + (surveys), labour = (monthly jobs), inflation mixed (core 2.9%).",
    "Compressed archive tape (publication dates, not survey periods):\n" + tape,
    "CATCH-UP — WITHIN ARCHIVE WINDOW",
    "10 Nov Alpha October survey: confidence -7 (confirmed), conditions +3. Source example.invalid.",
    "9 Dec **** Alpha CPI, 13:00 Paris: consensus 0.3% m/m; prior 0.2%.",
    "Growth: " + LONG, "Labour: short body.", flagged.strip(), bullets.strip(), aligned.strip(),
    piped.strip(), score.strip(), "9 Dec | Alpha CPI | 0.3% | 0.2%", "1 Dec 1.2345",
    "Costs $5 and <b>tags</b> on 9 Dec; ~3% carry; see https://example.invalid/path?q=1 for more.",
])
for role in ("flash", "scenario", "impulse", "recent", "today", "ahead", "other", "baseline"):
    problems = account(SYNTHETIC, md(SYNTHETIC, role))
    expect(f"synthetic brief, role {role}: every word, number and flag accounted for", problems == [],
           str(problems[:3]))
expect("the transformation is deterministic", md(SYNTHETIC) == md(SYNTHETIC))
expect("no HTML is produced", "<div" not in md(SYNTHETIC) and "<span" not in md(SYNTHETIC)
       and "<b>" not in md(SYNTHETIC).replace("\\<b>", ""))

# Every real Trading file in the local cache (git-ignored). Skipped, and said
# so, on a machine that has none.
cache = _os.path.join(_REPO_ROOT, "data", "cache")
real = sorted(glob.glob(_os.path.join(cache, "*_TRADING.txt")))
if not real:
    print("  SKIP - no *_TRADING.txt in data/cache: real-file accounting not run here")
else:
    sections = 0
    bad = []
    for path in real:
        name = _os.path.basename(path)
        note = parse_trading_note(io.open(path, encoding="utf-8").read(), scope=name.split("_")[0])
        for s in note.sections:
            sections += 1
            problems = account(s.body or "", trading_markdown(s.body or "", s.role))
            if problems:
                bad.append((name, s.header, problems[:2]))
    expect(f"real files: {len(real)} briefs, {sections} sections - every word, number and flag "
           "accounted for, in order", bad == [], str(bad[:3]))

print(f"\n{PASS} ok, {FAIL} fail")
sys.exit(0 if FAIL == 0 else 1)
