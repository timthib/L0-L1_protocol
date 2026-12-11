"""File and tree hashes for the M8 lock, and the list of what the test plan pins.

A tree hash is SHA-256 over sorted lines "<relative path>\\0<file sha256>\\n" for every file
under the directory, skipping caches. Renaming, adding or removing a file changes it.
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
}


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


def _tree_files(root: Path) -> list[Path]:
    out = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in SKIP_DIRS for part in rel.parts):
            continue
        if path.name.endswith(SKIP_SUFFIXES):
            continue
        out.append(path)
    return sorted(out, key=lambda p: p.relative_to(root).as_posix())


def tree_sha256(root: Path) -> str:
    if not root.is_dir():
        raise FileNotFoundError(root)
    digest = hashlib.sha256()
    for path in _tree_files(root):
        rel = path.relative_to(root).as_posix()
        digest.update(f"{rel}\0{file_sha256(path)}\n".encode("utf-8"))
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
