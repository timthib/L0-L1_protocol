"""Summarize gateway usage.jsonl: tokens and implicit cache hits."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path, nargs="?", default=None)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    path = args.path
    if path is None:
        for cand in (
            root.parent / "work" / "gateway_logs" / "usage.jsonl",
            Path("/share/timotheethibault-local/l0l1/m4-runs/gateway/usage.jsonl"),
        ):
            if cand.is_file():
                path = cand
                break
    if path is None or not path.is_file():
        raise SystemExit("usage.jsonl not found")

    by_day: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    total = defaultdict(int)
    with path.open(encoding="utf-8") as f:
        for line in f:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            if row.get("status") != 200:
                total["errors"] += 1
                continue
            day = str(row.get("ts", ""))[:10] or "unknown"
            pt = int(row.get("prompt_tokens") or 0)
            ct = int(row.get("completion_tokens") or 0)
            tt = int(row.get("total_tokens") or pt + ct)
            cached = int(row.get("cached_tokens") or 0)
            for bucket in (by_day[day], total):
                bucket["calls"] += 1
                bucket["prompt_tokens"] += pt
                bucket["completion_tokens"] += ct
                bucket["total_tokens"] += tt
                bucket["cached_tokens"] += cached

    print(json.dumps({"path": str(path), "total": dict(total), "by_day": {k: dict(v) for k, v in sorted(by_day.items())}}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())