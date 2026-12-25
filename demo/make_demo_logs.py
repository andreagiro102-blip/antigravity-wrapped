"""Generate a fake ~/.gemini/antigravity folder with one year of plausible Antigravity logs.

Used for the screenshot and the video in the README, so that no real usage is published:

    python demo/make_demo_logs.py demo/fake-antigravity
    python -m antigravity_wrapped --antigravity-dir demo/fake-antigravity --year 2026

Add --no-tokens-before 2026-07-01 to leave token counts and model names out of the steps before
that date, as in older transcripts.

The logs mimic the real format, including duplicate step_index entries, CHECKPOINT
compaction steps, subagent conversations, and conversation_summaries.db metadata.
"""
import argparse
import json
import os
import random
import sqlite3
from datetime import date, datetime, timedelta, timezone

R = random.Random(2026)
PROJECTS = ["web-dashboard", "api-server", "mobile-app", "data-pipeline", "docs-site", "cli-tools"]
WEIGHTS = [30, 24, 18, 12, 9, 7]
MODELS = [  # (model, first day it is used)
    ("gemini-3.5-pro-high", date(2026, 1, 1)),
    ("gemini-4-hydrogen-medium", date(2026, 2, 15)),
    ("gemini-4-neon-high", date(2026, 5, 10)),
    ("claude-opus-5-5-medium", date(2026, 7, 1)),
    ("gemini-4-neon-medium", date(2026, 9, 1)),
]
TOOLS = (
    ["read_file"] * 9
    + ["run_command"] * 8
    + ["edit_file"] * 6
    + ["write_file"] * 4
    + ["grep_search"] * 3
    + ["search_web", "search_web", "update_steps", "swarm"]
)


def model_for(day):
    live = [m for m, start in MODELS if start <= day]
    return live[-1] if R.random() < 0.72 else R.choice(live + ["gemini-4-carbon-medium"])


def session(day, cid, project):
    # mostly late evening / night - the demo user is a night owl
    hour = R.choice([21, 22, 22, 23, 23, 0, 1, 14, 15, 10])
    t = datetime(day.year, day.month, day.day, hour, R.randint(0, 59), tzinfo=timezone.utc).astimezone()
    if hour < 5:
        t += timedelta(days=1)
    lines, ctx = [], R.randint(18_000, 35_000)
    step = 0
    for _ in range(R.randint(3, 12)):                       # prompts in this session
        t += timedelta(minutes=R.uniform(0.5, 5.5))
        lines.append({
            "step_index": step,
            "source": "USER_EXPLICIT",
            "type": "USER_INPUT",
            "status": "DONE",
            "created_at": t.isoformat(),
            "content": "(demo prompt)",
        })
        step += 1
        for turn in range(R.randint(2, 10)):                # planner turns for that prompt
            t += timedelta(seconds=R.uniform(4, 35))
            ctx += R.randint(1_000, 7_500)
            model = model_for(day)
            calls = [{"name": R.choice(TOOLS), "args": {}} for _ in range(R.choice([1, 1, 1, 2, 3]))]
            entry = {
                "step_index": step,
                "source": "MODEL",
                "type": "PLANNER_RESPONSE",
                "status": "DONE",
                "created_at": t.isoformat(),
                "model": model,
                "input_tokens": R.randint(400, 6_500),
                "cache_read_tokens": ctx,
                "output_tokens": R.randint(120, 2_800),
                "tool_calls": calls,
            }
            lines.append(entry)
            # occasionally emit a duplicate step_index like resumed transcripts do
            if turn == 0 and R.random() < 0.15:
                lines.append(entry)
            step += 1
        if ctx > 180_000 and R.random() < 0.3:
            t += timedelta(seconds=8)
            lines.append({
                "step_index": step,
                "source": "SYSTEM",
                "type": "CHECKPOINT",
                "status": "DONE",
                "created_at": t.isoformat(),
                "input_tokens": R.randint(1_500, 4_000),
                "cache_read_tokens": ctx,
                "output_tokens": R.randint(1_200, 3_500),
            })
            step += 1
            ctx = R.randint(25_000, 45_000)
    return project, lines, t.isoformat()


def init_db(db_path: str):
    if os.path.exists(db_path):
        os.remove(db_path)
    conn = sqlite3.connect(db_path)
    conn.execute(
        """CREATE TABLE conversation_summaries (
            conversation_id TEXT PRIMARY KEY,
            title TEXT NOT NULL DEFAULT "",
            preview TEXT NOT NULL DEFAULT "",
            step_count INTEGER NOT NULL DEFAULT 0,
            last_modified_time DATETIME NOT NULL,
            workspace_uris TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT "",
            source TEXT NOT NULL DEFAULT "",
            project_id TEXT NOT NULL DEFAULT "",
            agent_name TEXT NOT NULL DEFAULT "",
            parent_conversation_id TEXT NOT NULL DEFAULT "",
            nesting_depth INTEGER NOT NULL DEFAULT 0
        )"""
    )
    return conn


def without_tokens(entry):
    return {k: v for k, v in entry.items() if k != "model" and not k.endswith("_tokens")}


def main(out, no_tokens_before=date.min):
    os.makedirs(out, exist_ok=True)
    conn = init_db(os.path.join(out, "conversation_summaries.db"))
    day, sid = date(2026, 1, 5), 0
    while day <= date(2026, 11, 20):
        busy = 0.75 if day.weekday() < 5 else 0.35
        if 6 <= day.month <= 7 or day.month == 10:          # some heavier months
            busy += 0.15
        if R.random() < busy:
            for _ in range(R.choice([1, 1, 2, 2, 3])):
                sid += 1
                cid = f"demo-{sid:04d}-0000-0000-000000000000"
                project, lines, last_ts = session(day, cid, R.choices(PROJECTS, WEIGHTS)[0])
                if day < no_tokens_before:
                    lines = [without_tokens(x) for x in lines]
                logs_dir = os.path.join(out, "brain", cid, ".system_generated", "logs")
                os.makedirs(logs_dir, exist_ok=True)
                with open(os.path.join(logs_dir, "transcript.jsonl"), "w", encoding="utf-8") as fh:
                    fh.write("\n".join(json.dumps(x) for x in lines) + "\n")
                uri = json.dumps([f"file:///home/dev/code/{project}"])
                is_sub = R.random() < 0.08
                conn.execute(
                    "INSERT INTO conversation_summaries "
                    "(conversation_id, step_count, last_modified_time, workspace_uris, agent_name, nesting_depth) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (cid, len(lines), last_ts, uri, "worker" if is_sub else "", 1 if is_sub else 0),
                )
        day += timedelta(days=1)
    conn.commit()
    conn.close()
    print(f"{sid} demo conversations written to {out}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Write a year of made-up Antigravity logs.")
    ap.add_argument("out", nargs="?", default=os.path.join(os.path.dirname(__file__), "fake-antigravity"))
    ap.add_argument("--no-tokens-before", type=date.fromisoformat, default=date.min, metavar="YYYY-MM-DD")
    a = ap.parse_args()
    main(a.out, a.no_tokens_before)
