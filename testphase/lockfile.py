"""The test-phase lock (test plan, section 5, third hash): `testphase.lock.json`.

It pins the test-phase runner: the SHA-256 of every git-tracked file under `testphase/`, the M8
TEST_PLAN_HASH it runs under, the git commit, and the two rehearsal reports, which must have
passed on this same code. It lives under the test-phase run root, not in the repository (writing
it into `testphase/` would change the tree it pins). Copy its `lock_sha256` off the server before
any D0 score exists. `run` and `d0-batch` refuse when the tree no longer matches.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from testphase.config import PACKAGE, REPO
from testphase.util import Refused, atomic_write_json, now_utc, read_json, sha256_file, sha256_obj

LOCK_NAME = "testphase.lock.json"
LOCK_VERSION = 1
SKIP_PARTS = {"__pycache__", ".pytest_cache"}


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=120)


# Code outside testphase/ that the test phase executes for every L1 run and check (harness v2,
# proposed D-8). The M9 launch lock pinned it for the search only; this lock pins it from here on.
EXTRA_PINNED = ("agents/l1.py", "agents/modelproc.py", "smoke/agent_entry.py")
# Whole trees the test phase executes: the scorer runs harness/ (referee, contract, checks, scoring,
# and the code scan). Rerun audit F20: the lock did not pin it, so a harness change after the lock
# went unseen. Git-tracked files only, as for testphase/.
EXTRA_PINNED_TREES = ("harness",)


def tree_files(package: Path = PACKAGE, repo: Path = REPO) -> dict[str, str]:
    """{path relative to the repo: SHA-256}. Git-tracked files when the package is in a git
    checkout; otherwise every file except caches (tests and the synthetic rehearsal). For the
    real package, EXTRA_PINNED and EXTRA_PINNED_TREES are included too."""
    out = _package_files(package, repo)
    if Path(package).resolve() == PACKAGE.resolve():
        for tree in EXTRA_PINNED_TREES:
            if (Path(repo) / tree).is_dir():
                out.update(_package_files(Path(repo) / tree, repo))
        for name in EXTRA_PINNED:
            if (Path(repo) / name).is_file():
                out[name] = sha256_file(Path(repo) / name)
    return dict(sorted(out.items()))


def _package_files(package: Path, repo: Path) -> dict[str, str]:
    package, repo = Path(package).resolve(), Path(repo).resolve()
    try:
        rel = package.relative_to(repo)
        proc = _git(repo, "ls-files", "-z", "--", str(rel))
        names = [n for n in proc.stdout.split("\0") if n] if proc.returncode == 0 else []
    except (ValueError, OSError, subprocess.SubprocessError):
        names = []
    if names:
        return {name: sha256_file(repo / name) for name in sorted(names) if (repo / name).is_file()}
    out = {}
    for path in sorted(package.rglob("*")):
        if path.is_file() and not (SKIP_PARTS & set(path.parts)) and path.suffix != ".pyc":
            try:
                key = str(path.relative_to(repo))
            except ValueError:
                key = str(path.relative_to(package.parent))
            out[key] = sha256_file(path)
    return out


def tree_sha256(package: Path = PACKAGE, repo: Path = REPO) -> str:
    return sha256_obj(tree_files(package, repo))


def tree_dirty(package: Path = PACKAGE, repo: Path = REPO) -> bool:
    try:
        rel = Path(package).resolve().relative_to(Path(repo).resolve())
        extra = (list(EXTRA_PINNED) + list(EXTRA_PINNED_TREES)
                 if Path(package).resolve() == PACKAGE.resolve() else [])
        proc = _git(Path(repo), "status", "--porcelain", "--", str(rel), *extra)
    except (ValueError, OSError, subprocess.SubprocessError):
        return False
    return proc.returncode == 0 and bool(proc.stdout.strip())


def git_head(repo: Path = REPO) -> str | None:
    try:
        proc = _git(Path(repo), "rev-parse", "HEAD")
    except (OSError, subprocess.SubprocessError):
        return None
    return proc.stdout.strip() if proc.returncode == 0 else None


def plan_verify(plan: Path | None = None, lock: Path | None = None, extra: tuple[str, ...] = ()) -> str:
    """`python -m m8.hash_plan verify` in a subprocess. Returns TEST_PLAN_HASH, or refuses."""
    cmd = [sys.executable, "-m", "m8.hash_plan", "verify"]
    if plan is not None:
        cmd += ["--plan", str(plan)]
    if lock is not None:
        cmd += ["--lock", str(lock)]
    cmd += list(extra)
    proc = subprocess.run(cmd, cwd=str(REPO), capture_output=True, text=True, timeout=1800)
    if proc.returncode != 0:
        tail = (proc.stderr.strip().splitlines() or ["no output"])[-1]
        raise Refused(f"`python -m m8.hash_plan verify` refused: {tail}")
    lines = proc.stdout.strip().splitlines()
    if not lines:
        raise Refused("`python -m m8.hash_plan verify` printed no hash")
    return lines[-1].strip()


def write_lock(root: Path, *, plan_hash: str, reports: dict[str, Path], package: Path = PACKAGE,
               repo: Path = REPO, require_clean: bool = True) -> dict:
    path = Path(root) / LOCK_NAME
    if path.exists():
        raise Refused(f"{path} exists; the test-phase lock is written once")
    if require_clean and tree_dirty(package, repo):
        raise Refused("testphase/ has uncommitted changes; commit before locking")
    files = tree_files(package, repo)
    tree = sha256_obj(files)
    rehearsals = {}
    for name, report_path in sorted(reports.items()):
        if not Path(report_path).is_file():
            raise Refused(f"rehearsal {name} has not run (no {report_path})")
        report = read_json(report_path)
        if report.get("status") != "pass":
            raise Refused(f"rehearsal {name} did not pass")
        if report.get("tree_sha256") != tree:
            raise Refused(f"rehearsal {name} ran on other test-phase code; run it again on this code")
        if report.get("tasks_per_bank") is not None:
            raise Refused(f"rehearsal {name} ran on a cut task list; run it on all tasks")
        rehearsals[name] = {"report_sha256": sha256_file(report_path), "finished_utc": report.get("finished_utc")}
    body = {"version": LOCK_VERSION, "files": files, "tree_sha256": tree, "test_plan_hash": plan_hash,
            "git_commit": git_head(repo), "rehearsals": rehearsals}
    doc = {"lock_sha256": sha256_obj(body), "body": body, "created_utc": now_utc()}
    atomic_write_json(path, doc)
    return doc


def verify_lock(root: Path, *, plan_hash: str | None = None, package: Path = PACKAGE, repo: Path = REPO) -> dict:
    path = Path(root) / LOCK_NAME
    if not path.is_file():
        raise Refused(f"no test-phase lock at {path}: rehearse, then `python -m testphase lock`")
    doc = read_json(path)
    if sha256_obj(doc["body"]) != doc["lock_sha256"]:
        raise Refused("the test-phase lock file was edited")
    live = tree_files(package, repo)
    if sha256_obj(live) != doc["body"]["tree_sha256"]:
        changed = sorted(k for k in set(live) | set(doc["body"]["files"])
                         if live.get(k) != doc["body"]["files"].get(k))
        raise Refused(f"testphase/ changed since the lock: {changed[:5]}")
    if plan_hash is not None and plan_hash != doc["body"]["test_plan_hash"]:
        raise Refused("the M8 TEST_PLAN_HASH differs from the one the test-phase lock was written under")
    return doc
