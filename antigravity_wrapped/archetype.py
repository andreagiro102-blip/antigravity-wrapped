"""Your "coding personality" - the card people screenshot and share.

`signals` (built in stats.py) contains, among others:
    night_share            share of prompts typed between 22:00 and 04:59   (0-1)
    morning_share          share of prompts typed between 05:00 and 09:59   (0-1)
    weekend_share          share of prompts on Saturday/Sunday              (0-1)
    longest_streak_days    longest run of consecutive active days
    active_days, period_days
    avg_session_min        average active minutes per session
    longest_session_min
    subagent_share         share of model steps run by subagents / swarm    (0-1)
    tool_calls_per_prompt  how much Antigravity does on its own per prompt
    top_tool               most used tool name ("read_file", "run_command", ...)
    cache_hit_rate         share of input tokens served from the prompt cache (0-1)
    models_used, projects, api_usd
"""
from __future__ import annotations


def pick_archetype(signals: dict) -> tuple[str, str] | None:
    """Return (title, one-line reason) - e.g. ("The Night Owl", "41% of your prompts came between 10 pm and 5 am").

    Returning None hides the card.
    """
    s = signals
    # rarest traits first: the first rule that matches wins
    if s.get("night_share", 0) > 0.25:
        return ("The Night Owl", f"{s['night_share']:.0%} of your prompts came between 10 pm and 5 am")
    if s.get("morning_share", 0) > 0.30:
        return ("The Early Bird", f"{s['morning_share']:.0%} of your prompts came between 5 and 10 am")
    if s.get("weekend_share", 0) > 0.35:
        return ("The Weekend Warrior", f"{s['weekend_share']:.0%} of your prompts on Saturdays and Sundays")
    if s.get("subagent_share", 0) > 0.25:
        return ("The Swarm Commander",
                f"{s['subagent_share']:.0%} of your model steps were run by subagents and swarm workers")
    if s.get("avg_session_min", 0) > 60:
        return ("The Marathoner", f"your sessions lasted {s['avg_session_min']:.0f} minutes on average")
    if s.get("tool_calls_per_prompt", 0) > 25:
        return ("The Delegator",
                f"Antigravity made {s['tool_calls_per_prompt']:.0f} tool calls for every prompt you typed")
    if s.get("longest_streak_days", 0) >= 14:
        return ("The Streak Keeper",
                f"you shipped {s['longest_streak_days']} consecutive days without missing one")
    if s.get("models_used", 0) >= 5:
        return ("The Polyglot", f"you worked across {s['models_used']} different models")
    n = s.get("active_days", 0)
    return ("The Builder", f"you worked with Antigravity on {n} day{'' if n == 1 else 's'}")
