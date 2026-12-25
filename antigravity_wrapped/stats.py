"""Turn scanned Antigravity steps into the numbers shown in the report."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta

from .archetype import pick_archetype
from .pricing import message_cost
from .scan import TOKEN_KINDS, Scan

IDLE_GAP_MIN = 15   # a pause longer than this does not count as time spent in a session
MAX_UNCOUNTED = .1  # with token counts missing on more of the active days, charts use active time


class NoData(Exception):
    pass


def _active_minutes(events) -> float:
    total = 0.0
    for a, b in zip(events, events[1:]):
        gap = (b - a).total_seconds() / 60
        if gap <= IDLE_GAP_MIN:
            total += gap
    return total


def _stretches(events) -> list:
    """Split sorted timestamps into (start, end) runs without a pause longer than IDLE_GAP_MIN."""
    out = []
    for t in events:
        if out and (t - out[-1][1]).total_seconds() / 60 <= IDLE_GAP_MIN:
            out[-1][1] = t
        else:
            out.append([t, t])
    return out


def _clock_time(stretches) -> tuple[float, float, int]:
    """(hours with any conversation running, hours with two or more, most at the same moment).

    Conversations overlap when agents run side by side, so adding up their lengths would count
    the same hour several times."""
    edges = sorted([(s["start"], 1) for s in stretches if s["end"] > s["start"]]
                   + [(s["end"], -1) for s in stretches if s["end"] > s["start"]])
    active = parallel = 0.0
    running = peak = 0
    prev = None
    for t, step in edges:              # at the same instant, ends (-1) sort before starts (+1)
        if running:
            hours = (t - prev).total_seconds() / 3600
            active += hours
            parallel += hours if running > 1 else 0
        running += step
        peak = max(peak, running)
        prev = t
    return active, parallel, peak


def _split_at_midnight(stretches) -> dict:
    """{date: [stretches cut to that date]}, so a late night counts towards both days."""
    out = defaultdict(list)
    for s in stretches:
        a = s["start"]
        while a.date() < s["end"].date():
            midnight = datetime.combine(a.date() + timedelta(days=1), time(), a.tzinfo)
            out[a.date()].append({"start": a, "end": midnight})
            a = midnight
        out[a.date()].append({"start": a, "end": s["end"]})
    return out


def _longest_streak(days) -> tuple[int, date | None]:
    best, run, end, prev = 0, 0, None, None
    for d in sorted(days):
        run = run + 1 if prev and d - prev == timedelta(days=1) else 1
        if run > best:
            best, end = run, d
        prev = d
    return best, end


def build(sc: Scan, prices: dict, since: date | None = None, until: date | None = None,
          hide_projects: bool = False) -> dict:
    inside = lambda ts: (since is None or ts.date() >= since) and (until is None or ts.date() <= until)
    msgs = [m for m in sc.messages if inside(m.ts)]
    prompts = [p for p in sc.prompts if inside(p)]
    if not msgs:
        raise NoData("no Antigravity activity found in this period")

    tokens = {k: sum(m.tokens[k] for m in msgs) for k in TOKEN_KINDS}
    total_tokens = sum(tokens.values())
    by_model = defaultdict(lambda: {"tokens": 0, "usd": 0.0, "messages": 0})
    by_day = defaultdict(lambda: {"tokens": 0, "usd": 0.0, "messages": 0, "prompts": 0, "hours": 0.0})
    projects = defaultdict(lambda: {"tokens": 0, "usd": 0.0, "messages": 0, "sessions": set(), "hours": 0.0})
    tools = Counter()
    unpriced = Counter()
    usd_total = saved_total = 0.0

    for m in msgs:
        n = sum(m.tokens.values())
        usd, saved = (0.0, 0.0)
        if m.model and n > 0:
            usd, saved = message_cost(m, prices)
            if usd is None:
                unpriced[m.model] += n
                usd = 0.0
            by_model[m.model]["tokens"] += n
            by_model[m.model]["usd"] += usd
        if m.model and (n > 0 or not total_tokens):     # without any token counts, steps rank the models
            by_model[m.model]["messages"] += 1
        usd_total += usd
        saved_total += saved
        for bucket in (by_day[m.ts.date()], projects[m.project]):
            bucket["tokens"] += n
            bucket["usd"] += usd
            bucket["messages"] += 1
        projects[m.project]["sessions"].add(m.session)
        tools.update(m.tools.values())
    for p in prompts:
        by_day[p.date()]["prompts"] += 1

    # when you work: hour/weekday of the prompts you typed (fallback: model steps)
    clock = prompts or [m.ts for m in msgs]
    hours = [0] * 24
    weekdays = [0] * 7
    for t in clock:
        hours[t.hour] += 1
        weekdays[t.weekday()] += 1

    sessions = []
    for s in sc.sessions.values():
        ev = [t for t in s.events if inside(t)]
        if len(ev) >= 2:
            sessions.append({"id": s.id, "project": s.project, "start": ev[0],
                             "active_min": _active_minutes(ev)})
    longest = max(sessions, key=lambda s: s["active_min"], default=None)

    stretches, by_project = [], defaultdict(list)
    for s in sc.sessions.values():
        for a, b in _stretches([t for t in s.events if inside(t)]):
            stretches.append({"start": a, "end": b, "longest": bool(longest) and s.id == longest["id"]})
            by_project[s.project].append(stretches[-1])
    for d, parts in _split_at_midnight(stretches).items():
        if d in by_day:
            by_day[d]["hours"] = _clock_time(parts)[0]
    for name, p in projects.items():
        p["hours"] = _clock_time(by_project[name])[0]

    # What the charts measure. Older transcripts have no token counts, and a chart of tokens would
    # show those months as empty, so with too many such days everything is ranked by active time.
    worked = [d for d in sorted(by_day) if by_day[d]["messages"]]
    uncounted = [d for d in worked if not by_day[d]["tokens"]]
    partial = len(uncounted) > MAX_UNCOUNTED * len(worked)
    measure = "hours" if partial else "usd" if usd_total > 0 else "tokens"
    rank = lambda x: ((x["hours"],) if partial else ()) + (x["usd"], x["tokens"], x["messages"])

    ranked = sorted(projects.items(), key=lambda kv: rank(kv[1]), reverse=True)
    alias = {name: (f"Project {i + 1}" if hide_projects else name) for i, (name, _) in enumerate(ranked)}
    top_projects = [{"name": alias[name], "tokens": p["tokens"], "usd": p["usd"],
                     "hours": p["hours"], "sessions": len(p["sessions"])} for name, p in ranked[:6]]
    if longest:
        longest = {**longest, "project": alias.get(longest["project"], "Project ?" if hide_projects
                                                    else longest["project"])}

    days = sorted(by_day)
    streak, streak_end = _longest_streak(days)
    busiest = max(days, key=lambda d: rank(by_day[d]))
    months = defaultdict(lambda: {"tokens": 0, "usd": 0.0, "hours": 0.0})
    for d in days:
        for k in ("tokens", "usd", "hours"):
            months[d.strftime("%Y-%m")][k] += by_day[d][k]

    fed = tokens["input"] + tokens["cache_read"] + tokens["cache_write"]
    session_min = sum(s["active_min"] for s in sessions)     # overlaps count once per session here
    active_hours, parallel_hours, parallel_peak = _clock_time(stretches)
    n_prompts = len(prompts)

    signals = {
        "night_share": sum(hours[h] for h in (22, 23, 0, 1, 2, 3, 4)) / max(1, len(clock)),
        "morning_share": sum(hours[h] for h in range(5, 10)) / max(1, len(clock)),
        "weekend_share": (weekdays[5] + weekdays[6]) / max(1, len(clock)),
        "longest_streak_days": streak,
        "active_days": len(days),
        "period_days": (days[-1] - days[0]).days + 1,
        "avg_session_min": session_min / max(1, len(sessions)),
        "longest_session_min": longest["active_min"] if longest else 0,
        "subagent_share": sum(m.sidechain for m in msgs) / len(msgs),
        "tool_calls_per_prompt": sum(tools.values()) / max(1, n_prompts),
        "top_tool": tools.most_common(1)[0][0] if tools else None,
        "cache_hit_rate": tokens["cache_read"] / fed if fed else 0,
        "models_used": len(by_model),
        "projects": len(projects),
        "api_usd": usd_total,
    }

    pace = {
        "usd_per_active_day": usd_total / max(1, len(worked) - len(uncounted) if partial else len(days)),
        "tokens_per_prompt": total_tokens / max(1, n_prompts),
        "prompts_per_active_day": n_prompts / max(1, len(days)),
        "tool_calls_per_prompt": signals["tool_calls_per_prompt"],
        "avg_session_min": signals["avg_session_min"],
    }

    return {
        "period": {"start": days[0], "end": days[-1]},
        "tokens": {**tokens, "total": total_tokens},
        "api_usd": usd_total,
        "cache_saved_usd": max(0.0, saved_total),
        "cache_hit_rate": signals["cache_hit_rate"],
        "unpriced": dict(unpriced),
        "measure": measure,
        "uncounted_days": {"days": len(uncounted), "of": len(worked), "start": uncounted[0], "end": uncounted[-1]}
        if partial else None,
        "messages": len(msgs),
        "prompts": n_prompts,
        "tool_calls": sum(tools.values()),
        "active_days": len(days),
        "active_hours": active_hours,
        "parallel_hours": parallel_hours,
        "parallel_peak": parallel_peak,
        "sessions": len(sessions),
        "streak": {"days": streak, "end": streak_end},
        "busiest_day": {"day": busiest, **by_day[busiest]},
        "longest_session": longest,
        "stretches": stretches,
        "hours": hours,
        "weekdays": weekdays,
        "daily": [{"day": d, **by_day[d]} for d in days],
        "months": [{"month": k, **v} for k, v in sorted(months.items())],
        "models": sorted(({"model": k, **v} for k, v in by_model.items()),
                         key=lambda x: (x["usd"], x["tokens"], x["messages"]), reverse=True),
        "projects": top_projects,
        "project_count": len(projects),
        "tools": tools.most_common(8),
        "pace": pace,
        "signals": signals,
        "archetype": pick_archetype(signals),
    }
