"""Publish the live feed into monitor/data/live.json.

Refuses when live.json or results.json is staged. Never writes results.json.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from export import assert_closed, build_feed, repo_root

BLOCKED = ("monitor/data/live.json", "monitor/data/results.json")


def staged_block(repo: Path) -> bool:
    """True when the index cannot be read, or either feed file is staged."""
    proc = subprocess.run(
        ["git", "diff", "--cached", "--name-only"],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return True
    for line in proc.stdout.splitlines():
        name = line.strip().replace("\\", "/")
        for blocked in BLOCKED:
            if name == blocked or name.endswith("/" + blocked):
                return True
    return False


def publish(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Publish live.json if it is not staged")
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--repo", type=Path)
    parser.add_argument("--snapshot", type=Path)
    args = parser.parse_args(argv)
    repo = (args.repo or repo_root()).resolve()
    if staged_block(repo):
        return 6
    closed = assert_closed(repo, args.root, args.snapshot)
    if closed is not None:
        return closed
    feed = build_feed(args.root)
    destination = repo / "monitor" / "data" / "live.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(feed, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


def main() -> None:
    sys.exit(publish())


if __name__ == "__main__":
    main()
