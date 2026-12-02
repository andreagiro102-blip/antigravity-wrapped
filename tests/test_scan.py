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

    def test_aligned_2026_12_pricing_and_suffixes(self):
        from antigravity_wrapped.pricing import price_for
        table = load_prices()
        self.assertEqual(price_for("CLAUDE-FABLE-5-2-MAX", table), (8.00, 40.00, 0.20))
        self.assertEqual(price_for("claude-sonnet-5-5-high", table), (2.00, 10.00, 0.10))
        self.assertEqual(price_for("claude-haiku-5-5", table, 100_000), (0.10, 0.50, 0.01))
        self.assertEqual(price_for("claude-haiku-5-5", table, 100_001), (0.50, 2.50, 0.05))
        self.assertEqual(price_for("gemini-4-neon-preview-11-20", table), (2.50, 15.00, 0.25))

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


if __name__ == "__main__":
    unittest.main()
