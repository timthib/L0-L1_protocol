"""File and tree hashes for the M8 lock, and the list of what the test plan pins.

A tree hash is SHA-256 over sorted lines "<relative path>\\0<file sha256>\\n" for every file
under the directory that `git ls-files` lists, skipping caches. Untracked and ignored files on
disk (scratch output, local copies) never enter it; renaming, adding or removing a tracked file
changes it. A directory outside a git checkout cannot be tree-hashed.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

SKIP_DIRS = frozenset({"__pycache__", ".pytest_cache", ".mypy_cache"})
SKIP_SUFFIXES = (".pyc", ".pyo")

# Recorded values from earlier milestones. The renderer checks the live files against these.
RECORDED = {
    "cluster_assignment": "ab2ac6b46270027ca00dceb9b0f21f595114ac8294b950e1f8627629722b6654",
    "hw1": "35839c6a52a3632060670dbaf9c409c7e9cc1d46e3b2684012e679d054c7c8cf",
    "data_manifest": "315573808b08713be8f8bf92593f9a76f4ddf8d617ec05b949a5e854bd736594",
    # SHA-256 of data/spec/windows.json as built in M2 (54b297d); all 15 tasks kept.
    "windows_spec": "58d8e3b7fab97de7a0eebdfb6f740a8de7309ba799aaaf0a337a312538d3f14a",
}

WINDOWS_SPEC_PATH = "data/spec/windows.json"


class HashError(RuntimeError):
    """A pinned input cannot be hashed or does not match its record."""


@dataclass(frozen=True)
class Ref:
    name: str
    path: str  # relative to repo root
    kind: str  # "file" or "tree"
    slot: str  # template slot that carries the hash


# M8 lock: what defines the test (what is measured, on which data, judged how). Changing any of
# these after the hash changes the experiment, so it needs a new plan version and a deviation.
REFERENCES: tuple[Ref, ...] = (
    Ref("methodology", "methodology.md", "file", "METHODOLOGY_SHA256"),
    Ref("analysis", "analysis", "tree", "ANALYSIS_TREE_SHA256"),
    Ref("harness", "harness", "tree", "HARNESS_TREE_SHA256"),
    # Rerun audit F20: the L1 loop and model loader decide what a valid model is, so they define
    # the test too. Before, a change to them (the harness v2 fix) left TEST_PLAN_HASH unchanged.
    Ref("agents", "agents", "tree", "AGENTS_TREE_SHA256"),
    Ref("smoke", "smoke", "tree", "SMOKE_TREE_SHA256"),
    Ref("hw1", "harness/hw1.py", "file", "HW1_SHA256"),
    Ref("gbm", "harness/gbm.py", "file", "GBM_SHA256"),
    Ref("starting_context", "agents/context.py", "file", "STARTING_CONTEXT_SHA256"),
    Ref("cluster_assignment", "clusters_assigment/cluster_assignment.json", "file",
        "CLUSTER_ASSIGNMENT_SHA256"),
    Ref("windows_code", "data/lib", "tree", "WINDOWS_CODE_SHA256"),
    Ref("windows_spec", "data/spec/windows.json", "file", "WINDOWS_SPEC_SHA256"),
)

# Launch lock (written by experiment/runner.py when the search starts): the code that runs the
# search. It may still be finished after the M8 hash, but not changed once the search has started.
# Not pinned anywhere: monitor/ (read-only), m8/ tooling, docs, prompts.
EXECUTION_REFERENCES: tuple[Ref, ...] = (
    Ref("agents", "agents", "tree", ""),
    Ref("arms", "arms", "tree", ""),
    Ref("experiment", "experiment", "tree", ""),
    Ref("pilot", "pilot", "tree", ""),
    Ref("l1_entry", "smoke/agent_entry.py", "file", ""),
    Ref("gate", "m12/gate.py", "file", ""),  # the runner summary's valid-model rate (F5)
    Ref("gateway", "setup/gateway/llm_gateway.py", "file", ""),
    Ref("data_loaders", "data/sources", "tree", ""),
)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def text_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _git_toplevel(path: Path) -> Path:
    try:
        out = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise HashError(f"{path} is not inside a git checkout; tree hashes cover git-tracked "
                        "files only") from exc
    return Path(out.stdout.strip()).resolve()


def _tree_files(root: Path) -> list[str]:
    """Paths relative to `root` of the files `git ls-files` lists under it, sorted, caches skipped."""
    root = root.resolve()
    top = _git_toplevel(root)
    rel_root = root.relative_to(top).as_posix()
    try:
        out = subprocess.run(["git", "-C", str(top), "ls-files", "-z", "--full-name", "--", rel_root],
                             capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError) as exc:
        raise HashError(f"git ls-files failed under {root}") from exc
    prefix = "" if rel_root == "." else rel_root + "/"
    rels = []
    for raw in out.stdout.split(b"\0"):
        if not raw:
            continue
        full = raw.decode("utf-8", "surrogateescape")
        if not full.startswith(prefix):
            continue
        rel = full[len(prefix):]
        parts = rel.split("/")
        if any(part in SKIP_DIRS for part in parts) or rel.endswith(SKIP_SUFFIXES):
            continue
        rels.append(rel)
    return sorted(set(rels))


def tree_sha256(root: Path) -> str:
    """SHA-256 over the git-tracked files under `root` (their content as on disk)."""
    if not root.is_dir():
        raise FileNotFoundError(root)
    files = _tree_files(root)
    if not files:
        raise HashError(f"no git-tracked files under {root}")
    digest = hashlib.sha256()
    for rel in files:
        digest.update(f"{rel}\0{file_sha256(root / rel)}\n".encode("utf-8"))
    return digest.hexdigest()


def ref_sha256(ref: Ref, repo: Path = REPO) -> str:
    target = repo / ref.path
    return tree_sha256(target) if ref.kind == "tree" else file_sha256(target)


def reference_hashes(repo: Path = REPO, refs: tuple[Ref, ...] = REFERENCES) -> dict[str, dict]:
    return {
        ref.name: {"path": ref.path, "kind": ref.kind, "sha256": ref_sha256(ref, repo)}
        for ref in refs
    }


def canonical_json(obj: object) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def git_head(repo: Path = REPO) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"],
                             capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip() or None


def git_dirty(repo: Path = REPO, paths: tuple[str, ...] = ()) -> bool:
    try:
        out = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--", *paths],
                             capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return True
    return bool(out.stdout.strip())


def git_tag_exists(tag: str, repo: Path = REPO) -> bool:
    try:
        subprocess.run(["git", "-C", str(repo), "rev-parse", "-q", "--verify", f"refs/tags/{tag}"],
                       capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return False
    return True


def git_uncommitted(path: str, repo: Path = REPO) -> bool:
    """True when `path` is not tracked by git, or differs from HEAD (staged or not)."""
    try:
        subprocess.run(["git", "-C", str(repo), "ls-files", "--error-unmatch", "--", path],
                       capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return True
    return git_dirty(repo, (path,))


def check_windows_spec(repo: Path = REPO) -> str:
    """data/spec/windows.json must hash to the M2 record and keep every task (none "blocked")."""
    path = repo / WINDOWS_SPEC_PATH
    if not path.is_file():
        raise HashError(f"{WINDOWS_SPEC_PATH} is missing")
    digest = file_sha256(path)
    if digest != RECORDED["windows_spec"]:
        raise HashError(f"{WINDOWS_SPEC_PATH} hash {digest} differs from the recorded "
                        f"{RECORDED['windows_spec']}")
    try:
        tasks = json.loads(path.read_text(encoding="utf-8"))["tasks"]
    except (ValueError, KeyError, TypeError) as exc:
        raise HashError(f"{WINDOWS_SPEC_PATH} has no readable task table") from exc
    blocked = sorted(name for name, row in tasks.items()
                     if not isinstance(row, dict) or row.get("status") == "blocked")
    if blocked:
        raise HashError(f"{WINDOWS_SPEC_PATH} marks tasks as blocked: {blocked}")
    return digest
