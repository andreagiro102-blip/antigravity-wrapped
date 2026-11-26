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
PRICES_UPDATED = "2026-11"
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
    # Claude models available inside Antigravity
    "claude-opus-4-6": (5.00, 25.00, 0.50),
    "claude-opus-4-7": (5.00, 25.00, 0.50),
    "claude-opus-4-8": (5.00, 25.00, 0.50),
    "claude-opus-5": (5.00, 25.00, 0.50),
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-fable-5": (10.00, 50.00, 1.00),
    "claude-fable-5-1": (10.00, 50.00, 0.25),
    "claude-sonnet-4-5": (3.00, 15.00, 0.30),
    "claude-sonnet-4-6": (3.00, 15.00, 0.30),
    "claude-sonnet-5": (2.00, 10.00, 0.20),
    "claude-haiku-4-5": (1.00, 5.00, 0.10),
}
CACHE_WRITE_MULT = 1.25

_EFFORT_RE = re.compile(r"-(?:minimal|low|medium|high|xhigh)$")
_DATE_RE = re.compile(r"-\d{8}$")


def load_prices(path: str | None = None) -> dict:
    table = dict(PRICES)
    if path:
        with open(path, encoding="utf-8") as fh:
            table.update({k: tuple(v) for k, v in json.load(fh).items()})
    return table


def price_for(model: str, table: dict):
    """Exact match, then without an Antigravity effort suffix (-low/-medium/-high/-xhigh)
    or a date suffix (-20261001).

    No blind prefix matching on purpose: unknown models are reported as unpriced instead.
    """
    if model in table:
        return table[model]
    base = _EFFORT_RE.sub("", model)
    if base in table:
        return table[base]
    base = _DATE_RE.sub("", base)
    return table.get(base)


def message_cost(msg, table: dict):
    """(cost in USD, saved by cache reads) for one step, or (None, 0) if unpriced."""
    p = price_for(msg.model, table)
    if p is None:
        return None, 0.0
    pin, pout, pread = p
    t = msg.tokens
    usd = (
        t["input"] * pin
        + t["output"] * pout
        + t["cache_read"] * pread
        + t["cache_write"] * pin * CACHE_WRITE_MULT
    ) / 1e6
    saved = t["cache_read"] * (pin - pread) / 1e6
    return usd, saved
