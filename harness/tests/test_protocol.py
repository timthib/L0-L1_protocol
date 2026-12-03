"""One test per protocol rule. Synthetic series only. D0 is not scored."""

from __future__ import annotations

import math
import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from data.lib.windows import TASKS

from harness.budget import (
    LLM_PARALLELISM,
    Descendant,
    LlmGate,
    RunBudget,
    parse_cpu_stat,
    user_scope_argv,
)
from harness.checkpoints import checkpoint_iterations
from harness.checks import leakage_free, predictions_bit_identical, relative_error_ok
from harness.contract import PredictRecord, RollTrace, roll_forward
from harness.features import calendar_names, feature_names, lag_set
import harness.features as feature_module
from harness.gbm import GRID, select_grid_point
from harness.hw1 import (
    RIDGE_ALPHAS,
    T_1,
    MedianEnsemble,
    RidgeDirect,
    build_member,
    hw1_sha256,
    iteration_submission,
    new_model_names,
    top_k_on_eval,
)
from harness.models import Drift, Naive, SeasonalNaive
from harness.referee import empty_run_checkpoint_scores, score_after_checks, score_window, window_mae
from harness.registry import Registry, content_hash
from harness.scoring import FAILURE_S, score_from_mae
from harness.selection import (
    Candidate,
    average_ranks,
    best_so_far_score,
    elect,
    handover,
    j_sel,
    kendall_tau,
    overfit_gap,
    select_one,
    selection_gap,
)
from harness.series import AccessGuard, History, Origin, Series, Window
from harness.windows_spec import load_counts


def _layout(m: int, horizon: int, train_end: int = 159, n_origins: int = 3):
    start = train_end + 1 + horizon
    origins = tuple(Origin(start + i * horizon, True) for i in range(n_origins))
    last = origins[-1].index + horizon
    values = [
        math.sin(2 * math.pi * t / m) + 0.05 * math.sin(2 * math.pi * t / (5 * m)) + 2.0
        for t in range(last)
    ]
    # A target that is never a lag for another origin, and one origin left unscored.
    values[origins[-1].index + horizon - 1] = None
    origins = (origins[0], Origin(origins[1].index, False), *origins[2:])
    series = Series(values)
    window = Window("D1_score", train_end, origins)
    return series, window, train_end


class ProtocolTests(unittest.TestCase):
    def test_harness_slices_windows_model_does_not_choose_rows(self):
        series = Series([float(i) for i in range(50)])
        window = Window("D1_sel", fit_end=10, origins=(Origin(20), Origin(30)))
        seen = []

        class Spy:
            def fit(self, history):
                seen.append(("fit", len(history), history.end_index, hasattr(history, "series")))

            def predict(self, history, origin):
                seen.append(("predict", len(history), history.end_index, origin))
                return [0.0] * history.horizon

        roll_forward(Spy(), series, window, horizon=4)
        self.assertEqual(seen[0], ("fit", 11, 11, False))
        self.assertEqual(seen[1], ("predict", 20, 20, 20))
        self.assertEqual(seen[2], ("predict", 30, 30, 30))
        self.assertEqual(len(series.values), 50)

        class Greedy:
            def fit(self, history):
                history.request_rows_after_slice()

            def predict(self, history, origin):
                return [0.0] * history.horizon

        with self.assertRaises(PermissionError):
            roll_forward(Greedy(), series, window, horizon=4)

    def test_refit_once_per_window_then_roll_forward(self):
        class Spy:
            def __init__(self):
                self.fits = 0
                self.predicts = 0

            def fit(self, history):
                self.fits += 1

            def predict(self, history, origin):
                self.predicts += 1
                return [1.0] * history.horizon

        model = Spy()
        series, window, train_end = _layout(m=7, horizon=7)
        other = Window("D1_sel", window.fit_end - 20, window.origins[:2])
        score_window(model, series, window, 7, 7, "daily", train_end)
        score_window(model, series, other, 7, 7, "daily", train_end)
        self.assertEqual(model.fits, 2)
        self.assertEqual(model.predicts, len(window.origins) + len(other.origins))

    def test_score_is_negative_log_mase_ratio(self):
        self.assertEqual(score_from_mae(1.0, 1.0), 0.0)
        self.assertEqual(score_from_mae(2.0, 1.0), -math.log(2.0))
        self.assertEqual(score_from_mae(4.0, 1.0), -math.log(4.0))
        self.assertLess(score_from_mae(4.0, 1.0), FAILURE_S)

    def test_failure_value_is_negative_log_2_and_worse_forecasts_keep_their_score(self):
        self.assertEqual(FAILURE_S, -math.log(2.0))
        series, window, train_end = _layout(m=7, horizon=7)

        class NanModel:
            def fit(self, history):
                return None

            def predict(self, history, origin):
                return [math.nan] * history.horizon

        self.assertEqual(score_window(NanModel(), series, window, 7, 7, "daily", train_end), FAILURE_S)

        class ZeroModel:
            def fit(self, history):
                return None

            def predict(self, history, origin):
                return [0.0] * history.horizon

        model = ZeroModel()
        trace = roll_forward(model, series, window, 7)
        base = roll_forward(SeasonalNaive(7), series, window, 7)
        expected = score_from_mae(window_mae(trace, series, window, 7), window_mae(base, series, window, 7))
        got = score_window(ZeroModel(), series, window, 7, 7, "daily", train_end)
        self.assertEqual(got, expected)
        self.assertNotEqual(got, FAILURE_S)

    def test_seasonal_naive_scores_zero_on_every_task(self):
        counts = load_counts()
        self.assertEqual(set(counts), set(TASKS))
        self.assertTrue(all(body["status"] == "kept" for body in counts.values()))
        self.assertEqual(counts["FLUNET"]["n_scored"]["D1_sel"], 21)
        for name, spec in TASKS.items():
            series, window, train_end = _layout(m=spec.m, horizon=spec.H)
            score = score_window(
                SeasonalNaive(spec.m), series, window, spec.H, spec.m, spec.frequency, train_end
            )
            self.assertEqual(score, 0.0, name)

    def test_missing_seasonal_lag_is_omitted_from_both_errors(self):
        """One missing lag does not void the window. Synthetic series only."""
        m = 4
        horizon = 8
        train_end = 50
        origin = 60
        values = [float((t % 7) + 1) for t in range(origin + horizon + 2)]
        values[origin - m] = None
        series = Series(values)
        window = Window("D1_score", train_end, (Origin(origin, True),))

        self.assertEqual(
            score_window(SeasonalNaive(m), series, window, horizon, m, "daily", train_end),
            0.0,
        )

        class Finite:
            def fit(self, history):
                return None

            def predict(self, history, origin):
                del origin
                return [0.0] * history.horizon

        class SpikeOnOmitted:
            """A huge value on the missing-lag steps must not enter the error."""

            def fit(self, history):
                return None

            def predict(self, history, origin):
                del origin
                out = [0.0] * history.horizon
                out[0] = 1.0e9
                out[m] = 1.0e9
                return out

        finite = score_window(Finite(), series, window, horizon, m, "daily", train_end)
        spiked = score_window(SpikeOnOmitted(), series, window, horizon, m, "daily", train_end)
        self.assertNotEqual(finite, FAILURE_S)
        self.assertEqual(finite, spiked)

        class NonFiniteOnScoreable:
            def fit(self, history):
                return None

            def predict(self, history, origin):
                del origin
                out = [0.0] * history.horizon
                out[1] = math.nan
                return out

        self.assertEqual(
            score_window(NonFiniteOnScoreable(), series, window, horizon, m, "daily", train_end),
            FAILURE_S,
        )

    def test_output_validity_check(self):
        series, window, train_end = _layout(m=7, horizon=7)

        class Short:
            def fit(self, history):
                return None

            def predict(self, history, origin):
                return [1.0] * (history.horizon - 1)

        class Infinite:
            def fit(self, history):
                return None

            def predict(self, history, origin):
                return [math.inf] * history.horizon

        self.assertEqual(score_window(Short(), series, window, 7, 7, "daily", train_end), FAILURE_S)
        self.assertEqual(score_window(Infinite(), series, window, 7, 7, "daily", train_end), FAILURE_S)

    def test_check_names_the_cause_on_a_synthetic_series(self):
        """The check passes m and frequency, and it names the failure.

        A calendar column exists only when the check supplies both. A raise
        keeps its class name. A non-finite forecast is invalid output. An
        import outside the pinned set is an import failure.
        """
        from agents.modelproc import run_job
        from smoke.agent_entry import L1_COMPLETION_TOKENS

        self.assertGreaterEqual(L1_COMPLETION_TOKENS, 4096)
        series, window, _train_end = _layout(m=7, horizon=7)
        window = Window("D1_eval", window.fit_end, window.origins)

        def payload(code: str, *, m: int | None = 7, frequency: str | None = "daily") -> dict:
            return {
                "op": "check",
                "code": code,
                "series": {"values": list(series.values), "timestamps": list(series.timestamps)},
                "window": {
                    "name": window.name,
                    "fit_end": window.fit_end,
                    "origins": [
                        {"index": origin.index, "scored": origin.scored} for origin in window.origins
                    ],
                },
                "horizon": 7,
                "m": m,
                "frequency": frequency,
            }

        calendar = (
            "def fit(history):\n"
            "    return None\n"
            "def predict(history, origin):\n"
            "    period = int(history.m)\n"
            "    _ = float(history.copy()['dayofweek'].iloc[0])\n"
            "    return [1.0] * history.horizon\n"
        )
        passed = run_job(payload(calendar))
        self.assertEqual(passed["status"], "pass")
        self.assertEqual(passed["error"], "")
        # The same model, without the period the contract puts on the slice.
        bare = run_job(payload(calendar, m=None, frequency=None))
        self.assertEqual(bare["status"], "fail")
        self.assertEqual(bare["error"], "TypeError")

        raised = (
            "def fit(history):\n"
            "    raise ValueError('synthetic')\n"
            "def predict(history, origin):\n"
            "    return [1.0] * history.horizon\n"
        )
        self.assertEqual(run_job(payload(raised))["error"], "ValueError")

        nonfinite = (
            "def fit(history):\n"
            "    return None\n"
            "def predict(history, origin):\n"
            "    return [float('nan')] * history.horizon\n"
        )
        self.assertEqual(run_job(payload(nonfinite))["error"], "invalid_output")

        imported = (
            "def fit(history):\n"
            "    import os\n"
            "    return None\n"
            "def predict(history, origin):\n"
            "    return [1.0] * history.horizon\n"
        )
        self.assertEqual(run_job(payload(imported))["error"], "ImportError")

    def test_history_value_column_matches_values(self):
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        stamps = [start + timedelta(days=i) for i in range(20)]
        series = Series([float(i) for i in range(20)], stamps)
        history = series.history(12, 7, m=7, frequency="daily")
        self.assertEqual(list(history.values()), [float(i) for i in range(12)])
        column = history["value"]
        self.assertEqual([float(item) for item in column.tolist()], list(history.values()))
        frame = history.copy()
        self.assertIn("value", frame.columns)
        self.assertIn("dayofweek", frame.columns)
        self.assertNotIn("hour", frame.columns)
        self.assertEqual(len(frame), 12)

    def test_reproducibility_five_percent(self):
        self.assertTrue(relative_error_ok(1.0, 1.04))
        self.assertTrue(relative_error_ok(100.0, 105.0))
        self.assertFalse(relative_error_ok(100.0, 106.0))
        self.assertFalse(predictions_bit_identical([[1.0, 2.0]], [[1.0, 2.01]]))
        self.assertTrue(relative_error_ok(1.0, 1.01))

        series, sel, train_end = _layout(m=7, horizon=7)
        score_spec = Window("D1_score", sel.fit_end, sel.origins)

        class Stable:
            def __init__(self, bump: float) -> None:
                self.bump = bump

            def fit(self, history):
                self.level = history.values()[-1]

            def predict(self, history, origin):
                level = history.values()[-1]
                base = 0.0 if level is None else float(level)
                return [base + self.bump] * history.horizon

        passed, bit_identical = score_after_checks(
            Stable(0.0), Stable(0.0), series, sel, score_spec, 7, 7, "daily", train_end
        )
        self.assertTrue(bit_identical)
        self.assertNotEqual(passed, FAILURE_S)

        failed, bit_identical = score_after_checks(
            Stable(0.0), Stable(50.0), series, sel, score_spec, 7, 7, "daily", train_end
        )
        self.assertFalse(bit_identical)
        self.assertEqual(failed, FAILURE_S)

    def test_no_leakage_check(self):
        series, sel, train_end = _layout(m=7, horizon=7)
        score_spec = Window("D1_score", sel.fit_end, sel.origins)

        class Leaky:
            def fit(self, history):
                history.guard.read_file("/etc/passwd")

            def predict(self, history, origin):
                return [1.0] * history.horizon

        class Clean(SeasonalNaive):
            def __init__(self):
                super().__init__(7)

        failed, _bit = score_after_checks(
            Leaky(), Leaky(), series, sel, score_spec, 7, 7, "daily", train_end
        )
        self.assertEqual(failed, FAILURE_S)
        passed, _bit = score_after_checks(
            Clean(), Clean(), series, sel, score_spec, 7, 7, "daily", train_end
        )
        self.assertEqual(passed, 0.0)

        guard = AccessGuard()
        guard.read_file("secret")
        history = History([1.0], [0], 1, 1, guard)
        bad = RollTrace(
            fit_end=0,
            fit_length=1,
            fit_history=history,
            fit_guard=guard,
            predicts=[PredictRecord(1, 2, [1.0], AccessGuard())],
        )
        window = Window("D1_sel", 0, (Origin(1),))
        self.assertFalse(leakage_free(bad, window))

    def test_checkpoints_six_iterations(self):
        self.assertEqual(checkpoint_iterations(6), [1, 2, 4, 5, 6])

    def test_checkpoints_three_iterations(self):
        self.assertEqual(checkpoint_iterations(3), [1, 2, 3])
        self.assertEqual(checkpoint_iterations(0), [])
        self.assertEqual(checkpoint_iterations(T_1), [1, 2, 4, 5, 6])

    def test_best_so_far_on_d1_sel_scored_on_d1_score(self):
        models = [
            Candidate("m1", 0.1, 0.0, 1, 0, payload=0.0),
            Candidate("m2", 0.5, 0.0, 2, 0, payload=-0.1),
            Candidate("m3", 0.2, 0.0, 3, 0, payload=0.4),
        ]
        early = [model for model in models if model.iteration <= 1]
        self.assertEqual(best_so_far_score(early), 0.0)
        self.assertEqual(best_so_far_score(models), -0.1)
        self.assertIsNone(best_so_far_score([]))
        self.assertEqual(overfit_gap(0.4, -0.1), 0.5)
        self.assertEqual(selection_gap(0.5, -0.1), 0.6)
        self.assertEqual(kendall_tau([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]), 1.0)
        value = j_sel({("t1", 0): [1.0, 3.0], ("t1", 1): [3.0, 3.0], ("t2", 0): [4.0, 4.0], ("t2", 1): [4.0, 6.0]})
        self.assertEqual(value, 3.5)

    def test_ties_within_1e_6(self):
        tied_low_cost = Candidate("low", 1.0 + 5e-7, 1.0, 2, 0)
        earlier = Candidate("early", 1.0, 5.0, 1, 0)
        just_outside = Candidate("out", 1.0 + 1e-6, 0.0, 3, 0)
        self.assertEqual(select_one([earlier, tied_low_cost, just_outside]).id, "out")
        same = Candidate("later", 2.0, 3.0, 2, 0)
        first = Candidate("first", 2.0, 3.0, 1, 0)
        self.assertEqual(select_one([same, first]).id, "first")
        ranks = average_ranks(
            [
                Candidate("a", 5.0, 0.0, 1, 0),
                Candidate("b", 3.0, 0.0, 2, 0),
                Candidate("c", 3.0, 0.0, 3, 0),
                Candidate("d", 1.0, 0.0, 4, 0),
            ]
        )
        self.assertEqual(ranks["a"], 1.0)
        self.assertEqual(ranks["b"], 2.5)
        self.assertEqual(ranks["c"], 2.5)
        self.assertEqual(ranks["d"], 4.0)

    def test_handover_top_n_e(self):
        field = [
            Candidate("p1", 5.0, 1.0, 1, 0),
            Candidate("p2", 4.0, 1.0, 1, 1),
            Candidate("p3", 3.0, 1.0, 2, 0),
            Candidate("lowcost", 2.0, 1.0, 3, 0),
            Candidate("highcost", 2.0 + 5e-7, 9.0, 3, 1),
            Candidate("out", 0.0, 0.0, 4, 0),
        ]
        top = handover(field, 4)
        self.assertEqual([item.id for item in top], ["p1", "p2", "p3", "lowcost"])

    def test_election_on_t_eval(self):
        on_train = [
            Candidate("A", 0.9, 1.0, 1, 0),
            Candidate("B", 0.5, 1.0, 1, 1),
            Candidate("C", 0.1, 1.0, 2, 0),
        ]
        handed = handover(on_train, 2)
        on_eval = {
            "A": Candidate("A", 0.1, 1.0, 1, 0),
            "B": Candidate("B", 0.8, 1.0, 1, 1),
            "C": Candidate("C", 0.99, 1.0, 2, 0),
        }
        winner = elect([on_eval[item.id] for item in handed])
        self.assertEqual(winner.id, "B")
        self.assertNotIn("C", [item.id for item in handed])

    def test_budget_stops_at_each_cap_and_keeps_saved_models(self):
        tokens = RunBudget(token_cap=100, gpu_cap=1e9, cpu_cap=1e9)
        self.assertTrue(tokens.save("already"))
        self.assertFalse(tokens.charge_tokens(100))
        self.assertTrue(tokens.stopped)
        self.assertFalse(tokens.save("late"))
        self.assertEqual(tokens.saved, ["already"])

        gpu = RunBudget(token_cap=10**9, gpu_cap=1.0, cpu_cap=1e9)
        self.assertTrue(gpu.note_gpu(100, 0.4))
        self.assertTrue(gpu.note_gpu(50, 1.0))
        self.assertAlmostEqual(gpu.gpu_seconds, 0.9)
        self.assertFalse(gpu.note_gpu(100, 0.2))
        self.assertEqual(gpu.stop_reason, "gpu")
        self.assertNotIn("pid", RunBudget.note_gpu.__code__.co_varnames)

        cpu = RunBudget(token_cap=10**9, gpu_cap=1e9, cpu_cap=2.0)
        self.assertIsNone(cpu.note_cpu_stat(0, [Descendant(1, 0.1), Descendant(2, 0.4)]))
        killed = cpu.note_cpu_stat(2_000_000, [Descendant(1, 0.5), Descendant(3, 0.2)])
        self.assertEqual(cpu.cpu.core_seconds, 2.0)
        self.assertEqual(cpu.stop_reason, "cpu")
        self.assertIn(2, killed)
        self.assertEqual(parse_cpu_stat("usage_usec 2029944\nuser_usec 1\nsystem_usec 1\n"), 2029944)

        argv = user_scope_argv(["python", "fit.py"])
        self.assertIn("MemoryMax=4G", argv)
        self.assertIn("CPUQuota=200%", argv)
        self.assertFalse(any("cpu.max" in part for part in argv))

        quiet = RunBudget(token_cap=10, gpu_cap=1.0, cpu_cap=1.0)
        with quiet.uncharged():
            quiet.charge_tokens(10)
            quiet.note_gpu(100, 5)
        self.assertEqual(quiet.tokens, 0)
        self.assertEqual(quiet.gpu_seconds, 0.0)
        self.assertFalse(quiet.stopped)

    def test_llm_width_is_35_not_50(self):
        self.assertEqual(LLM_PARALLELISM, 35)
        gate = LlmGate()
        self.assertEqual(gate.width, 35)
        release = threading.Event()

        def work():
            def hold():
                release.wait(timeout=2)
            gate.run(hold)

        threads = [threading.Thread(target=work) for _ in range(50)]
        for thread in threads:
            thread.start()
        deadline = time.time() + 2
        while time.time() < deadline and gate.peak < 35:
            time.sleep(0.01)
        self.assertEqual(gate.peak, 35)
        self.assertEqual(gate.in_flight, 35)
        release.set()
        for thread in threads:
            thread.join(timeout=2)
            self.assertFalse(thread.is_alive())

    def test_registry_identity_at_save_and_retrieval(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = Registry(Path(tmp))
            fields = {
                "run": "r1",
                "step": 2,
                "framework": "fw",
                "framework_hash": "abc",
                "task": "ARXIV",
                "bank": "T_train",
                "seed": 7,
                "checkpoint": 4,
                "t_c": 4,
                "model": "m-early",
                "iteration_built": 2,
                "parent": "abc",
            }
            payload = {"weights": [1, 2, 3]}
            saved = registry.save_model(fields, payload)
            fields["task"] = "OTHER"
            payload["weights"].append(9)
            got = registry.get(
                run="r1", step=2, framework="fw", task="ARXIV", seed=7, checkpoint=4, model="m-early"
            )
            self.assertEqual(got.task, "ARXIV")
            self.assertEqual(got.seed, 7)
            self.assertEqual(got.content_hash, saved.content_hash)
            self.assertTrue(registry.verify(got))
            self.assertEqual(registry._payloads[registry._key(got)]["weights"], [1, 2, 3])
            later = dict(fields)
            later.update({"task": "ARXIV", "model": "m-late", "iteration_built": 6, "checkpoint": 6, "t_c": 6})
            registry.save_model(later, {"weights": [4]})
            snap = registry.snapshot(run="r1", step=2, framework="fw", task="ARXIV", seed=7, t_c=4)
            self.assertEqual([item.model for item in snap], ["m-early"])
            flagged = registry.record_rerun(got, bit_identical=False)
            self.assertFalse(flagged.bit_identical)
            self.assertEqual(flagged.task, "ARXIV")

    def test_gbm_grid_selected_on_d1_eval_only(self):
        self.assertEqual(len(GRID), 8)
        keys = {(point.num_leaves, point.learning_rate, point.n_estimators) for point in GRID}
        self.assertEqual(
            keys,
            {(leaves, rate, trees) for leaves in (15, 31) for rate in (0.05, 0.1) for trees in (200, 500)},
        )
        for point in GRID:
            self.assertEqual(point.min_child_samples, 20)
            self.assertEqual(point.subsample, 0.8)
            self.assertEqual(point.colsample_bytree, 0.8)
            self.assertEqual(point.objective, "regression_l1")
            self.assertEqual(point.seed, 0)
        self.assertIn(168, lag_set(24, "hourly"))
        self.assertNotIn(168, lag_set(7, "daily"))
        self.assertIn("hour", calendar_names("hourly"))
        self.assertNotIn("hour", calendar_names("weekly"))
        self.assertNotIn("dayofweek", calendar_names("weekly"))
        self.assertIn("month", calendar_names("weekly"))

        scores = {point: 0.0 for point in GRID}
        few = next(
            point
            for point in GRID
            if point.n_estimators == 200 and point.learning_rate == 0.05 and point.num_leaves == 15
        )
        many = next(
            point
            for point in GRID
            if point.n_estimators == 500 and point.learning_rate == 0.1 and point.num_leaves == 31
        )
        scores[few] = 1.0
        scores[many] = 1.0 + 5e-7
        self.assertEqual(select_grid_point(scores), few)
        scores[many] = 1.0 + 1e-4
        self.assertEqual(select_grid_point(scores), many)
        with self.assertRaises(ValueError):
            select_grid_point(scores, D1_sel=1.0)
        with self.assertRaises(ValueError):
            select_grid_point(scores, D1_score=1.0)
        with self.assertRaises(ValueError):
            select_grid_point(scores, D0=1.0)

    def test_hw1_hashed_and_not_tuned_on_held_out_windows(self):
        self.assertEqual(T_1, 6)
        self.assertEqual(checkpoint_iterations(T_1), [1, 2, 4, 5, 6])
        self.assertEqual(new_model_names(1, "daily"), ("naive", "seasonal_naive", "drift"))
        self.assertIn("mstl_24_168", new_model_names(2, "hourly"))
        self.assertNotIn("mstl_24_168", new_model_names(2, "weekly"))
        self.assertEqual(len(new_model_names(3, "daily")), 13)
        self.assertEqual(len(new_model_names(4, "daily")), 8)
        submitted = iteration_submission(
            2, "daily", {"naive": 0.2, "drift": 0.5, "seasonal_naive": 0.1}
        )
        self.assertEqual(submitted[:2], ("ets_damped_aicc", "theta"))
        self.assertIn("drift", submitted)
        self.assertIn("naive", submitted)
        self.assertIn("seasonal_naive", submitted)
        with self.assertRaises(ValueError):
            top_k_on_eval({"naive": 1.0}, D1_sel=1.0)
        with self.assertRaises(ValueError):
            top_k_on_eval({"naive": 1.0}, D1_score=1.0)
        with self.assertRaises(ValueError):
            top_k_on_eval({"naive": 1.0}, D0=1.0)
        stored = (Path(__file__).resolve().parents[1] / "hw1.sha256").read_text(encoding="utf-8").strip()
        self.assertEqual(stored, hw1_sha256())
        self.assertEqual(len(stored), 64)

    def test_registry_round_trip_keeps_both_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            registry = Registry(root)
            left_fields = {
                "run": "run-1",
                "step": 1,
                "framework": "fw-alpha",
                "framework_hash": "hash-alpha",
                "task": "ARXIV",
                "bank": "T_train",
                "seed": 1,
                "checkpoint": 3,
                "t_c": 3,
                "model": "shared-model",
                "iteration_built": 1,
                "parent": "hash-alpha",
            }
            right_fields = {
                "run": "run-1",
                "step": 4,
                "framework": "fw-beta",
                "framework_hash": "hash-beta",
                "task": "ENERGINET",
                "bank": "T_train",
                "seed": 9,
                "checkpoint": 3,
                "t_c": 4,
                "model": "shared-model",
                "iteration_built": 4,
                "parent": "hash-beta",
            }
            left_payload = {"weights": [1, 2]}
            right_payload = {"weights": [4], "code": "beta"}
            saved_left = registry.save_model(left_fields, left_payload)
            saved_right = registry.save_model(right_fields, right_payload)
            left_fields["task"] = "CHANGED"
            left_payload["weights"].append(99)
            right_fields["seed"] = 0
            right_payload["code"] = "mutated"
            names = sorted(path.name for path in root.glob("*.json"))
            self.assertEqual(len(names), 2)
            self.assertNotIn("run-1-shared-model-3.json", names)
            joined = "\n".join(names)
            for token in ("fw-alpha", "fw-beta", "ARXIV", "ENERGINET", "shared-model"):
                self.assertIn(token, joined)

            reloaded = Registry(root)
            got_left = reloaded.get(
                run="run-1",
                step=1,
                framework="fw-alpha",
                task="ARXIV",
                seed=1,
                checkpoint=3,
                model="shared-model",
            )
            got_right = reloaded.get(
                run="run-1",
                step=4,
                framework="fw-beta",
                task="ENERGINET",
                seed=9,
                checkpoint=3,
                model="shared-model",
            )
            self.assertEqual(got_left, saved_left)
            self.assertEqual(got_right, saved_right)
            self.assertNotEqual(got_left, got_right)
            loaded_left = reloaded._payloads[reloaded._key(got_left)]
            loaded_right = reloaded._payloads[reloaded._key(got_right)]
            self.assertEqual(loaded_left, {"weights": [1, 2]})
            self.assertEqual(loaded_right, {"weights": [4], "code": "beta"})
            self.assertEqual(got_left.content_hash, content_hash(loaded_left))
            self.assertEqual(got_right.content_hash, content_hash(loaded_right))
            self.assertTrue(reloaded.verify(got_left))
            self.assertTrue(reloaded.verify(got_right))
            flagged = reloaded.record_rerun(got_left, bit_identical=True)
            self.assertTrue(flagged.bit_identical)
            self.assertEqual(flagged.task, "ARXIV")
            with self.assertRaises(ValueError):
                reloaded.record_rerun(flagged, bit_identical=False)
            again = Registry(root)
            reread = again.get(
                run="run-1",
                step=1,
                framework="fw-alpha",
                task="ARXIV",
                seed=1,
                checkpoint=3,
                model="shared-model",
            )
            self.assertTrue(reread.bit_identical)
            self.assertEqual(again._payloads[again._key(reread)]["weights"], [1, 2])

    def test_calendar_columns_follow_the_origin_timestamp(self):
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        first = datetime(2024, 1, 10, 3, tzinfo=timezone.utc)
        second = datetime(2024, 6, 18, 16, tzinfo=timezone.utc)
        self.assertNotEqual(first.hour, second.hour)
        self.assertNotEqual(first.weekday(), second.weekday())
        self.assertNotEqual(first.month, second.month)
        i1 = int((first - start).total_seconds() // 3600)
        i2 = int((second - start).total_seconds() // 3600)
        horizon = 2
        stamps = [start + timedelta(hours=i) for i in range(i2 + horizon)]
        values = [float((i % 17) + 1) for i in range(len(stamps))]
        series = Series(values, stamps)
        window = Window("synthetic", i1 - 1, (Origin(i1), Origin(i2)))
        names = feature_names(24, "hourly")
        hour_at = names.index("hour")
        dow_at = names.index("dayofweek")
        month_at = names.index("month")
        captured = []
        real = feature_module.feature_row

        def spy(values_row, origin, m, frequency, timestamp=None):
            row = real(values_row, origin, m, frequency, timestamp)
            captured.append((origin, timestamp, row))
            return row

        feature_module.feature_row = spy
        try:
            model = RidgeDirect(RIDGE_ALPHAS[0], 24, "hourly")
            roll_forward(model, series, window, horizon)
        finally:
            feature_module.feature_row = real

        def row_for(index):
            matches = [item for item in captured if item[0] == index]
            self.assertTrue(matches)
            return matches[0]

        fit_origin, fit_stamp, fit_row = row_for(180)
        self.assertEqual(fit_stamp, stamps[180])
        self.assertEqual(fit_row[hour_at], stamps[180].hour)
        self.assertEqual(fit_row[dow_at], stamps[180].weekday())
        self.assertEqual(fit_row[month_at], stamps[180].month)
        _origin, first_stamp, first_row = row_for(i1)
        _origin, second_stamp, second_row = row_for(i2)
        self.assertEqual(first_stamp, first)
        self.assertEqual(second_stamp, second)
        self.assertEqual(first_row[hour_at], first.hour)
        self.assertEqual(second_row[hour_at], second.hour)
        self.assertNotEqual(first_row[hour_at], second_row[hour_at])
        self.assertEqual(first_row[dow_at], first.weekday())
        self.assertEqual(second_row[dow_at], second.weekday())
        self.assertNotEqual(first_row[dow_at], second_row[dow_at])
        self.assertEqual(first_row[month_at], first.month)
        self.assertEqual(second_row[month_at], second.month)
        self.assertNotEqual(first_row[month_at], second_row[month_at])

    def test_hw1_ensemble_iterations_fit_and_predict(self):
        scores = {"naive": 0.2, "drift": 0.5, "seasonal_naive": 0.1}
        built = [
            build_member("median_ensemble_top3", 7, "daily", D1_eval=scores),
            build_member("submit_ensemble", 7, "daily", D1_eval=scores),
        ]
        for model in built:
            self.assertIsInstance(model, MedianEnsemble)
            self.assertEqual({type(member) for member in model.members}, {Naive, Drift, SeasonalNaive})
        with self.assertRaises(ValueError):
            build_member("median_ensemble_top3", 7, "daily", D1_eval=scores, D1_sel=1.0)
        with self.assertRaises(ValueError):
            build_member("submit_ensemble", 7, "daily", D1_eval=scores, D1_score=1.0)
        with self.assertRaises(ValueError):
            build_member("median_ensemble_top3", 7, "daily", D0=1.0)
        series = Series([float(i + 1) for i in range(40)])
        horizon = 4
        history = series.history(30, horizon)
        for model in built:
            model.fit(history)
            forecast = model.predict(history, 30)
            self.assertEqual(len(forecast), horizon)
            self.assertTrue(all(math.isfinite(value) for value in forecast))

    def test_no_completed_iteration_has_one_failure_checkpoint(self):
        self.assertEqual(checkpoint_iterations(0), [])
        scores = empty_run_checkpoint_scores(0)
        self.assertEqual(len(scores), 1)
        self.assertEqual(scores, [FAILURE_S])
        self.assertEqual(scores[0], -math.log(2.0))


if __name__ == "__main__":
    unittest.main()
