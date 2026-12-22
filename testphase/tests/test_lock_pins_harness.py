"""F20: the test-phase lock pins harness/, which the scorer runs."""

from __future__ import annotations

import shutil
import subprocess

from testphase import lockfile


def test_real_tree_includes_every_tracked_harness_file():
    files = lockfile.tree_files()
    tracked = subprocess.run(["git", "-C", str(lockfile.REPO), "ls-files", "--", "harness"],
                             capture_output=True, text=True, check=True).stdout.split()
    assert tracked and set(tracked) <= set(files)
    assert "harness/referee.py" in files and "harness/scoring.py" in files


def test_a_harness_change_changes_the_tree_hash(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    for name in ("testphase", "harness"):
        shutil.copytree(lockfile.REPO / name, repo / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x"],
                   check=True)
    monkeypatch.setattr(lockfile, "PACKAGE", repo / "testphase")
    before = lockfile.tree_sha256(repo / "testphase", repo)
    assert not lockfile.tree_dirty(repo / "testphase", repo)
    (repo / "harness" / "scoring.py").write_text("# changed\n", encoding="utf-8")
    assert lockfile.tree_sha256(repo / "testphase", repo) != before
    assert lockfile.tree_dirty(repo / "testphase", repo)
