<div align="center">

# Antigravity Wrapped

**Your year with Antigravity, in one page.**
Tokens, API-equivalent cost, models, projects, tools, working hours and your
coding personality, built from the logs already on your machine.

![demo](assets/demo.gif)

<sub>Report made from <a href="demo/make_demo_logs.py">generated demo logs</a>. ▶ <a href="assets/demo.mp4">Full-quality video</a></sub>

</div>

---

## Quick start

You only need Python 3.9+. Pick one:

```bash
# pipx: runs it without installing anything permanently
pipx run --spec git+https://github.com/andreagiro102-blip/antigravity-wrapped antigravity-wrapped

# uv
uvx --from git+https://github.com/andreagiro102-blip/antigravity-wrapped antigravity-wrapped

# plain pip
pip install git+https://github.com/andreagiro102-blip/antigravity-wrapped
antigravity-wrapped
```

It reads `~/.gemini/antigravity`, writes **`antigravity-wrapped.html`** in the current folder and
opens it in your browser. The file is self-contained (no network, fonts embedded): hover any bar,
day or row to read its numbers, and click **Save as PDF** for an A4 copy. Or skip the browser:

```bash
antigravity-wrapped --pdf          # also writes antigravity-wrapped.pdf, using Chrome, Edge or Chromium headless
```

## What's inside

| | |
|---|---|
| **Tokens & cost** | Total tokens split into cache read, output and input (plus cache write if logged), and what the same usage would cost at API list prices |
| **Your personality** | *The Night Owl*, *The Weekend Warrior*, *The Swarm Commander*, *The Marathoner*, *The Delegator* or *The Builder*, with the number that earned it |
| **Rhythm** | Month-by-month (or day-by-day for short periods), busiest day, longest streak, longest session |
| **Calendar** | One square per day for the whole period, shaded by cost |
| **Clock & week** | Your peak hour and favourite weekday |
| **Caching** | How much of the input came from the prompt cache, and roughly how much that saved |
| **Models** | Which Gemini and Claude models you used inside Antigravity (including effort tiers) and how much each one cost |
| **Projects & tools** | Your top workspaces from `conversation_summaries.db`, and which tools Antigravity reached for (`read_file`, `run_command`, `edit_file`, `swarm`…) |

<details><summary><b>See a full report</b></summary>
<br><img src="assets/report.png" width="600" alt="Full Antigravity Wrapped report (demo data)">
</details>

## Options

| Flag | What it does |
|---|---|
| `--year 2026` | Only one calendar year |
| `--since 2026-10-01` / `--until ...` | Any date range |
| `--hide-projects` | Shows "Project 1, 2..." instead of workspace folder names. **Use it before sharing** |
| `--json` | Prints the raw numbers instead of HTML, for your own charts |
| `--prices prices.json` | Adds or overrides model prices: `{"model-id": [input, output, cache_read]}` in $ per million tokens |
| `-o file.html` | Output path |
| `--pdf [file.pdf]` | Also save a PDF, with the Chrome, Edge or Chromium already installed (`ANTIGRAVITY_WRAPPED_BROWSER` to pick one) |
| `--no-open` | Don't open the browser |
| `--antigravity-dir PATH` | Another Antigravity data folder (also respects `ANTIGRAVITY_DATA_DIR` / `ANTIGRAVITY_DIR`) |

## How it reads Antigravity logs accurately

Antigravity stores per-conversation JSONL transcripts under
`~/.gemini/antigravity/brain/<conversation-id>/.system_generated/logs/transcript.jsonl`
and workspace/subagent metadata in `~/.gemini/antigravity/conversation_summaries.db`.

Antigravity Wrapped handles the quirks of that format cleanly:

- **Deduplicates steps** by `(conversation_id, step_index)` so resumed or re-serialized transcript
  lines are never double-counted
- **Attributes `CHECKPOINT` steps** (context compaction, which logs token usage without a `model`
  field) to the conversation's active model
- **Counts only explicit prompts** (`USER_INPUT` with `source == "USER_EXPLICIT"`), leaving out
  system messages, ephemeral messages, and conversation history injections
- **Detects subagents & swarm workers** from `conversation_summaries.db` (`parent_conversation_id`,
  `nesting_depth`, `agent_name`) to compute your subagent share and *The Swarm Commander* trait
- **Measures active hours** without pauses longer than 15 minutes, so a window left open overnight
  does not inflate your time
- **Handles both Gemini and Claude models** (including Antigravity effort suffixes like `-low`,
  `-medium`, `-high`, `-xhigh`) and **never guesses a price**: an unknown model is shown as
  *unpriced*, with its tokens still counted

The cost is an **API-equivalent** figure. It estimates what the same token volume would cost at
standard API list prices.

## Privacy

- Runs 100% locally. No network calls, no telemetry.
- Prompt and reply text is never read into the report. Only timestamps, token counts, model names,
  tool names and workspace folder names are used.
- `conversation_summaries.db` is opened in **read-only** mode.
- `--hide-projects` removes workspace folder names too.

## Try it without your own data

```bash
python demo/make_demo_logs.py demo/fake-antigravity
python -m antigravity_wrapped --antigravity-dir demo/fake-antigravity --year 2026
```

## Development

No dependencies, standard library only.

```bash
git clone https://github.com/andreagiro102-blip/antigravity-wrapped
cd antigravity-wrapped
python -m unittest discover -s tests -t .     # tests on synthetic logs
python -m antigravity_wrapped                  # run from source
```

```
antigravity_wrapped/
  scan.py       reads brain transcripts + conversation_summaries.db and deduplicates steps
  pricing.py    API list prices for Gemini & Claude models (update when new models ship)
  stats.py      aggregates everything into the numbers in the report
  archetype.py  picks your coding personality
  render.py     self-contained HTML with inline SVG charts and hover tooltips
  pdf.py        HTML -> PDF with a local headless Chromium
  fonts/        Fraunces, Inter, JetBrains Mono (latin subsets, embedded in the report)
```

Contributions are welcome, especially **prices for new models** (`pricing.py`) and **new
personalities** (`archetype.py`).

## License

MIT. Unofficial project, not affiliated with or endorsed by Google.
The embedded fonts are under the SIL Open Font License 1.1, see
[`antigravity_wrapped/fonts/OFL.txt`](antigravity_wrapped/fonts/OFL.txt).
