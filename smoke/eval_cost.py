"""GPU minutes to score one framework on one seed across the 5 training tasks.

The inner loop is not run. Series values are not printed.
"""

from __future__ import annotations

import json
import os
import resource
import subprocess
import sys
import threading
import time
from pathlib import Path

from agents.gpu import pick_free_gpu, sample_utilization
from agents.l1 import _series_payload, _window_payload
from agents.modelproc import ARF_PYTHON
from harness.contract import roll_forward
from smoke.account import agent_prefix
from smoke.bank import load_task
from smoke.tiny_run import FOLD_TRAIN

# The worker runs this tree, so the per-task log is the module that launched it.
TREE = Path(__file__).resolve().parents[1]

FRAMEWORK = Path(
    "/share/timotheethibault-local/l0l1/m6-runs/tiny/l0/frameworks/adaptive_ensemble/framework.py"
)
SEED = 101
OUT = Path("/share/timotheethibault-local/l0l1/m6-runs/eval5")


def _window_body(window) -> dict:
    return _window_payload(window)


def _task_body(held) -> dict:
    return {
        "task": held.task,
        "series": _series_payload(held.series),
        "horizon": held.horizon,
        "m": held.m,
        "frequency": held.frequency,
        "train_end": held.train_end,
        "spec": held.spec,
        "eval_window": _window_body(held.windows["D1_eval"]),
        "sel_window": _window_body(held.windows["D1_sel"]),
        "score_window": _window_body(held.windows["D1_score"]),
    }


def _score_task(namespace: dict, task: dict, seed: int) -> None:
    """One framework, one seed, one task. A raise is not a measurement."""
    from agents.modelproc import _series, _window

    model_type = namespace["FrameworkModel"]
    series = _series(task["series"])
    horizon = int(task["horizon"])
    period = int(task["m"])
    frequency = str(task["frequency"])
    spec = task["spec"]
    sel = _window(task["sel_window"])
    score_spec = _window(task["score_window"])
    eval_window = _window(task["eval_window"])

    def make():
        return model_type(None, spec, seed)

    # Same model rolls as the harness score: two on D1_sel, then D1_score, D1_eval, D1_sel.
    for window in (sel, sel, score_spec, eval_window, sel):
        roll_forward(make(), series, window, horizon, m=period, frequency=frequency)


def worker() -> int:
    job = json.loads(sys.stdin.read())
    namespace: dict = {"__name__": "framework"}
    try:
        exec(job["framework_py"], namespace)  # noqa: S102  stored framework, not an LLM string
        if not callable(namespace.get("FrameworkModel")):
            raise RuntimeError("no_model")
        started = resource.getrusage(resource.RUSAGE_SELF)
        cpu = time.process_time()
        seed = int(job["seed"])
        task_rows = []
        status = Path("/tmp/m6-eval5-status.txt")
        for task in job["tasks"]:
            name = str(task["task"])
            status.write_text(name + "\n", encoding="utf-8")
            before = resource.getrusage(resource.RUSAGE_SELF)
            wall0 = time.perf_counter()
            error = ""
            scored = True
            try:
                _score_task(namespace, task, seed)
            except Exception as exc:
                # A model that throws is a failed score. It does not end the run.
                # Class name only. The message can echo a series value.
                error = type(exc).__name__
                scored = False
            after = resource.getrusage(resource.RUSAGE_SELF)
            task_rows.append(
                {
                    "task": name,
                    "scored": scored,
                    "error": error,
                    "wall_s": time.perf_counter() - wall0,
                    "cpu_core_seconds": (after.ru_utime - before.ru_utime)
                    + (after.ru_stime - before.ru_stime),
                    # Parent samples GPU for the whole run; per-task GPU is filled there.
                    "gpu_seconds": None,
                }
            )
        ended = resource.getrusage(resource.RUSAGE_SELF)
        body = {
            "returned": True,
            "tasks": len(job["tasks"]),
            "framework": "adaptive_ensemble",
            "seed": seed,
            "task_errors": [
                {"task": row["task"], "error": row["error"]} for row in task_rows
            ],
            "per_task": task_rows,
            "cpu_core_seconds": (ended.ru_utime - started.ru_utime)
            + (ended.ru_stime - started.ru_stime),
            "harness_cpu_s": time.process_time() - cpu,
        }
    except Exception as exc:
        # Class name only. The message can echo a series value.
        body = {"returned": False, "error": type(exc).__name__}
    sys.stdout.write(json.dumps(body) + "\n")
    return 0 if body.get("returned") else 1


def parent() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    held = []
    for name in FOLD_TRAIN:
        item, _public = load_task(name, OUT / "hashcheck")
        held.append(item)
    gpu = pick_free_gpu()
    os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu["index"])
    job = {
        "framework_py": FRAMEWORK.read_text(encoding="utf-8"),
        "seed": SEED,
        "tasks": [_task_body(item) for item in held],
    }
    pair = sorted(os.sched_getaffinity(0))[:2]
    cpu_list = ",".join(str(cpu) for cpu in pair)
    argv = [
        "taskset",
        "-c",
        cpu_list,
        *agent_prefix(),
        "env",
        f"PYTHONPATH={TREE}",
        "PYTHONUNBUFFERED=1",
        f"CUDA_VISIBLE_DEVICES={gpu['index']}",
        "OMP_NUM_THREADS=2",
        "MKL_NUM_THREADS=2",
        "OPENBLAS_NUM_THREADS=2",
        ARF_PYTHON,
        "-m",
        "smoke.eval_cost",
        "--worker",
    ]
    samples: list[tuple[float, float, float]] = []
    stop = threading.Event()
    status_path = Path("/tmp/m6-eval5-status.txt")
    # /tmp is sticky. The worker owns this file, so the parent cannot unlink it.
    try:
        if status_path.exists():
            status_path.unlink()
    except OSError:
        pass

    def loop() -> None:
        previous = time.monotonic()
        while not stop.is_set():
            util = sample_utilization(gpu["index"])
            now = time.monotonic()
            task_name = ""
            try:
                task_name = status_path.read_text(encoding="utf-8").strip().splitlines()[0]
            except (OSError, IndexError):
                task_name = ""
            samples.append((util, now - previous, task_name))
            previous = now
            stop.wait(0.5)

    thread = threading.Thread(target=loop, daemon=True)
    harness_cpu = time.process_time()
    started = time.perf_counter()
    thread.start()
    proc = subprocess.run(
        argv,
        cwd=str(TREE),
        input=json.dumps(job),
        text=True,
        capture_output=True,
    )
    stop.set()
    thread.join(timeout=2)
    wall = time.perf_counter() - started
    harness_cpu = time.process_time() - harness_cpu
    line = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    try:
        body = json.loads(line) if line else {"returned": False, "error": "no-json"}
    except json.JSONDecodeError:
        body = {"returned": False, "error": "no-json"}
    gpu_seconds = sum(util / 100.0 * dt for util, dt, _name in samples)
    # Attribute GPU samples to the task named in the status file at sample time.
    per_task_gpu: dict[str, float] = {}
    for util, dt, name in samples:
        if not name:
            continue
        per_task_gpu[name] = per_task_gpu.get(name, 0.0) + util / 100.0 * dt
    for row in body.get("per_task") or []:
        row["gpu_seconds"] = float(per_task_gpu.get(str(row.get("task") or ""), 0.0))
    # The parent's own CPU is the launch and the sampler. The worker reports the scoring CPU.
    body["gpu_seconds"] = gpu_seconds
    body["gpu_minutes"] = gpu_seconds / 60.0
    body["wall_s"] = wall
    body["parent_cpu_s"] = harness_cpu
    body["returncode"] = proc.returncode
    body["gpu_index"] = gpu["index"]
    body["samples"] = len(samples)
    body["max_util"] = max((util for util, _dt, _name in samples), default=0.0)
    if not body.get("returned"):
        body["worker_error"] = str(body.get("error") or "failed")
    text = json.dumps(body, indent=2) + "\n"
    secret = Path("/share/timotheethibault-local/l0l1/.env")
    if secret.exists():
        for raw in secret.read_text(encoding="utf-8").splitlines():
            if raw.startswith("DASHSCOPE_API_KEY="):
                key = raw.split("=", 1)[1].strip().strip('"').strip("'")
                if key and key in text:
                    raise SystemExit("refusing to write a result that contains the API key")
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "result.json").write_text(text, encoding="utf-8")
    print(
        "eval5 "
        f"returned={body.get('returned')} tasks={body.get('tasks')} "
        f"gpu_s={gpu_seconds:.4f} gpu_min={body['gpu_minutes']:.6f} "
        f"cpu_s={float(body.get('cpu_core_seconds') or 0):.4f} "
        f"harness_cpu_s={float(body.get('harness_cpu_s') or 0):.4f} "
        f"wall_s={wall:.2f} rc={proc.returncode}",
        flush=True,
    )
    for row in body.get("per_task") or []:
        print(
            "eval5_task "
            f"task={row.get('task')} scored={row.get('scored')} "
            f"wall_s={float(row.get('wall_s') or 0):.4f} "
            f"cpu_s={float(row.get('cpu_core_seconds') or 0):.4f} "
            f"gpu_s={float(row.get('gpu_seconds') or 0):.4f} "
            f"error={row.get('error') or ''}",
            flush=True,
        )
    return 0 if body.get("returned") else 1


def main() -> int:
    if "--worker" in sys.argv:
        return worker()
    return parent()


if __name__ == "__main__":
    raise SystemExit(main())
