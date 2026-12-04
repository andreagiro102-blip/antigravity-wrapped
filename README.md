<div align="center">

# Antigravity Wrapped

**Spotify Wrapped for Google Antigravity — your year in review, in one local page.**
Tokens, API-equivalent cost, Gemini & Claude models, projects, tools, working hours, calendar heatmap, coding personality, and a privacy-safe PNG share card — built from the logs already on your machine.

[![Live Demo](https://img.shields.io/badge/Live_Demo-Interactive_Report-3b5bdb?style=for-the-badge)](https://andreagiro102-blip.github.io/antigravity-wrapped/demo.html)
[![Release](https://img.shields.io/github/v/release/andreagiro102-blip/antigravity-wrapped?style=for-the-badge&color=2f4858)](https://github.com/andreagiro102-blip/antigravity-wrapped/releases)
[![CI](https://img.shields.io/github/actions/workflow/status/andreagiro102-blip/antigravity-wrapped/ci.yml?style=for-the-badge&label=tests)](https://github.com/andreagiro102-blip/antigravity-wrapped/actions)
[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-3b5bdb?style=for-the-badge)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero-2f4858?style=for-the-badge)](#development)
[![MIT License](https://img.shields.io/badge/license-MIT-8aa39b?style=for-the-badge)](LICENSE)

![demo](assets/demo.gif)

<sub>Report made from <a href="demo/make_demo_logs.py">generated demo logs</a>. ▶ <a href="assets/demo.mp4">Full-quality video</a> · 🌐 <a href="https://andreagiro102-blip.github.io/antigravity-wrapped/demo.html">Try the interactive live demo</a></sub>

</div>

---

## Quick start

One command, zero third-party dependencies. You only need Python 3.9+:

```bash
# uvx (recommended: runs instantly without installing)
uvx --from git+https://github.com/andreagiro102-blip/antigravity-wrapped antigravity-wrapped

# pipx
pipx run --spec git+https://github.com/andreagiro102-blip/antigravity-wrapped antigravity-wrapped

# plain pip
pip install git+https://github.com/andreagiro102-blip/antigravity-wrapped
antigravity-wrapped
```

It reads `~/.gemini/antigravity`, prints a concise terminal recap, writes **`antigravity-wrapped.html`** in the current folder, and opens it in your browser. The report is 100% self-contained (no network calls, fonts embedded) with **Light & Dark editorial themes**, interactive hover tooltips, a one-click **Share Card** PNG exporter, and **Save as PDF**:

```bash
antigravity-wrapped --year 2026 --pdf   # also writes antigravity-wrapped.pdf via headless Chrome, Edge or Chromium
```

## Privacy-safe Share Card

Click **Share Card** in the report header to export a **1200×630** (X / LinkedIn / Reddit) or **1080×1350** (Stories) PNG card in Paper or Ink theme, or copy a clean text recap. **Project folder names and prompts are never included on the share card.**

<p align="center">
  <img src="assets/share-card.png" width="760" alt="Antigravity Wrapped 2026 privacy-safe PNG share card showing tokens, API-equivalent cost, active days, coding personality, and monthly rhythm">
</p>

## What's inside

| | |
|---|---|
| **Tokens & API-equivalent cost** | Total tokens split into cache read, cache write (when explicitly logged), output and input, plus what the same usage would cost at public API list prices (`1.25×` cache write on Claude, `1.0×` on Gemini) and your average pace per active day |
| **Coding personality** | *The Night Owl*, *The Early Bird*, *The Weekend Warrior*, *The Swarm Commander*, *The Marathoner*, *The Delegator*, *The Streak Keeper*, *The Polyglot*, or *The Builder* — with the stat that earned it |
| **Rhythm & streaks** | Month-by-month (or day-by-day for short periods), busiest day, longest streak, longest session, and active hours |
| **Calendar heatmap** | GitHub-style daily activity grid for the entire period, shaded by cost or tokens |
| **Clock & week** | Your peak coding hour and favourite weekday |
| **Prompt caching** | Cache hit rate and estimated net API savings |
| **Models** | Gemini 4 / 3.x / 2.5 and Claude 5.5 / 5 / 4.x models (including effort tiers like `-high`, `-medium` and long-context tiers) with cost and token share |
| **Projects & tools** | Your top workspaces from `conversation_summaries.db`, and which tools Antigravity reached for (`read_file`, `run_command`, `edit_file`, `swarm`…) |
| **Dark mode, Share Card & PDF** | Instant light/dark editorial toggle, offline Canvas PNG share card (landscape & portrait), and print-ready A4 PDF export |

<details><summary><b>See a full report screenshot</b></summary>
<br><img src="assets/report.png" width="600" alt="Full Antigravity Wrapped report (demo data)">
</details>

## Options

| Flag | What it does |
|---|---|
| `--year 2026` | Only one calendar year |
| `--since 2026-10-01` / `--until ...` | Any custom date range |
| `--hide-projects` | Shows "Project 1, 2..." instead of workspace folder names. **Use it before sharing the full HTML** |
| `--json` | Prints the raw stats as JSON instead of HTML, for your own scripts or dashboards |
| `--prices prices.json` | Adds or overrides model prices: `{"model-id": [input, output, cache_read]}` (or optional 4th `cache_write`) in $ per million tokens |
| `-o file.html` | Output path |
| `--pdf [file.pdf]` | Also save an A4 PDF using locally installed Chrome, Edge, Chromium or Brave (`ANTIGRAVITY_WRAPPED_BROWSER` to pick one) |
| `--no-open` | Don't open the browser automatically |
| `--antigravity-dir PATH` | Another Antigravity data folder (also respects `ANTIGRAVITY_DATA_DIR` / `ANTIGRAVITY_DIR`) |

## How it reads Google Antigravity logs accurately

Google Antigravity stores per-conversation JSONL transcripts under
`~/.gemini/antigravity/brain/<conversation-id>/.system_generated/logs/transcript.jsonl`
and workspace/subagent metadata in `~/.gemini/antigravity/conversation_summaries.db`.

Antigravity Wrapped handles the quirks of that format cleanly:

- **Deduplicates steps** by `(conversation_id, step_index)` so resumed or re-serialized transcript lines are never double-counted
- **Attributes `CHECKPOINT` steps** (context compaction, which logs token usage without a `model` field) to the conversation's active model
- **Counts only explicit prompts** (`USER_INPUT` with `source == "USER_EXPLICIT"`), excluding system messages, ephemeral messages, and history injections
- **Detects subagents & swarm workers** from `conversation_summaries.db` (`parent_conversation_id`, `nesting_depth`, `agent_name`) to compute your subagent share and *The Swarm Commander* trait
- **Measures active hours** without pauses longer than 15 minutes, so a window left open overnight does not inflate your coding time
- **Prices Gemini and Claude models accurately** (including Antigravity effort suffixes like `-low`, `-medium`, `-high`, `-xhigh` and `claude-haiku-5-5` long-context tiers) and **never guesses a price**: an unknown model is shown as *unpriced*, with its tokens still counted

The cost is an **API-equivalent** figure showing what the same token volume would cost at standard API list prices.

## Privacy

- Runs **100% locally**. No network calls, no API keys, no telemetry.
- Prompt and reply text is never read into the report. Only timestamps, token counts, model names, tool names and workspace folder names are used.
- `conversation_summaries.db` is opened in **read-only** mode.
- The **Share Card** never includes project names, and `--hide-projects` strips workspace folder names from the full HTML report too.

## FAQ

**Does Antigravity Wrapped work on Windows, macOS, and Linux?**
Yes. It uses only the Python 3.9+ standard library and handles Windows, macOS, and Linux paths out of the box.

**How do I try it without my own Antigravity logs?**
Open the [interactive live demo](https://andreagiro102-blip.github.io/antigravity-wrapped/demo.html) in your browser, or run locally on synthetic logs:

```bash
python demo/make_demo_logs.py demo/fake-antigravity
python -m antigravity_wrapped --antigravity-dir demo/fake-antigravity --year 2026
```

**Also using Claude Code?**
Check out the sister project: **[Claude Code Wrapped](https://github.com/andreagiro102-blip/claude-wrapped)** ([live demo](https://andreagiro102-blip.github.io/claude-wrapped/)) — built with the same zero-dependency accuracy and editorial design for `~/.claude/projects`.

## Development

No dependencies, Python standard library only.

```bash
git clone https://github.com/andreagiro102-blip/antigravity-wrapped
cd antigravity-wrapped
python -m unittest discover -s tests -t .     # unit tests on synthetic logs
python -m antigravity_wrapped                  # run from source
```

```
antigravity_wrapped/
  scan.py       reads brain transcripts + conversation_summaries.db and deduplicates steps
  pricing.py    API list prices for Gemini & Claude models (update when new models ship)
  stats.py      aggregates everything into the numbers in the report
  archetype.py  picks your coding personality
  render.py     self-contained HTML with inline SVG charts, dark mode & Canvas share card
  pdf.py        HTML -> A4 PDF with a local headless Chromium
  fonts/        Fraunces, Inter, JetBrains Mono (latin subsets, embedded in the report)
```

Contributions are welcome, especially **prices for new models** (`pricing.py`) and **new personalities** (`archetype.py`).

## License

MIT. Unofficial project, not affiliated with or endorsed by Google.
The embedded fonts are under the SIL Open Font License 1.1, see [`antigravity_wrapped/fonts/OFL.txt`](antigravity_wrapped/fonts/OFL.txt).
