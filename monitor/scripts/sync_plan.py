"""Copy the test plan into the site tree, so the build never reads outside monitor/.

Stage 1, the draft Tim validated:

    python3 monitor/scripts/sync_plan.py --ref origin/main --source m8/test_plan.DRAFT.md

Stage 2, the hashed plan, after the server pushes the lock:

    python3 monitor/scripts/sync_plan.py --ref origin/grok/test-plan-lock \
        --source m8/test_plan.md --lock m8/test_plan.lock.json

The plan text is read with `git show <ref>:<path>`, so the working tree is never touched. It is
written to monitor/src/plan/test_plan.md, and monitor/src/plan/plan_source.json records the source
path, the git commit and the SHA-256 of the copied text.

SHA-256 is taken as m8/hashing.text_sha256 takes it: over the UTF-8 bytes of the text as Python's
Path.read_text returns it (universal newlines). With --lock, the copy must hash to the lock's
body.plan.sha256, and TEST_PLAN_HASH is taken from the lock; on a mismatch nothing is written.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path

MONITOR = Path(__file__).resolve().parents[1]
REPO = MONITOR.parent
OUT_DIR = MONITOR / "src" / "plan"
OUT_TEXT = OUT_DIR / "test_plan.md"
OUT_META = OUT_DIR / "plan_source.json"


def git(*args: str) -> bytes:
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True).stdout


def read_at(ref: str, path: str) -> str:
    raw = git("show", f"{ref}:{path}")
    # Same text as Path.read_text(encoding="utf-8"): universal newlines.
    return io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8", newline=None).read()


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--ref", required=True, help="git ref to read from, e.g. origin/main")
    p.add_argument("--source", required=True, help="plan path in the repo at that ref")
    p.add_argument("--lock", help="lock file path at the same ref (stage 2)")
    args = p.parse_args(argv)

    commit = git("rev-parse", f"{args.ref}^{{commit}}").decode().strip()
    text = read_at(commit, args.source)
    digest = text_sha256(text)
    meta: dict[str, object] = {
        "stage": "hashed" if args.lock else "draft",
        "source_path": args.source,
        "git_ref": args.ref,
        "git_commit": commit,
        "sha256": digest,
    }
    if args.lock:
        lock = json.loads(read_at(commit, args.lock))
        body = lock["body"]
        recorded = body["plan"]["sha256"]
        if body["plan"]["path"] != args.source:
            print(f"refused: the lock pins {body['plan']['path']}, not {args.source}", file=sys.stderr)
            return 2
        if digest != recorded:
            print(f"refused: the copied plan hashes to {digest}, the lock records {recorded}",
                  file=sys.stderr)
            return 2
        meta.update({
            "lock_path": args.lock,
            "test_plan_hash": lock["test_plan_hash"],
            "lock_plan_sha256": recorded,
            "lock_created_utc": lock.get("created_utc"),
            "lock_git_commit": body.get("git_commit"),
        })

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with OUT_TEXT.open("w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    if text_sha256(OUT_TEXT.read_text(encoding="utf-8")) != digest:
        print("refused: the written copy does not hash like the source", file=sys.stderr)
        return 2
    OUT_META.write_text(json.dumps(meta, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(meta, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
