"""One tiny run of an arm.

Feedback and no-feedback share the loop. No-feedback drops every score from
the report and still shows the frameworks. Independent sampling draws a fresh
framework from the starting context, with no history and no scores, until the
paired L0 spend is reached on tokens, GPU-seconds, and CPU core-seconds.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from agents.costs import ResourceSpend, scores_need_a_combined_cost
from agents.frameworks import history_text
from agents.l0 import final_report_text, write_iteration
from agents.l1 import FIT_TIMEOUT_S, ToolSession, _series_payload, _window_payload
from agents.llm import GatewayClient
from agents.modelproc import CheckTimeout, run_as_agent
from agents.report import agent_visible_report, contains_score, feedback_report, hash_text, strip_scores
from agents.sandbox import run_tool_process
from harness.budget import RunBudget
from harness.checkpoints import checkpoint_iterations
from harness.referee import empty_run_checkpoint_scores
from harness.registry import Registry
from harness.scoring import FAILURE_S
from harness.selection import Candidate, elect, handover, j_sel, overfit_gap, selection_gap

TOKEN_CAP = 2_000_000
GPU_CAP = 10_000.0
CPU_CAP = 10_000.0
N_E = 2


@dataclass(frozen=True)
class ArmSpec:
    name: str
    show_scores: bool
    show_history: bool
    fresh_until_cost: bool


L0_ARM = ArmSpec("l0", True, True, False)
NO_FEEDBACK = ArmSpec("no_feedback", False, True, False)
INDEPENDENT = ArmSpec("independent", False, False, True)


def run_arm(
    spec: ArmSpec,
    *,
    client: GatewayClient,
    task: dict,
    built: dict,
    repo: Path,
    run_root: Path,
    python: str,
    gpu_index: int,
    seed: int,
    paired: ResourceSpend | None = None,
) -> dict:
    arm_dir = run_root / spec.name
    framework_dir = arm_dir / "frameworks"
    framework_dir.mkdir(parents=True, exist_ok=True)
    registry = Registry(arm_dir / "registry")
    spend = ResourceSpend()
    scored: list[dict] = []
    batch = 0

    def one_batch(n: int) -> None:
        nonlocal batch
        batch += 1
        history, report = arm_context(spec, scored)
        rows, tokens = write_iteration(
            client,
            task,
            framework_dir,
            n=n,
            seed=seed + client.calls,
            history=history,
            report=report,
        )
        spend.tokens += tokens
        for position, row in enumerate(rows):
            scored.append(
                _execute_framework(
                    row,
                    batch=batch,
                    position=position,
                    spec=spec,
                    client=client,
                    task=task,
                    built=built,
                    repo=repo,
                    arm_dir=arm_dir,
                    python=python,
                    gpu_index=gpu_index,
                    registry=registry,
                    spend=spend,
                    seed=seed,
                )
            )

    if spec.fresh_until_cost:
        if paired is None:
            raise ValueError("independent sampling needs the paired L0 spend")
        one_batch(2)
        while not spend.covers(paired) and client.calls < client.call_cap - 1:
            one_batch(1)
    else:
        one_batch(2)

    visible = agent_visible_report(feedback_report(scored), show_scores=spec.show_scores)
    if spec.fresh_until_cost:
        prompt_report = "T_train only. No earlier framework and no score.\n"
    else:
        prompt_report = visible
    final_text, final_tokens = final_report_text(client, task, prompt_report, seed + client.calls)
    spend.tokens += final_tokens
    if not spec.show_scores:
        final_text = strip_scores(final_text)
        visible = strip_scores(visible)
        if contains_score(visible) or contains_score(final_text):
            raise RuntimeError("the agent report still has a score")
    (arm_dir / "agent_report.txt").write_text(visible, encoding="utf-8")
    (arm_dir / "final_report.txt").write_text(final_text, encoding="utf-8")
    final_hash = hash_text(final_text)
    (arm_dir / "final_report.sha256").write_text(final_hash + "\n", encoding="utf-8")
    (arm_dir / "harness_scores.json").write_text(
        json.dumps(
            [
                {
                    "name": row["name"],
                    "j_sel": row["j_sel"],
                    "overfit_gap": row["overfit_gap"],
                    "selection_gap": row["selection_gap"],
                }
                for row in scored
            ]
        ),
        encoding="utf-8",
    )

    tie = scores_need_a_combined_cost([row["j_sel"] for row in scored])
    # A tie within 1e-6 does not fold the three resources into Candidate.cost.
    # Equal costs fall through to iteration, then position in the iteration.
    candidates = [
        Candidate(
            id=row["name"],
            score=row["j_sel"],
            cost=0.0,
            iteration=row["iteration"],
            position=row["position"],
        )
        for row in scored
    ]
    handed = handover(candidates, min(N_E, len(candidates)))
    elected = elect(handed).id
    ranked = True

    readback = _read_back(repo, arm_dir / "registry", client.run_id, task, seed, scored)
    summary = {
        "arm": spec.name,
        "run_id": client.run_id,
        "task": task["task"],
        "llm_calls": client.calls,
        "spend": spend.as_dict(),
        "frameworks": [
            {"name": row["name"], "framework_hash": row["framework_hash"], "source": row["source"]}
            for row in scored
        ],
        "submits": [row["submit"] for row in scored],
        "tie": tie,
        "ranked": ranked,
        "elected": elected,
        "final_report_sha256": final_hash,
        "readback": readback,
        "cost_matched": spend.matched_against(paired) if paired is not None else None,
        "child_can_widen_affinity": scored[0]["child_can_widen_affinity"] if scored else None,
        "uid_drop": scored[0]["uid_drop"] if scored else None,
        "sandbox_uid": scored[0]["sandbox_uid"] if scored else None,
        "gpu_index": gpu_index,
    }
    (arm_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


def arm_context(spec: ArmSpec, scored: list[dict]) -> tuple[str | None, str | None]:
    """What the next L0 call is allowed to see.

    History is the framework directory. No-feedback gets that history and no
    score. Independent sampling gets neither history nor a score.
    """
    history = history_text(scored) if spec.show_history and scored else None
    report = None
    if scored and spec.show_scores:
        report = feedback_report(scored)
    elif scored and not spec.fresh_until_cost:
        report = strip_scores(feedback_report(scored))
    return history, report


def _execute_framework(
    row: dict,
    *,
    batch: int,
    position: int,
    spec: ArmSpec,
    client: GatewayClient,
    task: dict,
    built: dict,
    repo: Path,
    arm_dir: Path,
    python: str,
    gpu_index: int,
    registry: Registry,
    spend: ResourceSpend,
    seed: int,
) -> dict:
    payload = _agent_payload(task, built)
    session = ToolSession(payload, built["series"], built["eval_window"], task["H"])
    budget = RunBudget(TOKEN_CAP, GPU_CAP, CPU_CAP)
    safe_arm = "".join(ch if ch.isalnum() else "-" for ch in spec.name).strip("-")
    safe = "".join(ch if ch.isalnum() else "-" for ch in row["name"]).strip("-") or "fw"
    unit = f"l0l1-{safe_arm}-{batch}-{safe}"[:64]
    sandbox = run_tool_process(
        session,
        repo=repo,
        python=python,
        unit=unit,
        gpu_index=gpu_index,
        budget=budget,
    )
    spend.gpu_seconds += budget.gpu_seconds
    spend.cpu_core_seconds += budget.cpu.core_seconds
    _save_framework_record(registry, client.run_id, task, row, seed)
    submit = "fail"
    code = None
    if session.submitted and session.submitted[-1]["status"] == "pass":
        submit = "pass"
        code = session.submitted[-1]["code"]
    checkpoint_scores, s_eval, s_sel, stored = _checkpoint_scores(
        code,
        session,
        built,
        task,
        budget,
        registry,
        client.run_id,
        row,
        seed,
        python=python,
    )
    if not stored:
        submit = "fail"
    value = j_sel({(task["task"], seed): checkpoint_scores})
    return {
        **row,
        "submit": submit,
        "j_sel": value,
        "overfit_gap": overfit_gap(s_eval, checkpoint_scores[-1]),
        "selection_gap": selection_gap(s_sel, checkpoint_scores[-1]),
        "iteration": batch,
        "position": position,
        "checkpoint_count": len(checkpoint_scores),
        "child_can_widen_affinity": sandbox["child_can_widen_affinity"],
        "uid_drop": sandbox["uid_drop"],
        "sandbox_uid": sandbox["sandbox_uid"],
        "tool_calls": sandbox["calls"],
        "stored": stored,
    }


def _checkpoint_scores(code, session, built, task, budget, registry, run_id, row, seed, *, python):
    if session.calls == 0 or code is None:
        if session.calls == 0:
            if checkpoint_iterations(0):
                raise RuntimeError("checkpoint_iterations(0) stays empty")
            scores = empty_run_checkpoint_scores(0)
        else:
            if not checkpoint_iterations(1):
                raise RuntimeError("a completed iteration has a checkpoint index")
            scores = [FAILURE_S]
        return scores, FAILURE_S, FAILURE_S, False
    model_id = f"{row['name']}-submitted"
    if not budget.save(model_id):
        return [FAILURE_S], FAILURE_S, FAILURE_S, False
    registry.save_model(
        _fields(run_id, task, row, seed, model="submitted", checkpoint=1, t_c=1, iteration_built=1),
        {"code": code, "m": task["m"], "kind": "fit_predict"},
    )
    with budget.uncharged():
        scored_model = _score_in_agent(code, built, task, python)
    points = checkpoint_iterations(1)
    if points != [1]:
        raise RuntimeError("one completed iteration has checkpoint 1")
    return [scored_model["s_score"]], scored_model["s_eval"], scored_model["s_sel"], True


def _score_in_agent(code: str, built: dict, task: dict, python: str) -> dict:
    """Reload the submitted source in the agent process and score it there."""
    job = {
        "op": "score",
        "code": code,
        "series": _series_payload(built["series"]),
        "eval_window": _window_payload(built["eval_window"]),
        "sel_window": _window_payload(built["sel_window"]),
        "score_window": _window_payload(built["score_window"]),
        "horizon": task["H"],
        "train_end": built["train_end"],
        "task": {"m": task["m"], "frequency": task["frequency"]},
    }
    try:
        result = run_as_agent(job, timeout=FIT_TIMEOUT_S, preferred_python=python)
    except CheckTimeout:
        return {"s_score": FAILURE_S, "s_eval": FAILURE_S, "s_sel": FAILURE_S}
    return result


def _save_framework_record(registry: Registry, run_id: str, task: dict, row: dict, seed: int) -> None:
    folder = Path(row["path"])
    files = {
        name: _sha(folder / name)
        for name in ("framework.py", "prompts.md", "config.yaml")
    }
    registry.save_model(
        _fields(run_id, task, row, seed, model="framework", checkpoint=0, t_c=0, iteration_built=0),
        {"directory_hash": row["framework_hash"], "files": files, "kind": "framework"},
    )


def _fields(run_id, task, row, seed, *, model, checkpoint, t_c, iteration_built) -> dict:
    return {
        "run": run_id,
        "step": 1,
        "framework": row["name"],
        "framework_hash": row["framework_hash"],
        "task": task["task"],
        "bank": "T_train",
        "seed": seed,
        "checkpoint": checkpoint,
        "t_c": t_c,
        "model": model,
        "iteration_built": iteration_built,
        "parent": "",
    }


def _sha(path: Path) -> str:
    import hashlib

    return hashlib.sha256(path.read_bytes()).hexdigest()


def _agent_payload(task: dict, built: dict) -> dict:
    from agents.taskview import agent_payload

    return agent_payload(task, built)


def _read_back(repo: Path, registry_dir: Path, run_id: str, task: dict, seed: int, scored: list[dict]) -> list[dict]:
    found = []
    for row in scored:
        if not row.get("stored"):
            continue
        request = _lookup_for(run_id, task, seed, row)
        child = subprocess.run(
            [
                __import__("sys").executable,
                "-m",
                "agents.readback",
                str(repo),
                str(registry_dir),
                str(_write_lookup(registry_dir, row, request)),
            ],
            cwd=str(repo),
            capture_output=True,
            text=True,
            check=False,
        )
        if child.returncode != 0 or not child.stdout.strip():
            found.append({"ok": False, "new_process": True, "framework": row["name"]})
            continue
        body = json.loads(child.stdout.strip().splitlines()[-1])
        body["new_process"] = True
        body["framework"] = row["name"]
        found.append(body)
    return found


def _lookup_for(run_id: str, task: dict, seed: int, row: dict) -> dict:
    model = {
        "run": run_id,
        "step": 1,
        "framework": row["name"],
        "task": task["task"],
        "seed": seed,
        "checkpoint": 1,
        "model": "submitted",
    }
    framework = dict(model)
    framework["checkpoint"] = 0
    framework["model"] = "framework"
    return {"horizon": task["H"], "model": model, "framework_record": framework}


def _write_lookup(registry_dir: Path, row: dict, request: dict) -> Path:
    path = registry_dir.parent / f"lookup-{row['name']}.json"
    path.write_text(json.dumps(request), encoding="utf-8")
    return path
