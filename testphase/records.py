"""The registry `analysis/` reads (`python -m analysis --registry <root>/analysis_registry`).

Three record kinds, in the schema of `analysis/study.py: load_study` (and `analysis/synthetic.py`):
- "framework": every framework of every run of the active folds, with its checkpoint scores on
  T_train and T_eval from the search (the analysis re-derives hand-over, election and RQ4 points
  from them; the freeze checked it gets the search's answers);
- "checkpoint": per test-phase L1 run (framework, task, seed) and checkpoint c, the model selected
  on D1_sel, with s on D1_score and on D0; for L1*(r) on T_test, also every other model of the
  last checkpoint's set, with e(m; after) for RQ2 (a);
- "reference": GBM per task, s on D1_score and on D0.
HW-1 goes to a separate registry with the "checkpoint" schema (arm "hw1"): `analysis/` has no
reader for it yet, and an unknown kind would stop `load_study`.
"""

from __future__ import annotations

from harness.scoring import FAILURE_S
from testphase.config import E_FAIL
from testphase.util import sha256_text


def e_after(score_res: dict | None, d0_res: dict | None) -> float:
    """e(m; after): MASE pooled over D1_score and D0 (methodology B.5, RQ2 (a)). E_FAIL when the
    model's output is invalid on either window."""
    if not score_res or not d0_res:
        return E_FAIL
    if score_res.get("mae_sum") is None or d0_res.get("mae_sum") is None or not d0_res.get("scale"):
        return E_FAIL
    count = int(score_res.get("mae_count") or 0) + int(d0_res.get("mae_count") or 0)
    if count <= 0:
        return E_FAIL
    return (float(score_res["mae_sum"]) + float(d0_res["mae_sum"])) / count / float(d0_res["scale"])


def _s_d0(d0_res: dict | None) -> float | None:
    """None when D0 output is invalid: the analysis scores a missing value as a failure."""
    if not d0_res or not d0_res.get("valid"):
        return None
    return float(d0_res["s_d0"])


def framework_record(run, row: dict, n_e: int, outer_completed: int) -> tuple[dict, dict]:
    fields = {"run": run.run_id, "step": row["outer_iteration"], "framework": row["name"],
              "framework_hash": row["framework_hash"], "task": "-", "bank": "framework", "seed": 0,
              "checkpoint": 0, "t_c": 0, "model": "framework", "iteration_built": 0, "parent": ""}
    payload = {"kind": "framework", "arm": run.arm, "fold": run.fold, "run_index": run.run_index,
               "outer_iteration": row["outer_iteration"], "position": row["position"], "cost": 0.0,
               "framework_py": row["framework_py"], "prompts": row["prompts"],
               "train_scores": row["train_scores"], "eval_scores": row["eval_scores"],
               "n_e": n_e, "outer_completed": outer_completed}
    return fields, payload


def checkpoint_records(doc: dict, d0_by_sha: dict[str, dict], *, arm: str | None = None,
                       run: str | None = None) -> list[tuple[dict, dict]]:
    """Records of one test-phase unit. `d0_by_sha[code sha]` is the D0 result of that model."""
    unit = doc["unit"]
    sc = doc["scores"]
    codes = {}
    for idx, item in enumerate(doc["l1"].get("iterations") or [], start=1):
        if item.get("check") == "pass" and str(item.get("code") or "").strip():
            codes[int(item.get("iteration") or idx)] = sha256_text(str(item["code"]))
    base = {"run": run or unit["run_id"], "step": unit["iteration"], "framework": unit["name"],
            "framework_hash": unit["framework_hash"], "task": unit["task"], "bank": unit["role"],
            "seed": unit["seed"], "parent": unit["framework_hash"]}
    common = {"kind": "checkpoint", "arm": arm or unit["arm"], "fold": unit["fold"],
              "run_index": unit["run_index"], "estimator_classes": []}
    out = []
    indices = sc["checkpoint_indices"] or [0]
    chosen_list = sc["selected_iterations"]
    for c, (tc, chosen) in enumerate(zip(indices, chosen_list), start=1):
        if chosen is None:
            fields = dict(base, checkpoint=c, t_c=int(tc), model="selected", iteration_built=0)
            payload = dict(common, failed=True, selected=True, s_d0=None, s_d1_score=None, e_after=None,
                           selected_model=None, code_sha256=None)
            out.append((fields, payload))
            continue
        sha = codes[int(chosen)]
        score_res = doc["score_results"][sha]
        d0_res = d0_by_sha.get(sha)
        fields = dict(base, checkpoint=c, t_c=int(tc), model="selected", iteration_built=int(chosen))
        payload = dict(common, failed=not score_res.get("checks_passed", False), selected=True,
                       s_d0=_s_d0(d0_res), s_d1_score=float(score_res["s_score"]),
                       e_after=e_after(score_res, d0_res), selected_model=f"it{int(chosen):02d}", code_sha256=sha)
        out.append((fields, payload))
    if unit.get("rq2") and chosen_list and chosen_list[-1] is not None:
        c_last, tc_last, chosen_last = len(indices), int(indices[-1]), int(chosen_list[-1])
        for it, sha in sorted(codes.items()):
            if it == chosen_last or it > tc_last:
                continue
            score_res = doc["score_results"][sha]
            d0_res = d0_by_sha.get(sha)
            fields = dict(base, checkpoint=c_last, t_c=tc_last, model=f"it{it:02d}", iteration_built=it)
            payload = dict(common, failed=not score_res.get("checks_passed", False), selected=False,
                           s_d0=_s_d0(d0_res), s_d1_score=float(score_res["s_score"]),
                           e_after=e_after(score_res, d0_res), selected_model=f"it{it:02d}", code_sha256=sha)
            out.append((fields, payload))
    return out


def d0_codes(doc: dict) -> dict[str, str]:
    """sha -> code of every model of this unit that the D0 batch scores: the model selected at
    each checkpoint, and for RQ2 units every model of the last checkpoint's set."""
    sc = doc["scores"]
    codes = {}
    for idx, item in enumerate(doc["l1"].get("iterations") or [], start=1):
        if item.get("check") == "pass" and str(item.get("code") or "").strip():
            codes[int(item.get("iteration") or idx)] = str(item["code"])
    wanted = {int(c) for c in sc["selected_iterations"] if c is not None}
    if doc["unit"].get("rq2") and sc["checkpoint_indices"]:
        wanted |= {it for it in codes if it <= int(sc["checkpoint_indices"][-1])}
    return {sha256_text(codes[it]): codes[it] for it in sorted(wanted)}


def reference_record(task: str, gbm_doc: dict, d0_res: dict | None) -> tuple[dict, dict]:
    fields = {"run": "reference", "step": 0, "framework": "gbm", "framework_hash": "0" * 64, "task": task,
              "bank": "T_test", "seed": 0, "checkpoint": 1, "t_c": 1, "model": "gbm", "iteration_built": 1,
              "parent": ""}
    score = gbm_doc["score"]
    s_score = float(score["s_score"]) if score.get("checks_passed") else FAILURE_S
    s_d0 = float(d0_res["s_d0"]) if (d0_res and d0_res.get("valid") and score.get("checks_passed")) else FAILURE_S
    payload = {"kind": "reference", "s_d0": s_d0, "s_d1_score": s_score, "grid_point": gbm_doc["chosen"],
               "checks_passed": bool(score.get("checks_passed"))}
    return fields, payload


def hw1_records(task: str, fold: int, hw1_doc: dict, d0_by_model: dict[str, dict], seeds) -> list[tuple[dict, dict]]:
    """HW-1 in the checkpoint schema, repeated under each of its seeds (see references.py)."""
    from testphase.runner import model_key

    by_name = {c["name"]: c for c in hw1_doc["candidates"]}
    out = []
    for seed in seeds:
        for c, (tc, name) in enumerate(zip(hw1_doc["checkpoints"], hw1_doc["selected"]), start=1):
            cand = by_name[name]
            score_res = hw1_doc["scores"][name]
            d0_res = d0_by_model.get(model_key(cand["model"]))
            fields = {"run": "hw1", "step": 0, "framework": "hw1", "framework_hash": "0" * 64, "task": task,
                      "bank": "T_test", "seed": int(seed), "checkpoint": c, "t_c": int(tc), "model": "selected",
                      "iteration_built": int(cand["iteration"]), "parent": ""}
            payload = {"kind": "checkpoint", "arm": "hw1", "fold": fold, "run_index": 0,
                       "failed": not score_res.get("checks_passed", False), "selected": True,
                       "s_d0": _s_d0(d0_res), "s_d1_score": float(score_res["s_score"]),
                       "e_after": e_after(score_res, d0_res), "estimator_classes": [], "selected_model": name}
            out.append((fields, payload))
    return out
