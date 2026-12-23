"""Gate G1 (and the G3 watch): is the L1 harness producing valid models, task by task?

No gate before M9 looked at the share of L1 runs that end with a valid model. The pilot's 49.8 %
failure, the smoke test's 1 of 12 checks and the tiny run's bare counts all went through. This
module reads the L1 records of a run root and prints the G1 report (rerun tracker, "Go/no-go
gates before spend"):

* valid rate per task: the share of L1 runs whose last checkpoint scores a real model;
* ScoreTimeout share of scored models;
* top error labels of failed iterations, with API outages (`api:*`) counted apart from model
  errors, and the share of the largest harness label (ImportError, NameError, invalid_output,
  Rejected);
* median tokens per L1 run;
* the canary report (`python -m m12.canary`) and the sandbox / firewall verdict, when given
  (`setup/launch_gate.sh` output, `LAUNCH_GATE=PASS`, and/or `07_sandbox_checks.sh`);
* pass or fail of each check against the thresholds, and an overall verdict.

The thresholds are configurable (`--thresholds file.json`, or one flag each) because Timothee has
not fixed them yet; the defaults are the tracker's proposals and the report says so.

It reads only `runs/*/l1/*/*/*.json` under the root (T_train and T_eval records: D1 only), prints
rates and counts, never a score or a series value, and writes nothing unless `--out` is given.

    python -m m12.gate $ROOT/m9b-runs [--canary canary.json] [--probe probe.log] [--out g1.json]
    python -m m12.gate $ROOT/m9b-runs --watch g1.json     # G3: per-task drop over the last 100 runs

Exit code: 0 pass, 1 fail, 2 incomplete (a check had no input).

The same `valid_model` definition is used by the runner summary (experiment/runner.py) and the
monitor (monitor/validity.py), so the three never disagree.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

FAILURE_S = -math.log(2.0)  # harness.scoring.FAILURE_S; restated so the monitor needs no harness
EPS = 1e-9

# D1 missing counts from data/data_report.md (M2). A task with any missing D1 value is "gappy".
MISSING_D1 = {
    "ENERGINET": 0, "IRCEL": 985, "RIVM": 382, "GIOS": 396, "XVPCA": 328, "STACKEX": 0, "ARXIV": 0,
    "ZENODO": 0, "TOR": 28, "LYFT": 0, "MUENCHEN_RAD": 0, "WATERINFO_VL": 1, "TREASURY": 0, "BFE": 0,
    "FLUNET": 415,
}
GAPPY_TASKS = tuple(sorted(t for t, n in MISSING_D1.items() if n > 0))

# Error labels the harness itself produces when its interface hides something (v1 faults 1-5).
HARNESS_LABELS = ("ImportError", "NameError", "invalid_output", "Rejected")  # D-9's list, unchanged (D-11)
API_PREFIX = "api:"


@dataclass
class Thresholds:
    """G1 thresholds. Defaults are the tracker's proposals, not fixed by Timothee."""

    valid_rate_gap_free: float = 0.70
    valid_rate_gappy: float = 0.50
    score_timeout_share_max: float = 0.02
    harness_label_share_max: float = 0.10
    median_tokens_max: float = 45_000
    min_runs_per_task: int = 20
    gappy_tasks: tuple[str, ...] = GAPPY_TASKS
    harness_labels: tuple[str, ...] = HARNESS_LABELS
    # G3 (during the search): stop when a task falls this far under its G1 rate over its last N runs.
    watch_drop: float = 0.15
    watch_window: int = 100
    source: str = "proposed defaults (not fixed by Timothee)"

    @classmethod
    def load(cls, path: Path | None, **overrides) -> "Thresholds":
        values: dict = {}
        source = cls.source
        if path is not None:
            values = json.loads(Path(path).read_text(encoding="utf-8"))
            unknown = set(values) - {f for f in cls.__dataclass_fields__ if f != "source"}
            if unknown:
                raise ValueError(f"unknown threshold keys: {sorted(unknown)}")
            source = f"file {path}"
        set_flags = {k: v for k, v in overrides.items() if v is not None}
        if set_flags:
            source += " + flags " + ", ".join(sorted(set_flags))
        values.update(set_flags)
        for key in ("gappy_tasks", "harness_labels"):
            if key in values:
                values[key] = tuple(values[key])
        return cls(**values, source=source)


# --- one L1 record ---------------------------------------------------------------------------

def label_root(label: str) -> str:
    """'check:ImportError:os' -> 'ImportError'; 'ImportError:os' -> 'ImportError'; 'api:Timeout' -> 'api:Timeout'."""
    text = str(label)
    if text.startswith(API_PREFIX):
        return text
    for prefix in ("check:", "sel:", "score:", "l1:"):
        if text.startswith(prefix):
            text = text[len(prefix):]
            break
    return text.split(":", 1)[0]


def valid_model(record: dict) -> bool:
    """True when the L1 run's last checkpoint scores a real model: some model passed the check,
    one was selected at the last checkpoint, and its D1_score value is not the failure value.
    A model scored exactly at -log 2 by chance counts as failed; that is vanishingly rare."""
    scores = record.get("scores") or {}
    if not scores.get("models"):
        return False
    cps = scores.get("checkpoints") or []
    chosen = scores.get("selected_iterations") or []
    if not cps or not chosen or chosen[-1] is None:
        return False
    return abs(float(cps[-1]) - FAILURE_S) > EPS


def check_passed(record: dict) -> bool:
    """At least one iteration's model passed the submit check."""
    return bool((record.get("scores") or {}).get("models"))


def failed_iteration_labels(record: dict) -> list[str]:
    """One label per iteration that ended without a passing model. `no_submit` and an empty
    label are kept as such: they are failures too (L1 wrote no code)."""
    l1 = record.get("l1") or {}
    out = []
    for item in l1.get("iterations") or []:
        if item.get("check") == "pass":
            continue
        if item.get("api_error"):
            out.append(f"{API_PREFIX}{item['api_error']}")
            continue
        out.append(str(item.get("check_error") or "no_label"))
    return out


def score_timeouts(record: dict) -> tuple[int, int]:
    """(scored models, of which ScoreTimeout). Each model passing the check gets a sel op; a
    timed-out score op of a selected model adds one more."""
    scores = record.get("scores") or {}
    models = scores.get("models") or []
    timeouts = sum(1 for m in models if str(m.get("sel_error") or "") == "ScoreTimeout")
    if "score:ScoreTimeout" in (scores.get("errors") or []):
        timeouts += 1
    return len(models), min(timeouts, len(models))


def record_task(record: dict) -> str:
    return str(record.get("task") or "?")


def record_arm(path: Path, root: Path) -> str:
    run_id = path.relative_to(root / "runs").parts[0]
    parts = run_id.split("-")
    return "-".join(parts[2:-1]) if len(parts) >= 4 else run_id


def iter_records(root: Path):
    """(arm, record) for every saved L1 record under the root, oldest first."""
    rows = []
    for path in root.glob("runs/*/l1/*/*/*.json"):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        rows.append((str(doc.get("finished_utc") or ""), str(path), record_arm(path, root), doc))
    rows.sort()
    for _, _, arm, doc in rows:
        yield arm, doc


# --- the report --------------------------------------------------------------------------------

def _rate(k: int, n: int) -> float | None:
    return round(k / n, 4) if n else None


def valid_rates(records) -> dict:
    """{"by_task": {task: {n, valid, check_pass, rate, check_rate}}, "by_arm": {...}, "total": {...}}.
    Shared with the runner summary and the monitor."""
    by_task: dict[str, Counter] = defaultdict(Counter)
    by_arm: dict[str, Counter] = defaultdict(Counter)
    total: Counter = Counter()
    for arm, rec in records:
        v, c = valid_model(rec), check_passed(rec)
        for bucket in (by_task[record_task(rec)], by_arm[arm], total):
            bucket["n"] += 1
            bucket["valid"] += int(v)
            bucket["check_pass"] += int(c)

    def row(c: Counter) -> dict:
        return {"n": c["n"], "valid": c["valid"], "check_pass": c["check_pass"],
                "rate": _rate(c["valid"], c["n"]), "check_rate": _rate(c["check_pass"], c["n"])}

    return {"by_task": {k: row(v) for k, v in sorted(by_task.items())},
            "by_arm": {k: row(v) for k, v in sorted(by_arm.items())},
            "total": row(total)}


@dataclass
class Check:
    name: str
    status: str  # "pass" | "fail" | "missing"
    detail: str
    value: object = None


@dataclass
class Report:
    root: str
    thresholds: dict
    l1_runs: int
    valid: dict
    errors: dict
    score_timeouts: dict
    tokens: dict
    frameworks: dict | None = None
    checks: list[Check] = field(default_factory=list)
    verdict: str = "incomplete"

    def to_json(self) -> dict:
        out = asdict(self)
        out["checks"] = [asdict(c) for c in self.checks]
        return out


def framework_health(root: Path) -> dict:
    """Every framework L0 wrote, read from runs/*/iterations/it*.json and the framework folders."""
    out = {"frameworks": 0, "empty_prompts": [], "duplicates_in_iteration": [], "copies_of_earlier": 0}
    for run in sorted(root.glob("runs/*")):
        seen: set[str] = set()
        for it in sorted(run.glob("iterations/it[0-9][0-9].json")):
            try:
                rows = json.loads(it.read_text(encoding="utf-8")).get("frameworks") or []
            except (OSError, ValueError):
                continue
            hashes: list[str] = []
            for row in rows:
                out["frameworks"] += 1
                name, digest = str(row.get("name")), str(row.get("framework_hash"))
                prompts = run / "frameworks" / name / "prompts.md"
                if not prompts.exists() or not prompts.read_text(encoding="utf-8").strip():
                    out["empty_prompts"].append(f"{run.name}/{name}")
                if digest in hashes:
                    out["duplicates_in_iteration"].append(f"{run.name}/{it.stem}/{name}")
                elif digest in seen:
                    out["copies_of_earlier"] += 1
                hashes.append(digest)
            seen.update(hashes)
    return out


def build_report(root: Path, thr: Thresholds, *, canary: dict | None = None,
                 probe_text: str | None = None, records=None) -> Report:
    rows = list(records if records is not None else iter_records(Path(root)))
    valid = valid_rates(rows)

    labels: Counter = Counter()
    api: Counter = Counter()
    scored = timeouts = 0
    tokens: list[int] = []
    for _, rec in rows:
        for lab in failed_iteration_labels(rec):
            (api if lab.startswith(API_PREFIX) else labels)[lab] += 1
        s, t = score_timeouts(rec)
        scored += s
        timeouts += t
        tokens.append(int((rec.get("l1") or {}).get("tokens") or 0))
    model_failures = sum(labels.values())
    roots: Counter = Counter()
    for lab, n in labels.items():
        roots[label_root(lab)] += n

    report = Report(
        root=str(root),
        thresholds=asdict(thr),
        l1_runs=len(rows),
        valid=valid,
        errors={
            "failed_iterations": model_failures,
            "api_failed_iterations": sum(api.values()),
            "top_labels": labels.most_common(15),
            "top_label_roots": [(k, n, _rate(n, model_failures)) for k, n in roots.most_common(10)],
            "api_labels": api.most_common(10),
        },
        score_timeouts={"scored_models": scored, "ScoreTimeout": timeouts, "share": _rate(timeouts, scored)},
        tokens={"median": statistics.median(tokens) if tokens else None,
                "mean": round(statistics.fmean(tokens), 1) if tokens else None},
    )
    checks = report.checks

    # 1. valid rate per task
    if not valid["by_task"]:
        checks.append(Check("valid_rate_per_task", "missing", "no L1 records under the root"))
    for task, row in valid["by_task"].items():
        gappy = task in thr.gappy_tasks
        floor = thr.valid_rate_gappy if gappy else thr.valid_rate_gap_free
        kind = "gappy" if gappy else "gap-free"
        if row["n"] < thr.min_runs_per_task:
            checks.append(Check(f"valid_rate:{task}", "missing",
                                f"{row['n']} L1 runs, fewer than {thr.min_runs_per_task}", row["rate"]))
            continue
        ok = row["rate"] >= floor
        checks.append(Check(f"valid_rate:{task}", "pass" if ok else "fail",
                            f"{row['valid']}/{row['n']} = {row['rate']:.1%} ({kind}, floor {floor:.0%})",
                            row["rate"]))

    # 1b. frameworks (G1, 23 Dec): no empty prompt, and n different frameworks per iteration
    fw = framework_health(Path(root)) if records is None else None
    if fw is not None:
        report.frameworks = fw
        bad = fw["empty_prompts"] + fw["duplicates_in_iteration"]
        checks.append(Check("frameworks", "pass" if fw["frameworks"] and not bad else
                            ("missing" if not fw["frameworks"] else "fail"),
                            f"{fw['frameworks']} frameworks; empty prompts {len(fw['empty_prompts'])}, "
                            f"duplicates inside an iteration {len(fw['duplicates_in_iteration'])}, "
                            f"copies of an earlier iteration {fw['copies_of_earlier']} (reported only)"))

    # 2. ScoreTimeout share
    share = report.score_timeouts["share"]
    if share is None:
        checks.append(Check("score_timeout_share", "missing", "no scored models"))
    else:
        checks.append(Check("score_timeout_share", "pass" if share < thr.score_timeout_share_max else "fail",
                            f"{timeouts}/{scored} = {share:.1%} (max {thr.score_timeout_share_max:.0%})", share))

    # 3. no single harness label above the cap, out of failed iterations (API outages excluded)
    if model_failures == 0:
        checks.append(Check("harness_label_share", "pass" if rows else "missing",
                            "no failed iterations" if rows else "no L1 records", 0.0))
    else:
        worst = max(((lab, roots.get(lab, 0)) for lab in thr.harness_labels), key=lambda x: x[1])
        s = worst[1] / model_failures
        checks.append(Check("harness_label_share", "pass" if s <= thr.harness_label_share_max else "fail",
                            f"largest harness label {worst[0]}: {worst[1]}/{model_failures} = {s:.1%} "
                            f"(max {thr.harness_label_share_max:.0%})", round(s, 4)))

    # 3b. no_fit_predict (D-11): reported, not gated. A first attempt with a class is common and
    # L1 now gets a hint; what matters is how many runs never recover, which the floors catch.
    seen_nfp = unrecovered = 0
    for _, rec in rows:
        if "no_fit_predict" in {label_root(lab) for lab in failed_iteration_labels(rec)}:
            seen_nfp += 1
            if not valid_model(rec):
                unrecovered += 1
    checks.append(Check("no_fit_predict", "info",
                        f"{roots.get('no_fit_predict', 0)} failed iterations; in {seen_nfp} runs, "
                        f"{unrecovered} of which ended with no valid model (reported only)", unrecovered))

    # 4. median tokens
    med = report.tokens["median"]
    if med is None:
        checks.append(Check("median_tokens", "missing", "no L1 records"))
    else:
        checks.append(Check("median_tokens", "pass" if med <= thr.median_tokens_max else "fail",
                            f"median {med:,.0f} tokens per L1 run (max {thr.median_tokens_max:,.0f})", med))

    # 5. canary (python -m m12.canary --out canary.json)
    if canary is None:
        checks.append(Check("canary", "missing", "no canary report given (--canary)"))
    else:
        failed = [f"{r['canary']}/{r.get('task', '?')}/{r['op']}" for r in canary.get("results", [])
                  if not r.get("ok")]
        n = len(canary.get("results", []))
        ok = n > 0 and not failed
        checks.append(Check("canary", "pass" if ok else "fail",
                            f"{n - len(failed)}/{n} canary ops passed"
                            + (f"; failed: {', '.join(failed[:8])}" if failed else ""), not failed))

    # 6. sandbox and firewall probe: the output of setup/launch_gate.sh (LAUNCH_GATE=...) and/or
    # setup/probes/07_sandbox_checks.sh (RESULT sandbox_checks=...). Every verdict line present
    # must say PASS (the last of each kind counts), and at least one must be present.
    if probe_text is None:
        checks.append(Check("sandbox_probe", "missing", "no probe output given (--probe)"))
    else:
        found = {}
        for key, pattern in (("LAUNCH_GATE", r"^\s*LAUNCH_GATE=(\w+)"),
                             ("RESULT sandbox_checks", r"RESULT\s+sandbox_checks=(\w+)")):
            m = re.findall(pattern, probe_text, flags=re.MULTILINE)
            if m:
                found[key] = m[-1]
        ok = bool(found) and all(v == "PASS" for v in found.values())
        detail = ", ".join(f"{k}={v}" for k, v in found.items()) or "no LAUNCH_GATE or sandbox_checks line"
        checks.append(Check("sandbox_probe", "pass" if ok else "fail", detail))

    statuses = {c.status for c in checks}
    report.verdict = "fail" if "fail" in statuses else ("incomplete" if "missing" in statuses else "pass")
    return report


# --- G3: the watch during the search ------------------------------------------------------------

def watch(records, baseline: dict, thr: Thresholds) -> list[dict]:
    """Tasks whose valid rate over their last `watch_window` runs is `watch_drop` or more under
    their G1 rate. `baseline` is a G1 report (to_json) or {"by_task": {task: {"rate": r}}}."""
    by_task = (baseline.get("valid") or baseline).get("by_task") or {}
    recent: dict[str, list[bool]] = defaultdict(list)
    for _, rec in records:  # oldest first
        recent[record_task(rec)].append(valid_model(rec))
    alerts = []
    for task, flags in sorted(recent.items()):
        base = (by_task.get(task) or {}).get("rate")
        tail = flags[-thr.watch_window:]
        if base is None or len(tail) < thr.watch_window:
            continue
        rate = sum(tail) / len(tail)
        if rate <= base - thr.watch_drop + EPS:
            alerts.append({"task": task, "g1_rate": base, "recent_rate": round(rate, 4), "window": len(tail)})
    return alerts


# --- printing -------------------------------------------------------------------------------------

def render(report: Report) -> str:
    lines = [f"G1 report for {report.root}", f"Thresholds: {report.thresholds['source']}",
             f"L1 runs: {report.l1_runs}", "", "Valid-model rate per task:"]
    for task, row in report.valid["by_task"].items():
        kind = "gappy" if task in report.thresholds["gappy_tasks"] else "gap-free"
        rate = "n/a" if row["rate"] is None else f"{row['rate']:.1%}"
        crate = "n/a" if row["check_rate"] is None else f"{row['check_rate']:.1%}"
        lines.append(f"  {task:<14} {kind:<9} valid {rate:>6} ({row['valid']}/{row['n']}), check passed {crate}")
    lines.append("Valid-model rate per arm:")
    for arm, row in report.valid["by_arm"].items():
        rate = "n/a" if row["rate"] is None else f"{row['rate']:.1%}"
        lines.append(f"  {arm:<14} {rate:>6} ({row['valid']}/{row['n']})")
    st = report.score_timeouts
    lines += ["", f"ScoreTimeout: {st['ScoreTimeout']} of {st['scored_models']} scored models",
              f"Failed iterations: {report.errors['failed_iterations']} model, "
              f"{report.errors['api_failed_iterations']} API outage", "Top error labels:"]
    for lab, n in report.errors["top_labels"][:10]:
        lines.append(f"  {n:>7}  {lab}")
    if report.errors["api_labels"]:
        lines.append("API outages (not model errors):")
        for lab, n in report.errors["api_labels"]:
            lines.append(f"  {n:>7}  {lab}")
    med = report.tokens["median"]
    lines += ["", f"Median tokens per L1 run: {'n/a' if med is None else f'{med:,.0f}'}", "", "Checks:"]
    for c in report.checks:
        lines.append(f"  [{c.status.upper():<7}] {c.name}: {c.detail}")
    lines += ["", f"G1 VERDICT: {report.verdict.upper()}"]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Gate G1 report (and G3 watch) from a search run root.")
    ap.add_argument("root", type=Path, help="the search run root, e.g. $ROOT/m9b-runs")
    ap.add_argument("--thresholds", type=Path, help="JSON file of threshold overrides")
    ap.add_argument("--valid-gap-free", type=float, dest="valid_rate_gap_free")
    ap.add_argument("--valid-gappy", type=float, dest="valid_rate_gappy")
    ap.add_argument("--score-timeout-max", type=float, dest="score_timeout_share_max")
    ap.add_argument("--label-share-max", type=float, dest="harness_label_share_max")
    ap.add_argument("--median-tokens-max", type=float, dest="median_tokens_max")
    ap.add_argument("--min-runs-per-task", type=int, dest="min_runs_per_task")
    ap.add_argument("--canary", type=Path, help="JSON written by python -m m12.canary --out")
    ap.add_argument("--probe", type=Path,
                    help="output of sudo setup/launch_gate.sh and/or setup/probes/07_sandbox_checks.sh")
    ap.add_argument("--out", type=Path, help="also write the report as JSON")
    ap.add_argument("--watch", type=Path, help="G3: a G1 report JSON; alert on per-task drops")
    ap.add_argument("--json", action="store_true", help="print JSON instead of text")
    args = ap.parse_args(argv)
    thr = Thresholds.load(args.thresholds, **{k: getattr(args, k) for k in (
        "valid_rate_gap_free", "valid_rate_gappy", "score_timeout_share_max", "harness_label_share_max",
        "median_tokens_max", "min_runs_per_task")})

    if args.watch is not None:
        baseline = json.loads(args.watch.read_text(encoding="utf-8"))
        alerts = watch(iter_records(args.root), baseline, thr)
        print(json.dumps({"g3_alerts": alerts, "drop": thr.watch_drop, "window": thr.watch_window}, indent=1))
        if alerts:
            print("G3 ALERT: stop the search and tell Timothee.", file=sys.stderr)
        return 1 if alerts else 0

    canary = json.loads(args.canary.read_text(encoding="utf-8")) if args.canary else None
    probe = args.probe.read_text(encoding="utf-8", errors="replace") if args.probe else None
    report = build_report(args.root, thr, canary=canary, probe_text=probe)
    if args.out is not None:
        args.out.write_text(json.dumps(report.to_json(), indent=1, default=str) + "\n", encoding="utf-8")
    print(json.dumps(report.to_json(), indent=1, default=str) if args.json else render(report))
    return {"pass": 0, "fail": 1}.get(report.verdict, 2)


if __name__ == "__main__":
    raise SystemExit(main())
