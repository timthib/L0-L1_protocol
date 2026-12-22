"""Shared starting context.

The same text for L0, no-feedback, and independent sampling. It states the
objective, the task, the definitions, the API, the budget, the libraries,
the framework format, and the rules. It does not suggest a forecasting model.

Every number below comes from the code that enforces it (experiment/config.py,
agents/l1.py), so the text cannot drift from the real limits (F8-F10, F23).
"""

from __future__ import annotations

from agents import l1 as _l1
from harness.checkpoints import checkpoint_iterations
from harness.scoring import FAILURE_S

T_1_MIN = 6
T_1_MAX = 20
# The L1 loop reads only this many characters of prompts.md (smoke/agent_entry.py).
PROMPT_CHAR_LIMIT = int(getattr(_l1, "PROMPT_CHAR_LIMIT", 1500))
# Harness v2 (WS1): one limit covers a fit plus every predict of the check. v1's 600 s per-fit
# limit never fired under the per-run wall limit, so it is not what L0 should be told.
CHECK_TIMEOUT_S = int(getattr(_l1, "V2_CHECK_TIMEOUT_S", _l1.FIT_TIMEOUT_S))


def _run_limits() -> tuple[int, int]:
    from experiment.config import HANG_GUARD_S, LLM_TOKEN_CAP

    return int(HANG_GUARD_S), int(LLM_TOKEN_CAP)


def starting_context(
    *, task: str, frequency: str, horizon: int, m: int, calendar: list[str], n: int | None = None
) -> str:
    failure = f"{FAILURE_S:.6f}"
    points = ", ".join(str(t) for t in checkpoint_iterations(6))
    calendar_list = ", ".join(calendar)
    wall_s, token_cap = _run_limits()
    n_line = (
        f"n, the number of frameworks you write per iteration, is fixed at {n} by the harness."
        if n is not None
        else "n, the number of frameworks you write per iteration, is fixed by the harness."
    )
    return "\n".join(
        [
            "Objective. Produce the most efficient framework for one task type under a hard budget.",
            "Efficient means the framework score across the checkpoints, not a single final model.",
            "You write frameworks. You do not forecast, and you do not grade yourself.",
            "",
            f"Task. name={task}. type=univariate point forecast. frequency={frequency}.",
            f"H={horizon}. m={m}. Calendar columns: {calendar_list}.",
            "",
            "Score s. On a window, s = -log(MASE / MASE of the seasonal-naive baseline).",
            f"s = 0 matches that baseline. A failed model scores {failure}, which is -log 2.",
            "A real forecast worse than that keeps its real value.",
            "",
            "J_sel. Mean over tasks of the median over seeds of the mean over checkpoints.",
            "At each checkpoint the harness selects on a window you never see and scores on another",
            "window you never see. You receive J_sel only when the arm's report includes it.",
            "",
            "Checkpoints. Nothing inside an L1 iteration changes at a checkpoint.",
            "With K completed iterations and K at least 5, the iterations are the first, the last,",
            f"and 3 evenly spaced between them. K = 6 gives {points}.",
            "With K below 5, every completed iteration is a checkpoint.",
            "A run with no completed iteration has one failure score and no iteration index.",
            "",
            "Framework API. The harness calls run(api, budget, seed) once per task and seed.",
            "api has one method, api.run_l1(budget, seed). It runs the L1 loop: t_1 iterations in",
            "which an LLM is given your prompts file and writes fit(history) and predict(history, origin).",
            "Call api.run_l1 once and return the dict it returns. api has no other method:",
            "there is no get_train, get_eval, task_spec or submit_model, and framework.py never",
            "touches data. A run that never calls api.run_l1 builds no model and scores -log 2.",
            f"The L1 loop reads the first {PROMPT_CHAR_LIMIT} characters of the prompts file.",
            "Your levers are the prompts file and t_1.",
            "",
            "Inside the L1 loop. fit and predict receive history, a copy of the past.",
            "history.values() is a list of floats, with None for a missing value.",
            "history.timestamps() lists the timestamps; in predict it has one more entry than values(),",
            "the timestamp of the origin. history.frame() is a pandas table with a value column",
            "(NaN for a missing value) and the calendar columns. history.horizon is H, history.m is m,",
            "history.frequency is the frequency. The value at the origin is not included.",
            "predict returns the next H values. Each iteration ends with a check that returns",
            "pass or fail, never a score.",
            "",
            f"Budget per L1 run: {token_cap} LLM tokens and {wall_s} seconds of wall time, then it stops.",
            f"Each check (one fit plus every predict of the check) is stopped after {CHECK_TIMEOUT_S} seconds.",
            f"{int(_l1.TOOL_CALL_LIMIT)} tool calls per L1 iteration.",
            "LLM tokens, GPU-seconds and CPU core-seconds are counted separately.",
            "2 CPU cores and 4 GB for each L1 run. LLM calls go through the gateway, 35 at a time.",
            "Temperature is 0.7. Each call carries a seed.",
            "",
            "Libraries. The sandbox can import numpy, pandas, scipy, scikit-learn, statsmodels,",
            "lightgbm, and torch. No internet. No pretrained weights.",
            "",
            "Framework format. One directory: framework.py defining run(api, budget, seed),",
            "a prompts file, and config.yaml. The directory is hashed.",
            n_line,
            f"t_1, the number of L1 inner iterations, is a whole number from {T_1_MIN} to {T_1_MAX},",
            "set in config.yaml as t_1. A missing value means 6; a value outside the range is",
            "moved to the nearest end. The report shows the t_1 each framework ran with.",
            "",
            "Rules. Do not read another task, another seed, or another arm.",
            "The report you are given is T_train only.",
            "Write the framework files. Do not name a forecasting method.",
        ]
    )
