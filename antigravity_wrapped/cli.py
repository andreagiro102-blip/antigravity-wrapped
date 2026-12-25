"""Command line entry point: `antigravity-wrapped`."""
from __future__ import annotations

import argparse
import json
import os
import sys
import webbrowser
from datetime import date
from pathlib import Path

from . import __version__
from .pdf import html_to_pdf
from .pricing import load_prices
from .render import big, model_name, render, usd
from .scan import default_antigravity_dir, scan
from .stats import NoData, build


def _date(s: str) -> date:
    try:
        return date.fromisoformat(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected YYYY-MM-DD, got {s!r}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="antigravity-wrapped",
                                 description="Your Antigravity year (or month) in review, from local logs.")
    ap.add_argument("--year", type=int, help="only this calendar year")
    ap.add_argument("--since", type=_date, help="start date, YYYY-MM-DD")
    ap.add_argument("--until", type=_date, help="end date, YYYY-MM-DD")
    ap.add_argument("-o", "--out", default="antigravity-wrapped.html", help="output HTML file")
    ap.add_argument("--pdf", nargs="?", const="", metavar="FILE",
                    help="also save a PDF (default: next to the HTML); uses Chrome, Edge or Chromium headless")
    ap.add_argument("--json", action="store_true", help="print the numbers as JSON instead of writing HTML")
    ap.add_argument("--hide-projects", action="store_true", help="replace project names with 'Project 1, 2...'")
    ap.add_argument("--prices", help="JSON file with extra/override model prices")
    ap.add_argument("--antigravity-dir", default=default_antigravity_dir(),
                    help="Antigravity data dir (default ~/.gemini/antigravity)")
    ap.add_argument("--no-open", action="store_true", help="do not open the report in the browser")
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    a = ap.parse_args(argv)

    since, until = a.since, a.until
    if a.year:
        try:
            since, until = since or date(a.year, 1, 1), until or date(a.year, 12, 31)
        except ValueError:
            print(f"Invalid --year: {a.year}", file=sys.stderr)
            return 1
    if since and until and since > until:
        print(f"--since ({since}) cannot be after --until ({until})", file=sys.stderr)
        return 1

    if not os.path.isdir(os.path.join(a.antigravity_dir, "brain")):
        print(f"No Antigravity logs found in {a.antigravity_dir}/brain", file=sys.stderr)
        return 1

    try:
        prices = load_prices(a.prices)
    except (OSError, ValueError, TypeError) as e:
        print(f"Could not load --prices file: {e}", file=sys.stderr)
        return 1

    sc = scan(a.antigravity_dir)
    try:
        s = build(sc, prices, since, until, a.hide_projects)
    except NoData as e:
        print(e, file=sys.stderr)
        return 1

    if a.json:
        print(json.dumps(s, default=str, indent=2))
        return 0

    path = os.path.abspath(a.out)
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(render(s))
    print(f"Antigravity Wrapped ({s['period']['start']} to {s['period']['end']})")   # ASCII only: Windows cp1252
    print(f"  Transcripts : {sc.files:,} ({s['messages']:,} model steps)")
    cost_part = f" | {usd(s['api_usd'])} API-equivalent" if s["api_usd"] > 0 else ""
    gap = s["uncounted_days"]
    if s["tokens"]["total"]:
        print(f"  Tokens      : {big(s['tokens']['total'])}{cost_part} ({s['cache_hit_rate']:.0%} cache hit)")
        if gap:
            print(f"                not logged on {gap['days']:,} of {gap['of']:,} days, so charts use active time")
    else:
        print("  Tokens      : not in these logs, so charts use active time")
    print(f"  Activity    : {s['active_days']:,} days | {s['prompts']:,} prompts | {s['active_hours']:,.0f}h active | {s['streak']['days']}d streak")
    if s["archetype"]:
        print(f"  Personality : {s['archetype'][0]} ({s['archetype'][1]})")
    if s["models"]:
        print(f"  Top model   : {model_name(s['models'][0]['model'])}")
    print(f"Report: {path}")
    if a.pdf is not None:
        pdf = a.pdf or os.path.splitext(path)[0] + ".pdf"
        err = html_to_pdf(path, pdf)
        print(f"PDF:    {os.path.abspath(pdf)}" if not err else f"PDF not saved: {err}")

    if s["unpriced"]:
        print(f"\nNo price for: {', '.join(sorted(s['unpriced']))} (tokens counted, cost not). See --prices.")

    if not a.no_open:
        webbrowser.open(Path(path).as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
