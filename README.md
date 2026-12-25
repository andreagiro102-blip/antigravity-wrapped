# Antigravity Wrapped

Your year with Google Antigravity on one page, made from the logs already on your computer.

![The report on demo data: the year plot, totals, monthly cost and the share card](assets/demo.gif)

[Open the live demo](https://andreagiro102-blip.github.io/antigravity-wrapped/demo.html), watch the [video](assets/demo.mp4), or see the [whole page](assets/report.png). All of them use [generated logs](demo/make_demo_logs.py).

[![CI](https://img.shields.io/github/actions/workflow/status/andreagiro102-blip/antigravity-wrapped/ci.yml?label=tests)](https://github.com/andreagiro102-blip/antigravity-wrapped/actions)

## Quick start

You need Python 3.9 or newer and nothing else.

```bash
# uvx (runs it without installing)
uvx --from git+https://github.com/andreagiro102-blip/antigravity-wrapped antigravity-wrapped

# pipx
pipx run --spec git+https://github.com/andreagiro102-blip/antigravity-wrapped antigravity-wrapped

# plain pip
pip install git+https://github.com/andreagiro102-blip/antigravity-wrapped
antigravity-wrapped
```

It reads `~/.gemini/antigravity`, prints a short recap in the terminal, writes `antigravity-wrapped.html` in the current folder and opens it. The page works offline and has a light and a dark mode. To get a PDF as well:

```bash
antigravity-wrapped --year 2026 --pdf   # uses the Chrome, Edge or Chromium you already have
```

## What's on the page

The headline is your coding personality, such as The Night Owl or The Delegator, with the number that earned it. Under it is the year plot: every stretch of work you did, placed by date and time of day, so late nights, weeks off and changes of habit are easy to spot. Phones get the same plot with the dates running down the page.

Below that:

- total tokens, and what they would cost at API list prices
- active days and hours, time with several agents running at once, sessions, prompts, tool calls, longest streak and busiest day
- cost by month (by day for short periods) and a calendar with one square per day
- prompts by weekday, and how much of the input came from the prompt cache
- the models, projects and tools you used most

## Share card

**Share card** makes a PNG of the headline, the year plot and four totals, in landscape (1200×630) or portrait (1080×1350), light or dark. It shows the dates and hours you worked. It leaves out project names and prompts.

<img src="assets/share-card.png" width="760" alt="Share card: The Night Owl, a plot of every working session in 2026 by date and hour, 2.3B tokens, $875 at API list prices, 241 active days, 225 active hours">

## Options

| Flag | What it does |
|---|---|
| `--year 2026` | Only one calendar year |
| `--since 2026-10-01` / `--until ...` | Any custom date range |
| `--hide-projects` | Shows "Project 1, 2..." instead of workspace folder names. Use it before sharing the full HTML |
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

The parts of that format that need care:

- **Deduplicates steps** by `(conversation_id, step_index)` so resumed or re-serialized transcript lines are never double-counted
- **Attributes `CHECKPOINT` steps** (context compaction, which logs token usage without a `model` field) to the conversation's active model
- **Counts only explicit prompts** (`USER_INPUT` with `source == "USER_EXPLICIT"`), excluding system messages, ephemeral messages, and history injections
- **Detects subagents & swarm workers** from `conversation_summaries.db` (`parent_conversation_id`, `nesting_depth`, `agent_name`) to compute your subagent share and *The Swarm Commander* trait
- Measures active hours by the clock: pauses over 15 minutes are left out, and an hour with six agents running side by side counts as one hour. The "In parallel" row shows how long two or more sessions overlapped
- Works with older transcripts that have no token counts. If more than a tenth of your active days lack them, months, days and projects are compared by active time instead of cost, and the page says which dates are affected ([example](assets/report-missing-tokens.png)). With no counts at all, the page leads with active hours
- **Prices Gemini and Claude models accurately** (including Antigravity effort suffixes like `-low`, `-medium`, `-high`, `-xhigh` and `claude-haiku-5-5` long-context tiers) and **never guesses a price**: an unknown model is shown as *unpriced*, with its tokens still counted

The cost is an **API-equivalent** figure showing what the same token volume would cost at standard API list prices.

## Privacy

- The tool makes no network calls and needs no API key.
- Prompt and reply text never reaches the report. It uses timestamps, token counts, model names, tool names and workspace folder names.
- `conversation_summaries.db` is opened read-only.
- The HTML report shows folder names unless you pass `--hide-projects`.

## FAQ

**Does Antigravity Wrapped work on Windows, macOS, and Linux?**
Yes. It uses only the Python 3.9+ standard library and handles Windows, macOS, and Linux paths out of the box.

**How do I try it without my own Antigravity logs?**
Open the [interactive live demo](https://andreagiro102-blip.github.io/antigravity-wrapped/demo.html) in your browser, or run it on synthetic logs (`--no-tokens-before 2026-07-01` on the first command imitates older transcripts):

```bash
python demo/make_demo_logs.py demo/fake-antigravity
python -m antigravity_wrapped --antigravity-dir demo/fake-antigravity --year 2026
```

**Also using Claude Code?**
There is a sister project for `~/.claude/projects`: [Claude Code Wrapped](https://github.com/andreagiro102-blip/claude-wrapped).

## Development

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
  render.py     the HTML page, its SVG charts and the share card
  pdf.py        HTML -> A4 PDF with a local headless Chromium
  fonts/        Barlow and Barlow Condensed (latin subsets, embedded in the report)
```

Contributions are welcome, especially **prices for new models** (`pricing.py`) and **new personalities** (`archetype.py`).

## License

MIT. Unofficial project, not affiliated with or endorsed by Google.
The embedded fonts are under the SIL Open Font License 1.1, see [`antigravity_wrapped/fonts/OFL.txt`](antigravity_wrapped/fonts/OFL.txt).
