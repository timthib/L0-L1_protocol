"""Preflight before incremental M7 seed extends. Refuses to run a full pilot."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

UPSTREAM = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions"
MODEL = "deepseek-v4-flash-0731"


def _framework_job_count(summary: dict) -> int:
    n = 0
    for key in ("l0_runs", "independent_runs"):
        for run in summary.get(key) or []:
            n += len(run.get("frameworks") or [])
    return n


def _check_api() -> None:
    key = os.environ.get("DASHSCOPE_API_KEY")
    if not key:
        raise SystemExit("DASHSCOPE_API_KEY not set")
    body = {
        "model": MODEL,
        "messages": [{"role": "user", "content": "ping"}],
        "max_tokens": 8,
        "enable_thinking": False,
    }
    req = urllib.request.Request(
        UPSTREAM,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            if resp.status != 200:
                raise SystemExit(f"API status {resp.status}")
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8"))
        except json.JSONDecodeError:
            detail = {}
        code = (detail.get("error") or {}).get("code") or exc.code
        raise SystemExit(f"API blocked: {code}") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description="M7 incremental preflight")
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--require-api", action="store_true")
    parser.add_argument("--min-jobs", type=int, default=0)
    args = parser.parse_args()

    if args.require_api:
        _check_api()
        print("API_OK")

    if not args.summary.is_file():
        raise SystemExit(f"missing summary: {args.summary}")
    summary = json.loads(args.summary.read_text(encoding="utf-8"))
    expected = _framework_job_count(summary)
    if expected < 1:
        raise SystemExit("summary has no frameworks")
    min_jobs = args.min_jobs if args.min_jobs > 0 else expected

    if not args.archive.is_file():
        raise SystemExit(
            f"missing archive {args.archive}; run pilot.rebuild_archive or finish pilot with --preserve-runs. "
            "Refusing a full pilot rerun."
        )
    manifest = json.loads(args.archive.read_text(encoding="utf-8"))
    n_jobs = int(manifest.get("n_jobs") or len(manifest.get("jobs") or []))
    if n_jobs < min_jobs:
        raise SystemExit(
            f"archive n_jobs={n_jobs} < required {min_jobs} (summary frameworks={expected}). "
            "Restore framework trees or finish an in-progress preserved pilot; do not wipe for a full rerun."
        )
    print(json.dumps({"expected_jobs": expected, "n_jobs": n_jobs, "summary": str(args.summary)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())