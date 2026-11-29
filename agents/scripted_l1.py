"""Tiny-run L1. A few tool calls, then one submitted model.

The model repeats the value from m steps earlier. The starting context does
not mention it. This process prints neither series values nor scores.
"""

from __future__ import annotations

import json
import sys

SOURCE = """
def fit(history):
    return None

def predict(history, origin):
    period = PERIOD
    buffer = list(history.values())
    out = []
    step = 0
    while step < history.horizon:
        src = len(buffer) - period
        if src < 0 or buffer[src] is None:
            out.append(float("nan"))
        else:
            out.append(float(buffer[src]))
        buffer.append(out[-1])
        step += 1
    return out
"""


def call(tool: str, **fields) -> dict:
    sys.stdout.write(json.dumps({"tool": tool, **fields}) + "\n")
    sys.stdout.flush()
    line = sys.stdin.readline()
    if not line:
        raise SystemExit(1)
    return json.loads(line)


def main() -> int:
    try:
        spec = call("task_spec")["result"]
        train = call("get_train")["result"]
        evaluation = call("get_eval")["result"]
        if not isinstance(train.get("n"), int) or not isinstance(evaluation.get("n"), int):
            raise RuntimeError("tool shape")
        period = int(spec["m"])
        code = SOURCE.replace("PERIOD", str(period))
        answer = call("submit_model", code=code)
        status = answer.get("result", {}).get("status")
        if status not in {"pass", "fail"}:
            raise RuntimeError("submit status")
        return 0
    except Exception as exc:
        sys.stderr.write(f"scripted_l1 {type(exc).__name__}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
