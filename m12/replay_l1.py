"""Replay failed M9 L1 units under harness v1 (as run) and v2 (interface faults fixed).

Purpose (22 Dec 2026): measure how much of the M9 L1 failure rate comes from the harness
interface rather than from the model. The failing code of the search was never saved, so the
replay saves it (`record_failed_code`).

* Reads the search root (`$ROOT/m9-runs`) only: L1 records to pick units, and the framework
  folders, checked against their hash. Writes nothing there.
* Writes only under --out, which must be a new folder outside the search root.
* Loads T_train and T_eval of the needed folds, like the search. Never T_test, never D0.
* Scores nothing: the measure is the share of runs with at least one model that passes the
  check (L1 `status`), plus the error labels and the failing code.

Usage on the server, from the repo checkout:
    python -m m12.replay_l1 --search-root $ROOT/m9-runs --out $ROOT/m12-replay --plan-only
    python -m m12.replay_l1 --search-root $ROOT/m9-runs --out $ROOT/m12-replay --execute
    python -m m12.replay_l1 --out $ROOT/m12-replay --summary
"""

from __future__ import annotations

import argparse
import json
import random
import threading
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from agents.frameworks import directory_hash
from experiment.search import (InfraError, PinnedModelError, atomic_write_json,
                               l1_infra_failure, now_utc, read_json)
from experiment.config import LLM_TOKEN_CAP

# D1 has missing values on these tasks (measured 22 Dec on eva3: FLUNET 51 %, IRCEL 4.5 %,
# GIOS 1.8 %, RIVM 1.7 %, XVPCA 1.5 %).
GAPPY = frozenset({"FLUNET", "GIOS", "IRCEL", "RIVM", "XVPCA"})
ARMS = ("l0", "no_feedback", "independent")
VERSIONS = ("v1", "v2")


def parse_run_id(run_id: str) -> tuple[int, str]:
    """m9-f1-no_feedback-r3 -> (1, "no_feedback")."""
    parts = run_id.split("-")
    if len(parts) < 4 or not parts[1].startswith("f"):
        raise ValueError(f"not a search run id: {run_id}")
    return int(parts[1][1:]), "-".join(parts[2:-1])


def failed_units(search_root: Path) -> list[dict]:
    """Every L1 record of the search whose run produced no valid model."""
    out = []
    for path in sorted(search_root.glob("runs/*/l1/*/*/*.json")):
        rel = path.relative_to(search_root / "runs")
        run_id, _l1, bank, fw_dir = rel.parts[:4]
        doc = read_json(path)
        if (doc.get("l1") or {}).get("status") == "pass":
            continue
        fold, arm = parse_run_id(run_id)
        out.append({
            "run_id": run_id, "fold": fold, "arm": arm, "bank": bank,
            "framework": doc["framework"], "framework_hash": doc["framework_hash"],
            "framework_dir": f"runs/{run_id}/frameworks/{doc['framework']}",
            "task": doc["task"], "seed": int(doc["seed"]),
            "t_1": int((doc.get("l1") or {}).get("t_1") or 0),
            "record": str(rel),
            "group": "gappy" if doc["task"] in GAPPY else "clean",
        })
    return out


def pick(units: list[dict], n_gappy: int, n_clean: int, seed: int) -> list[dict]:
    """A stratified sample: per group, arms in turn, each arm's units shuffled with `seed`."""
    rng = random.Random(seed)
    chosen = []
    for group, n in (("gappy", n_gappy), ("clean", n_clean)):
        pools = {arm: [u for u in units if u["group"] == group and u["arm"] == arm] for arm in ARMS}
        for pool in pools.values():
            rng.shuffle(pool)
        taken = 0
        while taken < n and any(pools.values()):
            for arm in ARMS:
                if taken < n and pools[arm]:
                    chosen.append(pools[arm].pop())
                    taken += 1
    for i, unit in enumerate(chosen):
        unit["unit"] = f"u{i:03d}"
    return chosen


def check_out(search_root: Path, out: Path) -> None:
    s, o = search_root.resolve(), out.resolve()
    if o == s or s in o.parents or o in s.parents:
        raise SystemExit("--out must be a separate folder, outside the search root")


def plan(search_root: Path, out: Path, n_gappy: int, n_clean: int, seed: int) -> dict:
    check_out(search_root, out)
    if (out / "plan.json").exists():
        return read_json(out / "plan.json")
    units = pick(failed_units(search_root), n_gappy, n_clean, seed)
    for unit in units:
        folder = search_root / unit["framework_dir"]
        if directory_hash(folder) != unit["framework_hash"]:
            raise SystemExit(f"framework hash drifted: {folder}")
    doc = {"created_utc": now_utc(), "search_root": str(search_root), "seed": seed,
           "n_gappy": n_gappy, "n_clean": n_clean, "versions": list(VERSIONS), "units": units}
    out.mkdir(parents=True, exist_ok=True)
    atomic_write_json(out / "plan.json", doc)
    return doc


def request_for(unit: dict, version: str, search_root: Path, out: Path) -> dict:
    folder = search_root / unit["framework_dir"]
    return {
        "fold": unit["fold"], "bank": unit["bank"], "run_id": f"m12-replay-{unit['unit']}-{version}",
        "arm": unit["arm"], "task": unit["task"], "seed": unit["seed"],
        "framework": unit["framework"], "framework_hash": unit["framework_hash"],
        "framework_py": (folder / "framework.py").read_text(encoding="utf-8"),
        "prompts": (folder / "prompts.md").read_text(encoding="utf-8"),
        "t_1": unit["t_1"], "token_cap": LLM_TOKEN_CAP, "record_iteration_code": True,
        "work_dir": str(out / "work" / f"{unit['unit']}-{version}"),
        "unit_tag": f"rp{unit['unit']}{version}",
    }


def with_flags(templates: dict, *, harness_v2: bool) -> dict:
    """The templates with the L1 job flags set: harness_v2, and record_failed_code always.

    `ServerBackend.run_l1` starts every L1 job from `agent_job_base[task]`, so flags set there
    reach `smoke.agent_entry` without a change to the search code. The originals are not touched.
    """
    import copy

    out: dict = {}
    for fold, banks in templates.items():
        out[fold] = {}
        for bank, tmpl in banks.items():
            clone = copy.copy(tmpl)
            clone.agent_job_base = {task: dict(base, harness_v2=harness_v2, record_failed_code=True)
                                    for task, base in tmpl.agent_job_base.items()}
            out[fold][bank] = clone
    return out


def execute(doc: dict, out: Path, backends: dict, parallel: int, retries: int = 2) -> None:
    """backends: {version: an object with run_l1(request)}, one per harness version."""
    search_root = Path(doc["search_root"])
    abort = threading.Event()
    jobs = [(u, v) for u in doc["units"] for v in doc["versions"]
            if not (out / "results" / v / f"{u['unit']}.json").exists()]

    def one(unit: dict, version: str) -> None:
        req = request_for(unit, version, search_root, out)
        for attempt in range(retries + 1):
            if abort.is_set():
                return
            res = backends[version].run_l1(req)
            reason = l1_infra_failure(res)
            if reason is None:
                atomic_write_json(out / "results" / version / f"{unit['unit']}.json",
                                  {"unit": unit, "version": version, "finished_utc": now_utc(), "l1": res})
                return
        raise InfraError(f"{unit['unit']} {version}: {reason}")

    with ThreadPoolExecutor(max_workers=parallel) as pool:
        futures = {pool.submit(one, u, v): (u["unit"], v) for u, v in jobs}
        errors = []
        for fut in as_completed(futures):
            try:
                fut.result()
            except PinnedModelError:
                abort.set()
                raise
            except Exception as exc:  # noqa: BLE001 - record and go on; a re-launch resumes
                errors.append(f"{futures[fut]}: {type(exc).__name__}: {exc}")
    if errors:
        atomic_write_json(out / "errors.json", errors)


def summarize(out: Path) -> dict:
    doc = read_json(out / "plan.json")
    table: dict[str, Counter] = defaultdict(Counter)
    labels: dict[str, Counter] = defaultdict(Counter)
    for version in doc["versions"]:
        for unit in doc["units"]:
            path = out / "results" / version / f"{unit['unit']}.json"
            key = f"{version} {unit['group']}"
            if not path.exists():
                table[key]["missing"] += 1
                continue
            l1 = read_json(path)["l1"]
            table[key]["n"] += 1
            table[key]["valid"] += int(l1.get("status") == "pass")
            table[key]["tokens"] += int(l1.get("tokens") or 0)
            table[f"{version} arm={unit['arm']}"]["n"] += 1
            table[f"{version} arm={unit['arm']}"]["valid"] += int(l1.get("status") == "pass")
            for item in l1.get("iterations") or []:
                if item.get("check") != "pass" and item.get("check_error") not in (None, "", "no_submit"):
                    labels[key][str(item["check_error"])] += 1
    rates = {k: {**v, "valid_rate": round(v["valid"] / v["n"], 3) if v.get("n") else None}
             for k, v in sorted(table.items())}
    report = {"rates": rates, "top_errors": {k: v.most_common(20) for k, v in sorted(labels.items())}}
    atomic_write_json(out / "summary.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--search-root", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--n-gappy", type=int, default=75)
    ap.add_argument("--n-clean", type=int, default=75)
    ap.add_argument("--seed", type=int, default=20261222)
    ap.add_argument("--parallel", type=int, default=35)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--plan-only", action="store_true")
    mode.add_argument("--execute", action="store_true")
    mode.add_argument("--summary", action="store_true")
    args = ap.parse_args(argv)
    if args.summary:
        print(json.dumps(summarize(args.out), indent=1))
        return 0
    if args.search_root is None:
        ap.error("--search-root is required")
    doc = plan(args.search_root, args.out, args.n_gappy, args.n_clean, args.seed)
    counts = Counter((u["group"], u["arm"]) for u in doc["units"])
    print(json.dumps({"units": len(doc["units"]), "by_group_arm": {f"{g}/{a}": n for (g, a), n in sorted(counts.items())},
                      "folds": sorted({u["fold"] for u in doc["units"]})}, indent=1))
    if args.plan_only:
        return 0
    from experiment.server import ServerBackend, load_templates

    folds = tuple(sorted({u["fold"] for u in doc["units"]}))
    templates, _public = load_templates(folds, args.out, None)
    backends = {v: ServerBackend(with_flags(templates, harness_v2=(v == "v2")), cpu_only=True)
                for v in doc["versions"]}
    try:
        execute(doc, args.out, backends, args.parallel)
    finally:
        for backend in backends.values():
            backend.close()
    print(json.dumps(summarize(args.out), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
