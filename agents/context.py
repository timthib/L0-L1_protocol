"""Shared starting context.

The same text for L0, no-feedback, and independent sampling. It states the
objective, the task, the definitions, the API, the budget, the libraries,
the framework format, and the rules. It does not suggest a forecasting model.
"""

from __future__ import annotations

from harness.checkpoints import checkpoint_iterations
from harness.scoring import FAILURE_S


def starting_context(*, task: str, frequency: str, horizon: int, m: int, calendar: list[str]) -> str:
    failure = f"{FAILURE_S:.6f}"
    points = ", ".join(str(t) for t in checkpoint_iterations(6))
    calendar_list = ", ".join(calendar)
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
            "API. Data only through get_train(), get_eval(), and task_spec().",
            "task_spec() returns frequency, H, m, and the calendar.",
            "submit_model takes fit(history) and predict(history, origin).",
            "predict returns the next H values. The check returns pass or fail, never a score.",
            "history.values() is the prefix the harness chose. The value at the origin is not included.",
            "predict also receives the timestamp of the origin.",
            "",
            "Budget. Hard caps on LLM tokens, GPU-seconds, and CPU core-seconds.",
            "Those three numbers stay separate. 30 tool calls per L1 iteration. 10 minutes per fit.",
            "2 CPU cores and 4 GB for each L1 run. LLM calls go through the gateway, 35 at a time.",
            "Temperature is 0.7. Each call carries a seed.",
            "",
            "Libraries. The sandbox can import numpy, pandas, scipy, scikit-learn, statsmodels,",
            "lightgbm, and torch. No internet. No pretrained weights.",
            "",
            "Framework format. One directory: framework.py defining run(api, budget, seed),",
            "a prompts file, and config.yaml. The directory is hashed.",
            "n, the number of frameworks in an iteration, is between 2 and 6.",
            "T_1, the number of L1 inner iterations, is between 6 and 20.",
            "",
            "Rules. Do not ask for any window beyond get_train and get_eval.",
            "Do not read another task, another seed, or another arm.",
            "The report you are given is T_train only.",
            "Write the framework files. Do not name a forecasting method.",
        ]
    )
