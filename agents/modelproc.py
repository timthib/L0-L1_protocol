"""Run a submitted model as l0l1agent, where the pinned libraries import.

python3.14 keeps numpy in Tim's home, which uid 999 cannot read. The arf
interpreter on the shared prefix imports numpy, pandas, scipy, scikit-learn,
statsmodels, lightgbm, and torch. This module does not install packages.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from harness.series import Origin, Series, Window

REPO = Path(__file__).resolve().parents[1]
AGENT_USER = "l0l1agent"
AGENT_UID = 999
# Shared prefix. uid 999 can import numpy here. The 3.14 user site is not readable.
ARF_PYTHON = "/share/timotheethibault-nfs/miniconda3/envs/arf/bin/python"

_PYTHON: str | None = None


class UidDropFailed(RuntimeError):
    """sudo -n to l0l1agent did not happen. The run stops."""


class CheckTimeout(RuntimeError):
    """The fit did not finish inside the limit."""


def agent_python(preferred: str | None = None) -> str:
    """An interpreter uid 999 can run and import numpy with. Cached after the first probe."""
    global _PYTHON
    if _PYTHON:
        return _PYTHON
    candidates = []
    for path in (preferred, sys.executable, ARF_PYTHON):
        if path and path not in candidates and os.path.isfile(path):
            candidates.append(path)
    saw_sudo = False
    for path in candidates:
        probe = subprocess.run(
            ["sudo", "-n", "-u", AGENT_USER, "--", path, "-c", "import numpy"],
            capture_output=True,
            text=True,
        )
        if probe.returncode == 0:
            _PYTHON = path
            return path
        if "password is required" in (probe.stderr or ""):
            raise UidDropFailed("uid drop to l0l1agent failed")
        saw_sudo = True
    if not saw_sudo:
        raise UidDropFailed("uid drop to l0l1agent failed")
    confirm = subprocess.run(
        ["sudo", "-n", "-u", AGENT_USER, "--", "true"],
        capture_output=True,
        text=True,
    )
    if confirm.returncode != 0:
        raise UidDropFailed("uid drop to l0l1agent failed")
    raise UidDropFailed("the agent process cannot import numpy")


def run_as_agent(job: dict, *, timeout: float, preferred_python: str | None = None) -> dict:
    """Execute the job as uid 999. A failed drop raises. A timeout raises CheckTimeout."""
    python = agent_python(preferred_python)
    argv = [
        "sudo",
        "-n",
        "-u",
        AGENT_USER,
        "--",
        "env",
        f"PYTHONPATH={REPO}",
        "PYTHONUNBUFFERED=1",
        python,
        "-m",
        "agents.modelproc",
    ]
    proc = subprocess.Popen(
        argv,
        cwd=str(REPO),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        stdout, stderr = proc.communicate(json.dumps(job), timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_group(proc)
        raise CheckTimeout("fit exceeded the time limit") from None
    if proc.returncode != 0:
        if stderr and "password is required" in stderr:
            raise UidDropFailed("uid drop to l0l1agent failed")
        confirm = subprocess.run(
            ["sudo", "-n", "-u", AGENT_USER, "--", "true"],
            capture_output=True,
            text=True,
        )
        if confirm.returncode != 0:
            raise UidDropFailed("uid drop to l0l1agent failed")
        raise RuntimeError("the agent model process failed")
    line = stdout.strip().splitlines()[-1] if stdout.strip() else ""
    if not line:
        raise RuntimeError("the agent model process failed")
    return json.loads(line)


def _kill_group(proc: subprocess.Popen) -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)
    for pipe in (proc.stdin, proc.stdout, proc.stderr):
        if pipe is not None and not pipe.closed:
            pipe.close()


def _decode_stamp(value):
    if isinstance(value, dict) and "__dt__" in value:
        return datetime.fromisoformat(value["__dt__"])
    return value


def _window(payload: dict) -> Window:
    origins = tuple(Origin(int(item["index"]), bool(item["scored"])) for item in payload["origins"])
    return Window(str(payload["name"]), int(payload["fit_end"]), origins)


def _series(payload: dict) -> Series:
    return Series(list(payload["values"]), [_decode_stamp(item) for item in payload["timestamps"]])



def _seed_all(seed: int) -> None:
    """Harness v2: the same random state before every fit and predict, so the reproducibility
    re-run (two fits of the same code) agrees for stochastic models too."""
    import random

    random.seed(seed)
    try:
        import numpy

        numpy.random.seed(seed % (2**32))
    except ImportError:
        pass
    torch = sys.modules.get("torch")
    if torch is not None:
        try:
            torch.manual_seed(seed)
        except Exception:
            pass


class _Seeded:
    """Wraps a submitted model: seeds before fit and before each predict (harness v2)."""

    def __init__(self, model: object, seed: int) -> None:
        self._model = model
        self._seed = int(seed)
        # The harness's score_window swallows exceptions from fit and predict; keep the last one
        # so sel and score can label the failure instead of returning an empty error.
        self.last_error: BaseException | None = None

    def fit(self, history) -> None:
        _seed_all(self._seed)
        try:
            self._model.fit(history)
        except Exception as exc:
            self.last_error = exc
            raise

    def predict(self, history, origin):
        _seed_all(self._seed + 1 + int(origin))
        try:
            return self._model.predict(history, origin)
        except Exception as exc:
            self.last_error = exc
            raise


def _loader(job: dict):
    """One loader for check, sel and score, so a model that passes the check is scored under the
    same harness. v1 (the M9 search) is unchanged: no seeding, class-name errors."""
    from agents.l1 import error_label, load_submitted

    v2 = bool(job.get("harness_v2"))
    seed = int(job.get("model_seed") or 0)

    def load(code: str):
        model = load_submitted(code, v2=v2)
        return _Seeded(model, seed) if v2 else model

    def label(exc: BaseException) -> str:
        return error_label(exc) if v2 else type(exc).__name__

    return load, label


def _why_failed(models: list, label, fallback: str) -> str:
    """Harness v2: the label of an exception swallowed by the referee, else `fallback`."""
    for model in models:
        error = getattr(model, "last_error", None)
        if error is not None:
            return label(error)
    return fallback


def run_job(job: dict) -> dict:
    """Check or score. stdout of the model is discarded by the caller. No series is returned."""
    from harness.checks import output_valid
    from harness.contract import roll_forward
    from harness.referee import score_after_checks, score_window
    from harness.scoring import FAILURE_S

    code = job["code"]
    series = _series(job["series"])
    horizon = int(job["horizon"])
    load, label = _loader(job)
    if job["op"] == "check":
        window = _window(job["window"])
        period = job.get("m")
        frequency = job.get("frequency")
        try:
            model = load(code)
            trace = roll_forward(
                model,
                series,
                window,
                horizon,
                m=None if period is None else int(period),
                frequency=None if frequency is None else str(frequency),
            )
            if output_valid(trace, window, horizon):
                return {"status": "pass", "error": ""}
            return {"status": "fail", "error": "invalid_output"}
        except Exception as exc:
            # The class name only (v1). The message can echo a series value. v2 adds the module
            # or name for ImportError and NameError, which come from the code, not the data.
            body = {"status": "fail", "error": label(exc)}
            if job.get("harness_v2"):
                # Kept in the record for diagnosis, never shown to L1: a message can echo a value.
                import traceback

                body["detail"] = traceback.format_exception_only(type(exc), exc)[-1].strip()[:300]
            return body
    if job["op"] == "sel":
        # Step 4a: every model of a run needs s on D1_sel to be a selection candidate. The
        # reproducibility re-run and the D1_score fit are only for the model selected at a
        # checkpoint (op "score"), as in "Harness checks before scoring".
        task = job["task"]
        loaded = []
        try:
            loaded.append(load(code))
            s_sel = score_window(
                loaded[0],
                series,
                _window(job["sel_window"]),
                horizon,
                int(task["m"]),
                str(task["frequency"]),
                int(job["train_end"]),
            )
        except Exception as exc:
            return {"s_sel": FAILURE_S, "error": label(exc)}
        if s_sel == FAILURE_S and job.get("harness_v2"):
            return {"s_sel": s_sel, "error": _why_failed(loaded, label, "invalid_output")}
        return {"s_sel": s_sel, "error": ""}
    if job["op"] != "score":
        raise ValueError("unknown model job")
    task = job["task"]
    sel = _window(job["sel_window"])
    score_spec = _window(job["score_window"])
    eval_window = _window(job["eval_window"])
    try:
        first = load(code)
        second = load(code)
        s_score, bit_identical = score_after_checks(
            first,
            second,
            series,
            sel,
            score_spec,
            horizon,
            int(task["m"]),
            str(task["frequency"]),
            int(job["train_end"]),
        )
        s_eval = score_window(
            load(code),
            series,
            eval_window,
            horizon,
            int(task["m"]),
            str(task["frequency"]),
            int(job["train_end"]),
        )
        s_sel = score_window(
            load(code),
            series,
            sel,
            horizon,
            int(task["m"]),
            str(task["frequency"]),
            int(job["train_end"]),
        )
    except Exception as exc:
        return {
            "s_score": FAILURE_S,
            "s_eval": FAILURE_S,
            "s_sel": FAILURE_S,
            "bit_identical": False,
            "error": label(exc),
        }
    error = ""
    if s_score == FAILURE_S and job.get("harness_v2"):
        # invalid output, the 5 % re-run, or leakage: the referee does not say which.
        error = _why_failed([first, second], label, "failed_checks")
    return {
        "s_score": s_score,
        "s_eval": s_eval,
        "s_sel": s_sel,
        "bit_identical": bit_identical,
        "error": error,
    }


def main() -> int:
    job = json.loads(sys.stdin.read())
    saved = sys.stdout
    sys.stdout = open(os.devnull, "w")
    try:
        result = run_job(job)
    finally:
        sys.stdout.close()
        sys.stdout = saved
    saved.write(json.dumps(result) + "\n")
    saved.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main())
