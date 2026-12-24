"""Export a finished (or running) M9 search root to one compact search.json for the site.

    python3 monitor/reader/export_m9.py --root <m9 run root> --out /tmp/search.json

Standard library only. It reads what experiment/runner.py and experiment/search.py write:
status.json, launch.lock.json, launch_args.jsonl, the *_summary.json, fold_<f>.done,
failures.jsonl, and per run run_meta.json, iterations/itNN.json and itNN.done.json,
search_done.json, election.json, result.json and l1/<bank>/<hash>-<name>/<task>-s<seed>.json.

What it emits is search data on T_train and T_eval only: J_sel per framework (D1_score on those
banks), the hand-over and the elected framework, counts, tokens and times. It never reads a
D0 score, a T_test record or anything of the test phase (m11). It refuses, and writes nothing,
when the root holds a path named like d0 or m11, or an L1 bank other than T_train and T_eval.
Server paths are not emitted; only the root's base name is.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = 1
BANKS = ("T_train", "T_eval")
PLANNED_L1_PER_RUN = 360  # (I·n + n_E) × S × 5 tasks at I = 5, n = 4, n_E = 4, S = 3
FORBIDDEN_TOKENS = {"d0", "m11", "t_test", "ttest", "testphase"}
L1_NAME = re.compile(r"^(?P<task>.+)-s(?P<seed>\d+)\.json$")
SUMMARY_NAMES = ("m9_summary.json", "g1_summary.json", "tiny_summary.json")
MAX_LISTED = 20


class ExportError(RuntimeError):
    pass


def _tokens(name: str) -> set[str]:
    low = name.lower()
    parts = set(re.split(r"[^a-z0-9_]+", low)) | set(re.split(r"[^a-z0-9]+", low))
    return {p for p in parts if p}


def check_root(root: Path) -> None:
    """Refuse a root that holds sealed or test-phase material anywhere under it."""
    if not root.is_dir():
        raise ExportError(f"{root} is not a directory")
    if not (root / "status.json").is_file() and not (root / "runs").is_dir():
        raise ExportError(f"{root} has neither status.json nor runs/: not a search root")
    for here, dirs, files in os.walk(root, followlinks=False):
        for name in list(dirs) + files:
            bad = _tokens(name) & FORBIDDEN_TOKENS
            if bad:
                rel = Path(here, name).relative_to(root)
                raise ExportError(f"refused: {rel} looks like {sorted(bad)[0]} material")
        rel_here = Path(here).relative_to(root).parts
        if len(rel_here) == 3 and rel_here[0] == "runs" and rel_here[2] == "l1":
            extra = sorted(set(dirs) - set(BANKS))
            if extra:
                raise ExportError(f"refused: runs/{rel_here[1]}/l1 has bank {extra[0]}, not T_train or T_eval")
        dirs[:] = [d for d in dirs if not Path(here, d).is_symlink()]


def _read(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _num(value, digits: int = 4):
    try:
        return round(float(value), digits)
    except (TypeError, ValueError):
        return None


def _parse_utc(text) -> datetime | None:
    if not isinstance(text, str):
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None


def _launch(root: Path) -> dict:
    out: dict = {}
    lock = _read(root / "launch.lock.json") or {}
    out["launch_hash"] = lock.get("launch_hash")
    out["test_plan_hash"] = (lock.get("body") or {}).get("test_plan_hash")
    out["git_commit"] = lock.get("git_commit")
    launches = []
    path = root / "launch_args.jsonl"
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                launches.append(json.loads(line))
            except ValueError:
                continue
    full = [row for row in launches if not row.get("gate_only")] or launches
    last = full[-1] if full else {}
    out["cpu_only"] = last.get("cpu_only")
    out["score_parallel"] = last.get("score_parallel")
    out["launches"] = len(launches)
    out["first_launch_utc"] = launches[0].get("utc") if launches else None
    out["last_launch_utc"] = last.get("utc")
    return out


def _summary(root: Path) -> dict | None:
    for name in SUMMARY_NAMES:
        doc = _read(root / name)
        if isinstance(doc, dict):
            keep = ("mode", "started_utc", "finished_utc", "abort_reason", "runs_planned", "runs_done",
                    "folds_done", "l1_runs_on_disk")
            return dict({k: doc.get(k) for k in keep}, file=name)
    return None


def _l1_files(run_dir: Path) -> list[Path]:
    files = []
    for bank in BANKS:
        base = run_dir / "l1" / bank
        if base.is_dir():
            files.extend(sorted(base.glob("*/*.json")))
    return files


def _expected_l1(run_dir: Path, frameworks: list[dict], meta: dict, election: dict | None) -> set[str]:
    seeds = meta.get("seeds") or []
    want = set()
    for fw in frameworks:
        folder = f"{str(fw.get('framework_hash', ''))[:16]}-{fw.get('name')}"
        for task in meta.get("t_train") or []:
            for seed in seeds:
                want.add(f"l1/T_train/{folder}/{task}-s{seed}.json")
    if election:
        by_name = {fw.get("name"): fw for fw in frameworks}
        for name in election.get("evaluated_on_t_eval") or []:
            fw = by_name.get(name, {})
            folder = f"{str(fw.get('framework_hash', ''))[:16]}-{name}"
            for task in meta.get("t_eval") or []:
                for seed in seeds:
                    want.add(f"l1/T_eval/{folder}/{task}-s{seed}.json")
    return want


def export_run(run_dir: Path, status: dict, failures: Counter) -> tuple[dict, dict]:
    meta = _read(run_dir / "run_meta.json") or {}
    result = _read(run_dir / "result.json") or {}
    election = _read(run_dir / "election.json")
    it_dir = run_dir / "iterations"
    iterations, frameworks, starts = [], [], []
    l0_tokens = 0
    step = 0
    while (it_dir / f"it{step + 1:02d}.json").is_file():
        step += 1
        it = _read(it_dir / f"it{step:02d}.json") or {}
        done = _read(it_dir / f"it{step:02d}.done.json") or {}
        l0_tokens += int(it.get("l0_tokens") or 0)
        if it.get("written_utc"):
            starts.append(it["written_utc"])
        records = {r.get("name"): r for r in done.get("records") or []}
        rows = []
        for fw in it.get("frameworks") or []:
            rec = records.get(fw.get("name"), {})
            frameworks.append(dict(fw, **{k: rec.get(k) for k in ("j_sel", "valid_runs", "runs")}))
            rows.append(fw.get("name"))
        iterations.append({"step": step, "l0_tokens": int(it.get("l0_tokens") or 0),
                           "scored": bool(done), "frameworks": rows})

    j_eval = (election or {}).get("j_sel_eval") or {}
    handed = (election or {}).get("handed_over") or result.get("handed_over") or []
    elected = (election or {}).get("elected") or result.get("elected")
    fws = []
    for fw in frameworks:
        name = fw.get("name")
        fws.append({
            "name": name,
            "it": fw.get("iteration"),
            "pos": fw.get("position"),
            "hash": str(fw.get("framework_hash") or "")[:12] or None,
            "train": _num(fw.get("j_sel")),
            "eval": _num(j_eval.get(name)),
            "valid": fw.get("valid_runs"),
            "of": fw.get("runs"),
            "handed": name in handed,
            "elected": name == elected,
        })

    l1 = _l1_files(run_dir)
    n_fail = n_err = n_tokens = 0
    walls, stops = [], Counter()
    for path in l1:
        doc = _read(path)
        if not isinstance(doc, dict):
            n_fail += 1
            stops["unreadable"] += 1
            continue
        info = doc.get("l1") or {}
        if info.get("status") != "pass":
            n_fail += 1
        if (doc.get("scores") or {}).get("errors"):
            n_err += 1
        n_tokens += int(info.get("tokens") or 0)
        if info.get("wall_s") is not None:
            walls.append(float(info["wall_s"]))
        if info.get("error"):
            stops[str(info["error"]).split(":")[0][:40]] += 1

    present = {str(p.relative_to(run_dir)) for p in l1}
    expected = _expected_l1(run_dir, frameworks, meta, election)
    off = sorted(expected - present)[:MAX_LISTED]
    off += sorted(present - expected)[: MAX_LISTED - len(off)]

    start = min(starts) if starts else None
    end = result.get("finished_utc") or (status.get("updated_utc") if status.get("state") != "running" else None)
    t0, t1 = _parse_utc(start), _parse_utc(end)
    run_id = run_dir.name
    out = {
        "id": run_id,
        "fold": meta.get("fold", status.get("fold")),
        "arm": meta.get("arm", status.get("arm")),
        "run": meta.get("run_index", status.get("run_index")),
        "state": status.get("state") or ("done" if result.get("completed") else "unknown"),
        "start_utc": start,
        "end_utc": end,
        "wall_s": round((t1 - t0).total_seconds(), 1) if t0 and t1 else None,
        "outer_iterations": result.get("outer_iterations_completed", step),
        "l0_tokens": l0_tokens,
        "elected": elected,
        "elected_hash": str((election or {}).get("elected_framework_hash") or result.get("elected_framework_hash") or "")[:12] or None,
        "handed_over": handed,
        "all_handed_over_failed": (election or {}).get("all_handed_over_failed"),
        "l1": {"files": len(l1), "expected": len(expected), "failed": n_fail, "score_errors": n_err,
               "tokens": n_tokens, "mean_wall_s": round(sum(walls) / len(walls), 1) if walls else None},
        "failure_lines": failures.get(run_id, 0),
        "iterations": iterations,
        "frameworks": fws,
    }
    flag = None
    if len(l1) != PLANNED_L1_PER_RUN or off:
        flag = {"id": run_id, "files": len(l1), "planned": PLANNED_L1_PER_RUN,
                "expected_from_records": len(expected), "missing": len(expected - present),
                "unexpected": len(present - expected), "listed": off}
    return out, flag


def export(root: Path) -> dict:
    check_root(root)
    status = _read(root / "status.json") or {}
    failures: Counter = Counter()
    if (root / "failures.jsonl").is_file():
        for line in (root / "failures.jsonl").read_text(encoding="utf-8").splitlines():
            try:
                failures[json.loads(line).get("run_id")] += 1
            except ValueError:
                failures["unreadable"] += 1
    run_dirs = sorted(p for p in (root / "runs").iterdir() if p.is_dir()) if (root / "runs").is_dir() else []
    runs, flags = [], []
    for run_dir in run_dirs:
        row, flag = export_run(run_dir, status.get(run_dir.name) or {}, failures)
        runs.append(row)
        if flag:
            flags.append(flag)
    for run_id, st in status.items():  # planned runs with no directory yet
        if not any(r["id"] == run_id for r in runs):
            runs.append({"id": run_id, "fold": st.get("fold"), "arm": st.get("arm"), "run": st.get("run_index"),
                         "state": st.get("state"), "l1": {"files": 0}, "iterations": [], "frameworks": []})
    runs.sort(key=lambda r: (r.get("fold") or 0, str(r.get("arm")), r.get("run") or 0))

    l1_runs = sum(r["l1"].get("files", 0) for r in runs)
    walls = [(r["l1"]["mean_wall_s"], r["l1"]["files"]) for r in runs if r["l1"].get("mean_wall_s") is not None]
    starts = [r["start_utc"] for r in runs if r.get("start_utc")]
    ends = [r["end_utc"] for r in runs if r.get("end_utc")]
    first, last = (_parse_utc(min(starts)) if starts else None), (_parse_utc(max(ends)) if ends else None)
    sample = next((_read(d / "run_meta.json") for d in run_dirs if (d / "run_meta.json").is_file()), None) or {}
    pinned = sample.get("pinned_llm") or {}
    code = next(((_read(d / "result.json") or {}).get("code") for d in run_dirs
                 if (d / "result.json").is_file()), None) or {}
    launch = _launch(root)
    for key in ("test_plan_hash", "launch_hash", "git_commit"):
        launch[key] = launch.get(key) or code.get(key)
    launch["model_id"] = pinned.get("model_id") or (code.get("pinned_llm") or {}).get("model_id")
    launch["temperature"] = pinned.get("temperature")

    return {
        "schema": SCHEMA,
        "kind": "m9-search",
        "exported_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "root_name": root.name,
        "launch": launch,
        "summary": _summary(root),
        "folds_done": sorted(int(p.stem.split("_")[1].split(".")[0]) for p in root.glob("fold_*.done")),
        "totals": {
            "runs": len(runs),
            "runs_by_state": dict(sorted(Counter(str(r.get("state")) for r in runs).items())),
            "l1_runs": l1_runs,
            "l1_failed": sum(r["l1"].get("failed", 0) for r in runs),
            "l1_score_errors": sum(r["l1"].get("score_errors", 0) for r in runs),
            "l1_tokens": sum(r["l1"].get("tokens", 0) for r in runs),
            "l0_tokens": sum(r.get("l0_tokens") or 0 for r in runs),
            "mean_l1_wall_s": round(sum(w * n for w, n in walls) / sum(n for _, n in walls), 1) if walls else None,
            "search_wall_s": round((last - first).total_seconds(), 1) if first and last else None,
            "first_start_utc": min(starts) if starts else None,
            "last_end_utc": max(ends) if ends else None,
            "failure_lines": sum(failures.values()),
            "runs_flagged_l1_count": len(flags),
        },
        "l1_count_flags": flags,
        "runs": runs,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Export an M9 search root to search.json (T_train and T_eval only).")
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True, help="outside this repository")
    args = p.parse_args(argv)
    repo = Path(__file__).resolve().parents[2]
    out = args.out.resolve()
    if out == repo or repo in out.parents:
        print("refused: --out must be outside the repository; commit the file by hand after review",
              file=sys.stderr)
        return 2
    try:
        doc = export(args.root.resolve())
    except ExportError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(out)
    t = doc["totals"]
    print(f"wrote {out}: {t['runs']} runs, {t['l1_runs']} L1 files, {t['runs_flagged_l1_count']} runs flagged, "
          f"{out.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
