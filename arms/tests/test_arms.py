"""Arm rules that do not need the LLM endpoint."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agents.context import starting_context
from agents.costs import ResourceSpend, scores_need_a_combined_cost
from agents.frameworks import history_text, parse_frameworks, write_framework
from agents.l0 import FRAMEWORK_MAX_TOKENS, iteration_user_text, write_iteration
from agents.l1 import FIT_TIMEOUT_S, TOOL_CALL_LIMIT, ToolSession, check_on_eval
from agents.report import contains_score, feedback_report, strip_scores
from agents.taskview import agent_payload, build_synthetic, load_task_spec
from arms.driver import INDEPENDENT, L0_ARM, NO_FEEDBACK, arm_context
from harness.budget import RunBudget
from harness.checkpoints import checkpoint_iterations
from harness.referee import empty_run_checkpoint_scores
from harness.scoring import FAILURE_S, TIE_EPS
from harness.selection import Candidate, elect, handover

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

NUMPY_CODE = """
import numpy as np

def fit(history):
    return None

def predict(history, origin):
    return [float(np.float64(1.0))] * history.horizon
"""

COMPLETE = (
    "<<<FRAMEWORK {name}>>>\n<<<PY>>>\n"
    "def run(api, budget, seed):\n    return api.run_l1(budget, seed)\n"
    "<<<PROMPTS>>>\n{prompts}\n<<<CONFIG>>>\nn: 2\nt_1: 6\n<<<END>>>\n"
)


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

    def test_numpy_import_is_pass_or_fail_and_not_a_score(self):
        session = ToolSession(self.payload, self.built["series"], self.built["eval_window"], self.spec["H"])
        answer = session.handle({"tool": "submit_model", "code": NUMPY_CODE})
        self.assertEqual(set(answer), {"ok", "result"})
        self.assertIn(answer["result"]["status"], {"pass", "fail"})
        self.assertEqual(answer["result"]["status"], "pass")
        encoded = json.dumps(answer)
        self.assertNotIn("j_sel", encoded)
        self.assertNotIn("score", encoded.lower())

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

    def test_three_costs_stay_separate_and_a_tie_elects_the_earlier(self):
        short = ResourceSpend(tokens=5, gpu_seconds=1.0, cpu_core_seconds=0.0)
        target = ResourceSpend(tokens=5, gpu_seconds=1.0, cpu_core_seconds=0.1)
        self.assertFalse(short.covers(target))
        self.assertEqual(
            short.matched_against(target),
            {"tokens": True, "gpu_seconds": True, "cpu_core_seconds": False},
        )
        short.cpu_core_seconds = 0.1
        self.assertTrue(short.covers(target))
        self.assertNotIn("cost", short.as_dict())
        self.assertTrue(scores_need_a_combined_cost([0.0, TIE_EPS / 2]))
        self.assertFalse(scores_need_a_combined_cost([0.0, 1.0]))
        earlier = Candidate("early", 0.0, 0.0, 1, 0)
        later = Candidate("later", TIE_EPS / 2, 0.0, 1, 1)
        self.assertEqual(elect(handover([later, earlier], 2)).id, "early")

    def test_framework_parser_keeps_only_a_run_function(self):
        text = json.dumps(
            {
                "frameworks": [
                    {
                        "name": "fw1",
                        "framework_py": "def run(api, budget, seed):\n    return api.run_l1(budget, seed)\n",
                        "prompts": "tools\n",
                        "config": {"n": 2, "t_1": 6},
                    },
                    {"name": "bad", "framework_py": "x = 1\n", "prompts": "", "config": {}},
                    {"name": "idle", "framework_py": "def run(api, budget, seed):\n    return None\n",
                     "prompts": "", "config": {}},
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

    def test_a_block_without_end_does_not_count(self):
        cut = (
            "<<<FRAMEWORK alpha>>>\n<<<PY>>>\n"
            "def run(api, budget, seed):\n    return api.run_l1(budget, seed)\n"
            "<<<PROMPTS>>>\nuse the tools\n<<<CONFIG>>>\nn: 2\nt_1: 6\n"
        )
        self.assertEqual(parse_frameworks(cut, 2), [])
        both = cut + COMPLETE.format(name="beta", prompts="second")
        parsed = parse_frameworks(both, 2)
        self.assertEqual([row["name"] for row in parsed], ["beta"])


class HistoryTests(unittest.TestCase):
    def test_next_call_receives_the_framework_and_no_feedback_has_no_score(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            digest = write_framework(
                root / "alpha",
                "def run(api, budget, seed):\n    return None\n",
                "loop text\n",
                {"n": 2, "t_1": 6},
            )
            row = {
                "name": "alpha",
                "path": str(root / "alpha"),
                "framework_hash": digest,
                "j_sel": 0.125,
                "overfit_gap": 0.5,
                "selection_gap": -0.25,
                "checkpoint_count": 1,
            }
            history = history_text([row])
            self.assertIn("def run(api, budget, seed):", history)
            self.assertIn("loop text", history)
            self.assertIn("n: 2", history)
            self.assertIn("t_1: 6", history)
            self.assertIn(digest, history)
            l0_history, l0_report = arm_context(L0_ARM, [row])
            self.assertEqual(l0_history, history)
            self.assertTrue(contains_score(l0_report))
            quiet_history, quiet_report = arm_context(NO_FEEDBACK, [row])
            self.assertEqual(quiet_history, history)
            self.assertFalse(contains_score(quiet_report))
            self.assertNotIn("0.125", quiet_report)
            sent = iteration_user_text(n=2, history=quiet_history, report=quiet_report)
            self.assertIn("def run(api, budget, seed):", sent)
            self.assertIn(digest, sent)
            self.assertNotIn("J_sel", sent)
            self.assertNotIn("0.125", sent)
            bare_history, bare_report = arm_context(INDEPENDENT, [row])
            self.assertIsNone(bare_history)
            self.assertIsNone(bare_report)
            bare = iteration_user_text(n=2, history=bare_history, report=bare_report)
            self.assertNotIn("Frameworks you wrote earlier", bare)
            self.assertNotIn("J_sel", bare)
            self.assertNotIn(digest, bare)


class _Script:
    def __init__(self, replies: list[str], cap: int = 20) -> None:
        self._replies = list(replies)
        self.calls = 0
        self.call_cap = cap
        self.max_tokens = []

    def complete(self, messages, seed, max_tokens):
        self.calls += 1
        self.max_tokens.append(max_tokens)
        self.messages = messages
        if not self._replies:
            return "", 1
        return self._replies.pop(0), 3


class CompletionTests(unittest.TestCase):
    def test_a_short_reply_is_called_again_and_not_replaced(self):
        spec = load_task_spec(WINDOWS, "ARXIV")
        cut = (
            "<<<FRAMEWORK alpha>>>\n<<<PY>>>\n"
            "def run(api, budget, seed):\n    return None\n"
            "<<<PROMPTS>>>\nfirst\n<<<CONFIG>>>\nn: 2\nt_1: 6\n"
        )
        client = _Script([cut, COMPLETE.format(name="alpha", prompts="first"), COMPLETE.format(name="beta", prompts="second")])
        with tempfile.TemporaryDirectory() as tmp:
            rows, _tokens = write_iteration(
                client,
                spec,
                Path(tmp) / "frameworks",
                n=2,
                seed=1,
                history=None,
                report=None,
            )
        self.assertEqual([row["source"] for row in rows], ["llm", "llm"])
        self.assertEqual([row["name"] for row in rows], ["alpha", "beta"])
        self.assertGreaterEqual(min(client.max_tokens), FRAMEWORK_MAX_TOKENS)
        self.assertEqual(client.calls, 3)

    def test_still_short_fails_the_run(self):
        spec = load_task_spec(WINDOWS, "ARXIV")
        client = _Script(["not a framework\n"], cap=3)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(RuntimeError):
                write_iteration(
                    client,
                    spec,
                    Path(tmp) / "frameworks",
                    n=2,
                    seed=1,
                    history=None,
                    report=None,
                )


if __name__ == "__main__":
    unittest.main()
