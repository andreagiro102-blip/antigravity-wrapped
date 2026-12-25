"""Render the stats as one self-contained HTML file (inline CSS, SVG and fonts, no network)."""
from __future__ import annotations

import base64
import html
import json
import math
import os
import re
from datetime import date, datetime, timedelta

from .pricing import PRICES_UPDATED

REPO_URL = "https://github.com/andreagiro102-blip/antigravity-wrapped"
REPO_SHORT = "github.com/andreagiro102-blip/antigravity-wrapped"

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
FULL_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
WORDS = ["Zero", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine",
         "Ten", "Eleven", "Twelve"]
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")
FONTS = (  # (family, file, weight range) - latin subsets, SIL OFL 1.1 (see fonts/OFL.txt)
    ("Barlow", "Barlow-400.woff2", "400"),
    ("Barlow", "Barlow-600.woff2", "600"),
    ("Barlow Condensed", "BarlowCondensed-600.woff2", "600"),
)

_EFFORT_LABELS = {"minimal": "Min", "low": "Low", "medium": "Med", "high": "High", "xhigh": "XHigh"}


def esc(x) -> str:
    return html.escape(str(x))


def big(n: float) -> str:
    for div, suf in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if n >= div:
            v = n / div
            return f"{v:.1f}{suf}" if v < 100 else f"{v:.0f}{suf}"
    return f"{n:.0f}"


def usd(x: float) -> str:
    return f"${x:,.0f}" if x >= 10 or x == 0 else f"${x:,.2f}"


def hrs(x: float) -> str:
    return f"{x:,.0f} h" if x >= 10 or x == 0 else f"{x:.1f} h"


def model_name(m: str) -> str:
    base = re.sub(r"-\d{8}$", "", m)
    effort = ""
    em = re.search(r"-(minimal|low|medium|high|xhigh)$", base)
    if em:
        effort = f" ({_EFFORT_LABELS[em[1]]})"
        base = base[:em.start()]
    hit = re.match(r"claude-([a-z]+)-([\d-]+)$", base)
    if hit:
        return f"Claude {hit[1].title()} {hit[2].replace('-', '.')}{effort}"
    hit = re.match(r"gemini-([\d.]+)-([a-z]+)$", base)
    if hit:
        return f"Gemini {hit[1]} {hit[2].title()}{effort}"
    if base.startswith("gemini-"):
        parts = [p.title() if p != "agy" else "AGY" for p in base.split("-")]
        return " ".join(parts) + effort
    return base + effort


def day(d) -> str:
    return f"{d:%b} {d.day}, {d.year}"     # "%-d" is not portable (fails on Windows)


def short_day(d) -> str:
    return f"{d:%b} {d.day}"


def font_faces() -> str:
    """@font-face rules with the fonts inlined, so the report never touches the network.
    A missing font file just falls back to the system stack."""
    out = []
    for family, name, weight in FONTS:
        try:
            with open(os.path.join(FONT_DIR, name), "rb") as fh:
                data = base64.b64encode(fh.read()).decode("ascii")
        except OSError:
            continue
        out.append(f"@font-face{{font-family:'{family}';font-weight:{weight};font-style:normal;"
                   f"font-display:swap;src:url(data:font/woff2;base64,{data}) format('woff2')}}")
    return "\n".join(out)


def nice_step(mx: float, lines: int = 4) -> float:
    """Round grid step (1, 2, 2.5 or 5 x 10^k) giving about `lines` gridlines up to `mx`."""
    raw = (mx or 1) / lines
    mag = 10 ** math.floor(math.log10(raw))
    return next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)


def tip(title: str, value: str) -> str:
    """Hover data, shown by the tooltip script (title on top, numbers below)."""
    return f' data-t="{esc(title)}" data-v="{esc(value)}"'


def bars(values, labels, w=840, h=220, hot=None, fmt=None, every=1, grid=False, tips=None) -> str:
    """Vertical bar chart. `hot` = index to highlight, `every` = label every Nth bar,
    `grid` = horizontal gridlines labelled with `fmt`, `tips` = (title, value) per bar for hover.
    Charts with few bars print every value (there is no hover on paper)."""
    if not values:
        return ""
    fmt = fmt or (lambda v: f"{v:,.0f}")
    top, bottom = 24, 24
    left = 48 if grid else 0
    mx = max(values) or 1
    if grid:
        step = nice_step(mx)
        mx = step * math.ceil(mx / step)
    y = lambda v: top + (h - top - bottom) * (1 - v / mx)
    bw = (w - left) / len(values)
    few = len(values) <= 14
    out = []
    if grid:
        k = 0
        while k * step <= mx + 1e-9:
            gy = y(k * step)
            out.append(f'<line x1="{left}" x2="{w}" y1="{gy:.1f}" y2="{gy:.1f}" class="grid"/>'
                       f'<text x="{left - 8}" y="{gy + 3.5:.1f}" class="ax y">{esc(fmt(k * step))}</text>')
            k += 1
    else:
        out.append(f'<line x1="0" x2="{w}" y1="{y(0):.1f}" y2="{y(0):.1f}" class="grid"/>')
    for i, v in enumerate(values):
        x = left + i * bw
        t, tv = tips[i] if tips else (labels[i], fmt(v))
        g = [f'<rect x="{x:.1f}" y="0" width="{bw:.1f}" height="{h}" class="hit"/>']
        if v:
            bh = max(y(0) - y(v), 1.5)
            g.append(f'<rect x="{x + bw * .12:.1f}" y="{y(0) - bh:.1f}" width="{bw * .76:.1f}" height="{bh:.1f}" '
                     f'class="{"bar hot" if i == hot else "bar"}"/>')
        if i == hot:
            g.append(f'<text x="{x + bw / 2:.1f}" y="{y(v) - 7:.1f}" class="val">{esc(fmt(v))}</text>')
        elif few and v:
            g.append(f'<text x="{x + bw / 2:.1f}" y="{y(v) - 7:.1f}" class="pv">{esc(fmt(v))}</text>')
        out.append(f'<g class="b"{tip(t, tv)}>{"".join(g)}</g>')
        if i % every == 0:
            out.append(f'<text x="{x + bw / 2:.1f}" y="{h - 6}" class="ax">{esc(labels[i])}</text>')
    return f'<svg viewBox="0 0 {w} {h}" class="chart{" few" if few else ""}" role="img">{"".join(out)}</svg>'


def calendar(daily, start, end, key, fmt, busiest, w=840, blocks=1) -> str:
    """One square per day, weeks as columns (Monday on top), shaded by quartile of the active days.
    `fmt` describes a day for hover. `blocks` > 1 stacks the weeks in several rows, so a phone gets bigger squares."""
    by = {d["day"]: d for d in daily}
    active = sorted(d[key] for d in daily if d[key] > 0)
    cuts = [active[min(len(active) - 1, int(len(active) * k / 4))] for k in (1, 2, 3)] if active else []
    first = start - timedelta(start.weekday())
    weeks = (end - first).days // 7 + 1
    per = math.ceil(weeks / blocks)
    left, head = 48, 18
    pitch = min(22.0, (w - left) / per)
    cell, block_h = pitch * .86, head + 7 * pitch + 10
    out = []
    for b in range(blocks):
        oy = b * block_h
        for r, name in ((0, "Mon"), (2, "Wed"), (4, "Fri")):
            out.append(f'<text x="{left - 8}" y="{oy + head + r * pitch + cell * .78:.1f}" class="ax" '
                       f'text-anchor="end">{name}</text>')
        marks = []                     # (column, month label) where a month starts
        for c in range(per):
            wk = b * per + c
            if wk >= weeks:
                break
            for r in range(7):
                d = first + timedelta(wk * 7 + r)
                if d < start or d > end:
                    continue
                if d.day == 1 or (c == 0 and not marks):
                    marks.append((c, f"{d:%b}"))
                v = by.get(d, {})
                n = v.get(key, 0)
                worked = n > 0 or (key == "hours" and v.get("messages"))     # a lone step lasts 0 h
                lvl = "hot" if d == busiest else f"h{1 + sum(n > q for q in cuts)}" if worked else "h0"
                if worked:
                    val = fmt(v)
                    if v.get("prompts"):
                        val += f' · {v["prompts"]} prompt{"s" if v["prompts"] != 1 else ""}'
                elif v.get("messages"):
                    val = f'{v["messages"]} model steps (pre-token log)'
                else:
                    val = "no activity"
                out.append(f'<rect x="{left + c * pitch:.1f}" y="{oy + head + r * pitch:.1f}" width="{cell:.1f}" '
                           f'height="{cell:.1f}" class="d {lvl}"'
                           f'{tip(f"{d:%a} " + day(d), val)}/>')
        marks = [m for i, m in enumerate(marks) if i + 1 >= len(marks) or marks[i + 1][0] - m[0] >= 3]
        out += [f'<text x="{left + c * pitch:.1f}" y="{oy + 11}" class="ax" text-anchor="start">{m}</text>'
                for c, m in marks]
    vw = left + per * pitch
    vh = blocks * block_h - 10
    return (f'<svg viewBox="0 0 {vw:.0f} {vh:.0f}" class="cal" style="max-width:{vw:.0f}px" '
            f'role="img">{"".join(out)}</svg>')


def meter_rows(rows) -> str:
    """rows: (label, value text, share of the longest bar 0-1, secondary text, hover text)."""
    out = []
    for lbl, val, share, sec, hover in rows:
        out.append(f'<div class="mrow"{tip(lbl, hover)}><span class="mn">{esc(lbl)}</span>'
                   f'<span class="mbar"><i style="width:{max(share, .005) * 100:.1f}%"></i></span>'
                   f'<span class="mv">{esc(val)}</span>'
                   + (f'<span class="mt">{esc(sec)}</span>' if sec else "") + '</div>')
    return "".join(out)


def pct(x: float) -> str:
    return "&lt;0.1" if 0 < x < .001 else f"{x * 100:.1f}"


def token_table(t: dict) -> str:
    total = t["total"] or 1
    rows = (("Cache read", t["cache_read"]), ("Input", t["input"]),
            ("Output", t["output"]), ("Cache write", t.get("cache_write", 0)))
    return ('<table class="ledger">'
            + "".join(f'<tr><th scope="row">{lbl}</th><td>{big(v)}</td><td class="dim">{pct(v / total)}%</td></tr>'
                      for lbl, v in rows) + "</table>")


def top_six(count: int, by_what: str) -> str:
    return f"The top 6 of {count}, by {by_what}." if count > 6 else f"By {by_what}."


def span_title(start, end) -> str:
    """'Eleven months' / '23 days'."""
    days = (end - start).days + 1
    if days < 45:
        return f"{WORDS[days] if days < len(WORDS) else days} day{'s' if days != 1 else ''}"
    months = (end.year - start.year) * 12 + end.month - start.month + 1
    return f"{WORDS[months] if months < len(WORDS) else months} months"


DAY_STARTS = 6        # the plot's day runs 06:00 to 06:00, so a late night stays in one piece
NIGHT = (16 * 60, 23 * 60)      # 22:00 to 05:00, in minutes after 06:00


def plot_marks(stretches, start, end) -> dict:
    """Place every stretch of work on a (day, minutes after 06:00) grid.

    Returns {"cols": number of days, "first": date of column 0,
    "marks": [[column, minute, length, is_longest_session]]}. A stretch that runs past 06:00 is
    cut there and continues at the top of the next day."""
    cut = []
    for s in stretches:
        a, b = s["start"].replace(tzinfo=None), s["end"].replace(tzinfo=None)
        while True:
            col = (a - timedelta(hours=DAY_STARTS)).date()
            top = datetime(col.year, col.month, col.day, DAY_STARTS)
            stop = min(b, top + timedelta(days=1))
            cut.append((col, (a - top).total_seconds() / 60, (stop - a).total_seconds() / 60, s["longest"]))
            if b <= stop:
                break
            a = stop
    first = min([start] + [c[0] for c in cut])
    return {"cols": (end - first).days + 1, "first": first,
            "marks": [[(c - first).days, round(m), max(1, round(n)), int(hot)] for c, m, n, hot in cut]}


def plot_ticks(first, cols: int, room: int) -> list:
    """[(column, label)] for the date axis: days for a short period, months otherwise.
    At most `room` labels."""
    dates = [first + timedelta(i) for i in range(cols)]
    if cols <= 62:
        return [(i, short_day(d)) for i, d in enumerate(dates)][::math.ceil(cols / room)]
    months = [(i, d) for i, d in enumerate(dates) if d.day == 1]
    if first.day <= 15:
        months.insert(0, (0, first))
    many = first.year != dates[-1].year
    ticks = months[::math.ceil(len(months) / room)] if months else [(0, first)]
    # over several years, the first label of each year is the year itself
    return [(i, str(d.year) if many and (k == 0 or ticks[k - 1][1].year != d.year) else f"{d:%b}")
            for k, (i, d) in enumerate(ticks)]


def year_plot(p: dict, hours, tall=False) -> str:
    """Every stretch of work: date on one axis, time of day on the other, prompts per hour in the margin.
    `tall` runs the dates down the page, for phones."""
    left, head, gap = (48, 78, 8) if tall else (48, 20, 14)
    if tall:                                    # time across, dates down
        time_len, date_len, hist = 300, max(260, min(640, p["cols"] * 1.7)), 52
        w, h = left + time_len, head + date_len + 4
    else:                                       # dates across, time down
        time_len, date_len, hist = 408, 860, 100
        w, h = left + date_len + gap + hist + 32, head + time_len + 6
    tx = lambda m: m / 1440 * time_len
    pitch = date_len / p["cols"]

    def rect(t0, t1, cls):                      # a full-width band between two times
        if tall:
            return f'<rect x="{left + tx(t0):.1f}" y="{head}" width="{tx(t1 - t0):.1f}" height="{date_len:.1f}" class="{cls}"/>'
        return f'<rect x="{left}" y="{head + tx(t0):.1f}" width="{date_len}" height="{tx(t1 - t0):.1f}" class="{cls}"/>'

    out = [rect(*NIGHT, "night")]
    for k in range(5):
        m, lbl = k * 360, f"{(DAY_STARTS + 6 * k) % 24:02d}:00"
        if tall:
            x = left + tx(m)
            anchor = "start" if k == 0 else "end" if k == 4 else "middle"
            out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{head}" y2="{head + date_len:.1f}" class="grid"/>'
                       f'<text x="{x:.1f}" y="{head - 7}" class="ax" text-anchor="{anchor}">{lbl}</text>')
        else:
            y = head + tx(m)
            out.append(f'<line x1="{left}" x2="{left + date_len}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/>'
                       f'<text x="{left - 8}" y="{y + 4:.1f}" class="ax" text-anchor="end">{lbl}</text>')
    for col, lbl in plot_ticks(p["first"], p["cols"], 12):
        at = col * pitch
        if col and at > date_len - (14 if tall else 32):     # no room left for the label
            continue
        if tall:
            out.append(f'<text x="{left - 8}" y="{head + at + 10:.1f}" class="ax" text-anchor="end">{lbl}</text>')
        else:
            out.append(f'<text x="{left + at:.1f}" y="12" class="ax">{lbl}</text>')
    thick = max(1.2, min(pitch, 14))
    for hot in (0, 1):
        d = []
        for col, m, n, is_hot in p["marks"]:
            if is_hot != hot:
                continue
            at, t0, t1 = (col + .5) * pitch, tx(m), max(tx(m + n), tx(m) + 1.5)
            d.append(f"M{left + t0:.1f} {head + at:.1f}H{left + t1:.1f}" if tall
                     else f"M{left + at:.1f} {head + t0:.1f}V{head + t1:.1f}")
        if d:
            out.append(f'<path d="{"".join(d)}" class="mark{" hot" if hot else ""}" '
                       f'stroke-width="{thick * (1.6 if hot else 1):.1f}"/>')
    mx, slot = max(hours) or 1, time_len / 24
    peak = hours.index(max(hours))
    for i in range(24):
        hr = (i + DAY_STARTS) % 24
        n = hours[hr]
        size = n / mx * hist
        cls = "bar hot" if hr == peak else "bar"
        if tall:
            x = left + i * slot
            body = (f'<rect x="{x:.1f}" y="0" width="{slot:.1f}" height="{head - 20}" class="hit"/>'
                    f'<rect x="{x + 1:.1f}" y="{hist + 2 - size:.1f}" width="{slot - 2:.1f}" height="{size:.1f}" class="{cls}"/>')
        else:
            x, y = left + date_len + gap, head + i * slot
            body = (f'<rect x="{x}" y="{y:.1f}" width="{hist + 32}" height="{slot:.1f}" class="hit"/>'
                    f'<rect x="{x}" y="{y + 1.5:.1f}" width="{size:.1f}" height="{slot - 3:.1f}" class="{cls}"/>')
            if hr == peak:
                body += f'<text x="{x + size + 5:.1f}" y="{y + slot / 2 + 4:.1f}" class="val" text-anchor="start">{n:,}</text>'
        out.append(f'<g class="b"{tip(f"{hr:02d}:00 to {(hr + 1) % 24:02d}:00", f"{n:,} prompt" + ("" if n == 1 else "s"))}>{body}</g>')
    if not tall:
        out.append(f'<text x="{left + date_len + gap}" y="12" class="ax">Prompts per hour</text>')
    return (f'<svg viewBox="0 0 {w:.0f} {h:.0f}" class="plot {"narrow" if tall else "wide"}" role="img" '
            f'aria-label="Working sessions by date and time of day">{"".join(out)}</svg>')


def render(s: dict) -> str:
    p, t = s["period"], s["tokens"]
    priced = s["api_usd"] > 0
    counted, gap = t["total"] > 0, s["uncounted_days"]
    key = s["measure"]                       # "usd", "tokens" or "hours"
    vfmt = {"usd": usd, "tokens": big, "hours": hrs}[key]
    by_what = {"usd": "cost", "tokens": "tokens", "hours": "active time"}[key]
    nothing = {"tokens": 0, "usd": 0.0, "hours": 0.0, "prompts": 0, "messages": 0}

    def amount(x) -> str:        # hover text for anything with tokens (and maybe a cost)
        out = [hrs(x["hours"])] if key == "hours" else []
        if x["tokens"]:
            out += [usd(x["usd"])] if priced else []
            out.append(f'{big(x["tokens"])} tokens')
        elif counted:
            out.append("no token counts")
        return " · ".join(out)

    def plural(n, one, many=None) -> str:
        return f"{n:,} {one if n == 1 else many or one + 's'}"

    years = p["start"].year != p["end"].year
    when = day if years else short_day       # name the year only when there is more than one

    # timeline: daily bars for short periods, monthly otherwise
    short = (p["end"] - p["start"]).days <= 62
    bd = s["busiest_day"]
    what = {"usd": "Cost at API list prices", "tokens": "Tokens", "hours": "Active hours"}[key]
    if short:
        span = [p["start"] + timedelta(i) for i in range((p["end"] - p["start"]).days + 1)]
        by = {d["day"]: d for d in s["daily"]}
        rows = [by.get(d, nothing) for d in span]
        vals = [r[key] for r in rows]
        labels, hot, every = [str(d.day) for d in span], span.index(bd["day"]), max(1, len(span) // 12)
        tips = [(f"{d:%a} {short_day(d)}",
                 amount(r) + (f' · {plural(r["prompts"], "prompt")}' if r["prompts"] else "") if r["messages"]
                 else "no activity") for d, r in zip(span, rows)]
        timeline_title = f"{short_day(bd['day'])} was the biggest day"
        timeline_sub = f"{what}, per day."
    else:
        by_month = {m["month"]: m for m in s["months"]}
        all_months = []
        y, mo = p["start"].year, p["start"].month
        while (y, mo) <= (p["end"].year, p["end"].month):
            mk = f"{y:04d}-{mo:02d}"
            all_months.append(by_month.get(mk, {**nothing, "month": mk}))
            y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
        vals = [m[key] for m in all_months]
        firsts = [date(int(m["month"][:4]), int(m["month"][5:]), 1) for m in all_months]
        labels = [f"{d:%b}" for d in firsts]
        tips = [(f"{d:%B %Y}", amount(m) if m["month"] in by_month else "no activity")
                for d, m in zip(firsts, all_months)]
        hot, every = vals.index(max(vals)), max(1, math.ceil(len(vals) / 14))
        timeline_title = f"{firsts[hot]:%B}{f' {firsts[hot].year}' if years else ''} was the biggest month"
        timeline_sub = f"{what}, per month."

    timeline = (bars(vals, labels, w=1030, h=230, hot=hot, fmt=vfmt, every=every, grid=True, tips=tips)
                .replace('class="chart', 'class="wide chart', 1)
                + bars(vals, labels, w=360, h=200, hot=hot, fmt=vfmt, every=every * 2, grid=True, tips=tips)
                .replace('class="chart', 'class="narrow chart', 1))

    days_section = ""
    if not short:
        def cal(**kw):
            return calendar(s["daily"], p["start"], p["end"], key, amount, bd["day"], **kw)
        days_section = DAYS_SECTION.format(
            what={"usd": "higher the cost", "tokens": "more tokens", "hours": "longer you worked"}[key],
            busiest=esc(when(bd["day"])),
            cal=cal(w=1030, blocks=max(1, math.ceil((p["end"] - p["start"]).days / 380)))
            .replace('class="cal', 'class="wide cal', 1)
            + cal(w=360, blocks=max(2, math.ceil((p["end"] - p["start"]).days / 190)))
            .replace('class="cal', 'class="narrow cal', 1))

    hp, wd = s["hours"], s["weekdays"]
    peak_hour = max(range(24), key=lambda h: hp[h])
    peak_wd = max(range(7), key=lambda i: wd[i])
    week_svg = bars(wd, [d[:3] for d in DAYS], w=460, h=210, hot=peak_wd,
                    tips=[(FULL_DAYS[i], plural(wd[i], "prompt")) for i in range(7)])

    mkey = "usd" if priced else "tokens" if counted else "messages"
    by_model = {"usd": "cost", "tokens": "tokens", "messages": "model steps"}[mkey]
    if gap and counted:
        by_model += ", from the days with token counts"
    total_model = sum(m[mkey] for m in s["models"]) or 1
    top_model = max((m[mkey] for m in s["models"]), default=0) or 1

    def model_amount(m) -> str:
        if m["model"] in s["unpriced"]:
            return f'{big(m["tokens"])} tokens, no price · '
        return (f'{usd(m["usd"])} · ' if priced else "") + (f'{big(m["tokens"])} tokens · ' if counted else "")

    models = meter_rows((model_name(m["model"]),
                         f'{m["messages"]:,}' if not counted else
                         big(m["tokens"]) + " tokens" if not priced or m["model"] in s["unpriced"] else usd(m["usd"]),
                         m[mkey] / top_model,
                         f'{big(m["tokens"])} tokens' if priced and m["model"] not in s["unpriced"] else "",
                         model_amount(m) + plural(m["messages"], "step")
                         + f' · {m[mkey] / total_model:.0%} of the {"cost" if priced else "total"}')
                        for m in s["models"][:6])
    top_p = s["projects"][0][key] if s["projects"] else 1
    projects = meter_rows((x["name"],
                           big(x["tokens"]) + " tokens" if key == "usd" and x["usd"] == 0 and x["tokens"] > 0 else vfmt(x[key]),
                           x[key] / (top_p or 1), "",
                           (f'{big(x["tokens"])} tokens, no price' if key == "usd" and x["usd"] == 0 and x["tokens"] > 0 else amount(x))
                           + f' · {plural(x["sessions"], "session")}') for x in s["projects"])
    top_t = s["tools"][0][1] if s["tools"] else 1
    tools = meter_rows((name, f"{n:,}", n / top_t, "",
                        f"{plural(n, 'call')} · {n / (s['tool_calls'] or 1):.0%} of all tool calls")
                       for name, n in s["tools"])

    if s["archetype"]:
        headline, why = s["archetype"][0], s["archetype"][1][:1].upper() + s["archetype"][1][1:]
    else:
        headline, why = span_title(p["start"], p["end"]), ""

    ls, pace = s["longest_session"], s["pace"]
    caption = "Each mark is a stretch of work, from first to last step, cut at pauses over 15 minutes. "
    if ls:
        caption += (f'<span class="key">The longest session</span>, {ls["active_min"] / 60:.1f} hours on '
                    f'{esc(ls["project"])}, was on {when(ls["start"])}. ')
    if s["prompts"]:
        caption += f"You typed the most prompts between {peak_hour:02d}:00 and {(peak_hour + 1) % 24:02d}:00. "
    caption += ("Each day runs from 06:00 to 06:00, so work after midnight sits with the evening before. "
                "The band marks 22:00 to 05:00.")

    parallel = []
    if s["parallel_hours"] * 60 >= 1:
        n = s["parallel_hours"]
        parallel = [("In parallel", f"{n:,.0f} h" if n >= 1 else f"{n * 60:.0f} min",
                     f'up to {s["parallel_peak"]} at once')]
    ledger = [("Active days", f'{s["active_days"]:,}', f'of {(p["end"] - p["start"]).days + 1:,}'),
              *([("Active time", f'{s["active_hours"]:,.0f} h', "pauses left out")] if counted else []),
              *parallel,
              ("Sessions", f'{s["sessions"]:,}', f'{pace["avg_session_min"]:.0f} min on average'),
              ("Prompts you typed", f'{s["prompts"]:,}', f'{pace["prompts_per_active_day"]:.0f} per active day'),
              ("Tool calls", f'{s["tool_calls"]:,}', f'{pace["tool_calls_per_prompt"]:.1f} per prompt'),
              ("Longest streak", plural(s["streak"]["days"], "day"), f'ended {when(s["streak"]["end"])}'),
              ("Busiest day", when(bd["day"]), vfmt(bd[key]) + (" tokens" if key == "tokens" else ""))]
    ledger_html = "".join(f'<tr><th scope="row">{a}</th><td>{esc(b)}</td><td class="dim">{esc(c)}</td></tr>'
                          for a, b, c in ledger)
    cost = ""
    if priced:
        cost = (f'<p class="num second">{usd(s["api_usd"])}</p><p class="what">what the same tokens would cost at API '
                f'list prices, about {usd(pace["usd_per_active_day"])} per {"day with counts" if gap else "active day"}</p>')
    tokens_label = "tokens logged" if gap else "tokens"
    lead, lead_what = (big(t["total"]), tokens_label) if counted else \
        (f'{s["active_hours"]:,.0f}', "active hours, pauses left out")
    gap_note = ""
    if gap and counted:
        gap_note = (f'<p class="note">The logs have no token counts for {gap["days"]:,} of the {gap["of"]:,} days, between '
                    f'{when(gap["start"])} and {when(gap["end"])}. Those days are missing from the '
                    f'{"totals" if priced else "total"} above, so months, days and projects are compared by active time.</p>')
    elif gap:
        gap_note = ('<p class="note">These logs have no token counts, so there is no token total or cost. '
                    'Months, days and projects are compared by active time.</p>')

    unpriced = ""
    if s["unpriced"]:
        names = ", ".join(sorted(s["unpriced"]))
        unpriced = (f'<p class="warn">No price known for {esc(names)}: their tokens are counted, '
                    f'their cost is not. Pass <code>--prices</code> to add them.</p>')

    cache_line = f'{s["cache_hit_rate"]:.0%} of the input came from the prompt cache'
    cache_line += f', which saved about {usd(s["cache_saved_usd"])}.' if priced else "."
    cache_line += " Every turn sends the whole conversation again, so cached tokens pile up fast."

    plot = plot_marks(s["stretches"], p["start"], p["end"])
    period = day(p["end"]) if p["start"] == p["end"] else f"{when(p['start'])} to {day(p['end'])}"
    card_data = {
        "brand": "Antigravity Wrapped",
        "year": p["end"].year,
        "period": period,
        "headline": headline,
        "why": why + "." if why else "",
        "tokens": big(t["total"]) if counted else "",
        "tokensLabel": tokens_label,
        "apiUsd": usd(s["api_usd"]) if priced else "",
        "cacheHit": f"{s['cache_hit_rate']:.0%}",
        "activeDays": f"{s['active_days']:,}",
        "prompts": f"{s['prompts']:,}",
        "activeHours": f"{s['active_hours']:,.0f}",
        "streak": f"{s['streak']['days']}",
        "cols": plot["cols"],
        "marks": plot["marks"],
        "ticks": plot_ticks(plot["first"], plot["cols"], 12),
        "night": NIGHT,
        "fileSlug": f"antigravity-wrapped-{p['end'].year}-card.png",
        "repoUrl": REPO_URL,
        "repoShort": REPO_SHORT,
    }
    card_json = json.dumps(card_data, ensure_ascii=True, separators=(",", ":")).replace("</", "<\\/")

    week = (f'<section><h2>Most prompts on {FULL_DAYS[peak_wd]}s</h2><p class="sub">Prompts by weekday.</p>'
            f'{week_svg}</section>')
    projects = (f'<section><h2>Projects</h2><p class="sub">'
                f'{top_six(s["project_count"], by_what)}</p>{projects}</section>')
    tools = f'<section><h2>Tools</h2><p class="sub">By number of calls.</p>{tools}</section>'
    models = (f'<section{" class=models" if priced else ""}><h2>Models</h2><p class="sub">{top_six(len(s["models"]), by_model)}</p>'
              f'{models}</section>') if models else ""
    if counted:
        where = (f'<section><h2>Where the tokens went</h2><p class="sub">Share of all tokens.</p>{token_table(t)}'
                 f'<p class="note">{cache_line}</p>{unpriced}</section>')
        details = f'<div class="two">{week}{where}</div>{models}<div class="two">{projects}{tools}</div>'
    else:                                    # no token table, so the projects move up beside the weekdays
        details = f'<div class="two">{week}{projects}</div>{models}{tools}'

    return TEMPLATE.format(
        fonts=font_faces(),
        css=CSS,
        script=SCRIPT,
        card_json=card_json,
        year=p["end"].year,
        headline=esc(headline),
        why=f'<p class="why">{esc(why)}.</p>' if why else "",
        period=esc(period),
        plot=year_plot(plot, hp) + year_plot(plot, hp, tall=True),
        caption=caption,
        lead=lead,
        lead_what=lead_what,
        cost=cost,
        gap_note=gap_note,
        ledger=ledger_html,
        timeline_title=timeline_title,
        timeline_sub=timeline_sub,
        timeline=timeline,
        days=days_section,
        details=details,
        prices=f"Costs use API list prices from {PRICES_UPDATED};\nsubscriptions are billed differently. " if counted else "",
    )


_LIGHT = ("--ink:#14242e;--mute:#53646e;--line:#cdd6da;--paper:#f7f9f9;--night:#e2eaef;--mark:#1c5d8c;--hot:#b3126a;"
          "--h0:#e4eaec;--h1:#bdd2e0;--h2:#85adc9;--h3:#4681aa;--h4:#1c5d8c")

CSS = ":root{" + _LIGHT + """;
--text:Barlow,"Segoe UI",system-ui,-apple-system,sans-serif;--big:"Barlow Condensed","Arial Narrow",Barlow,sans-serif}
html{color-scheme:light}
html[data-theme="dark"]{color-scheme:dark;--ink:#e6edf0;--mute:#9aabb4;--line:#2f414c;--paper:#101c24;--night:#1a2a35;--mark:#74b3dc;--hot:#ff7ab8;
--h0:#1d2c36;--h1:#294759;--h2:#386b89;--h3:#528fb5;--h4:#8cc6ea}
*{box-sizing:border-box;-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{margin:0;background:var(--paper);color:var(--ink);font:17px/1.5 var(--text);font-variant-numeric:tabular-nums}
main{max-width:1078px;margin:0 auto;padding:28px 24px 48px}
section{margin-top:88px}
h1,h2,.num{font-family:var(--big);font-weight:600;margin:0}
h1{font-size:clamp(68px,13vw,148px);line-height:.9;letter-spacing:-.015em;text-wrap:balance}
h2{font-size:34px;line-height:1.1}
p{margin:0}
.sub{color:var(--mute);margin:4px 0 20px}
code{font:.92em Consolas,ui-monospace,monospace;overflow-wrap:anywhere}
.top{display:flex;justify-content:space-between;align-items:baseline;gap:8px 24px;flex-wrap:wrap;margin-bottom:52px}
.top p{font-weight:600}
.top p span{font-weight:400;color:var(--mute);margin-left:10px}
.actions{display:flex;gap:20px}
.share-btn{font-weight:600}
button{font:inherit;color:inherit;background:none;border:0;padding:4px 0;cursor:pointer;text-decoration:underline;
text-decoration-color:var(--line);text-decoration-thickness:2px;text-underline-offset:5px}
button:hover,button[aria-pressed="true"]{text-decoration-color:var(--hot)}
button:focus-visible{outline:2px solid var(--hot);outline-offset:4px}
.why{font-size:clamp(20px,2.6vw,27px);line-height:1.3;margin-top:clamp(20px,3.2vw,36px)}
/* the year plot */
.plot{display:block;width:100%;height:auto;margin-top:34px}
.plot .night{fill:var(--night)}
.plot .mark{stroke:var(--mark);fill:none}
.plot .mark.hot{stroke:var(--hot)}
.caption{color:var(--mute);margin-top:14px;max-width:76ch}
.caption .key{color:var(--hot);font-weight:600}
.grid{stroke:var(--line)}
.ax{font:13px var(--text);fill:var(--mute)}
.val{font:600 14px var(--text);fill:var(--ink)}
.bar{fill:var(--mark)}.bar.hot{fill:var(--hot)}
.hit{fill:transparent}
.b.on .hit{fill:var(--mute);fill-opacity:.14}
/* totals */
.totals{display:grid;grid-template-columns:1fr 1fr;gap:40px 72px;align-items:end}
.num{font-size:clamp(120px,19vw,208px);line-height:.8;letter-spacing:-.02em}
.num.second{font-size:64px;line-height:1;margin-top:34px;letter-spacing:0}
.what{color:var(--mute);max-width:38ch;margin-top:12px}
.second+.what{margin-top:0}
.ledger{width:100%;border-collapse:collapse}
.ledger th,.ledger td{text-align:left;font-weight:400;padding:9px 0;border-top:1px solid var(--line);vertical-align:baseline}
.ledger td{font-weight:600;text-align:right;padding-left:12px;white-space:nowrap}
.ledger .dim{font-weight:400;color:var(--mute);width:1%}
/* charts */
.chart{display:block;width:100%;height:auto;overflow:visible}
.chart .ax,.chart .val,.chart .pv{text-anchor:middle}
.chart .ax.y{text-anchor:end}
.chart .pv{display:none;font:12px var(--text);fill:var(--mute)}
.cal{display:block;width:100%;height:auto;margin-top:36px;overflow:visible}
.cal .d{stroke:transparent;stroke-width:1.5}.cal .d.on{stroke:var(--ink)}
.h0{fill:var(--h0)}.h1{fill:var(--h1)}.h2{fill:var(--h2)}.h3{fill:var(--h3)}.h4{fill:var(--h4)}.cal .hot{fill:var(--hot)}
.two{display:grid;grid-template-columns:1fr 1fr;gap:88px 72px;margin-top:88px}
.two>section{margin:0;min-width:0}
.note{color:var(--mute);margin-top:14px}
.totals .note{max-width:48ch}
.warn{margin-top:14px;padding-left:12px;border-left:3px solid var(--hot);overflow-wrap:anywhere}
.mrow{display:grid;grid-template-columns:minmax(0,200px) 1fr auto;align-items:center;gap:0 16px;padding:7px 0}
.models .mrow{grid-template-columns:minmax(0,230px) 1fr 74px 118px}
.two .mrow{grid-template-columns:minmax(0,136px) 1fr auto}
.mrow.on{background:var(--night)}
.mn{overflow-wrap:anywhere}
.mbar i{display:block;height:12px;background:var(--mark)}
.mv{font-weight:600;text-align:right}
.mt{color:var(--mute);text-align:right}
.narrow{display:none}
/* tooltip */
.tip{position:fixed;left:0;top:0;z-index:20;pointer-events:none;visibility:hidden;background:var(--ink);color:var(--paper);
padding:6px 10px;white-space:nowrap;font:15px/1.35 var(--text)}
.tip.show{visibility:visible}
.tip b{display:block;font-weight:600}
/* share card */
dialog{width:min(820px,calc(100% - 24px));max-height:94vh;border:1px solid var(--ink);padding:22px 24px;background:var(--paper);color:var(--ink)}
dialog::backdrop{background:#0b151ccc}
.row{display:flex;justify-content:space-between;align-items:baseline;gap:6px 24px;flex-wrap:wrap}
.choice{display:flex;gap:18px}
canvas{display:block;max-width:100%;max-height:60vh;margin:16px auto;outline:1px solid var(--line)}
.sheet-note{color:var(--mute);max-width:42ch;font-size:15px}
footer{border-top:1px solid var(--line);margin-top:88px;padding-top:14px;font-size:15px;color:var(--mute)}
@media (max-width:680px){
  main{padding:18px 16px 36px}
  body{font-size:16px}
  .top{margin-bottom:34px}
  section,.two{margin-top:64px}
  .totals,.two{grid-template-columns:minmax(0,1fr);gap:40px}
  .two{gap:64px}
  .wide{display:none}.narrow{display:block}
  .ax{font-size:12px}
  .mrow,.models .mrow{grid-template-columns:1fr auto auto;gap:3px 12px}
  .two .mrow{grid-template-columns:1fr auto}
  .mbar{grid-row:2;grid-column:1/-1}
}
@page{size:A4;margin:13mm 12mm}
@media print{
  :root,html[data-theme="dark"]{color-scheme:light;""" + _LIGHT + """;--paper:#fff}
  main{max-width:none;padding:0;zoom:.66}
  .actions,.tip,dialog{display:none!important}
  .wide{display:block!important}.narrow{display:none!important}
  .chart.few .pv{display:inline}
  section,.two{margin-top:54px}
  .two>section{margin:0}
  section,.two,.mrow{break-inside:avoid}
  h2{break-after:avoid}
}
"""

TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Antigravity Wrapped {year}</title>
<style>{fonts}
{css}</style></head>
<body><main>

<header>
  <div class="top"><p>Antigravity Wrapped {year} <span>{period}</span></p>
    <div class="actions">
      <button class="share-btn" type="button">Share card</button>
      <button class="theme-btn" type="button">Dark mode</button>
      <button class="pdf" type="button">Save as PDF</button>
    </div>
  </div>
  <h1>{headline}</h1>
  {why}
  {plot}
  <p class="caption">{caption}</p>
</header>

<section class="totals">
  <div><p class="num">{lead}</p><p class="what">{lead_what}</p>{cost}{gap_note}</div>
  <table class="ledger">{ledger}</table>
</section>

<section>
  <h2>{timeline_title}</h2>
  <p class="sub">{timeline_sub}</p>
  {timeline}
  {days}
</section>

{details}

<footer>Made on this computer from <code>~/.gemini/antigravity</code>. {prices}Unofficial, not affiliated with Google.</footer>
</main>

<dialog id="share-modal" aria-labelledby="share-title">
  <div class="row"><h2 id="share-title">Share card</h2><button class="close-btn" type="button">Close</button></div>
  <div class="row">
    <div class="choice" role="group" aria-label="Card shape">
      <button type="button" aria-pressed="true" data-ratio="wide">Landscape</button>
      <button type="button" aria-pressed="false" data-ratio="tall">Portrait</button>
    </div>
    <div class="choice" role="group" aria-label="Card colours">
      <button type="button" aria-pressed="true" data-card-theme="light">Light</button>
      <button type="button" aria-pressed="false" data-card-theme="dark">Dark</button>
    </div>
  </div>
  <canvas id="share-canvas" width="1200" height="630" role="img" aria-label="Preview of the share card"></canvas>
  <div class="row">
    <p class="sheet-note">The card shows the dates and hours you worked. Project names and prompts are left out.</p>
    <div class="choice">
      <button class="copy-btn" type="button">Copy as text</button>
      <button class="dl-btn" type="button">Download PNG</button>
    </div>
  </div>
</dialog>

<script id="wrapped-data" type="application/json">{card_json}</script>
<script>{script}</script>
</body></html>
"""

DAYS_SECTION = """{cal}
  <p class="note">One square per day. The stronger the blue, the {what}. The busiest day, {busiest}, is pink.</p>"""

SCRIPT = """
(function () {
  var tip = document.createElement("div"), t = document.createElement("b"), v = document.createElement("span");
  tip.className = "tip"; tip.setAttribute("role", "tooltip"); tip.append(t, v); document.body.append(tip);
  var on = null;
  function hide() { if (on) on.classList.remove("on"); on = null; tip.classList.remove("show"); }
  function move(e) {
    var el = e.target.closest && e.target.closest("[data-t]");
    if (!el) return hide();
    if (el !== on) {
      hide(); on = el; el.classList.add("on");
      t.textContent = el.getAttribute("data-t"); v.textContent = el.getAttribute("data-v") || "";
      tip.classList.add("show");
    }
    var w = tip.offsetWidth, h = tip.offsetHeight, x = e.clientX + 14, y = e.clientY - h - 14;
    if (x + w > innerWidth - 8) x = Math.max(8, e.clientX - w - 14);
    if (y < 8) y = e.clientY + 20;
    tip.style.transform = "translate(" + x + "px," + y + "px)";
  }
  document.addEventListener("pointermove", move);
  document.addEventListener("pointerdown", move);
  document.documentElement.addEventListener("pointerleave", hide);
  addEventListener("scroll", hide, { passive: true });
  addEventListener("beforeprint", hide);
  document.querySelector(".pdf").addEventListener("click", function () { hide(); print(); });

  var root = document.documentElement, qs = new URLSearchParams(location.search);
  var themeBtn = document.querySelector(".theme-btn");
  function setTheme(name) {
    if (name === "dark") root.setAttribute("data-theme", "dark");
    else root.removeAttribute("data-theme");
    themeBtn.textContent = name === "dark" ? "Light mode" : "Dark mode";
  }
  themeBtn.addEventListener("click", function () {
    setTheme(root.getAttribute("data-theme") === "dark" ? "light" : "dark");
  });
  setTheme(qs.get("theme") === "dark" ? "dark" : "light");

  var data = JSON.parse(document.getElementById("wrapped-data").textContent);
  var modal = document.getElementById("share-modal");
  var canvas = document.getElementById("share-canvas");
  var ratio = "wide", cardTheme = "light";
  var BIG = '"Barlow Condensed", "Arial Narrow", sans-serif', TEXT = 'Barlow, "Segoe UI", sans-serif';

  function drawCard() {
    var dark = cardTheme === "dark", tall = ratio === "tall";
    var W = tall ? 1080 : 1200, H = tall ? 1350 : 630, pad = tall ? 64 : 52;
    canvas.width = W; canvas.height = H;
    var ctx = canvas.getContext("2d");
    var ink = dark ? "#e6edf0" : "#14242e", mute = dark ? "#9aabb4" : "#53646e";
    var line = dark ? "#2f414c" : "#cdd6da", mark = dark ? "#74b3dc" : "#1c5d8c", hot = dark ? "#ff7ab8" : "#b3126a";
    function text(s, x, y, font, color, align) {
      ctx.font = font; ctx.fillStyle = color; ctx.textAlign = align || "left"; ctx.fillText(s, x, y);
      return ctx.measureText(s).width;
    }
    function fit(s, size, width, weight, family) {     // largest font size at which s fits
      do { ctx.font = weight + " " + size + "px " + family; size -= 2; } while (ctx.measureText(s).width > width && size > 14);
      return ctx.font;
    }
    ctx.fillStyle = dark ? "#101c24" : "#f7f9f9"; ctx.fillRect(0, 0, W, H);

    var small = (tall ? 26 : 21) + "px " + TEXT, y = pad + (tall ? 22 : 14);
    text(data.brand + " " + data.year, pad, y, "600 " + small, ink);
    text(data.period, W - pad, y, "400 " + small, mute, "right");

    y += tall ? 160 : 104;
    text(data.headline, pad, y, fit(data.headline, tall ? 168 : 118, W - pad * 2, "600", BIG), ink);
    if (data.why) {
      y += tall ? 84 : 58;
      text(data.why, pad, y, fit(data.why, tall ? 34 : 27, W - pad * 2, "400", TEXT), ink);
    }

    // the year plot: dates across, 06:00 at the top, 06:00 the next day at the bottom
    var ax = tall ? 20 : 16, x0 = pad + ax * 3.2, y0 = y + (tall ? 80 : 50), pw = W - pad - x0;
    var ph = H - y0 - (tall ? 350 : 134), pitch = pw / data.cols, k;
    ctx.fillStyle = dark ? "#1a2a35" : "#e2eaef";
    ctx.fillRect(x0, y0 + data.night[0] / 1440 * ph, pw, (data.night[1] - data.night[0]) / 1440 * ph);
    for (k = 0; k < 5; k++) {
      ctx.fillStyle = line; ctx.fillRect(x0, y0 + k * ph / 4, pw, 1);
      text(["06:00", "12:00", "18:00", "00:00", "06:00"][k], x0 - 9, y0 + k * ph / 4 + ax * .35, ax + "px " + TEXT, mute, "right");
    }
    data.ticks.forEach(function (m) { if (!m[0] || pw - m[0] * pitch > ax * 3) text(m[1], x0 + m[0] * pitch, y0 - 10, ax + "px " + TEXT, mute); });
    [0, 1].forEach(function (h) {
      ctx.fillStyle = h ? hot : mark;
      data.marks.forEach(function (m) {
        if (m[3] !== h) return;
        var w = Math.max(1.5, Math.min(pitch, 18)) * (h ? 1.6 : 1);
        ctx.fillRect(x0 + (m[0] + .5) * pitch - w / 2, y0 + m[1] / 1440 * ph, w, Math.max(2, m[2] / 1440 * ph));
      });
    });

    var facts = data.tokens ? [[data.tokens, data.tokensLabel]] : [];
    if (data.apiUsd) facts.push([data.apiUsd, "at API list prices"]);
    facts.push([data.activeDays, "active days"], [data.activeHours, "active hours"]);
    if (!data.tokens) facts.push([data.prompts, "prompts"]);
    var fy = tall ? H - 218 : H - 62, fx = pad;
    facts.forEach(function (f, i) {
      if (tall) { fx = pad + (i % 2) * (W - pad * 2) / 2; if (i === 2) fy += 104; }
      var w = text(f[0], fx, fy, "600 " + (tall ? 84 : 56) + "px " + BIG, ink);
      fx += w + 12;
      fx += text(f[1], fx, fy, (tall ? 28 : 21) + "px " + TEXT, mute) + 44;
    });
    text(data.repoShort, pad, H - (tall ? 44 : 24), (tall ? 22 : 16) + "px " + TEXT, mute);
  }

  function openModal() {
    hide();
    if (!modal.open) modal.showModal();
    // canvas text does not trigger font loading, so ask for the fonts before drawing
    Promise.all(["600 40px 'Barlow Condensed'", "600 20px Barlow", "20px Barlow"].map(function (f) {
      return document.fonts.load(f);
    })).then(drawCard, drawCard);
  }
  document.querySelector(".share-btn").addEventListener("click", openModal);
  document.querySelector(".close-btn").addEventListener("click", function () { modal.close(); });
  modal.addEventListener("click", function (e) { if (e.target === modal) modal.close(); });

  function choose(attr, value) {
    modal.querySelectorAll("[" + attr + "]").forEach(function (x) {
      x.setAttribute("aria-pressed", String(x.getAttribute(attr) === value));
    });
  }
  function setRatio(r) { ratio = r; choose("data-ratio", r); }
  function setCardTheme(c) { cardTheme = c; choose("data-card-theme", c); }
  modal.querySelectorAll("[data-ratio]").forEach(function (b) {
    b.addEventListener("click", function () { setRatio(b.getAttribute("data-ratio")); drawCard(); });
  });
  modal.querySelectorAll("[data-card-theme]").forEach(function (b) {
    b.addEventListener("click", function () { setCardTheme(b.getAttribute("data-card-theme")); drawCard(); });
  });

  document.querySelector(".dl-btn").addEventListener("click", function () {
    var a = document.createElement("a");
    a.download = data.fileSlug.replace(".png", (ratio === "tall" ? "-story" : "") + ".png");
    a.href = canvas.toDataURL("image/png");
    a.click();
  });

  var copyBtn = document.querySelector(".copy-btn");
  copyBtn.addEventListener("click", function () {
    var txt = [
      data.brand + " " + data.year + " (" + data.period + ")",
      data.headline + (data.why ? ": " + data.why : ""),
      data.tokens && data.tokens + " " + data.tokensLabel + (data.apiUsd ? ", " + data.apiUsd + " at API list prices" : "") + ", " + data.cacheHit + " of input from cache",
      data.activeDays + " active days, " + data.prompts + " prompts, " + data.activeHours + " active hours, longest streak " + data.streak + " days",
      data.repoUrl,
    ].filter(Boolean).join("\\n");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(txt).then(function () {
        copyBtn.textContent = "Copied";
        setTimeout(function () { copyBtn.textContent = "Copy as text"; }, 1800);
      });
    }
  });

  if (qs.get("card") === "1") {
    if (qs.get("cardTheme") === "dark") setCardTheme("dark");
    if (qs.get("ratio") === "tall") setRatio("tall");
    openModal();
  }
})();
"""
