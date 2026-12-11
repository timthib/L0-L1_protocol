"""Unit tests for M7 pilot bank, stats, and runner helpers."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

import pytest

from agents.costs import ResourceSpend
from data.lib.windows import D0_START, TASKS, daily_index
from pilot.bank import FOLD_1_TRAIN, build_d1_windows, load_train_task
from pilot.runner import paired_budget_reached, parse_t1
from pilot.archive import archive_completed_runs
from pilot.credits_schedule import is_off_peak_cst
from pilot.stats import (
    cluster_score_over_seeds,
    cluster_seed_sd,
    compute_pilot_statistics,
)

UTC = timezone.utc


def test_fold1_train_rejects_eval_and_test_tasks(tmp_path: Path) -> None:
    assert FOLD_1_TRAIN == ("ARXIV", "ENERGINET", "GIOS", "TREASURY", "ZENODO")
    for forbidden in ("EIA", "ENTSOE", "FRED", "NCMEC", "SO", "USGS", "WIKIPEDIA"):
        with pytest.raises(ValueError, match="not in Fold 1 T_train"):
            load_train_task(forbidden, tmp_path)


def test_build_d1_windows_never_builds_d0() -> None:
    spec = TASKS["ARXIV"]
    idx = daily_index(spec.d1_start, datetime(2025, 6, 30, tzinfo=UTC))
    built = build_d1_windows(idx, spec)
    assert set(built["windows"].keys()) == {"D1_train", "D1_eval", "D1_sel", "D1_score"}
    assert "D0" not in built["windows"]

    with pytest.raises(ValueError, match="D0 timestamp"):
        build_d1_windows(idx + [D0_START], spec)


def test_paired_budget_reached_handles_zero_gpu_spend() -> None:
    paired = ResourceSpend(tokens=300_000, gpu_seconds=0.0, cpu_core_seconds=1200.0)
    current = ResourceSpend(tokens=25_000, gpu_seconds=0.0, cpu_core_seconds=100.0)
    assert not paired_budget_reached(current, paired)

    reached_tok = ResourceSpend(tokens=300_000, gpu_seconds=0.0, cpu_core_seconds=500.0)
    assert paired_budget_reached(reached_tok, paired)

    reached_cpu = ResourceSpend(tokens=200_000, gpu_seconds=0.0, cpu_core_seconds=1200.0)
    assert paired_budget_reached(reached_cpu, paired)


def test_parse_t1_clamps_range(tmp_path: Path) -> None:
    (tmp_path / "config.yaml").write_text("n: 4\nt_1: 8\n", encoding="utf-8")
    assert parse_t1(tmp_path) == 8

    (tmp_path / "config.yaml").write_text("n: 4\nt_1: 2\n", encoding="utf-8")
    assert parse_t1(tmp_path) == 6

    (tmp_path / "config.yaml").write_text("n: 4\nt_1: 99\n", encoding="utf-8")
    assert parse_t1(tmp_path) == 20


def test_cluster_score_and_seed_sd() -> None:
    tsc = {
        "101": [-0.20, -0.18, -0.16],  # mean = -0.18
        "202": [-0.22, -0.20, -0.18],  # mean = -0.20
        "303": [-0.19, -0.17, -0.15],  # mean = -0.17
    }
    assert math.isclose(cluster_score_over_seeds(tsc), -0.18, abs_tol=1e-12)
    expected_sd = math.sqrt(
        (
            (-0.18 - (-0.18333333333333335)) ** 2
            + (-0.20 - (-0.18333333333333335)) ** 2
            + (-0.17 - (-0.18333333333333335)) ** 2
        )
        / 2.0
    )
    assert math.isclose(cluster_seed_sd(tsc), expected_sd, abs_tol=1e-12)


def test_off_peak_window_cst() -> None:
    from datetime import datetime, timezone, timedelta

    cst = timezone(timedelta(hours=8))
    assert is_off_peak_cst(datetime(2026, 12, 5, 23, 0, tzinfo=cst))
    assert not is_off_peak_cst(datetime(2026, 12, 5, 12, 0, tzinfo=cst))


def test_archive_completed_runs_writes_manifest(tmp_path: Path) -> None:
  m7 = tmp_path / "m7-runs"
  arm_dir = m7 / "l0-r1" / "frameworks" / "fw_a"
  arm_dir.mkdir(parents=True)
  (arm_dir / "framework.py").write_text(
      "def run(api, budget, seed):\n    return api.run_l1(budget, seed)\n",
      encoding="utf-8",
  )
  (arm_dir / "config.yaml").write_text("n: 2\nt_1: 8\n", encoding="utf-8")
  (arm_dir / "prompts.md").write_text("p", encoding="utf-8")
  from agents.frameworks import directory_hash

  fh = directory_hash(arm_dir)
  l0 = [
      {
          "run_index": 1,
          "frameworks": [
              {
                  "name": "fw_a",
                  "framework_hash": fh,
                  "iteration": 1,
                  "position": 1,
                  "t_1": 8,
              }
          ],
      }
  ]
  archive_completed_runs(m7, l0, [])
  manifest = json.loads((m7 / "archive" / "manifest.json").read_text(encoding="utf-8"))
  assert manifest["n_jobs"] == 1


def _make_run_dir(m7: Path) -> list[dict]:
  from agents.frameworks import directory_hash

  run_root = m7 / "l0-r1"
  fw = run_root / "frameworks" / "fw_a"
  fw.mkdir(parents=True)
  (fw / "framework.py").write_text("def run(api, budget, seed):\n    return None\n", encoding="utf-8")
  (fw / "config.yaml").write_text("t_1: 6\n", encoding="utf-8")
  (fw / "prompts.md").write_text("p", encoding="utf-8")
  (run_root / "registry").mkdir()
  (run_root / "registry" / "entry.json").write_text("{}", encoding="utf-8")
  (run_root / "work").mkdir()
  return [{
      "run_index": 1,
      "frameworks": [{"name": "fw_a", "framework_hash": directory_hash(fw), "iteration": 1, "position": 1}],
  }]


def test_end_of_run_cleanup_keeps_frameworks_for_archive(tmp_path: Path) -> None:
  """Regression: the end-of-run discard removed run_root, so the M7 archive was empty."""
  from pilot.runner import _discard_run_scratch

  m7 = tmp_path / "m7-runs"
  l0 = _make_run_dir(m7)
  _discard_run_scratch(m7 / "l0-r1")
  assert not (m7 / "l0-r1" / "registry").exists()
  assert not (m7 / "l0-r1" / "work").exists()
  assert (m7 / "l0-r1" / "frameworks" / "fw_a" / "framework.py").exists()
  archive_completed_runs(m7, l0, [])
  manifest = json.loads((m7 / "archive" / "manifest.json").read_text(encoding="utf-8"))
  assert manifest["n_jobs"] == 1


def test_archive_fails_loudly_when_a_framework_is_missing(tmp_path: Path) -> None:
  import shutil

  m7 = tmp_path / "m7-runs"
  l0 = _make_run_dir(m7)
  shutil.rmtree(m7 / "l0-r1" / "frameworks")
  with pytest.raises(RuntimeError, match="missing at archive time"):
      archive_completed_runs(m7, l0, [])


def test_compute_pilot_statistics_gates_and_signal() -> None:
    clusters = FOLD_1_TRAIN

    def _make_fw(
        name: str,
        iteration: int,
        pos: int,
        base_by_cluster: dict[str, float],
        seed_jitter: float,
    ) -> dict:
        tsc = {}
        medians = {}
        for c in clusters:
            b = base_by_cluster[c]
            tsc[c] = {
                "101": [b - seed_jitter, b - seed_jitter],
                "202": [b, b],
                "303": [b + seed_jitter, b + seed_jitter],
            }
            medians[c] = b
        return {
            "name": name,
            "framework_hash": f"hash_{name}",
            "iteration": iteration,
            "position": pos,
            "j_sel": sum(medians.values()) / len(clusters),
            "task_seed_checkpoints": tsc,
        }

    l0_runs = []
    ind_runs = []
    l0_bases = {
        "ARXIV": -0.10,
        "ENERGINET": -0.25,
        "GIOS": -0.69,
        "TREASURY": -0.05,
        "ZENODO": -0.30,
    }
    ind_bases = {
        "ARXIV": -0.18,
        "ENERGINET": -0.24,
        "GIOS": -0.69,
        "TREASURY": -0.12,
        "ZENODO": -0.45,
    }

    for r in range(1, 6):
        run_shift = 0.001 * (r - 3)
        l0_fws = [
            _make_fw(
                f"l0_r{r}_i1_k{k}",
                1,
                k,
                {c: l0_bases[c] + run_shift - 0.02 * (k - 1) for c in clusters},
                seed_jitter=0.001,
            )
            for k in range(1, 5)
        ]
        ind_fws = [
            _make_fw(
                f"ind_r{r}_i1_k{k}",
                1,
                k,
                {c: ind_bases[c] - run_shift - 0.02 * (k - 1) for c in clusters},
                seed_jitter=0.001,
            )
            for k in range(1, 5)
        ]
        l0_runs.append({"run_index": r, "frameworks": l0_fws})
        ind_runs.append({"run_index": r, "frameworks": ind_fws})

    res = compute_pilot_statistics(l0_runs, ind_runs)
    assert res["r_pilot"] == 5
    assert res["planned_r"] == 8
    assert res["s"] == 3
    assert math.isclose(res["mde"], 0.65 * res["sigma_delta"], rel_tol=1e-12)
    assert res["gates"]["seed_gate_pass"] is True
    assert math.isclose(res["sd_seed_over_sqrt_s"], res["sd_seed"] / math.sqrt(3), rel_tol=1e-12)
    assert res["gates"]["seed_gate_pass"] == (res["sd_seed_over_sqrt_s"] <= res["mde_half"])
    assert res["gates"]["run_gate_pass"] is True
    assert res["signal"]["clearly_larger"] is True
    assert res["signal"]["reading"] == "signal_above_seed_noise"


def test_seed_requirement_observed_and_bootstrap_smoke() -> None:
    from pilot.seed_requirement import bootstrap_seed_gate, observed_gates

    clusters = ("ARXIV", "ENERGINET", "GIOS", "TREASURY", "ZENODO")

    def _fw(name: str, jitter: float) -> dict:
        tsc = {
            c: {"101": [jitter], "202": [0.0], "303": [-jitter]} for c in clusters
        }
        return {
            "name": name,
            "framework_hash": f"h_{name}",
            "iteration": 1,
            "position": 1,
            "j_sel": 0.0,
            "task_seed_checkpoints": tsc,
        }

    l0 = [{"run_index": 1, "frameworks": [_fw("a", 0.001)]}]
    ind = [{"run_index": 1, "frameworks": [_fw("b", 0.001)]}]
    summary = {"l0_runs": l0, "independent_runs": ind}
    obs = observed_gates(summary)
    assert obs["s_observed"] == 3
    boot = bootstrap_seed_gate(summary, s_min=3, s_max=5, n_boot=50, seed=1)
    assert 3 in boot["pass_rate"]
    assert boot["pass_rate"][3] >= 0.0
