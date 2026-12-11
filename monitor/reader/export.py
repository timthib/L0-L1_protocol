"""Export a live monitor feed from a run tree.

The feed keeps T_train identities and drops every other bank. It strips series
payloads. It does not write results.json, and it does not score anything.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path

STRIP_KEYS = {"series", "values", "history", "window", "y", "target"}
SEALED_KEYS = {"d0", "d1_sel", "d1_score"}
CALL_RE = re.compile(r"^call-\d+\.txt$")
IDENTITY_KEYS = (
    "run",
    "step",
    "framework",
    "framework_hash",
    "task",
    "bank",
    "seed",
    "checkpoint",
    "t_c",
    "model",
    "iteration_built",
    "parent",
    "content_hash",
    "bit_identical",
)
CHECK_KEYS = ("valid_output", "rerun_5pct", "leakage", "bit_identical")
FRAMEWORK_FILES = ("framework.py", "prompts.md", "config.yaml")


def repo_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / ".git").exists() and (parent / "methodology.md").exists():
            return parent
    return here.parents[2]


def can_open(path: Path) -> bool:
    """True when the path can be opened. Do not read what is inside."""
    try:
        if path.is_symlink():
            target = path.resolve()
        else:
            target = path
        if target.is_dir():
            return os.access(target, os.R_OK | os.X_OK)
        if target.is_file():
            return os.access(target, os.R_OK)
    except OSError:
        return False
    return False


def forbidden_paths(repo: Path, snapshot: Path | None) -> list[Path]:
    paths = [repo / "data" / "raw", repo / "data" / "snapshot"]
    if snapshot is not None:
        paths.append(snapshot)
    return paths


def assert_closed(repo: Path, root: Path, snapshot: Path | None) -> int | None:
    """Exit before any feed file is opened when a snapshot or data/raw is readable."""
    resolved_root = root.resolve()
    for path in forbidden_paths(repo, snapshot):
        if can_open(path):
            return 3
        if not path.exists():
            continue
        try:
            resolved_root.relative_to(path.resolve())
        except ValueError:
            continue
        return 3
    return None


def inside_repo(path: Path, repo: Path) -> bool:
    try:
        path.resolve().relative_to(repo.resolve())
    except ValueError:
        return False
    return True


def is_number(value: object) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def stripped_key(key: str) -> bool:
    return key in STRIP_KEYS or key.lower() in SEALED_KEYS


def strip_payload(value: object) -> object:
    if isinstance(value, list):
        if all(is_number(item) for item in value):
            return None
        cleaned: list[object] = []
        for item in value:
            nxt = strip_payload(item)
            if nxt is None and isinstance(item, (list, dict)):
                continue
            cleaned.append(nxt)
        if value and not cleaned:
            return None
        return cleaned
    if isinstance(value, dict):
        out: dict[str, object] = {}
        for key, item in value.items():
            if not isinstance(key, str) or stripped_key(key):
                continue
            nxt = strip_payload(item)
            if nxt is None and isinstance(item, (list, dict)):
                continue
            out[key] = nxt
        return out
    return value


def scalar(value: object) -> int | float | None:
    if is_number(value):
        return value  # type: ignore[return-value]
    return None


def read_json(path: Path) -> object | None:
    if path.is_symlink() or not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return None


def read_text(path: Path) -> str | None:
    if path.is_symlink() or not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return None


def looks_like_run(path: Path) -> bool:
    if path.is_symlink() or not path.is_dir():
        return False
    try:
        names = {child.name for child in path.iterdir()}
    except OSError:
        return False
    markers = {
        "summary.json",
        "harness_scores.json",
        "agent_report.txt",
        "final_report.txt",
        "failed.json",
        "caps.json",
        "harness_checks.json",
        "frameworks",
        "registry",
        "l0_completions",
        "gateway",
    }
    return bool(names & markers)


def child_dirs(path: Path) -> list[Path]:
    if path.is_symlink() or not path.is_dir():
        return []
    try:
        children = list(path.iterdir())
    except OSError:
        return []
    return sorted(child for child in children if child.is_dir() and not child.is_symlink())


def discover(root: Path) -> list[tuple[str | None, str, str | None, Path]]:
    """Return (fold, arm, run, directory). Missing levels stay None."""
    found: list[tuple[str | None, str, str | None, Path]] = []
    if root.is_symlink() or not root.is_dir():
        return found
    for child in child_dirs(root):
        if looks_like_run(child):
            found.append((None, child.name, None, child))
            continue
        arms = child_dirs(child)
        if not arms:
            continue
        for arm in arms:
            if looks_like_run(arm):
                found.append((child.name, arm.name, None, arm))
                continue
            runs = child_dirs(arm)
            for run in runs:
                found.append((child.name, arm.name, run.name, run))
            if not runs:
                found.append((child.name, arm.name, None, arm))
    return found


def state_of(run_dir: Path) -> str:
    if (run_dir / "failed.json").is_file() and not (run_dir / "failed.json").is_symlink():
        return "failed"
    summary = run_dir / "summary.json"
    if summary.is_file() and not summary.is_symlink():
        return "finished"
    try:
        has_file = any(path.is_file() for path in run_dir.rglob("*") if not path.is_symlink())
    except OSError:
        has_file = False
    if has_file:
        return "in_progress"
    return "not_started"


def caps_from(data: object) -> dict | None:
    if not isinstance(data, dict):
        return None
    out: dict[str, object] = {}
    for key in ("tokens", "gpu_seconds", "cpu_core_seconds"):
        out[key] = scalar(data.get(key))
    if all(value is None for value in out.values()):
        return None
    return out


def find_caps(run_dir: Path, root: Path) -> dict | None:
    seen: set[Path] = set()
    for path in (run_dir / "caps.json", run_dir.parent / "caps.json", root / "caps.json"):
        if path in seen:
            continue
        seen.add(path)
        parsed = caps_from(read_json(path))
        if parsed is not None:
            return parsed
    return None


def spend_from(summary: dict | None) -> dict | None:
    if summary is None or not isinstance(summary.get("spend"), dict):
        return None
    raw = summary["spend"]
    tokens = scalar(raw.get("tokens"))
    gpu = scalar(raw.get("gpu_seconds"))
    cpu = scalar(raw.get("cpu_core_seconds"))
    if tokens is None and gpu is None and cpu is None:
        return None
    return {
        "tokens": tokens,
        "gpu_seconds": gpu,
        "cpu_core_seconds": cpu,
        "gpu_hours": None if gpu is None else gpu / 3600.0,
        "cpu_minutes": None if cpu is None else cpu / 60.0,
    }


def train_scores(run_dir: Path) -> list[dict]:
    data = read_json(run_dir / "harness_scores.json")
    if not isinstance(data, list):
        return []
    kept = []
    for row in data:
        if not isinstance(row, dict) or row.get("bank") != "T_train":
            continue
        kept.append(
            {
                "name": row.get("name") if isinstance(row.get("name"), str) else None,
                "j_sel": scalar(row.get("j_sel")),
                "overfit_gap": scalar(row.get("overfit_gap")),
                "selection_gap": scalar(row.get("selection_gap")),
            }
        )
    return kept


def checks_of(run_dir: Path) -> dict[str, str]:
    recorded = {key: "not recorded" for key in CHECK_KEYS}
    data = read_json(run_dir / "harness_checks.json")
    if not isinstance(data, dict):
        return recorded
    for key in CHECK_KEYS:
        value = data.get(key)
        if value in ("pass", "fail"):
            recorded[key] = value
    return recorded


def gateway_of(run_dir: Path) -> tuple[list[dict], int | None]:
    paths = []
    for path in (run_dir / "usage.jsonl", run_dir / "gateway" / "usage.jsonl"):
        if path.is_file() and not path.is_symlink():
            paths.append(path)
    counts: dict[int, int] = {}
    total: int | None = None
    for path in paths:
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeError):
            continue
        for line in lines:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(row, dict):
                continue
            status = row.get("status")
            if isinstance(status, int) and not isinstance(status, bool) and status >= 400:
                counts[status] = counts.get(status, 0) + 1
            tokens = row.get("total_tokens")
            if isinstance(tokens, int) and not isinstance(tokens, bool):
                total = tokens if total is None else total + tokens
    errors = [{"status": status, "count": count} for status, count in sorted(counts.items())]
    return errors, total


def clean_identity(identity: dict) -> dict:
    out: dict[str, object] = {}
    for key in IDENTITY_KEYS:
        if key not in identity or stripped_key(key):
            continue
        value = identity[key]
        if value is None or isinstance(value, str) or isinstance(value, bool) or is_number(value):
            out[key] = value
    return out


def registry_rows(run_dir: Path) -> list[dict]:
    folder = run_dir / "registry"
    if folder.is_symlink() or not folder.is_dir():
        return []
    rows = []
    for path in sorted(folder.glob("*.json")):
        data = read_json(path)
        if not isinstance(data, dict):
            continue
        identity = data.get("identity")
        if not isinstance(identity, dict) or identity.get("bank") != "T_train":
            continue
        payload = data.get("payload")
        stripped = strip_payload(payload) if isinstance(payload, dict) else {}
        rows.append({"identity": clean_identity(identity), "payload": stripped})
    return rows


def hash_framework(folder: Path) -> str | None:
    digest = hashlib.sha256()
    present = False
    for name in FRAMEWORK_FILES:
        path = folder / name
        if path.is_symlink() or not path.is_file():
            continue
        present = True
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    if not present:
        return None
    return digest.hexdigest()


def frameworks_of(run_dir: Path, summary: dict | None) -> list[dict]:
    stored: dict[str, str] = {}
    if summary and isinstance(summary.get("frameworks"), list):
        for row in summary["frameworks"]:
            if not isinstance(row, dict) or not isinstance(row.get("name"), str):
                continue
            digest = row.get("framework_hash")
            if isinstance(digest, str):
                stored[row["name"]] = digest
    folder = run_dir / "frameworks"
    if folder.is_symlink() or not folder.is_dir():
        return []
    rows = []
    for child in child_dirs(folder):
        if not (child / "framework.py").is_file() or (child / "framework.py").is_symlink():
            continue
        entry: dict[str, object] = {
            "name": child.name,
            "content_hash": stored.get(child.name) or hash_framework(child),
            "framework_py": read_text(child / "framework.py"),
            "prompts_md": read_text(child / "prompts.md"),
            "config_yaml": read_text(child / "config.yaml"),
        }
        source = None
        if summary and isinstance(summary.get("frameworks"), list):
            for row in summary["frameworks"]:
                if isinstance(row, dict) and row.get("name") == child.name and isinstance(row.get("source"), str):
                    source = row["source"]
        if source is not None:
            entry["source"] = source
        rows.append(entry)
    return rows


def completions_of(run_dir: Path) -> list[dict]:
    folder = run_dir / "l0_completions"
    if folder.is_symlink() or not folder.is_dir():
        return []
    rows = []
    try:
        children = sorted(folder.iterdir())
    except OSError:
        return []
    for path in children:
        if path.is_symlink() or not path.is_file() or not CALL_RE.match(path.name):
            continue
        text = read_text(path)
        if text is None:
            continue
        rows.append({"name": path.name, "text": text})
    return rows


def string_field(summary: dict | None, key: str) -> str | None:
    if summary is None:
        return None
    value = summary.get(key)
    if isinstance(value, str):
        return value
    return None


def failed_indexes(summary: dict | None) -> list[int]:
    if summary is None or not isinstance(summary.get("submits"), list):
        return []
    return [index for index, item in enumerate(summary["submits"]) if item == "fail"]


def build_run(fold: str | None, arm: str, run_name: str | None, run_dir: Path, root: Path) -> dict:
    summary_data = read_json(run_dir / "summary.json")
    summary = summary_data if isinstance(summary_data, dict) else None
    state = state_of(run_dir)
    gateway_errors, gateway_tokens = gateway_of(run_dir)
    return {
        "fold": fold,
        "arm": arm,
        "run": run_name,
        "state": state,
        "run_id": string_field(summary, "run_id"),
        "task": string_field(summary, "task"),
        "elected": string_field(summary, "elected"),
        "llm_calls": scalar(summary.get("llm_calls")) if summary else None,
        "spend": spend_from(summary),
        "caps": find_caps(run_dir, root),
        "gateway_tokens": gateway_tokens,
        "train": train_scores(run_dir),
        "checks": checks_of(run_dir),
        "failed_submit_indexes": failed_indexes(summary),
        "gateway_api_errors": gateway_errors,
        "drilldown": {
            "frameworks": frameworks_of(run_dir, summary),
            "completions": completions_of(run_dir),
            "agent_report": read_text(run_dir / "agent_report.txt"),
            "final_report": read_text(run_dir / "final_report.txt"),
            "registry": registry_rows(run_dir),
        },
    }


def build_feed(root: Path) -> dict:
    runs = [build_run(fold, arm, run_name, path, root) for fold, arm, run_name, path in discover(root)]
    failed_submits = []
    gateway = []
    missing_summary = []
    for run in runs:
        where = {"fold": run["fold"], "arm": run["arm"], "run": run["run"]}
        for index in run["failed_submit_indexes"]:
            failed_submits.append({**where, "index": index})
        for error in run["gateway_api_errors"]:
            gateway.append({**where, **error})
        if run["state"] == "in_progress":
            missing_summary.append(where)
    return {
        "feed": "live",
        "runs": runs,
        "errors": {
            "failed_submits": failed_submits,
            "gateway_api_errors": gateway,
            "runs_without_summary": missing_summary,
        },
    }


def write_outside(payload: dict, out: Path, repo: Path) -> int:
    if inside_repo(out, repo):
        return 4
    if out.name == "results.json":
        return 7
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


def run(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export the live monitor feed")
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args(argv)
    repo = (args.repo or repo_root()).resolve()
    root = args.root
    closed = assert_closed(repo, root, args.snapshot)
    if closed is not None:
        return closed
    if inside_repo(args.out, repo):
        return 4
    if args.out.name == "results.json":
        return 7
    feed = build_feed(root)
    return write_outside(feed, args.out, repo)


def main() -> None:
    sys.exit(run())


if __name__ == "__main__":
    main()
