"""The test-phase lock, and the two rehearsals end to end on fakes."""

from __future__ import annotations

import json
import shutil

import pytest

from testphase.lockfile import tree_sha256, verify_lock, write_lock
from testphase.util import Refused

PLAN = "a" * 64


@pytest.fixture
def tree(tmp_path):
    """A stand-in package outside git, so the lock hashes every file in it."""
    pkg = tmp_path / "repo" / "testphase"
    pkg.mkdir(parents=True)
    (pkg / "a.py").write_text("A = 1\n")
    (pkg / "b.py").write_text("B = 2\n")
    return pkg, tmp_path / "repo"


def _reports(root, digest, **override):
    paths = {}
    for kind in ("teval", "synthetic"):
        path = root / "rehearsal" / kind / "report.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        body = {"status": "pass", "tree_sha256": digest, "tasks_per_bank": None, "finished_utc": "t"}
        body.update(override.get(kind, {}))
        path.write_text(json.dumps(body))
        paths[kind] = path
    return paths


def _lock(root, pkg, repo, reports, plan=PLAN):
    return write_lock(root, plan_hash=plan, reports=reports, package=pkg, repo=repo, require_clean=False)


def test_lock_written_once_and_verified(tmp_path, tree):
    pkg, repo = tree
    root = tmp_path / "m11"
    doc = _lock(root, pkg, repo, _reports(root, tree_sha256(pkg, repo)))
    assert set(doc["body"]["rehearsals"]) == {"teval", "synthetic"}
    assert verify_lock(root, plan_hash=PLAN, package=pkg, repo=repo)["lock_sha256"] == doc["lock_sha256"]
    with pytest.raises(Refused, match="written once"):
        _lock(root, pkg, repo, _reports(root, tree_sha256(pkg, repo)))
    with pytest.raises(Refused, match="TEST_PLAN_HASH"):
        verify_lock(root, plan_hash="b" * 64, package=pkg, repo=repo)
    (pkg / "a.py").write_text("A = 3\n")
    with pytest.raises(Refused, match="changed since the lock"):
        verify_lock(root, package=pkg, repo=repo)


def test_an_edited_lock_file_refuses(tmp_path, tree):
    pkg, repo = tree
    root = tmp_path / "m11"
    _lock(root, pkg, repo, _reports(root, tree_sha256(pkg, repo)))
    path = root / "testphase.lock.json"
    doc = json.loads(path.read_text())
    doc["body"]["test_plan_hash"] = "c" * 64
    path.write_text(json.dumps(doc))
    with pytest.raises(Refused, match="edited"):
        verify_lock(root, package=pkg, repo=repo)


@pytest.mark.parametrize("override,match", [
    ({"teval": {"status": "fail"}}, "did not pass"),
    ({"synthetic": {"tree_sha256": "0" * 64}}, "other test-phase code"),
    ({"synthetic": {"tasks_per_bank": 1}}, "cut task list"),
])
def test_lock_needs_both_rehearsals_on_this_code(tmp_path, tree, override, match):
    pkg, repo = tree
    root = tmp_path / "m11"
    with pytest.raises(Refused, match=match):
        _lock(root, pkg, repo, _reports(root, tree_sha256(pkg, repo), **override))
    assert not (root / "testphase.lock.json").exists()


def test_lock_needs_the_reports(tmp_path, tree):
    pkg, repo = tree
    root = tmp_path / "m11"
    with pytest.raises(Refused, match="has not run"):
        _lock(root, pkg, repo, {"teval": root / "none.json"})


# --- rehearsals ---------------------------------------------------------------------------------

def _frameworks(search, tmp_path):
    """Two framework directories, as the pilot would hand them over."""
    out = tmp_path / "pilot"
    for k, src in enumerate(sorted(search.glob("runs/m9tiny-f1-*/saved/*/framework"))[:2]):
        shutil.copytree(src, out / f"fw{k}")
    return out


def test_rehearse_teval(cfg, entries, tmp_path):
    from experiment.bank import fold_banks
    from testphase.backend import InProcessScorer
    from testphase.plan import role_tasks
    from testphase.rehearse import rehearse_teval
    from testphase.synthetic import SyntheticL1

    d1 = entries[0]
    tasks = role_tasks(1, "T_eval", None)
    l1 = SyntheticL1()
    report = rehearse_teval(cfg, 1, _frameworks(cfg.search_root, tmp_path), 2, l1, InProcessScorer(),
                            {t: d1[t] for t in tasks}, sleep=lambda _s: None, log=lambda _m: None)
    assert report["status"] == "pass", report["problems"]
    assert report["l1_runs"] == 2 * len(tasks) * cfg.s
    assert report["standin_models_compared"] > 0 and report["registry_records"] > 0
    assert {r["bank"] for r in l1.requests} == {"T_eval"}
    assert not {r["task"] for r in l1.requests} & set(fold_banks(1)["T_test"])
    assert (cfg.root / "rehearsal" / "teval" / "report.json").is_file()


def test_rehearse_teval_never_takes_a_test_task(cfg, entries, tmp_path):
    from experiment.bank import fold_banks
    from testphase.backend import InProcessScorer
    from testphase.rehearse import rehearse_teval
    from testphase.synthetic import SyntheticL1

    d1 = entries[0]
    sealed = sorted(fold_banks(1)["T_test"])[0]
    with pytest.raises(Refused):
        rehearse_teval(cfg, 1, _frameworks(cfg.search_root, tmp_path), 1, SyntheticL1(), InProcessScorer(),
                       {sealed: d1[sealed]}, log=lambda _m: None)


def test_rehearse_synthetic_end_to_end(tmp_path):
    """All three folds, all 15 tasks, the D0 batch and analysis/ on the records."""
    from testphase.config import TPConfig
    from testphase.rehearse import rehearse_synthetic

    report = rehearse_synthetic(TPConfig(root=tmp_path / "m11"), r=1, s=1, outer_i=2, parallel=4,
                                log=lambda _m: None)
    assert report["status"] == "pass", report["problems"]
    assert report["tasks_per_bank"] is None and report["tree_sha256"] == tree_sha256()
    assert report["d0_models_scored"] > 0
