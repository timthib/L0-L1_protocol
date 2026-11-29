"""Arm rules that do not need the LLM endpoint."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from agents.context import starting_context
from agents.costs import ResourceSpend, scores_need_a_combined_cost
from agents.frameworks import parse_frameworks
from agents.l1 import FIT_TIMEOUT_S, TOOL_CALL_LIMIT, ToolSession, check_on_eval
from agents.report import contains_score, feedback_report, strip_scores
from agents.taskview import agent_payload, build_synthetic, load_task_spec
from harness.budget import RunBudget
from harness.checkpoints import checkpoint_iterations
from harness.referee import empty_run_checkpoint_scores
from harness.scoring import FAILURE_S, TIE_EPS

ROOT = Path(__file__).resolve().parents[2]
WINDOWS = ROOT / "data" / "spec" / "windows.json"

PASS_CODE = """
def fit(history):
    return None

def predict(history, origin):
    return [1.0] * history.horizon
"""

FAIL_CODE = """
def fit(history):
    return None

def predict(history, origin):
    return [float("nan")] * history.horizon
"""

HANG_CODE = """
def fit(history):
    while True:
        pass

def predict(history, origin):
    return [1.0] * history.horizon
"""


class ReportTests(unittest.TestCase):
    def test_no_feedback_report_has_no_score(self):
        report = feedback_report(
            [
                {
                    "name": "fw1",
                    "framework_hash": "abc123",
                    "j_sel": 0.125,
                    "overfit_gap": 0.5,
                    "selection_gap": -0.25,
                    "checkpoint_count": 1,
                }
            ]
        )
        self.assertTrue(contains_score(report))
        self.assertIn("J_sel:", report)
        visible = strip_scores(report)
        self.assertFalse(contains_score(visible))
        self.assertIn("framework: fw1", visible)
        self.assertIn("framework_hash: abc123", visible)
        self.assertNotIn("0.125", visible)
        self.assertNotIn("J_sel", visible)
        self.assertNotIn("overfit_gap", visible)
        self.assertNotIn("selection_gap", visible)

    def test_starting_context_does_not_suggest_a_model(self):
        text = starting_context(
            task="ARXIV",
            frequency="daily",
            horizon=7,
            m=7,
            calendar=["time_index"],
        )
        lowered = text.lower()
        for phrase in ("you should use", "try a", "arima", "prophet", "lstm", "xgboost", "recommend"):
            self.assertNotIn(phrase, lowered)
        self.assertIn("run(api, budget, seed)", text)
        self.assertIn("pass or fail", text)


class ToolTests(unittest.TestCase):
    def setUp(self):
        self.spec = load_task_spec(WINDOWS, "ARXIV")
        self.built = build_synthetic(self.spec)
        self.payload = agent_payload(self.spec, self.built)

    def test_agent_view_stops_before_selection(self):
        encoded = json.dumps(self.payload)
        self.assertNotIn("D1_sel", encoded)
        self.assertNotIn("D1_score", encoded)
        self.assertNotIn("D0", encoded)
        self.assertLess(self.payload["eval"]["n"], len(self.built["series"].values))
        self.assertGreater(self.built["sel_window"].origins[0].index, self.built["eval_last"])
        self.assertEqual(self.payload["task_spec"]["H"], 7)
        self.assertEqual(self.payload["task_spec"]["m"], 7)
        self.assertNotIn("mase_scale", self.payload["task_spec"])

    def test_submit_returns_pass_or_fail_and_not_a_score(self):
        passed = check_on_eval(
            PASS_CODE, self.built["series"], self.built["eval_window"], self.spec["H"], timeout_s=30
        )
        failed = check_on_eval(
            FAIL_CODE, self.built["series"], self.built["eval_window"], self.spec["H"], timeout_s=30
        )
        self.assertEqual(passed, "pass")
        self.assertEqual(failed, "fail")
        session = ToolSession(self.payload, self.built["series"], self.built["eval_window"], self.spec["H"])
        answer = session.handle({"tool": "submit_model", "code": PASS_CODE})
        self.assertEqual(set(answer), {"ok", "result"})
        self.assertEqual(answer["result"], {"status": "pass"})
        self.assertNotIn("j_sel", json.dumps(answer))

    def test_thirty_tool_calls_then_stop(self):
        session = ToolSession(self.payload, self.built["series"], self.built["eval_window"], self.spec["H"])
        for _ in range(TOOL_CALL_LIMIT):
            answer = session.handle({"tool": "task_spec"})
            self.assertTrue(answer["ok"])
        blocked = session.handle({"tool": "task_spec"})
        self.assertEqual(blocked["error"], "tool_limit")
        self.assertNotIn("result", blocked)

    def test_fit_timeout_is_ten_minutes_and_a_hang_fails(self):
        self.assertEqual(FIT_TIMEOUT_S, 600)
        status = check_on_eval(
            HANG_CODE, self.built["series"], self.built["eval_window"], self.spec["H"], timeout_s=0.4
        )
        self.assertEqual(status, "fail")


class HarnessHookTests(unittest.TestCase):
    def test_empty_run_is_one_failure_score(self):
        self.assertEqual(checkpoint_iterations(0), [])
        self.assertEqual(empty_run_checkpoint_scores(0), [FAILURE_S])

    def test_save_is_refused_while_uncharged(self):
        budget = RunBudget(100, 10.0, 10.0)
        with budget.uncharged():
            self.assertFalse(budget.save("model"))
        self.assertTrue(budget.save("model"))

    def test_three_costs_stay_separate_until_a_tie(self):
        short = ResourceSpend(tokens=5, gpu_seconds=1.0, cpu_core_seconds=0.0)
        target = ResourceSpend(tokens=5, gpu_seconds=1.0, cpu_core_seconds=0.1)
        self.assertFalse(short.covers(target))
        short.cpu_core_seconds = 0.1
        self.assertTrue(short.covers(target))
        self.assertNotIn("cost", short.as_dict())
        self.assertTrue(scores_need_a_combined_cost([0.0, TIE_EPS / 2]))
        self.assertFalse(scores_need_a_combined_cost([0.0, 1.0]))

    def test_framework_parser_keeps_only_a_run_function(self):
        text = json.dumps(
            {
                "frameworks": [
                    {
                        "name": "fw1",
                        "framework_py": "def run(api, budget, seed):\n    return None\n",
                        "prompts": "tools\n",
                        "config": {"n": 2, "t_1": 6},
                    },
                    {"name": "bad", "framework_py": "x = 1\n", "prompts": "", "config": {}},
                ]
            }
        )
        parsed = parse_frameworks(text, 2)
        self.assertEqual([row["name"] for row in parsed], ["fw1"])

    def test_delimiter_blocks_parse_without_json(self):
        text = (
            "<<<FRAMEWORK alpha>>>\n<<<PY>>>\n"
            "def run(api, budget, seed):\n    return api.run_l1(budget, seed)\n"
            "<<<PROMPTS>>>\nuse the tools\n<<<CONFIG>>>\nn: 2\nt_1: 6\n<<<END>>>\n"
            "<<<FRAMEWORK beta>>>\n<<<PY>>>\n"
            "def run(api, budget, seed):\n    return api.run_l1(budget, seed)\n"
            "<<<PROMPTS>>>\nsecond\n<<<CONFIG>>>\nn: 2\nt_1: 8\n<<<END>>>\n"
        )
        parsed = parse_frameworks(text, 2)
        self.assertEqual([row["name"] for row in parsed], ["alpha", "beta"])
        self.assertEqual(parsed[1]["config"]["t_1"], 8)
        quoted = "The template was <<<FRAMEWORK name>>> <<<PY>>> def run... <<<PROMPTS>>> text <<<END>>>"
        self.assertEqual(parse_frameworks(quoted, 2), [])


if __name__ == "__main__":
    unittest.main()
