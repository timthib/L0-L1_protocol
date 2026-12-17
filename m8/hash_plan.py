"""Hash the rendered test plan and every code/data reference it pins (M8).

    python -m m8.hash_plan lock   --plan m8/test_plan.md   # once; refuses to overwrite
    python -m m8.hash_plan verify --plan m8/test_plan.md   # prints TEST_PLAN_HASH or fails

The lock file `m8/test_plan.lock.json` holds the plan's SHA-256, each reference's SHA-256, the
data-manifest and environment-lock hashes the plan names, and the git commit. TEST_PLAN_HASH is
SHA-256 of the canonical JSON of that body. `verify` recomputes everything from disk, so a later
edit to `analysis/` or `harness/` breaks it; the experiment runner refuses to start then.

The lock is refused when the plan still holds `{{` slots, a `> OPEN` line or a DRAFT banner, when
a reference hash written in the plan does not match the file on disk, or when the pinned paths
have uncommitted changes. Copy the hash off the server afterwards (M8 gate: two places + a tag).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from m8.hashing import (
    REFERENCES,
    REPO,
    canonical_json,
    file_sha256,
    git_dirty,
    git_head,
    reference_hashes,
    text_sha256,
)

LOCK = REPO / "m8" / "test_plan.lock.json"
HEX64 = re.compile(r"\b[0-9a-f]{64}\b")
LOCK_VERSION = 1


class LockError(RuntimeError):
    pass


def _plan_checks(text: str) -> None:
    if "{{" in text:
        raise LockError("the plan still has unfilled {{slots}}")
    if re.search(r"^> OPEN ", text, re.MULTILINE):
        raise LockError("the plan still has an open question")
    if not text.strip():
        raise LockError("the plan is empty")
    if "DRAFT" in text.splitlines()[0]:
        raise LockError("a DRAFT plan cannot be hashed")


def _external_from_plan(text: str) -> dict[str, str]:
    """Data manifest and env lock hashes are named in the plan; they are not on this disk."""
    out = {}
    m = re.search(r"Data snapshot manifest: SHA-256 `([0-9a-f]{64})`", text)
    if m:
        out["data_manifest_sha256"] = m.group(1)
    m = re.search(r"Python environment: lock file `([^`]+)`, SHA-256 `([0-9a-f]{64})`", text)
    if m:
        out["env_lock_path"] = m.group(1)
        out["env_lock_sha256"] = m.group(2)
    return out


def build_lock_body(plan: Path, repo: Path = REPO, *, require_clean: bool = True) -> dict:
    text = plan.read_text(encoding="utf-8")
    _plan_checks(text)
    refs = reference_hashes(repo)
    in_plan = set(HEX64.findall(text))
    stale = [name for name, row in refs.items() if row["sha256"] not in in_plan]
    if stale:
        raise LockError(f"plan was rendered against other code; stale references: {stale}")
    external = _external_from_plan(text)
    if "data_manifest_sha256" not in external or "env_lock_sha256" not in external:
        raise LockError("the plan must name the data manifest and the environment lock hashes")
    env_path = Path(external["env_lock_path"])
    if env_path.is_file() and file_sha256(env_path) != external["env_lock_sha256"]:
        raise LockError("environment lock file on disk differs from the plan")
    try:
        plan_rel = str(plan.resolve().relative_to(repo.resolve()))
    except ValueError:
        plan_rel = str(plan)
    if require_clean and git_dirty(repo, tuple(r.path for r in REFERENCES) + (plan_rel,)):
        raise LockError("pinned paths have uncommitted changes; commit before hashing")
    return {
        "version": LOCK_VERSION,
        "plan": {"path": plan_rel, "sha256": text_sha256(text)},
        "references": refs,
        "external": external,
        "git_commit": git_head(repo),
    }


def test_plan_hash(body: dict) -> str:
    return text_sha256(canonical_json(body))


def write_lock(plan: Path, lock: Path = LOCK, repo: Path = REPO, *, require_clean: bool = True) -> str:
    if lock.exists():
        raise LockError(f"{lock} exists; M8 is hashed once. A new version needs a new plan file.")
    body = build_lock_body(plan, repo, require_clean=require_clean)
    digest = test_plan_hash(body)
    doc = {"test_plan_hash": digest, "body": body,
           "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    lock.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return digest


def verify_lock(plan: Path, lock: Path = LOCK, repo: Path = REPO) -> str:
    """Recompute from disk and compare. Returns TEST_PLAN_HASH, or raises LockError."""
    if not lock.is_file():
        raise LockError(f"no lock file at {lock}; M8 is not hashed")
    doc = json.loads(lock.read_text(encoding="utf-8"))
    stored = doc["body"]
    if test_plan_hash(stored) != doc["test_plan_hash"]:
        raise LockError("lock file was edited: body does not match test_plan_hash")
    text = plan.read_text(encoding="utf-8")
    if text_sha256(text) != stored["plan"]["sha256"]:
        raise LockError("test plan changed since the hash")
    live = reference_hashes(repo)
    for name, row in stored["references"].items():
        if name not in live or live[name]["sha256"] != row["sha256"]:
            raise LockError(f"reference {name} ({row['path']}) changed since the hash")
    return doc["test_plan_hash"]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Lock or verify the M8 test plan hash.")
    p.add_argument("command", choices=("lock", "verify"))
    p.add_argument("--plan", type=Path, default=REPO / "m8" / "test_plan.md")
    p.add_argument("--lock", type=Path, default=LOCK)
    args = p.parse_args(argv)
    try:
        if args.command == "lock":
            digest = write_lock(args.plan.resolve(), args.lock)
        else:
            digest = verify_lock(args.plan.resolve(), args.lock)
    except (LockError, FileNotFoundError) as exc:
        print(f"{args.command} refused: {exc}", file=sys.stderr)
        return 2
    print(digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
