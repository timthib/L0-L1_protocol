"""The 15 clusters and the A/B/C fold rotation.

Groups come from clusters_assigment/cluster_assignment.json. The fold table
is the one in B.2: each cluster is a test cluster in exactly one fold.
"""

from __future__ import annotations

import json
from pathlib import Path


FOLD_ROLES = {
    1: {"A": "T_train", "B": "T_eval", "C": "T_test"},
    2: {"A": "T_test", "B": "T_train", "C": "T_eval"},
    3: {"A": "T_eval", "B": "T_test", "C": "T_train"},
}


def assignment_path(repo: Path | None = None) -> Path:
    root = repo if repo is not None else Path(__file__).resolve().parents[1]
    return root / "clusters_assigment" / "cluster_assignment.json"


def load_groups(path: Path | None = None) -> dict[str, list[str]]:
    document = json.loads((path or assignment_path()).read_text(encoding="utf-8"))
    groups = {name: list(document["groups"][name]) for name in ("A", "B", "C")}
    if [len(groups[name]) for name in ("A", "B", "C")] != [5, 5, 5]:
        raise ValueError("the fold table needs groups of 5, 5 and 5")
    seen: set[str] = set()
    for members in groups.values():
        for cluster in members:
            if cluster in seen:
                raise ValueError(f"cluster {cluster} is in more than one group")
            seen.add(cluster)
    if len(seen) != 15:
        raise ValueError("G is 15")
    return groups


def all_clusters(groups: dict[str, list[str]]) -> list[str]:
    ordered: list[str] = []
    for name in ("A", "B", "C"):
        ordered.extend(groups[name])
    return ordered


def role_of(groups: dict[str, list[str]], fold: int, cluster: str) -> str:
    for name, members in groups.items():
        if cluster in members:
            return FOLD_ROLES[fold][name]
    raise KeyError(cluster)


def clusters_in_role(groups: dict[str, list[str]], fold: int, role: str) -> list[str]:
    found: list[str] = []
    for name in ("A", "B", "C"):
        if FOLD_ROLES[fold][name] == role:
            found.extend(groups[name])
    return found


def fold_where(groups: dict[str, list[str]], cluster: str, role: str) -> int:
    for fold in (1, 2, 3):
        if role_of(groups, fold, cluster) == role:
            return fold
    raise KeyError((cluster, role))
