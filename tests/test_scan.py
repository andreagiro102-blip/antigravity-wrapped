"""The numbers are only worth sharing if deduplication is right - test it on synthetic logs."""
import json
import os
import sqlite3
import tempfile
import unittest
from datetime import date

from antigravity_wrapped.pricing import load_prices
from antigravity_wrapped.render import render
from antigravity_wrapped.scan import scan
from antigravity_wrapped.stats import build


def user_step(step_index, ts, content="fix the login bug"):
    return {
        "step_index": step_index,
        "source": "USER_EXPLICIT",
        "type": "USER_INPUT",
        "status": "DONE",
        "created_at": ts,
        "content": content,
    }


def planner_step(step_index, ts, model="gemini-4-neon-high", inp=100, out=200, cr=1000, tools=None):
    return {
        "step_index": step_index,
        "source": "MODEL",
        "type": "PLANNER_RESPONSE",
        "status": "DONE",
        "created_at": ts,
        "model": model,
        "input_tokens": inp,
        "output_tokens": out,
        "cache_read_tokens": cr,
        "tool_calls": [{"name": t, "args": {}} for t in (tools or [])],
    }


def checkpoint_step(step_index, ts, inp=50, out=100, cr=500):
    return {
        "step_index": step_index,
        "source": "SYSTEM",
        "type": "CHECKPOINT",
        "status": "DONE",
        "created_at": ts,
        "input_tokens": inp,
        "output_tokens": out,
        "cache_read_tokens": cr,
    }


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, "conversation_summaries.db")
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            """CREATE TABLE conversation_summaries (
                conversation_id TEXT PRIMARY KEY,
                workspace_uris TEXT NOT NULL DEFAULT "",
                parent_conversation_id TEXT NOT NULL DEFAULT "",
                nesting_depth INTEGER NOT NULL DEFAULT 0,
                agent_name TEXT NOT NULL DEFAULT ""
            )"""
        )
        conn.execute(
            "INSERT INTO conversation_summaries VALUES (?, ?, ?, ?, ?)",
            ("conv-1", '["file:///c%3A/code/my%20app"]', "", 0, ""),
        )
        conn.commit()
        conn.close()

        self.write_conv("conv-1", [
            user_step(0, "2026-05-04T10:00:00Z", "fix the login bug"),
            planner_step(1, "2026-05-04T10:00:05Z", tools=["edit_file"]),
            # duplicate step_index (e.g. re-serialized on resume) must not double-count
            planner_step(1, "2026-05-04T10:00:06Z", tools=["edit_file"]),
            {"step_index": 2, "source": "SYSTEM", "type": "SYSTEM_MESSAGE", "created_at": "2026-05-04T10:00:07Z"},
        ])

    def tearDown(self):
        self.tmp.cleanup()

    def write_conv(self, cid, lines):
        logs_dir = os.path.join(self.tmp.name, "brain", cid, ".system_generated", "logs")
        os.makedirs(logs_dir, exist_ok=True)
        with open(os.path.join(logs_dir, "transcript.jsonl"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(json.dumps(x) for x in lines) + "\n{not json\n")

    def test_duplicate_step_counted_once(self):
        sc = scan(self.tmp.name)
        self.assertEqual(len(sc.messages), 1)
        m = sc.messages[0]
        self.assertEqual(m.tokens["output"], 200)
        self.assertEqual(list(m.tools.values()), ["edit_file"])
        self.assertEqual(m.project, "my app")

    def test_only_explicit_user_prompts(self):
        sc = scan(self.tmp.name)
        self.assertEqual(len(sc.prompts), 1)

    def test_checkpoint_inherits_active_model(self):
        self.write_conv("conv-2", [
            user_step(0, "2026-05-05T10:00:00Z"),
            planner_step(1, "2026-05-05T10:00:05Z", model="claude-opus-5-5-medium", inp=100, out=200, cr=1000),
            checkpoint_step(2, "2026-05-05T10:01:00Z", inp=50, out=100, cr=500),
        ])
        s = build(scan(self.tmp.name), load_prices(), since=date(2026, 5, 5))
        self.assertEqual(len(s["models"]), 1)
        self.assertEqual(s["models"][0]["model"], "claude-opus-5-5-medium")
        self.assertEqual(s["tokens"]["output"], 300)

    def test_cost_and_report(self):
        s = build(scan(self.tmp.name), load_prices())
        # gemini-4-neon: (2.50, 15.00, 0.25) -> (100*2.5 + 200*15 + 1000*0.25) / 1e6 = 0.0035
        self.assertAlmostEqual(s["api_usd"], 0.0035)
        self.assertEqual(s["tool_calls"], 1)
        html = render(s)
        self.assertIn("my app", html)
        self.assertNotIn("fix the login bug", html)

    def test_archetype(self):
        from antigravity_wrapped.archetype import pick_archetype
        base = {"night_share": 0.05, "weekend_share": 0.2, "subagent_share": 0.05,
                "avg_session_min": 30, "tool_calls_per_prompt": 5, "active_days": 12}
        self.assertEqual(pick_archetype(base)[0], "The Builder")
        self.assertEqual(pick_archetype({**base, "tool_calls_per_prompt": 42})[0], "The Delegator")
        self.assertEqual(pick_archetype({**base, "subagent_share": 0.4})[0], "The Swarm Commander")
        self.assertEqual(pick_archetype({**base, "subagent_share": 0.4, "night_share": 0.4})[0], "The Night Owl")

    def test_hide_projects(self):
        html = render(build(scan(self.tmp.name), load_prices(), hide_projects=True))
        self.assertNotIn("my app", html)

    def test_unknown_model_is_unpriced_not_guessed(self):
        self.write_conv("conv-3", [
            planner_step(0, "2026-05-06T09:00:00Z", model="gemini-99-quantum-high"),
        ])
        s = build(scan(self.tmp.name), load_prices(), since=date(2026, 5, 6))
        self.assertEqual(s["api_usd"], 0)
        self.assertIn("gemini-99-quantum-high", s["unpriced"])

    def test_every_bar_has_hover_numbers(self):
        html = render(build(scan(self.tmp.name), load_prices()))
        self.assertGreaterEqual(html.count('<g class="b" data-t='), 24 + 7 + 2)
        self.assertIn('data-t="Monday"', html)
        self.assertIn('class="pdf"', html)

    def test_pdf_without_browser_explains_instead_of_crashing(self):
        from unittest import mock
        from antigravity_wrapped import pdf
        with mock.patch.object(pdf, "find_browser", return_value=None):
            err = pdf.html_to_pdf(__file__, os.path.join(self.tmp.name, "x.pdf"))
        self.assertIn("Save as PDF", err)

    def test_explicit_cache_write_and_family_pricing(self):
        self.write_conv("conv-cw", [
            # Gemini cache_write_tokens: billed at 1.0x input ($2.50/M for gemini-4-neon)
            {
                **planner_step(0, "2026-05-07T09:00:00Z", model="gemini-4-neon-high", inp=0, out=0, cr=0),
                "cache_write_tokens": 1_000_000,
            },
            # Claude cache_creation_input_tokens alias: billed at 1.25x input ($5.00/M for claude-opus-5-5 at $4/M)
            {
                **planner_step(1, "2026-05-07T09:01:00Z", model="claude-opus-5-5-medium", inp=0, out=0, cr=1_000_000),
                "cache_creation_input_tokens": 1_000_000,
            },
        ])
        s = build(scan(self.tmp.name), load_prices(), since=date(2026, 5, 7))
        self.assertEqual(s["tokens"]["cache_write"], 2_000_000)
        # Gemini: 1M * $2.50 = $2.50
        # Claude: 1M * $0.20 (cr) + 1M * $5.00 (cw = 1.25 * $4) = $5.20 -> total = $7.70
        self.assertAlmostEqual(s["api_usd"], 7.70, places=6)
        # Net cache savings: Gemini 0 + Claude (1M*(4-0.2) - 1M*(5-4)) = $2.80
        self.assertAlmostEqual(s["cache_saved_usd"], 2.80, places=6)
        html = render(s)
        self.assertIn("Cache write", html)

    def test_cache_write_not_estimated_when_absent(self):
        s = build(scan(self.tmp.name), load_prices())
        self.assertEqual(s["tokens"]["cache_write"], 0)
        html = render(s)
        self.assertIn("Cache write", html)

    def test_custom_four_tuple_cache_write_price(self):
        p_file = os.path.join(self.tmp.name, "prices.json")
        with open(p_file, "w", encoding="utf-8") as fh:
            json.dump({"custom-model": [2.0, 10.0, 0.2, 4.0]}, fh)
        self.write_conv("conv-custom", [
            {
                **planner_step(0, "2026-05-08T09:00:00Z", model="custom-model", inp=0, out=0, cr=0),
                "cache_write_tokens": 500_000,
            },
        ])
        s = build(scan(self.tmp.name), load_prices(p_file), since=date(2026, 5, 8))
        self.assertAlmostEqual(s["api_usd"], 2.0, places=6)
        self.assertEqual(s["cache_saved_usd"], 0.0)

    def test_fable_5_2_sonnet_5_5_and_haiku_5_5_pricing(self):
        self.write_conv("conv-new-claude", [
            planner_step(0, "2026-12-01T09:00:00Z", model="claude-fable-5-2-high", inp=10, out=200, cr=1000),
            planner_step(1, "2026-12-01T09:01:00Z", model="claude-sonnet-5-5-medium", inp=10, out=200, cr=1000),
            planner_step(2, "2026-12-01T09:02:00Z", model="claude-haiku-5-5", inp=10, out=200, cr=1000),
            planner_step(3, "2026-12-01T09:03:00Z", model="claude-haiku-5-5", inp=1000, out=200, cr=100_000),
        ])
        s = build(scan(self.tmp.name), load_prices(), since=date(2026, 12, 1))
        self.assertEqual(s["unpriced"], {})
        by_m = {m["model"]: m["usd"] for m in s["models"]}
        self.assertAlmostEqual(by_m["claude-fable-5-2-high"], (10 * 8 + 200 * 40 + 1000 * 0.20) / 1e6, places=6)
        self.assertAlmostEqual(by_m["claude-sonnet-5-5-medium"], (10 * 2 + 200 * 10 + 1000 * 0.10) / 1e6, places=6)
        expected_haiku = ((10 * 0.10 + 200 * 0.50 + 1000 * 0.01) + (1000 * 0.50 + 200 * 2.50 + 100_000 * 0.05)) / 1e6
        self.assertAlmostEqual(by_m["claude-haiku-5-5"], expected_haiku, places=6)

    def test_extra_archetypes_and_share_card_privacy(self):
        from antigravity_wrapped.archetype import pick_archetype
        base = {"night_share": 0.05, "morning_share": 0.1, "weekend_share": 0.2, "subagent_share": 0.05,
                "avg_session_min": 30, "tool_calls_per_prompt": 5, "longest_streak_days": 4,
                "models_used": 2, "active_days": 12}
        self.assertEqual(pick_archetype({**base, "morning_share": 0.45})[0], "The Early Bird")
        self.assertEqual(pick_archetype({**base, "longest_streak_days": 21})[0], "The Streak Keeper")
        self.assertEqual(pick_archetype({**base, "models_used": 6})[0], "The Polyglot")

        s = build(scan(self.tmp.name), load_prices())
        self.assertIn("pace", s)
        html = render(s)
        self.assertIn('id="share-modal"', html)
        self.assertIn('class="theme-btn"', html)
        marker = '<script id="wrapped-data" type="application/json">'
        start = html.index(marker) + len(marker)
        end = html.index("</script>", start)
        payload = json.loads(html[start:end])
        self.assertNotIn("my app", json.dumps(payload))
        self.assertEqual(payload["brand"], "Antigravity Wrapped")

    def test_aligned_2026_12_pricing_and_suffixes(self):
        from antigravity_wrapped.pricing import price_for
        from antigravity_wrapped.render import model_name
        table = load_prices()
        self.assertEqual(price_for("CLAUDE-FABLE-5-2-MAX", table), (8.00, 40.00, 0.20))
        self.assertEqual(price_for("claude-sonnet-5-5-high", table), (2.00, 10.00, 0.10))
        self.assertEqual(price_for("claude-haiku-5-5", table, 100_000), (0.10, 0.50, 0.01))
        self.assertEqual(price_for("claude-haiku-5-5", table, 100_001), (0.50, 2.50, 0.05))
        self.assertEqual(price_for("gemini-4-neon-preview-11-20", table), (2.50, 15.00, 0.25))
        self.assertEqual(price_for("gemini-helium-medium", table), (1.50, 7.50, 0.075))
        self.assertEqual(price_for("gemini-helium-xhigh", table), (1.50, 7.50, 0.075))
        self.assertEqual(price_for("gemini-4-helium-high", table), (1.50, 7.50, 0.075))
        self.assertEqual(price_for("gemini-4-hydrogen-tiered-high", table), (1.25, 10.00, 0.125))
        self.assertEqual(price_for("gemini-4-hydrogen-tiered-xhigh", table), (1.25, 10.00, 0.125))
        self.assertEqual(model_name("gemini-helium-medium"), "Gemini Helium (Med)")
        self.assertEqual(model_name("gemini-4-hydrogen-tiered-high"), "Gemini 4 Hydrogen Tiered (High)")

    def test_gemini_helium_cost_and_scan(self):
        self.write_conv("conv-helium", [
            planner_step(0, "2026-12-20T09:00:00Z", model="gemini-helium-medium", inp=100_000, out=20_000, cr=800_000),
        ])
        s = build(scan(self.tmp.name), load_prices(), since=date(2026, 12, 20))
        self.assertEqual(s["unpriced"], {})
        # (100k*1.50 + 20k*7.50 + 800k*0.075) / 1e6 = 0.15 + 0.15 + 0.06 = 0.36
        self.assertAlmostEqual(s["api_usd"], 0.36, places=6)
        # cache_saved = 800k * (1.50 - 0.075) / 1e6 = 1.14
        self.assertAlmostEqual(s["cache_saved_usd"], 1.14, places=6)

    def test_month_chart_includes_empty_gap_months(self):
        self.write_conv("conv-aug", [
            planner_step(0, "2026-08-10T10:00:00Z"),
        ])
        html = render(build(scan(self.tmp.name), load_prices()))
        self.assertIn('data-t="June 2026"', html)
        self.assertIn('data-t="July 2026"', html)

    def test_env_var_fallback_and_cli_validation(self):
        from unittest import mock
        from antigravity_wrapped.cli import main
        from antigravity_wrapped.scan import default_antigravity_dir
        with mock.patch.dict(os.environ, {"ANTIGRAVITY_DIR": self.tmp.name}, clear=False):
            os.environ.pop("ANTIGRAVITY_DATA_DIR", None)
            self.assertEqual(default_antigravity_dir(), self.tmp.name)
        out_html = os.path.join(self.tmp.name, "nested", "out.html")
        self.assertEqual(main(["--antigravity-dir", self.tmp.name, "-o", out_html, "--no-open"]), 0)
        self.assertTrue(os.path.isfile(out_html))

    def test_year_plot_cuts_days_at_six_in_the_morning(self):
        from datetime import datetime
        from antigravity_wrapped.render import plot_marks
        at = lambda *a: datetime(2026, 5, *a)
        p = plot_marks([
            {"start": at(5, 1, 0), "end": at(5, 1, 30), "longest": True},     # 01:00 belongs to May 4
            {"start": at(5, 5, 50), "end": at(5, 6, 20), "longest": False},   # runs over the 06:00 edge
        ], date(2026, 5, 5), date(2026, 5, 5))
        self.assertEqual(p["first"], date(2026, 5, 4))
        self.assertEqual(p["cols"], 2)
        self.assertEqual(p["marks"], [[0, 19 * 60, 30, 1], [0, 23 * 60 + 50, 10, 0], [1, 0, 20, 0]])

    def test_stretches_split_at_long_pauses(self):
        self.write_conv("conv-pause", [
            planner_step(0, "2026-05-09T10:00:00Z"),
            planner_step(1, "2026-05-09T10:10:00Z"),
            planner_step(2, "2026-05-09T10:40:00Z"),
        ])
        s = build(scan(self.tmp.name), load_prices(), since=date(2026, 5, 9))
        minutes = [(x["end"] - x["start"]).total_seconds() / 60 for x in s["stretches"]]
        self.assertEqual(minutes, [10, 0])
        self.assertTrue(all(x["longest"] for x in s["stretches"]))

    def write_spring(self, april_has_tokens):
        """An hour in April, two hours in May 2027; token counts only where asked, never in May."""
        def steps(month, count, tokens):
            out = [planner_step(i, f"2027-{month}-10T{10 + i // 6}:{i % 6}0:00Z") for i in range(count)]
            return out if tokens else [{k: v for k, v in x.items() if not k.endswith("_tokens")} for x in out]
        self.write_conv("conv-april", steps("04", 7, april_has_tokens))
        self.write_conv("conv-may", steps("05", 13, False))
        self.write_conv("conv-july", steps("07", 2, april_has_tokens))
        return build(scan(self.tmp.name), load_prices(), since=date(2027, 1, 1))

    def test_logs_without_token_counts_are_measured_by_active_time(self):
        s = self.write_spring(april_has_tokens=False)
        self.assertEqual(s["measure"], "hours")
        self.assertEqual(s["busiest_day"]["day"], date(2027, 5, 10))
        self.assertAlmostEqual(s["projects"][0]["hours"], 3 + 1 / 6)
        self.assertEqual([(m["model"], m["messages"]) for m in s["models"]], [("gemini-4-neon-high", 22)])
        page = render(s)
        self.assertIn("May was the biggest month", page)
        self.assertIn('data-t="May 2027" data-v="2.0 h"', page)
        self.assertIn("These logs have no token counts", page)
        self.assertNotIn('<p class="num">0</p>', page)
        self.assertNotIn("Where the tokens went", page)

    def test_months_without_token_counts_do_not_look_idle(self):
        s = self.write_spring(april_has_tokens=True)
        self.assertEqual((s["uncounted_days"]["days"], s["uncounted_days"]["of"]), (1, 3))
        page = render(s)
        self.assertIn("May was the biggest month", page)        # by tokens it would be April
        self.assertIn('data-v="2.0 h · no token counts"', page)
        self.assertIn('data-t="June 2027" data-v="no activity"', page)
        self.assertIn("1 of the 3 days", page)
        self.assertAlmostEqual(s["pace"]["usd_per_active_day"], s["api_usd"] / 2)

    def test_a_few_days_without_counts_keep_the_cost_charts(self):
        for n in range(1, 11):
            self.write_conv(f"conv-d{n}", [planner_step(0, f"2027-01-{n:02d}T12:00:00Z", inp=0 if n == 1 else 100,
                                                        out=0 if n == 1 else 200, cr=0)])
        s = build(scan(self.tmp.name), load_prices(), since=date(2027, 1, 1))
        self.assertEqual((s["measure"], s["uncounted_days"]), ("usd", None))

    def test_malformed_token_count_does_not_crash(self):
        self.write_conv("conv-odd", [{**planner_step(0, "2027-01-01T12:00:00Z"), "input_tokens": "n/a"}])
        s = build(scan(self.tmp.name), load_prices(), since=date(2027, 1, 1))
        self.assertEqual((s["tokens"]["input"], s["tokens"]["output"]), (0, 200))

    def test_time_past_midnight_counts_towards_both_days(self):
        from datetime import datetime
        from antigravity_wrapped.stats import _clock_time, _split_at_midnight
        parts = _split_at_midnight([{"start": datetime(2027, 1, 1, 23, 30), "end": datetime(2027, 1, 2, 1, 0)}])
        self.assertEqual({d.day: _clock_time(p)[0] for d, p in parts.items()}, {1: .5, 2: 1})

    def test_agents_side_by_side_do_not_multiply_active_hours(self):
        def every_ten_minutes(first_hour):
            return [planner_step(i, f"2026-05-11T{first_hour + i // 6:02d}:{i % 6}0:00Z") for i in range(13)]
        for n in range(3):
            self.write_conv(f"conv-agent-{n}", every_ten_minutes(10))      # three agents, 10:00 to 12:00
        self.write_conv("conv-later", every_ten_minutes(11))               # one more, 11:00 to 13:00
        self.write_conv("conv-after", every_ten_minutes(13))               # starts as the last one ends
        s = build(scan(self.tmp.name), load_prices(), since=date(2026, 5, 11))
        self.assertAlmostEqual(s["active_hours"], 5)
        self.assertAlmostEqual(s["parallel_hours"], 2)
        self.assertEqual(s["parallel_peak"], 4)
        self.assertAlmostEqual(s["pace"]["avg_session_min"], 120)          # still per session
        self.assertIn("up to 4 at once", render(s))

    def test_no_parallel_row_when_nothing_overlapped(self):
        s = build(scan(self.tmp.name), load_prices())
        self.assertEqual(s["parallel_hours"], 0)
        self.assertNotIn("In parallel", render(s))

    def test_report_leads_with_personality_and_plots_every_stretch(self):
        s = build(scan(self.tmp.name), load_prices())
        page = render(s)
        self.assertIn(f"<h1>{s['archetype'][0]}</h1>", page)
        self.assertEqual(page.count('class="plot '), 2)      # one drawing for desktop, one for phones
        self.assertIn("May 4, 2026</span>", page)            # one active day is not "May 4 to May 4"

    def test_dates_name_the_year_when_there_is_more_than_one(self):
        self.write_conv("conv-old", [planner_step(0, "2025-03-10T10:00:00Z")])
        page = render(build(scan(self.tmp.name), load_prices()))
        self.assertIn("Mar 10, 2025 to May 4, 2026", page)


if __name__ == "__main__":
    unittest.main()
