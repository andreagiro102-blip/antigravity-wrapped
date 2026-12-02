"""API list prices, used to show what your usage WOULD cost on the API.

Antigravity plan users do not pay per-token API rates: this is an "API-equivalent" figure.
Prices change - override them with `--prices my_prices.json`, a JSON object of
{"model-name": [input, output, cache_read]} in USD per million tokens.
"""
from __future__ import annotations

import json
import re

# USD per million tokens: (input, output, cache_read).
# Cache writes (if ever logged) are billed at 1.25x input.
PRICES_UPDATED = "2026-12"
PRICES = {
    # Gemini 4 / 3.x / 2.5 families used in Antigravity
    "gemini-4-neon": (2.50, 15.00, 0.25),
    "gemini-4-hydrogen": (1.25, 10.00, 0.125),
    "gemini-4-carbon": (0.50, 3.00, 0.05),
    "gemini-4-argon": (0.30, 2.50, 0.03),
    "gemini-4-pro": (2.50, 15.00, 0.25),
    "gemini-4-flash": (0.30, 2.50, 0.03),
    "gemini-pro-orchestrator-neon": (2.50, 15.00, 0.25),
    "gemini-flash-worker-agy": (0.30, 2.50, 0.03),
    "gemini-3.8-flash": (0.30, 2.50, 0.03),
    "gemini-3.5-pro": (1.25, 10.00, 0.125),
    "gemini-3-pro": (2.00, 12.00, 0.20),
    "gemini-3-flash": (0.50, 3.00, 0.05),
    "gemini-2.5-pro": (1.25, 10.00, 0.125),
    "gemini-2.5-flash": (0.30, 2.50, 0.03),
    # Claude models available inside Antigravity (aligned with claude-wrapped 2026-12)
    "claude-opus-4-1": (15.00, 75.00, 1.50),
    "claude-opus-4-5": (5.00, 25.00, 0.50),
    "claude-opus-4-6": (5.00, 25.00, 0.50),
    "claude-opus-4-7": (5.00, 25.00, 0.50),
    "claude-opus-4-8": (5.00, 25.00, 0.50),
    "claude-opus-5": (5.00, 25.00, 0.50),
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-fable-5": (10.00, 50.00, 1.00),
    "claude-fable-5-1": (10.00, 50.00, 0.25),
    "claude-fable-5-2": (8.00, 40.00, 0.20),
    "claude-sonnet-4": (3.00, 15.00, 0.30),
    "claude-sonnet-4-5": (3.00, 15.00, 0.30),
    "claude-sonnet-4-6": (3.00, 15.00, 0.30),
    "claude-sonnet-5": (2.00, 10.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-haiku-4-5": (1.00, 5.00, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
}
LONG_CONTEXT = {
    "claude-haiku-5-5": (100_000, (0.50, 2.50, 0.05)),
}
CACHE_WRITE_MULT = 1.25

_EFFORT_RE = re.compile(r"-(?:minimal|low|medium|high|xhigh|max)$", re.IGNORECASE)
_DATE_RE = re.compile(r"-\d{8}$")
_PREVIEW_RE = re.compile(r"-(?:preview|exp)(?:-\d{2}-\d{2})?$", re.IGNORECASE)


def load_prices(path: str | None = None) -> dict:
    table = dict(PRICES)
    if path:
        with open(path, encoding="utf-8") as fh:
            raw = json.load(fh)
        if not isinstance(raw, dict):
            raise ValueError("expected a JSON object mapping model names to [input, output, cache_read]")
        for k, v in raw.items():
            if not isinstance(v, list) or len(v) != 3:
                raise ValueError(f"invalid price entry for {k!r}: expected [input, output, cache_read]")
            table[k.strip().lower()] = (float(v[0]), float(v[1]), float(v[2]))
    return table


def _canonical(model: str, table: dict) -> str:
    s = model.strip().lower()
    if s in table:
        return s
    s = _EFFORT_RE.sub("", s)
    if s in table:
        return s
    s = _DATE_RE.sub("", s)
    if s in table:
        return s
    return _PREVIEW_RE.sub("", s)


def price_for(model: str, table: dict, prompt_tokens: int = 0):
    """Exact match, then without an Antigravity effort suffix (-low/-medium/-high/-xhigh/-max),
    a date suffix (-20261001), or a preview/exp tag.

    No blind prefix matching on purpose: unknown models are reported as unpriced instead.
    """
    key = _canonical(model, table)
    p = table.get(key)
    if p is None:
        return None
    if prompt_tokens and p == PRICES.get(key) and key in LONG_CONTEXT:
        limit, long_p = LONG_CONTEXT[key]
        if prompt_tokens > limit:
            return long_p
    return p


def message_cost(msg, table: dict):
    """(cost in USD, saved by cache reads) for one step, or (None, 0) if unpriced."""
    t = msg.tokens
    prompt_tokens = t["input"] + t["cache_read"] + t["cache_write"]
    p = price_for(msg.model, table, prompt_tokens)
    if p is None:
        return None, 0.0
    pin, pout, pread = p
    usd = (
        t["input"] * pin
        + t["output"] * pout
        + t["cache_read"] * pread
        + t["cache_write"] * pin * CACHE_WRITE_MULT
    ) / 1e6
    saved = t["cache_read"] * (pin - pread) / 1e6
    return usd, saved
