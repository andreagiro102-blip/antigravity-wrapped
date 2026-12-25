"""Read Antigravity transcripts (~/.gemini/antigravity/brain/*/.system_generated/logs/transcript.jsonl)
and optional workspace metadata from conversation_summaries.db.

Two quirks of the log format drive everything here:

1. A conversation step can appear more than once in transcript.jsonl (e.g. when a
   session is resumed or updated), so steps are deduplicated by (conversation_id, step_index)
   and the entry with the most complete usage (highest output_tokens) is kept.
2. CHECKPOINT steps record context-compaction token usage without a `model` field;
   they are attributed to the conversation's active model. Older transcripts without
   token fields still contribute to active days, sessions, prompts and tool calls.

Only metadata is kept in memory: timestamps, model names, token counts, tool names,
workspace folder names. Prompt and reply text is never stored or written out.
"""
from __future__ import annotations

import json
import os
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote

TOKEN_KINDS = ("input", "output", "cache_read", "cache_write")


@dataclass
class Message:
    id: str
    ts: datetime                     # local time, timezone-aware
    model: str
    project: str
    session: str
    sidechain: bool                  # run by a subagent or swarm worker
    tokens: dict
    tools: dict = field(default_factory=dict)   # tool call id -> tool name


@dataclass
class Session:
    id: str
    project: str
    events: list = field(default_factory=list)  # timestamps of conversation steps


@dataclass
class Scan:
    messages: list
    sessions: dict
    prompts: list                    # timestamps of prompts typed by the user
    files: int
    bad_lines: int


def default_antigravity_dir() -> str:
    return (
        os.environ.get("ANTIGRAVITY_DATA_DIR")
        or os.environ.get("ANTIGRAVITY_DIR")
        or os.path.expanduser("~/.gemini/antigravity")
    )


def parse_ts(s: str) -> datetime:
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone()


def _count(x) -> int:
    """A token count from the log. Missing or malformed values count as "not logged"."""
    try:
        return max(0, int(x or 0))
    except (ValueError, TypeError, OverflowError):
        return 0


def _project_from_uris(raw_uris: str) -> str:
    """Turn conversation_summaries.workspace_uris (JSON list of file:// URIs) into a folder name."""
    if not raw_uris:
        return "Scratchpad"
    try:
        uris = json.loads(raw_uris)
    except (ValueError, TypeError):
        uris = [raw_uris]
    if not isinstance(uris, list) or not uris:
        return "Scratchpad"
    first = str(uris[0]).strip()
    if not first:
        return "Scratchpad"
    decoded = unquote(first)
    for prefix in ("file:///", "file://"):
        if decoded.lower().startswith(prefix):
            decoded = decoded[len(prefix):]
            break
    decoded = decoded.replace("\\", "/").rstrip("/")
    return os.path.basename(decoded) or decoded or "Scratchpad"


def _load_db_metadata(ag_dir: str) -> dict[str, tuple[str, bool]]:
    """Return {conversation_id: (project_name, is_subagent)} from conversation_summaries.db."""
    db_path = os.path.join(ag_dir, "conversation_summaries.db")
    if not os.path.isfile(db_path):
        return {}
    meta: dict[str, tuple[str, bool]] = {}
    conn = None
    try:
        db_uri = Path(db_path).resolve().as_uri() + "?mode=ro"
        conn = sqlite3.connect(db_uri, uri=True, timeout=2.0)
        cur = conn.cursor()
        cur.execute(
            "SELECT conversation_id, workspace_uris, parent_conversation_id, nesting_depth "
            "FROM conversation_summaries"
        )
        for cid, uris, parent_id, depth in cur.fetchall():
            if not cid:
                continue
            project = _project_from_uris(uris or "")
            is_sub = bool(parent_id) or int(depth or 0) > 0
            meta[str(cid)] = (project, is_sub)
    except sqlite3.Error:
        return {}
    finally:
        if conn is not None:
            conn.close()
    return meta


def _transcript_files(ag_dir: str) -> list[tuple[str, str]]:
    """Return [(conversation_id, transcript_path)] under brain/."""
    brain_dir = os.path.join(ag_dir, "brain")
    if not os.path.isdir(brain_dir):
        return []
    found: list[tuple[str, str]] = []
    for entry in sorted(os.listdir(brain_dir)):
        logs_dir = os.path.join(brain_dir, entry, ".system_generated", "logs")
        if not os.path.isdir(logs_dir):
            continue
        primary = os.path.join(logs_dir, "transcript.jsonl")
        fallback = os.path.join(logs_dir, "transcript_full.jsonl")
        if os.path.isfile(primary):
            found.append((entry, primary))
        elif os.path.isfile(fallback):
            found.append((entry, fallback))
    return found


def scan(ag_dir: str) -> Scan:
    meta = _load_db_metadata(ag_dir)
    msgs: dict[str, Message] = {}
    sessions: dict[str, Session] = {}
    prompts: list[datetime] = []
    seen_prompts: set = set()
    seen_events: set = set()
    files = bad = 0

    for cid, path in _transcript_files(ag_dir):
        files += 1
        project, is_sub = meta.get(cid, ("Scratchpad", False))
        last_model = ""
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line_no, line in enumerate(fh):
                if not line.strip():
                    continue
                try:
                    d = json.loads(line)
                    when = parse_ts(d["created_at"])
                except (ValueError, KeyError, TypeError, AttributeError):
                    bad += 1
                    continue

                step_idx = d.get("step_index")
                step_key = (cid, step_idx if step_idx is not None else f"line:{line_no}")
                kind = d.get("type") or ""
                source = d.get("source") or ""

                if step_key not in seen_events:
                    seen_events.add(step_key)
                    sessions.setdefault(cid, Session(cid, project)).events.append(when)

                if kind == "USER_INPUT" and source == "USER_EXPLICIT":
                    if step_key not in seen_prompts:
                        seen_prompts.add(step_key)
                        prompts.append(when)
                    continue

                if kind not in ("PLANNER_RESPONSE", "CHECKPOINT"):
                    continue

                model = (d.get("model") or "").strip()
                if model:
                    last_model = model
                elif kind == "CHECKPOINT":
                    model = last_model

                raw_cw = d.get("cache_write_tokens")
                if raw_cw is None:
                    raw_cw = d.get("cache_creation_input_tokens")
                tokens = {
                    "input": _count(d.get("input_tokens")),
                    "output": _count(d.get("output_tokens")),
                    "cache_read": _count(d.get("cache_read_tokens")),
                    "cache_write": _count(raw_cw),
                }
                raw_calls = d.get("tool_calls") if isinstance(d.get("tool_calls"), list) else []
                tools = {
                    f"{cid}:{step_idx}:{i}": tc.get("name") or "?"
                    for i, tc in enumerate(raw_calls)
                    if isinstance(tc, dict) and tc.get("name")
                }

                # Skip completely empty checkpoint lines that have neither tokens nor tools
                if kind == "CHECKPOINT" and sum(tokens.values()) == 0 and not tools:
                    continue

                msg_key = f"{cid}:{step_idx}" if step_idx is not None else f"{cid}:line:{line_no}"
                prev = msgs.get(msg_key)
                if prev is None:
                    msgs[msg_key] = Message(msg_key, when, model, project, cid, is_sub, tokens, tools)
                    continue
                if tokens["output"] >= prev.tokens["output"] and sum(tokens.values()) >= sum(prev.tokens.values()):
                    prev.tokens = tokens
                if model and not prev.model:
                    prev.model = model
                prev.ts = min(prev.ts, when)
                prev.tools.update(tools)

    for s in sessions.values():
        s.events.sort()
    return Scan(list(msgs.values()), sessions, sorted(prompts), files, bad)
