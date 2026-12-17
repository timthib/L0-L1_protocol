"""Synthetic pilot summaries. No real pilot number is used except where a test says so."""

from __future__ import annotations

import copy

# The initial M7 pilot at S = 3 (milestones, 4 Dec 2026). Used to check gate arithmetic only.
INITIAL_S3 = {
    "config": {"s": 3, "seeds": [101, 202, 303]},
    "statistics": {
        "s": 3,
        "sigma_delta": 0.221,
        "mde": 0.144,
        "mde_half": 0.072,
        "sd_seed": 0.320,
        "sd_run": 0.200,
        "sd_run_over_sqrt_r": 0.0707,
        "signal": {"reading": "null_rq1_expected_b7_2_leads", "ratio_jsel_rms": 0.74},
        "gates": {"seed_gate_pass": False, "run_gate_pass": True, "both_noise_gates_pass": False},
    },
}


def passing(s: int = 4, sd_seed: float = 0.05, sd_run: float = 0.15, mde: float = 0.144) -> dict:
    """A synthetic summary whose seed gate passes at S = s."""
    doc = copy.deepcopy(INITIAL_S3)
    seeds = [101, 202, 303, 404, 505, 606][:s]
    doc["config"] = {"s": s, "seeds": seeds}
    st = doc["statistics"]
    st.update({"s": s, "mde": mde, "mde_half": mde / 2, "sigma_delta": mde / 0.65,
               "sd_seed": sd_seed, "sd_run": sd_run})
    st["gates"] = {"seed_gate_pass": sd_seed <= mde / 2,
                   "run_gate_pass": sd_run / 8 ** 0.5 <= mde / 2}
    st["gates"]["both_noise_gates_pass"] = st["gates"]["seed_gate_pass"] and st["gates"]["run_gate_pass"]
    return doc
