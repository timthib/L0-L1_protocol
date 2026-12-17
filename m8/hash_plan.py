"""Hash the rendered test plan and every code/data reference it pins (M8).

    python -m m8.hash_plan lock   --plan m8/test_plan.md [--manifest $ROOT/snapshot/manifest.json]
    python -m m8.hash_plan verify --plan m8/test_plan.md   # prints TEST_PLAN_HASH or fails

The lock file `m8/test_plan.lock.json` holds the plan's SHA-256, each reference's SHA-256, the
data-manifest and environment-lock hashes the plan names, and the git commit. TEST_PLAN_HASH is
SHA-256 of the canonical JSON of that body. `verify` recomputes everything from disk, so a later
edit to `analysis/` or `harness/` breaks it; the experiment runner refuses to start then.

The lock is refused when the plan still holds `{{` slots, a `> OPEN` line or a DRAFT banner, when
a reference hash written in the plan does not match the file on disk, when the pinned paths
have uncommitted changes, when `data/spec/windows.json` differs from its M2 record or marks a
task "blocked", or when the environment lock file the plan names is missing or differs from the
plan. `verify` repeats the windows and environment-lock checks. With `--manifest` (on the server,
where the snapshot lives), `lock` also checks the manifest file against the plan's manifest hash,
every file it lists against its recorded SHA-256, and its `data/spec/windows.json` entry against
the repo file; the lock body records whether that check ran. Copy the hash off the server
afterwards (M8 gate: two places + a tag).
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
    WINDOWS_SPEC_PATH,
    HashError,
    canonical_json,
    check_windows_spec,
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


def _env_lock_path(path_text: str, repo: Path) -> Path:
    path = Path(path_text)
    return path if path.is_absolute() else repo / path


def check_env_lock(external: dict, repo: Path = REPO) -> None:
    """The environment lock file is required: present, and hashing to what the plan names."""
    if not external.get("env_lock_path") or not external.get("env_lock_sha256"):
        raise LockError("the plan names no environment lock file and hash")
    path = _env_lock_path(external["env_lock_path"], repo)
    if not path.is_file():
        raise LockError(f"environment lock file {path} is missing; it is required")
    if file_sha256(path) != external["env_lock_sha256"]:
        raise LockError(f"environment lock file {path} differs from the hash the plan names")


def _windows_check(repo: Path) -> None:
    try:
        check_windows_spec(repo)
    except HashError as exc:
        raise LockError(str(exc)) from exc


def check_manifest(manifest: Path, expected_sha256: str, repo: Path = REPO) -> int:
    """Check the snapshot manifest file and every file it lists. Returns the number of files checked.

    Paths under `data/` (windows.json, build_snapshot.py) are repo files; the others are relative
    to the manifest's directory (the snapshot root), as data/build_snapshot.py writes them.
    """
    if not manifest.is_file():
        raise LockError(f"manifest file {manifest} is missing")
    digest = file_sha256(manifest)
    if digest != expected_sha256:
        raise LockError(f"manifest file {manifest} hashes to {digest}, not the plan's {expected_sha256}")
    try:
        rows = json.loads(manifest.read_text(encoding="utf-8"))["files"]
        listed = {row["path"]: row["sha256"] for row in rows}
    except (ValueError, KeyError, TypeError) as exc:
        raise LockError(f"manifest file {manifest} has no readable file list") from exc
    if not listed:
        raise LockError(f"manifest file {manifest} lists no files")
    if WINDOWS_SPEC_PATH not in listed:
        raise LockError(f"manifest lists no {WINDOWS_SPEC_PATH} entry")
    missing, bad = [], []
    for rel, sha in sorted(listed.items()):
        if Path(rel).is_absolute() or ".." in Path(rel).parts:
            raise LockError(f"manifest path {rel!r} leaves its root")
        target = (repo if rel.startswith("data/") else manifest.parent) / rel
        if not target.is_file():
            missing.append(rel)
        elif file_sha256(target) != sha:
            bad.append(rel)
    if WINDOWS_SPEC_PATH in bad:
        raise LockError(f"the manifest's {WINDOWS_SPEC_PATH} entry differs from the repo file")
    if missing or bad:
        raise LockError(f"files listed in the manifest are missing: {missing}; differ: {bad}")
    return len(listed)


def build_lock_body(plan: Path, repo: Path = REPO, *, require_clean: bool = True,
                    manifest: Path | None = None) -> dict:
    text = plan.read_text(encoding="utf-8")
    _plan_checks(text)
    refs = reference_hashes(repo)
    in_plan = set(HEX64.findall(text))
    stale = [name for name, row in refs.items() if row["sha256"] not in in_plan]
    if stale:
        raise LockError(f"plan was rendered against other code; stale references: {stale}")
    _windows_check(repo)
    external = _external_from_plan(text)
    if "data_manifest_sha256" not in external or "env_lock_sha256" not in external:
        raise LockError("the plan must name the data manifest and the environment lock hashes")
    check_env_lock(external, repo)
    manifest_check = None
    if manifest is not None:
        n = check_manifest(manifest, external["data_manifest_sha256"], repo)
        manifest_check = {"path": str(manifest), "files_checked": n}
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
        "data_manifest_check": manifest_check,
        "git_commit": git_head(repo),
    }


def test_plan_hash(body: dict) -> str:
    return text_sha256(canonical_json(body))


def write_lock(plan: Path, lock: Path = LOCK, repo: Path = REPO, *, require_clean: bool = True,
               manifest: Path | None = None) -> str:
    if lock.exists():
        raise LockError(f"{lock} exists; M8 is hashed once. A new version needs a new plan file.")
    body = build_lock_body(plan, repo, require_clean=require_clean, manifest=manifest)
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
    _windows_check(repo)
    check_env_lock(stored.get("external") or {}, repo)
    return doc["test_plan_hash"]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Lock or verify the M8 test plan hash.")
    p.add_argument("command", choices=("lock", "verify"))
    p.add_argument("--plan", type=Path, default=REPO / "m8" / "test_plan.md")
    p.add_argument("--lock", type=Path, default=LOCK)
    p.add_argument("--manifest", type=Path,
                   help="lock only: the snapshot manifest.json on the server; checks it and every "
                        "file it lists")
    args = p.parse_args(argv)
    if args.manifest is not None and args.command != "lock":
        p.error("--manifest applies to lock only")
    try:
        if args.command == "lock":
            digest = write_lock(args.plan.resolve(), args.lock,
                                manifest=args.manifest.resolve() if args.manifest else None)
        else:
            digest = verify_lock(args.plan.resolve(), args.lock)
    except (LockError, HashError, FileNotFoundError) as exc:
        print(f"{args.command} refused: {exc}", file=sys.stderr)
        return 2
    print(digest)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
