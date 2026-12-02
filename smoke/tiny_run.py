"""Tiny end-to-end run. framework.run executes as uid 999. I is not 10."""

from __future__ import annotations

import json
import os
import statistics
import subprocess
import threading
import time
from pathlib import Path

from agents.costs import ResourceSpend
from agents.frameworks import directory_hash
from agents.gpu import sample_utilization
from agents.l0 import final_report_text, write_iteration
from agents.l1 import load_submitted
from agents.llm import PINNED_MODEL, GatewayClient
from agents.modelproc import ARF_PYTHON
from agents.report import SCORE_LINE, feedback_report, hash_text, strip_scores
from smoke.account import ScopeAccount, agent_prefix, seen_agent
from harness.budget import LLM_PARALLELISM, LlmGate, RunBudget, user_scope_argv
from harness.checkpoints import checkpoint_iterations
from harness.referee import score_after_checks, score_window
from harness.registry import Registry
from harness.scoring import FAILURE_S
from harness.selection import Candidate, elect, handover, j_sel, overfit_gap, selection_gap
from smoke.bank import HeldTask

REPO = Path("/share/timotheethibault-local/l0l1/wt-m6")
SMOKE_TASKS = ("ARXIV", "ZENODO")
FOLD_TRAIN = ("ARXIV", "ENERGINET", "GIOS", "TREASURY", "ZENODO")
SEEDS = (101, 202, 303)
ARM_TOKEN_CAP = 45_000
L1_TOKEN_CAP = 20_000
OUTER_SAFETY = 4
HELD_OUT = __import__("re").compile(r"\b(T_eval|T_test|D0|D1_sel|D1_score)\b")
DECIMAL = __import__("re").compile(r"[-+]?(?:\d+\.\d+|\.\d+|\d+[eE][-+]?\d+)")


def _filter_report(text: str, *, drop_numbers: bool) -> str:
    kept = []
    for line in text.splitlines():
        if HELD_OUT.search(line):
            continue
        if drop_numbers and (DECIMAL.search(line) or SCORE_LINE.search(line)):
            continue
        kept.append(line)
    return "\n".join(kept) + ("\n" if kept else "")


def _job(task: HeldTask, framework_py: str, prompts: str, seed: int, run_id: str) -> dict:
    end = task.eval_last + 1
    window = task.windows["D1_eval"]
    if window.origins[0].index <= task.train_end:
        raise RuntimeError("eval origin is inside the training prefix")
    return {
        "framework_py": framework_py,
        "prompts": prompts,
        "seed": seed,
        "token_cap": L1_TOKEN_CAP,
        "run_id": run_id,
        "task_spec": task.spec,
        "train_n": task.train_end + 1,
        "eval_n": end,
        "horizon": task.horizon,
        "series_values": [None if value is None else float(value) for value in task.series.values[:end]],
        "series_timestamps": [stamp.isoformat() for stamp in task.series.timestamps[:end]],
        "eval_window": {
            "name": "D1_eval",
            "fit_end": window.fit_end,
            "origins": [{"index": origin.index, "scored": origin.scored} for origin in window.origins],
        },
    }


def _run_agent(job: dict, gpu_index: int, unit: str, timeout: float = 240) -> dict:
    budget = RunBudget(10**9, 10**9, 10**9)
    pair = sorted(os.sched_getaffinity(0))[:2]
    cpu_list = ",".join(str(cpu) for cpu in pair)
    inner = [
        *agent_prefix(),
        "env",
        f"PYTHONPATH={REPO}",
        "PYTHONUNBUFFERED=1",
        f"CUDA_VISIBLE_DEVICES={gpu_index}",
        ARF_PYTHON,
        "-m",
        "smoke.agent_entry",
    ]
    argv = user_scope_argv(["taskset", "-c", cpu_list, *inner])
    scope_at = argv.index("--scope")
    unique = f"{unit}-{time.time_ns() % 100000}"[:64]
    argv = argv[: scope_at + 1] + ["--unit", unique] + argv[scope_at + 1 :]
    proc = subprocess.Popen(
        argv,
        cwd=str(REPO),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    seen = {"uid": False}

    def watch() -> None:
        for _ in range(80):
            if seen_agent(proc.pid):
                seen["uid"] = True
                return
            time.sleep(0.1)

    watcher = threading.Thread(target=watch, daemon=True)
    account = ScopeAccount(budget, proc.pid, gpu_index, unique)
    account.start()
    watcher.start()
    started = time.perf_counter()
    try:
        stdout, _stderr = proc.communicate(json.dumps(job), timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, _stderr = proc.communicate()
        account.finish()
        return {
            "status": "fail",
            "code": "",
            "tokens": 0,
            "run_called": False,
            "error": "timeout",
            "cpu_core_seconds": budget.cpu.core_seconds,
            "gpu_seconds": budget.gpu_seconds,
            "wall_s": time.perf_counter() - started,
            "sandbox_uid": 999 if seen["uid"] else None,
        }
    finally:
        if account.cpu_thread.is_alive():
            account.finish()
    watcher.join(timeout=1)
    wall = time.perf_counter() - started
    line = stdout.strip().splitlines()[-1] if stdout.strip() else ""
    if not line:
        body = {"status": "fail", "code": "", "tokens": 0, "run_called": False, "error": "no-json"}
    else:
        body = json.loads(line)
    body["cpu_core_seconds"] = budget.cpu.core_seconds
    body["gpu_seconds"] = budget.gpu_seconds
    body["wall_s"] = wall
    body["sandbox_uid"] = 999 if seen["uid"] else None
    return body


def _score(code: str, task: HeldTask) -> dict:
    started = time.process_time()
    if not code:
        return {
            "s_score": FAILURE_S,
            "s_eval": FAILURE_S,
            "s_sel": FAILURE_S,
            "bit_identical": False,
            "harness_cpu_s": time.process_time() - started,
        }
    try:
        s_score, bit_identical = score_after_checks(
            load_submitted(code),
            load_submitted(code),
            task.series,
            task.windows["D1_sel"],
            task.windows["D1_score"],
            task.horizon,
            task.m,
            task.frequency,
            task.train_end,
        )
        s_eval = score_window(
            load_submitted(code),
            task.series,
            task.windows["D1_eval"],
            task.horizon,
            task.m,
            task.frequency,
            task.train_end,
        )
        s_sel = score_window(
            load_submitted(code),
            task.series,
            task.windows["D1_sel"],
            task.horizon,
            task.m,
            task.frequency,
            task.train_end,
        )
    except Exception:
        return {
            "s_score": FAILURE_S,
            "s_eval": FAILURE_S,
            "s_sel": FAILURE_S,
            "bit_identical": False,
            "harness_cpu_s": time.process_time() - started,
        }
    return {
        "s_score": s_score,
        "s_eval": s_eval,
        "s_sel": s_sel,
        "bit_identical": bit_identical,
        "harness_cpu_s": time.process_time() - started,
    }


def _save(registry: Registry, run_id: str, task: HeldTask, row: dict, seed: int, outer: int, scored: dict, code: str) -> dict:
    payload = {"code": code, "kind": "fit_predict"} if code else {"kind": "failure"}
    identity = registry.save_model(
        {
            "run": run_id,
            "step": outer,
            "framework": row["name"],
            "framework_hash": row["framework_hash"],
            "task": task.task,
            "bank": "T_train",
            "seed": seed,
            "checkpoint": 1,
            "t_c": 1,
            "model": "submitted",
            "iteration_built": 1,
            "parent": "",
            "bit_identical": scored["bit_identical"],
        },
        payload,
    )
    return {"hash": identity.content_hash, "checkpoint": 1}


def _save_framework(registry: Registry, run_id: str, task: HeldTask, row: dict, seed: int, outer: int) -> None:
    folder = Path(row["path"])
    registry.save_model(
        {
            "run": run_id,
            "step": outer,
            "framework": row["name"],
            "framework_hash": row["framework_hash"],
            "task": task.task,
            "bank": "T_train",
            "seed": seed,
            "checkpoint": 0,
            "t_c": 0,
            "model": "framework",
            "iteration_built": 0,
            "parent": "",
        },
        {
            "directory_hash": row["framework_hash"],
            "kind": "framework",
            "files": {
                name: __import__("hashlib").sha256((folder / name).read_bytes()).hexdigest()
                for name in ("framework.py", "prompts.md", "config.yaml")
            },
        },
    )


def _lookup(registry_dir: Path, request: dict, expected: str) -> dict:
    script = (
        "import json,sys\n"
        "from harness.registry import Registry\n"
        "reg = Registry(sys.argv[1])\n"
        "req = json.loads(sys.argv[2])\n"
        "ident = reg.get(**req)\n"
        "print(json.dumps({'ok': reg.verify(ident), 'hash': ident.content_hash}))\n"
    )
    proc = subprocess.run(
        [ARF_PYTHON, "-c", script, str(registry_dir), json.dumps(request)],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout.strip():
        return {"ok": False}
    body = json.loads(proc.stdout.strip().splitlines()[-1])
    body["matches"] = body.get("hash") == expected
    return body


def _framework_j(points: list[dict]) -> dict:
    grouped: dict[tuple[str, int], list[float]] = {}
    eval_last = {}
    sel_last = {}
    for point in points:
        grouped.setdefault((point["task"], point["seed"]), []).append(point["s_score"])
        eval_last[point["task"], point["seed"]] = point["s_eval"]
        sel_last[point["task"], point["seed"]] = point["s_sel"]
    value = j_sel(grouped)
    # Diagnostics at the only checkpoint, mean over the task-seed pairs.
    gaps_over = []
    gaps_sel = []
    for key, scores in grouped.items():
        gaps_over.append(overfit_gap(eval_last[key], scores[-1]))
        gaps_sel.append(selection_gap(sel_last[key], scores[-1]))
    return {
        "j_sel": value,
        "overfit_gap": sum(gaps_over) / len(gaps_over),
        "selection_gap": sum(gaps_sel) / len(gaps_sel),
        "checkpoint_count": len(next(iter(grouped.values()))),
    }


def _arm(
    name: str,
    *,
    show_scores: bool,
    show_history: bool,
    fresh_until_cost: bool,
    held: dict[str, HeldTask],
    run_root: Path,
    gpu_index: int,
    gate: LlmGate,
    paired: ResourceSpend | None,
) -> dict:
    arm_dir = run_root / name
    framework_dir = arm_dir / "frameworks"
    framework_dir.mkdir(parents=True, exist_ok=True)
    registry = Registry(arm_dir / "registry")
    client = GatewayClient(f"m6-{name}", call_cap=12, gate=gate)
    spec = held[SMOKE_TASKS[0]].spec
    spend = ResourceSpend()
    l1_rows: list[dict] = []
    frameworks: list[dict] = []
    points: dict[str, list[dict]] = {}
    outer = 0
    stop = None
    run_called = 0
    uid_ok = True

    def one_batch(n: int) -> None:
        nonlocal outer, stop, run_called, uid_ok
        if spend.tokens + 8_000 > ARM_TOKEN_CAP and not fresh_until_cost:
            return
        outer_next = outer + 1
        if outer_next > OUTER_SAFETY:
            return
        history = None
        report = None
        if frameworks and show_history:
            from agents.frameworks import history_text

            history = history_text(frameworks)
        if frameworks and show_scores:
            report = _visible(frameworks, points, drop_numbers=False)
        elif frameworks and not fresh_until_cost:
            report = _visible(frameworks, points, drop_numbers=True)
        rows, tokens = write_iteration(
            client,
            spec,
            framework_dir,
            n=n,
            seed=outer_next,
            history=history,
            report=report,
        )
        spend.tokens += tokens
        outer = outer_next
        for position, row in enumerate(rows):
            folder = Path(row["path"])
            if directory_hash(folder) != row["framework_hash"]:
                raise RuntimeError("framework hash drifted")
            code_text = (folder / "framework.py").read_text(encoding="utf-8")
            prompts = (folder / "prompts.md").read_text(encoding="utf-8")
            row["iteration"] = outer
            row["position"] = position
            frameworks.append(row)
            points[row["name"]] = []
            for task_name in SMOKE_TASKS:
                for seed in SEEDS:
                    if stop:
                        return
                    task = held[task_name]
                    unit = f"m6-{name}-{outer}-{position}-{task_name}-{seed}"[:64]
                    result = _run_agent(
                        _job(task, code_text, prompts, seed, client.run_id),
                        gpu_index,
                        unit,
                    )
                    if result.get("stop") == "missing_library":
                        stop = result
                        return
                    if result.get("stop") == "model_id":
                        stop = result
                        return
                    if result.get("run_called"):
                        run_called += 1
                    if result.get("sandbox_uid") != 999:
                        uid_ok = False
                    spend.tokens += int(result.get("tokens") or 0)
                    spend.gpu_seconds += float(result.get("gpu_seconds") or 0.0)
                    spend.cpu_core_seconds += float(result.get("cpu_core_seconds") or 0.0)
                    code = result.get("code") or ""
                    scored = _score(code, task)
                    _save_framework(registry, client.run_id, task, row, seed, outer)
                    saved = _save(registry, client.run_id, task, row, seed, outer, scored, code)
                    point = {
                        "task": task_name,
                        "seed": seed,
                        "s_score": scored["s_score"],
                        "s_eval": scored["s_eval"],
                        "s_sel": scored["s_sel"],
                        "checkpoint": saved["checkpoint"],
                        "hash": saved["hash"],
                        "step": outer,
                    }
                    points[row["name"]].append(point)
                    l1_rows.append(
                        {
                            "arm": name,
                            "framework": row["name"],
                            "task": task_name,
                            "seed": seed,
                            "step": outer,
                            "content_hash": saved["hash"],
                            "tokens": int(result.get("tokens") or 0),
                            "cpu_core_seconds": float(result.get("cpu_core_seconds") or 0.0),
                            "gpu_seconds": float(result.get("gpu_seconds") or 0.0),
                            "wall_s": float(result.get("wall_s") or 0.0),
                            "harness_cpu_s": scored["harness_cpu_s"],
                            "status": result.get("status"),
                            "run_called": bool(result.get("run_called")),
                            "run_l1_called": bool(result.get("run_l1_called")),
                            "model": (result.get("models") or [{}])[-1].get("model") if result.get("models") else result.get("model"),
                            "sandbox_uid": result.get("sandbox_uid"),
                        }
                    )

    if fresh_until_cost:
        if paired is None:
            raise ValueError("independent sampling needs the paired spend")
        one_batch(2)
        extra = 0
        while not spend.covers(paired) and extra < 3 and stop is None and client.calls < client.call_cap - 1:
            one_batch(1)
            extra += 1
    else:
        while outer < OUTER_SAFETY and stop is None and spend.tokens + 8_000 <= ARM_TOKEN_CAP:
            before = outer
            one_batch(2 if outer == 0 else 1)
            if outer == before or stop:
                break

    if stop:
        return {"arm": name, "stop": stop, "l1": l1_rows, "spend": spend.as_dict(), "outer": outer}

    summaries = []
    for row in frameworks:
        if not points[row["name"]]:
            continue
        summaries.append({"name": row["name"], "framework_hash": row["framework_hash"], **_framework_j(points[row["name"]])})
    visible = _filter_report(feedback_report(summaries) if summaries else "bank: T_train\n", drop_numbers=not show_scores)
    if fresh_until_cost:
        prompt_report = "T_train only. No earlier framework and no score.\n"
    else:
        prompt_report = visible
    final_text, final_tokens = final_report_text(client, spec, prompt_report, client.calls + 1)
    spend.tokens += final_tokens
    final_text = _filter_report(final_text, drop_numbers=not show_scores)
    if not show_scores:
        visible = strip_scores(visible)
        final_text = strip_scores(final_text)
        visible = _filter_report(visible, drop_numbers=True)
        final_text = _filter_report(final_text, drop_numbers=True)
    (arm_dir / "agent_report.txt").write_text(visible, encoding="utf-8")
    (arm_dir / "final_report.txt").write_text(final_text, encoding="utf-8")
    final_hash = hash_text(final_text)
    (arm_dir / "final_report.sha256").write_text(final_hash + "\n", encoding="utf-8")
    candidates = [
        Candidate(id=row["name"], score=row["j_sel"], cost=0.0, iteration=row["iteration"], position=row["position"])
        for row in summaries
    ]
    # summaries lost iteration. Rebuild from frameworks order.
    by_name = {row["name"]: row for row in summaries}
    candidates = []
    for row in frameworks:
        if row["name"] not in by_name:
            continue
        candidates.append(
            Candidate(
                id=row["name"],
                score=by_name[row["name"]]["j_sel"],
                cost=0.0,
                iteration=row["iteration"],
                position=row["position"],
            )
        )
    elected = None
    if candidates:
        elected = elect(handover(candidates, min(2, len(candidates)))).id
    lookups = []
    for row in l1_rows:
        request = {
            "run": client.run_id,
            "step": row["step"],
            "framework": row["framework"],
            "task": row["task"],
            "seed": row["seed"],
            "checkpoint": 1,
            "model": "submitted",
        }
        found = _lookup(arm_dir / "registry", request, row["content_hash"])
        framework_request = dict(request)
        framework_request["checkpoint"] = 0
        framework_request["model"] = "framework"
        framework = _lookup(arm_dir / "registry", framework_request, "")
        lookups.append(
            {
                "ok": bool(found.get("ok") and found.get("matches") and framework.get("ok")),
                "model_matches": bool(found.get("matches")),
                "framework_found": bool(framework.get("ok")),
                "task": row["task"],
                "seed": row["seed"],
                "framework": row["framework"],
            }
        )
    report_ok = HELD_OUT.search(visible) is None and HELD_OUT.search(final_text) is None
    if not show_scores:
        report_ok = report_ok and DECIMAL.search(visible) is None and DECIMAL.search(final_text) is None
        report_ok = report_ok and not SCORE_LINE.search(visible) and not SCORE_LINE.search(final_text)
    return {
        "arm": name,
        "run_id": client.run_id,
        "outer": outer,
        "outer_cap": ARM_TOKEN_CAP,
        "completed_fewer_than_5": outer < 5,
        "checkpoints": checkpoint_iterations(1),
        "spend": spend.as_dict(),
        "l1": l1_rows,
        "frameworks": [{"name": row["name"], "hash": row["framework_hash"]} for row in frameworks],
        "j_sel": [{key: row[key] for key in ("name", "j_sel", "checkpoint_count")} for row in summaries],
        "elected": elected,
        "final_report_sha256": final_hash,
        "report_pass": report_ok,
        "run_called": run_called,
        "uid_ok": uid_ok,
        "lookups": lookups,
        "cost_matched": spend.matched_against(paired) if paired is not None else None,
        "show_scores": show_scores,
    }


def _visible(frameworks: list[dict], points: dict[str, list[dict]], *, drop_numbers: bool) -> str:
    rows = []
    for row in frameworks:
        if not points.get(row["name"]):
            continue
        rows.append({"name": row["name"], "framework_hash": row["framework_hash"], **_framework_j(points[row["name"]])})
    return _filter_report(feedback_report(rows), drop_numbers=drop_numbers)


def measure_eval(code: str, tasks: list[HeldTask], gpu_index: int) -> dict:
    samples: list[tuple[float, float]] = []
    stop = threading.Event()

    def loop() -> None:
        previous = time.monotonic()
        while not stop.is_set():
            util = sample_utilization(gpu_index)
            now = time.monotonic()
            samples.append((util, now - previous))
            previous = now
            stop.wait(0.5)

    thread = threading.Thread(target=loop, daemon=True)
    cpu_start = time.process_time()
    thread.start()
    try:
        for task in tasks:
            _score(code, task)
    finally:
        stop.set()
        thread.join(timeout=2)
    gpu_seconds = sum(util / 100.0 * dt for util, dt in samples)
    return {
        "tasks": len(tasks),
        "gpu_seconds": gpu_seconds,
        "gpu_minutes": gpu_seconds / 60.0,
        "harness_cpu_s": time.process_time() - cpu_start,
        "samples": len(samples),
        "max_util": max((util for util, _dt in samples), default=0.0),
    }


def run_tiny(held: dict[str, HeldTask], gpu_index: int, run_root: Path) -> dict:
    run_root.mkdir(parents=True, exist_ok=True)
    gate = LlmGate(LLM_PARALLELISM)
    l0 = _arm(
        "l0",
        show_scores=True,
        show_history=True,
        fresh_until_cost=False,
        held=held,
        run_root=run_root,
        gpu_index=gpu_index,
        gate=gate,
        paired=None,
    )
    if l0.get("stop"):
        return {"stop": l0["stop"], "arms": [l0]}
    no_feedback = _arm(
        "no_feedback",
        show_scores=False,
        show_history=True,
        fresh_until_cost=False,
        held=held,
        run_root=run_root,
        gpu_index=gpu_index,
        gate=gate,
        paired=None,
    )
    if no_feedback.get("stop"):
        return {"stop": no_feedback["stop"], "arms": [l0, no_feedback]}
    paired = ResourceSpend(**l0["spend"])
    independent = _arm(
        "independent",
        show_scores=False,
        show_history=False,
        fresh_until_cost=True,
        held=held,
        run_root=run_root,
        gpu_index=gpu_index,
        gate=gate,
        paired=paired,
    )
    arms = [l0, no_feedback, independent]
    if independent.get("stop"):
        return {"stop": independent["stop"], "arms": arms}
    code = ""
    for row in l0["l1"]:
        if row["status"] == "pass":
            # The code is in the registry, not in the public row. Reload the first pass.
            code = _code_from_registry(run_root / "l0" / "registry", row)
            if code:
                break
    e_tasks = [held[name] for name in FOLD_TRAIN]
    e_smoke = [held[name] for name in SMOKE_TASKS]
    evaluation = measure_eval(code, e_tasks, gpu_index) if code else measure_eval("", e_tasks, gpu_index)
    evaluation_smoke = measure_eval(code, e_smoke, gpu_index) if code else {"gpu_minutes": 0.0, "harness_cpu_s": 0.0, "tasks": 2, "max_util": 0.0, "samples": 0, "gpu_seconds": 0.0}
    l1 = [row for arm in arms for row in arm["l1"]]
    return {
        "arms": [_public_arm(arm) for arm in arms],
        "l1": l1,
        "evaluation_5": evaluation,
        "evaluation_2": evaluation_smoke,
        "candidate_executed": bool(code),
    }


def _code_from_registry(registry_dir: Path, row: dict) -> str:
    registry = Registry(registry_dir)
    for identity in registry._records.values():
        if (
            identity.framework == row["framework"]
            and identity.task == row["task"]
            and identity.seed == row["seed"]
            and identity.model == "submitted"
        ):
            return str(registry._payloads[registry._key(identity)].get("code") or "")
    return ""


STORED_FRAMEWORKS = (
    Path("/share/timotheethibault-local/l0l1/m6-runs/tiny/l0/frameworks/adaptive_ensemble"),
    Path("/share/timotheethibault-local/l0l1/m6-runs/tiny/l0/frameworks/dynamic_blend"),
)


def run_stored(held: dict[str, HeldTask], gpu_index: int, run_root: Path) -> dict:
    """R = 1, the two stored frameworks, two tasks, S = 3. framework.run has to return."""
    run_root.mkdir(parents=True, exist_ok=True)
    arm_dir = run_root / "l0"
    arm_dir.mkdir(parents=True, exist_ok=True)
    registry = Registry(arm_dir / "registry")
    client = GatewayClient("m6-stored", call_cap=4, gate=LlmGate(LLM_PARALLELISM))
    frameworks = []
    for folder in STORED_FRAMEWORKS:
        code_text = (folder / "framework.py").read_text(encoding="utf-8")
        if "scipy" not in code_text or "sklearn" not in code_text or "lightgbm" not in code_text:
            raise RuntimeError("stored framework does not import the pinned libraries")
        frameworks.append(
            {
                "name": folder.name,
                "path": str(folder),
                "framework_hash": directory_hash(folder),
                "iteration": 1,
                "position": len(frameworks),
            }
        )
    l1_rows: list[dict] = []
    points: dict[str, list[dict]] = {row["name"]: [] for row in frameworks}
    run_called = 0
    for position, row in enumerate(frameworks):
        folder = Path(row["path"])
        code_text = (folder / "framework.py").read_text(encoding="utf-8")
        prompts = (folder / "prompts.md").read_text(encoding="utf-8")
        for task_name in SMOKE_TASKS:
            for seed in SEEDS:
                task = held[task_name]
                result = _run_agent(
                    _job(task, code_text, prompts, seed, client.run_id),
                    gpu_index,
                    f"m6s-{position}-{task_name}-{seed}",
                )
                if result.get("stop"):
                    print(
                        f"l1 {row['name']} {task_name} seed {seed} stop {result.get('stop')} {result.get('library') or result.get('error')}",
                        flush=True,
                    )
                    return {"stop": result, "l1": l1_rows, "outer": 1, "run_called": run_called}
                if not result.get("run_called"):
                    return {
                        "stop": {
                            "stop": "run_did_not_return",
                            "error": result.get("error"),
                            "framework": row["name"],
                            "task": task_name,
                            "seed": seed,
                        },
                        "l1": l1_rows,
                        "outer": 1,
                        "run_called": run_called,
                    }
                run_called += 1
                print(
                    f"l1 {row['name']} {task_name} seed {seed} status {result.get('status')} tokens {int(result.get('tokens') or 0)} gpu_s {float(result.get('gpu_seconds') or 0.0):.4f}",
                    flush=True,
                )
                code = result.get("code") or ""
                scored = _score(code, task)
                _save_framework(registry, client.run_id, task, row, seed, 1)
                saved = _save(registry, client.run_id, task, row, seed, 1, scored, code)
                points[row["name"]].append(
                    {
                        "task": task_name,
                        "seed": seed,
                        "s_score": scored["s_score"],
                        "s_eval": scored["s_eval"],
                        "s_sel": scored["s_sel"],
                    }
                )
                l1_rows.append(
                    {
                        "arm": "l0",
                        "framework": row["name"],
                        "task": task_name,
                        "seed": seed,
                        "step": 1,
                        "content_hash": saved["hash"],
                        "tokens": int(result.get("tokens") or 0),
                        "cpu_core_seconds": float(result.get("cpu_core_seconds") or 0.0),
                        "gpu_seconds": float(result.get("gpu_seconds") or 0.0),
                        "wall_s": float(result.get("wall_s") or 0.0),
                        "harness_cpu_s": scored["harness_cpu_s"],
                        "status": result.get("status"),
                        "run_called": True,
                        "run_l1_called": bool(result.get("run_l1_called")),
                        "sandbox_uid": result.get("sandbox_uid"),
                    }
                )
    summaries = []
    for row in frameworks:
        if points[row["name"]]:
            summaries.append(
                {"name": row["name"], "framework_hash": row["framework_hash"], **_framework_j(points[row["name"]])}
            )
    visible = _filter_report(feedback_report(summaries) if summaries else "bank: T_train\n", drop_numbers=False)
    spec = held[SMOKE_TASKS[0]].spec
    final_text, final_tokens = final_report_text(client, spec, visible, 1)
    final_text = _filter_report(final_text, drop_numbers=False)
    (arm_dir / "agent_report.txt").write_text(visible, encoding="utf-8")
    (arm_dir / "final_report.txt").write_text(final_text, encoding="utf-8")
    final_hash = hash_text(final_text)
    (arm_dir / "final_report.sha256").write_text(final_hash + "\n", encoding="utf-8")
    lookups = []
    for row in l1_rows:
        request = {
            "run": client.run_id,
            "step": row["step"],
            "framework": row["framework"],
            "task": row["task"],
            "seed": row["seed"],
            "checkpoint": 1,
            "model": "submitted",
        }
        found = _lookup(arm_dir / "registry", request, row["content_hash"])
        lookups.append(
            {
                "ok": bool(found.get("ok") and found.get("matches")),
                "model_matches": bool(found.get("matches")),
                "task": row["task"],
                "seed": row["seed"],
                "framework": row["framework"],
            }
        )
    report_ok = HELD_OUT.search(visible) is None and HELD_OUT.search(final_text) is None
    token_total = sum(row["tokens"] for row in l1_rows) + final_tokens
    one = next((row for row in l1_rows if row["run_called"]), None)
    pair = None
    if one:
        same = [
            row["gpu_seconds"]
            for row in l1_rows
            if row["framework"] == one["framework"] and row["seed"] == one["seed"]
        ]
        pair = sum(same)
    return {
        "run_id": client.run_id,
        "outer": 1,
        "outer_cap": ARM_TOKEN_CAP,
        "completed_fewer_than_5": True,
        "run_called": run_called,
        "uid_ok": all(row["sandbox_uid"] == 999 for row in l1_rows),
        "l1": l1_rows,
        "lookups": lookups,
        "lookup_ok": bool(lookups) and all(item["ok"] for item in lookups),
        "report_pass": report_ok and bool(final_hash),
        "final_report_sha256": final_hash,
        "final_tokens": final_tokens,
        "token_total": token_total,
        "tok_l1": None if one is None else one["tokens"],
        "gpu_seconds_two_tasks": pair,
        "frameworks": [row["name"] for row in frameworks],
    }


def _t1(folder: Path) -> int:
    for line in (folder / "config.yaml").read_text(encoding="utf-8").splitlines():
        if line.startswith("t_1:"):
            return int(line.split(":", 1)[1].strip())
    raise RuntimeError("the framework config has no t_1")


def run_inner_loop(held: dict[str, HeldTask], gpu_index: int, run_root: Path) -> dict:
    """One stored framework, one training task, one seed, its T_1, until framework.run returns.

    The 12-call smoke is not this run. A 1-task GPU time is not e.
    """
    run_root.mkdir(parents=True, exist_ok=True)
    folder = STORED_FRAMEWORKS[0]
    t_1 = _t1(folder)
    task_name = "ARXIV"
    seed = 101
    task = held[task_name]
    code_text = (folder / "framework.py").read_text(encoding="utf-8")
    prompts = (folder / "prompts.md").read_text(encoding="utf-8")
    job = _job(task, code_text, prompts, seed, "m6-inner")
    job["t_1"] = t_1
    # The planning cap is a guess. This measurement is not stopped by that guess.
    job["token_cap"] = 2_000_000
    result = _run_agent(job, gpu_index, "m6-inner", timeout=4 * 60 * 60)
    completed = int(result.get("iterations_completed") or 0)
    full = bool(
        result.get("run_called")
        and result.get("returned")
        and result.get("run_l1_called")
        and completed == t_1
        and result.get("stop") is None
        and result.get("error") is None
        and result.get("sandbox_uid") == 999
    )
    code = result.get("code") or ""
    scored = _score(code, task) if full else {"harness_cpu_s": 0.0}
    evaluation = None
    if full and code:
        evaluation = measure_eval(code, [held[name] for name in FOLD_TRAIN], gpu_index)
    iterations = []
    for row in result.get("iterations") or []:
        iterations.append(
            {
                "iteration": row.get("iteration"),
                "tokens": row.get("tokens"),
                "llm_calls": row.get("llm_calls"),
                "tool_calls": row.get("tool_calls"),
                "check": row.get("check"),
                "check_error": row.get("check_error"),
            }
        )
    return {
        "full": full,
        "framework": folder.name,
        "task": task_name,
        "seed": seed,
        "t_1": t_1,
        "iterations_completed": completed,
        "iterations": iterations,
        "llm_calls": result.get("llm_calls"),
        "tool_calls": result.get("tool_calls"),
        "tokens": int(result.get("tokens") or 0),
        "gpu_seconds": float(result.get("gpu_seconds") or 0.0),
        "cpu_core_seconds": float(result.get("cpu_core_seconds") or 0.0),
        "harness_cpu_s": float(scored.get("harness_cpu_s") or 0.0),
        "wall_s": float(result.get("wall_s") or 0.0),
        "status": result.get("status"),
        "stop": result.get("stop"),
        "error": result.get("error"),
        "sandbox_uid": result.get("sandbox_uid"),
        "model_saved": bool(code),
        "evaluation_5": None
        if evaluation is None
        else {
            "tasks": evaluation["tasks"],
            "gpu_seconds": evaluation["gpu_seconds"],
            "gpu_minutes": evaluation["gpu_minutes"],
            "harness_cpu_s": evaluation["harness_cpu_s"],
            "max_util": evaluation["max_util"],
            "samples": evaluation["samples"],
        },
    }


def _public_arm(arm: dict) -> dict:
    body = dict(arm)
    body.pop("l1", None)
    lookups = body.get("lookups") or []
    body["lookup_ok"] = bool(lookups) and all(item.get("ok") for item in lookups)
    body["lookup_count"] = len(lookups)
    # matches was compared to "" above. Recompute properly below if hash is present.
    return body


def main() -> int:
    """One full inner loop. Does not run the other smoke rows."""
    from agents.gpu import pick_free_gpu
    from smoke.bank import load_all

    out_dir = Path("/share/timotheethibault-local/l0l1/m6-runs/inner")
    gpu = pick_free_gpu()
    os.environ["CUDA_VISIBLE_DEVICES"] = str(gpu["index"])
    held, _public = load_all(out_dir / "hashcheck")
    body = run_inner_loop(held, gpu["index"], out_dir)
    body["gpu_index"] = gpu["index"]
    body["occupied"] = gpu["occupied_indexes"]
    text = json.dumps(body, indent=2) + "\n"
    secret_path = Path("/share/timotheethibault-local/l0l1/.env")
    if secret_path.exists():
        for line in secret_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("DASHSCOPE_API_KEY="):
                secret = line.split("=", 1)[1].strip().strip('"').strip("'")
                if secret and secret in text:
                    raise SystemExit("refusing to write a result that contains the API key")
    (out_dir / "result.json").write_text(text, encoding="utf-8")
    print(
        "inner "
        f"full={body['full']} framework={body['framework']} task={body['task']} "
        f"seed={body['seed']} t_1={body['t_1']} completed={body['iterations_completed']} "
        f"tokens={body['tokens']} gpu_s={body['gpu_seconds']:.4f} "
        f"cpu_s={body['cpu_core_seconds']:.4f} harness_cpu_s={body['harness_cpu_s']:.4f} "
        f"wall_s={body['wall_s']:.2f} model_saved={body['model_saved']} "
        f"uid={body['sandbox_uid']}",
        flush=True,
    )
    if body["evaluation_5"] is not None:
        ev = body["evaluation_5"]
        print(
            f"eval5 tasks={ev['tasks']} gpu_min={ev['gpu_minutes']:.6f} "
            f"harness_cpu_s={ev['harness_cpu_s']:.4f}",
            flush=True,
        )
    return 0 if body["full"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
