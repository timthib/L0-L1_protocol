from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime
from pathlib import Path

import pytest

from m8 import hash_plan, render
from m8.feasibility import CST, check_summary_s, decide, gates_at, largest_r_that_fits, wall_fit
from m8.hashing import RECORDED, REFERENCES, REPO, HashError, check_windows_spec, file_sha256, tree_sha256
from m8.tests.fixtures import INITIAL_S3, passing

START_5DEC = datetime(2026, 12, 5, 12, 0, tzinfo=CST)
START_9DEC = datetime(2026, 12, 9, 0, 0, tzinfo=CST)


# --- feasibility -----------------------------------------------------------------------------

def test_run_gate_is_reevaluated_at_the_hashed_r():
    st = INITIAL_S3["statistics"]
    assert gates_at(st, 3, 8).run_gate_pass
    assert not gates_at(st, 3, 6).run_gate_pass  # 0.2/sqrt(6) = 0.0816 > 0.072
    assert gates_at(st, 3, 6).r_min_for_run_gate == 8


def test_seed_gate_failure_stops_for_tim():
    d = decide(INITIAL_S3, start=START_5DEC)
    assert not d.ok and d.r is None and "seed gate" in d.reason


def test_b6_search_hours_match_methodology():
    w = wall_fit(3, 6, start=START_9DEC, outer_i=10)  # B.6 was written at I = 10
    assert round(w.search_hours, 1) == 168.3  # B.6: 168.3 search hours at R = 6
    assert round(w.test_hours, 1) == 24.8


def test_more_seeds_never_buy_fewer_runs():
    d = decide(passing(s=6, sd_run=0.2), start=START_9DEC, outer_i=10)
    # run gate needs R = 8; at S = 6 from 9 Dec the wall fits R = 3: stop, do not lower R.
    assert not d.ok and d.r is None and "wall fits only" in d.reason


def test_decide_takes_target_when_it_fits():
    d = decide(passing(s=4, sd_run=0.1), start=START_5DEC)
    assert d.ok and d.r == largest_r_that_fits(4, start=START_5DEC) and d.r >= 3


def test_seed_order_and_cap_are_enforced():
    doc = passing(s=4)
    doc["config"]["seeds"] = [101, 202, 303, 999]
    with pytest.raises(ValueError):
        check_summary_s(doc, 4)
    with pytest.raises(ValueError):
        check_summary_s(passing(s=4), 5)


# --- render ----------------------------------------------------------------------------------

def test_render_refuses_while_open_questions_remain(tmp_path):
    env = tmp_path / "arf.lock"
    env.write_text("@EXPLICIT\n")
    vals = render.build_values(passing(s=4, sd_run=0.1), s_confirmed=4, confirmed_by="Tim",
                               confirmed_at="2026-12-05T09:00", search_start=START_5DEC,
                               env_lock=env)
    with_open = render.TEMPLATE.read_text() + "\n> OPEN Q-TEST (test): an unsettled line.\n"
    with pytest.raises(render.RenderError, match="open question"):
        render.render(with_open, vals, draft=False)


def test_template_has_no_open_question_left():
    assert not [l for l in render.TEMPLATE.read_text().splitlines() if l.startswith("> OPEN")]


def test_render_requires_tim_and_matching_s():
    with pytest.raises(render.RenderError):
        render.build_values(passing(s=4, sd_run=0.1), s_confirmed=None, confirmed_by=None,
                            confirmed_at=None, search_start=START_5DEC)
    with pytest.raises(render.RenderError):
        render.build_values(passing(s=4, sd_run=0.1), s_confirmed=5, confirmed_by="Tim",
                            confirmed_at=None, search_start=START_5DEC)


def test_render_refuses_r_that_fails_the_run_gate(tmp_path):
    env = tmp_path / "arf.lock"
    env.write_text("@EXPLICIT\n")
    with pytest.raises(render.RenderError, match="gates do not pass"):
        render.build_values(passing(s=4, sd_run=0.2), s_confirmed=4, confirmed_by="Tim",
                            confirmed_at=None, search_start=START_5DEC, r=6, env_lock=env)


def test_draft_renders_with_open_items():
    vals = render.build_values(INITIAL_S3, s_confirmed=None, confirmed_by=None,
                               confirmed_at=None, search_start=START_5DEC, draft=True)
    text = render.render(render.TEMPLATE.read_text(), vals, draft=True)
    assert text.startswith("<!-- DRAFT")
    assert "{{S_CONFIRMED_BY}}" in text and "seed gate **FAIL**" in text


# --- hash ------------------------------------------------------------------------------------

def _mini_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    for ref in REFERENCES:
        src = REPO / ref.path
        dst = repo / ref.path
        dst.parent.mkdir(parents=True, exist_ok=True)
        if ref.kind == "tree":
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            shutil.copy2(src, dst)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-qm", "fixture"], check=True)
    return repo


def _plan(repo: Path, tmp_path: Path) -> Path:
    env = tmp_path / "arf.lock"
    env.write_text("@EXPLICIT\nhttps://example/numpy.conda#abc\n")
    vals = render.build_values(passing(s=4, sd_run=0.1), s_confirmed=4, confirmed_by="Tim",
                               confirmed_at="2026-12-05T09:00", search_start=START_5DEC,
                               env_lock=env, repo=repo, wall_kw={"scoring_parallel": 48},
                               timing_source="pilot_summary.json, test fixture")
    template = "\n".join(line for line in render.TEMPLATE.read_text().splitlines()
                         if not line.startswith("> OPEN "))
    plan = repo / "m8" / "test_plan.md"
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text(render.render(template, vals, draft=False))
    subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
    subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t",
                    "commit", "-qm", "plan"], check=True)
    return plan


def test_lock_verify_and_tamper(tmp_path):
    repo = _mini_repo(tmp_path)
    plan = _plan(repo, tmp_path)
    lock = tmp_path / "lock.json"
    digest = hash_plan.write_lock(plan, lock, repo)
    assert len(digest) == 64
    assert hash_plan.verify_lock(plan, lock, repo) == digest

    with pytest.raises(hash_plan.LockError, match="exists"):
        hash_plan.write_lock(plan, lock, repo)

    target = repo / "analysis" / "stats.py"
    target.write_text(target.read_text() + "\n# edit after hash\n")
    with pytest.raises(hash_plan.LockError, match="analysis"):
        hash_plan.verify_lock(plan, lock, repo)


def test_edited_lock_is_detected(tmp_path):
    repo = _mini_repo(tmp_path)
    plan = _plan(repo, tmp_path)
    lock = tmp_path / "lock.json"
    hash_plan.write_lock(plan, lock, repo)
    doc = json.loads(lock.read_text())
    doc["body"]["references"]["analysis"]["sha256"] = "0" * 64
    lock.write_text(json.dumps(doc))
    with pytest.raises(hash_plan.LockError, match="edited"):
        hash_plan.verify_lock(plan, lock, repo)


def test_lock_refuses_draft_and_dirty_tree(tmp_path):
    repo = _mini_repo(tmp_path)
    plan = _plan(repo, tmp_path)
    (repo / "harness" / "scoring.py").write_text("# uncommitted\n")
    with pytest.raises(hash_plan.LockError):
        hash_plan.write_lock(plan, tmp_path / "l.json", repo)
    draft = repo / "draft.md"
    draft.write_text("<!-- DRAFT -->\nx")
    with pytest.raises(hash_plan.LockError, match="DRAFT"):
        hash_plan.build_lock_body(draft, repo, require_clean=False)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), "-c", "user.email=t@t", "-c", "user.name=t", *args],
                   check=True, capture_output=True)


def test_tree_hash_ignores_caches(tmp_path):
    d = tmp_path / "t"
    (d / "__pycache__").mkdir(parents=True)
    (d / "a.py").write_text("x = 1\n")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "t/a.py")
    h = tree_sha256(d)
    (d / "__pycache__" / "a.cpython-313.pyc").write_bytes(b"\0")
    assert tree_sha256(d) == h
    (d / "b.py").write_text("")
    _git(tmp_path, "add", "t/b.py")
    assert tree_sha256(d) != h


# --- C1 hash checks (A3) ----------------------------------------------------------------------

def test_tree_hash_covers_git_tracked_files_only(tmp_path):
    d = tmp_path / "t"
    (d / "sub").mkdir(parents=True)
    (d / "a.py").write_text("x = 1\n")
    (d / "sub" / "b.py").write_text("y = 1\n")
    (tmp_path / "t2").mkdir()
    (tmp_path / "t2" / "c.py").write_text("")  # sibling with a shared prefix: not in t
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-qm", "x")
    h = tree_sha256(d)
    (d / "scratch.py").write_text("untracked\n")       # untracked: ignored
    (d / "sub" / "out.log").write_text("untracked\n")
    (tmp_path / ".gitignore").write_text("*.tmp\n")
    (d / "x.tmp").write_text("ignored\n")             # git-ignored: ignored
    assert tree_sha256(d) == h
    (d / "a.py").write_text("x = 2\n")               # tracked content as on disk counts
    assert tree_sha256(d) != h
    (d / "a.py").write_text("x = 1\n")
    _git(tmp_path, "add", "t/scratch.py")              # once tracked, it counts
    assert tree_sha256(d) != h
    # outside a git checkout there is no tracked list: refused, never a silent on-disk hash
    loose = tmp_path.parent / (tmp_path.name + "_loose")
    loose.mkdir()
    (loose / "a.py").write_text("")
    with pytest.raises(HashError, match="git"):
        tree_sha256(loose)


def test_windows_spec_is_recorded_and_checked(tmp_path):
    assert RECORDED["windows_spec"] == "58d8e3b7fab97de7a0eebdfb6f740a8de7309ba799aaaf0a337a312538d3f14a"
    assert check_windows_spec(REPO) == RECORDED["windows_spec"]
    repo = tmp_path / "r"
    spec = repo / "data" / "spec" / "windows.json"
    spec.parent.mkdir(parents=True)
    doc = json.loads((REPO / "data" / "spec" / "windows.json").read_text())
    spec.write_text(json.dumps(doc) + "\n")  # same content, other bytes
    with pytest.raises(HashError, match="differs from the recorded"):
        check_windows_spec(repo)


def test_windows_spec_refuses_blocked_task(tmp_path, monkeypatch):
    from m8 import hashing

    repo = tmp_path / "r"
    spec = repo / "data" / "spec" / "windows.json"
    spec.parent.mkdir(parents=True)
    doc = json.loads((REPO / "data" / "spec" / "windows.json").read_text())
    doc["tasks"]["FLUNET"]["status"] = "blocked"
    spec.write_text(json.dumps(doc))
    # pretend this were the recorded file, so only the blocked check can refuse it
    monkeypatch.setitem(hashing.RECORDED, "windows_spec", file_sha256(spec))
    with pytest.raises(HashError, match=r"blocked: \['FLUNET'\]"):
        check_windows_spec(repo)


def _final_kw(env: Path, repo: Path) -> dict:
    return dict(s_confirmed=4, confirmed_by="Tim", confirmed_at="2026-12-05T09:00",
                search_start=START_5DEC, env_lock=env, repo=repo, timing_source="test")


def test_render_refuses_uncommitted_windows_spec(tmp_path):
    repo = _mini_repo(tmp_path)
    env = tmp_path / "arf.lock"
    env.write_text("@EXPLICIT\n")
    render.build_values(passing(s=4, sd_run=0.1), **_final_kw(env, repo))  # committed: fine
    spec = repo / "data" / "spec" / "windows.json"
    original = spec.read_bytes()
    spec.write_bytes(original + b"\n")  # modified
    with pytest.raises(render.RenderError, match="modified or untracked"):
        render.build_values(passing(s=4, sd_run=0.1), **_final_kw(env, repo))
    spec.write_bytes(original)
    _git(repo, "rm", "-q", "--cached", "data/spec/windows.json")  # untracked, same bytes
    with pytest.raises(render.RenderError, match="modified or untracked"):
        render.build_values(passing(s=4, sd_run=0.1), **_final_kw(env, repo))
    # a draft still renders (it cannot be hashed)
    render.build_values(passing(s=4, sd_run=0.1), **dict(_final_kw(env, repo), draft=True))


def test_render_refuses_windows_spec_other_than_recorded(tmp_path, monkeypatch):
    from m8 import hashing

    repo = _mini_repo(tmp_path)
    env = tmp_path / "arf.lock"
    env.write_text("@EXPLICIT\n")
    monkeypatch.setitem(hashing.RECORDED, "windows_spec", "0" * 64)
    with pytest.raises(render.RenderError, match="windows_spec"):
        render.build_values(passing(s=4, sd_run=0.1), **_final_kw(env, repo))


def test_lock_and_verify_check_windows_spec(tmp_path, monkeypatch):
    from m8 import hashing

    repo = _mini_repo(tmp_path)
    plan = _plan(repo, tmp_path)
    lock = tmp_path / "lock.json"
    hash_plan.write_lock(plan, lock, repo)
    monkeypatch.setitem(hashing.RECORDED, "windows_spec", "0" * 64)
    with pytest.raises(hash_plan.LockError, match="windows.json"):
        hash_plan.build_lock_body(plan, repo)
    with pytest.raises(hash_plan.LockError, match="windows.json"):
        hash_plan.verify_lock(plan, lock, repo)


def test_env_lock_is_required_by_lock(tmp_path):
    repo = _mini_repo(tmp_path)
    plan = _plan(repo, tmp_path)
    env = tmp_path / "arf.lock"
    original = env.read_text()
    env.write_text(original + "# drift\n")
    with pytest.raises(hash_plan.LockError, match="differs"):
        hash_plan.write_lock(plan, tmp_path / "a.json", repo)
    env.unlink()
    with pytest.raises(hash_plan.LockError, match="missing"):
        hash_plan.write_lock(plan, tmp_path / "b.json", repo)
    assert not (tmp_path / "a.json").exists() and not (tmp_path / "b.json").exists()
    # a plan that names no environment lock is refused too
    text = plan.read_text()
    bare = repo / "m8" / "bare.md"
    bare.write_text("\n".join(l for l in text.splitlines() if "Python environment:" not in l) + "\n")
    with pytest.raises(hash_plan.LockError, match="environment lock"):
        hash_plan.build_lock_body(bare, repo, require_clean=False)


def test_env_lock_is_required_by_verify(tmp_path):
    repo = _mini_repo(tmp_path)
    plan = _plan(repo, tmp_path)
    lock = tmp_path / "lock.json"
    digest = hash_plan.write_lock(plan, lock, repo)
    env = tmp_path / "arf.lock"
    original = env.read_text()
    env.write_text(original + "# drift\n")
    with pytest.raises(hash_plan.LockError, match="differs"):
        hash_plan.verify_lock(plan, lock, repo)
    env.unlink()
    with pytest.raises(hash_plan.LockError, match="missing"):
        hash_plan.verify_lock(plan, lock, repo)
    env.write_text(original)
    assert hash_plan.verify_lock(plan, lock, repo) == digest


def test_env_lock_relative_path_resolves_against_repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "experiment_design").mkdir(parents=True)
    f = repo / "experiment_design" / "arf_env.lock"
    f.write_text("@EXPLICIT\n")
    ext = {"env_lock_path": "experiment_design/arf_env.lock", "env_lock_sha256": file_sha256(f)}
    hash_plan.check_env_lock(ext, repo)
    with pytest.raises(hash_plan.LockError, match="missing"):
        hash_plan.check_env_lock(ext, tmp_path / "elsewhere")


def _snapshot(tmp_path: Path, repo: Path) -> Path:
    """A fake server snapshot laid out as data/build_snapshot.py writes it."""
    snap = tmp_path / "snapshot"
    (snap / "harness_only").mkdir(parents=True)
    (snap / "agent_visible").mkdir()
    files = []
    for rel, body in (("harness_only/ARXIV.parquet", b"h"), ("agent_visible/ARXIV.parquet", b"a"),
                      ("drop_list.json", b'{"tasks": []}\n')):
        (snap / rel).write_bytes(body)
        files.append({"path": rel, "sha256": file_sha256(snap / rel)})
    files.append({"path": "data/spec/windows.json",
                  "sha256": file_sha256(repo / "data" / "spec" / "windows.json")})
    files.sort(key=lambda r: r["path"])
    manifest = snap / "manifest.json"
    manifest.write_text(json.dumps({"files": files}, indent=2, sort_keys=True) + "\n")
    return manifest


def _plan_naming_manifest(repo: Path, plan: Path, manifest: Path) -> None:
    text = plan.read_text().replace(RECORDED["data_manifest"], file_sha256(manifest))
    plan.write_text(text)
    _git(repo, "commit", "-qam", "plan names the test manifest")


def test_lock_checks_manifest_when_given(tmp_path):
    repo = _mini_repo(tmp_path)
    plan = _plan(repo, tmp_path)
    manifest = _snapshot(tmp_path, repo)

    # the plan names the M2 hash; this manifest file is another one
    with pytest.raises(hash_plan.LockError, match="not the plan's"):
        hash_plan.build_lock_body(plan, repo, manifest=manifest)
    with pytest.raises(hash_plan.LockError, match="missing"):
        hash_plan.build_lock_body(plan, repo, manifest=tmp_path / "none.json")

    _plan_naming_manifest(repo, plan, manifest)
    lock = tmp_path / "lock.json"
    digest = hash_plan.write_lock(plan, lock, repo, manifest=manifest)
    body = json.loads(lock.read_text())["body"]
    assert body["data_manifest_check"] == {"path": str(manifest), "files_checked": 4}
    assert hash_plan.verify_lock(plan, lock, repo) == digest
    # without --manifest the lock records that the check did not run
    assert hash_plan.build_lock_body(plan, repo)["data_manifest_check"] is None


def test_manifest_listed_files_are_checked(tmp_path):
    repo = _mini_repo(tmp_path)
    manifest = _snapshot(tmp_path, repo)
    sha = file_sha256(manifest)
    assert hash_plan.check_manifest(manifest, sha, repo) == 4
    parquet = manifest.parent / "agent_visible" / "ARXIV.parquet"
    parquet.write_bytes(b"changed")
    with pytest.raises(hash_plan.LockError, match=r"differ: \['agent_visible/ARXIV.parquet'\]"):
        hash_plan.check_manifest(manifest, sha, repo)
    parquet.unlink()
    with pytest.raises(hash_plan.LockError, match=r"missing: \['agent_visible/ARXIV.parquet'\]"):
        hash_plan.check_manifest(manifest, sha, repo)


def test_manifest_windows_entry_must_match_repo_file(tmp_path):
    repo = _mini_repo(tmp_path)
    snap = tmp_path / "snapshot"
    snap.mkdir()
    manifest = snap / "manifest.json"
    manifest.write_text(json.dumps({"files": [{"path": "data/spec/windows.json", "sha256": "0" * 64}]}))
    with pytest.raises(hash_plan.LockError, match="windows.json entry differs from the repo file"):
        hash_plan.check_manifest(manifest, file_sha256(manifest), repo)
    manifest.write_text(json.dumps({"files": [{"path": "drop_list.json", "sha256": "0" * 64}]}))
    with pytest.raises(hash_plan.LockError, match="no data/spec/windows.json entry"):
        hash_plan.check_manifest(manifest, file_sha256(manifest), repo)


def test_manifest_flag_on_the_command_line(tmp_path, monkeypatch, capsys):
    repo = _mini_repo(tmp_path)
    plan = _plan(repo, tmp_path)
    manifest = _snapshot(tmp_path, repo)
    _plan_naming_manifest(repo, plan, manifest)
    monkeypatch.setattr(hash_plan, "REPO", repo)
    real = hash_plan.write_lock
    monkeypatch.setattr(hash_plan, "write_lock",
                        lambda plan, lock, **kw: real(plan, lock, repo, **kw))
    lock = tmp_path / "lock.json"
    bad = tmp_path / "other.json"
    bad.write_text("{}")
    assert hash_plan.main(["lock", "--plan", str(plan), "--lock", str(lock), "--manifest", str(bad)]) == 2
    assert not lock.exists()
    assert hash_plan.main(["lock", "--plan", str(plan), "--lock", str(lock), "--manifest", str(manifest)]) == 0
    assert json.loads(lock.read_text())["body"]["data_manifest_check"]["files_checked"] == 4
    with pytest.raises(SystemExit):
        hash_plan.main(["verify", "--plan", str(plan), "--lock", str(lock), "--manifest", str(manifest)])


def test_final_render_needs_a_timing_source(tmp_path):
    env = tmp_path / "arf.lock"
    env.write_text("@EXPLICIT\n")
    vals = render.build_values(passing(s=4, sd_run=0.1), s_confirmed=4, confirmed_by="Tim",
                               confirmed_at=None, search_start=START_5DEC, env_lock=env)
    template = "\n".join(l for l in render.TEMPLATE.read_text().splitlines() if not l.startswith("> OPEN "))
    with pytest.raises(render.RenderError, match="TIMING_SOURCE"):
        render.render(template, vals, draft=False)


def test_b_run_scales_with_s():
    vals = render.build_values(passing(s=5, sd_run=0.1), s_confirmed=None, confirmed_by=None,
                               confirmed_at=None, search_start=START_5DEC, draft=True)
    # (I*4 + 4) * S * 5 at I = 5 (D-4), S = 5
    assert vals["L1_PER_RUN"] == "600" and vals["B_RUN_TOKENS"] == str(600 * 62000 + 100000)


def test_separate_scoring_slots_raise_the_r_that_fits():
    end = datetime(2026, 12, 19, 0, 0, tzinfo=CST)  # the old end date, where coupling binds
    coupled = largest_r_that_fits(5, start=START_5DEC, end=end, outer_i=10)
    decoupled = largest_r_that_fits(5, start=START_5DEC, end=end, scoring_parallel=48, outer_i=10)
    assert decoupled > coupled and decoupled == 8


# --- D-1, D-2, D-4, D-7, RQ4 (10-17 Dec 2026) --------------------------------------------------

START_13DEC = datetime(2026, 12, 13, 12, 0, tzinfo=CST)


def test_seed_gate_divides_by_sqrt_s_d1():
    g = gates_at(INITIAL_S3["statistics"], 3, 8)
    assert round(g.sd_seed_over_sqrt_s, 3) == 0.185 and not g.seed_gate_pass  # the debrief numbers
    assert gates_at(passing(s=3, sd_seed=0.10)["statistics"], 3, 8).seed_gate_pass  # 0.058 <= 0.072


def test_d2_waiver_runs_r8_and_is_never_inferred():
    from m8.feasibility import DEFAULT_END, check_waiver

    assert DEFAULT_END == datetime(2026, 12, 25, 18, 0, tzinfo=CST)  # D-10
    assert not decide(INITIAL_S3, start=START_13DEC).ok
    d = decide(INITIAL_S3, start=START_13DEC, waiver="D-2", rq4_extra_frameworks=4)
    assert d.ok and d.r == 8 and "waived as D-2" in d.reason and not d.gates.seed_gate_pass
    with pytest.raises(ValueError):
        check_waiver("D-2", 4)
    with pytest.raises(ValueError):
        check_waiver("D-9", 3)
    # a start too late for R = 8 is refused even under the waiver
    late = datetime(2026, 12, 20, 0, 0, tzinfo=CST)
    assert not decide(INITIAL_S3, start=late, waiver="D-2").ok


def test_waiver_must_be_declared_in_methodology(tmp_path):
    from m8.feasibility import check_waiver

    m = tmp_path / "methodology.md"
    m.write_text("no deviations here\n")
    with pytest.raises(ValueError, match="not declared"):
        check_waiver("D-2", 3, m)


def test_render_under_d2_states_the_waiver(tmp_path):
    env = tmp_path / "arf.lock"
    env.write_text("@EXPLICIT\n")
    kw = dict(s_confirmed=3, confirmed_by="Tim", confirmed_at="2026-12-12T10:00", search_start=START_13DEC,
              env_lock=env, timing_source="test")
    with pytest.raises(render.RenderError):
        render.build_values(INITIAL_S3, **kw)
    vals = render.build_values(INITIAL_S3, waiver="D-2", **kw)
    assert vals["R"] == "8" and vals["S"] == "3"
    assert "waived as deviation D-2" in vals["SEED_GATE"] and "not a pass" in vals["SEED_GATE"]
    assert vals["SD_SEED_OVER_SQRT_S"] == "0.1848" and vals["END_DATE"] == "25 Dec 2026, 18:00 CST"
    assert vals["L_RQ4"] == str(120 * 3 * 8)
    assert vals["OUTER_I"] == "5" and vals["L_SEARCH"] == "25920" and vals["L1_PER_RUN"] == "360"  # D-4
    assert vals["B_RUN_TOKENS"] == "22420000" and vals["B_RUN_CPU"] == "470160"
    with pytest.raises(render.RenderError, match="open question"):
        render.render(render.TEMPLATE.read_text() + "\n> OPEN Q-TEST (test): unsettled.\n", vals,
                      draft=False)
    settled = "\n".join(l for l in render.TEMPLATE.read_text().splitlines() if not l.startswith("> OPEN "))
    text = render.render(settled, vals, draft=False)
    assert "{{" not in text and "19 Dec" not in text.replace("moved from 19 Dec", "")


def _fake_conda(tmp_path, pip_version="1.0"):
    env = tmp_path / "env"
    (env / "bin").mkdir(parents=True)
    conda = tmp_path / "conda"
    conda.write_text("#!/bin/sh\necho '# platform: linux-64'\necho '@EXPLICIT'\n"
                     "echo 'https://conda.anaconda.org/x/numpy-1.26.4.conda#abc'\n")
    py = env / "bin" / "python"
    py.write_text(f"#!/bin/sh\necho 'pandas==2.2.2'\necho 'statsmodels=={pip_version}'\n")
    for f in (conda, py):
        f.chmod(0o755)
    return conda, env


def test_env_lock_write_once_and_check(tmp_path):
    from m8 import env_lock

    conda, env = _fake_conda(tmp_path)
    out = tmp_path / "arf_env.lock"
    args = ["--out", str(out), "--conda", str(conda), "--env", str(env)]
    assert env_lock.main(["write", *args]) == 0
    text = out.read_text()
    assert "@EXPLICIT" in text and "# pip: statsmodels==1.0" in text
    assert env_lock.main(["write", *args]) == 0  # same content: fine
    assert env_lock.main(["check", *args]) == 0
    conda2, env2 = _fake_conda(tmp_path / "b", pip_version="2.0")
    drift = ["--out", str(out), "--conda", str(conda2), "--env", str(env2)]
    assert env_lock.main(["check", *drift]) == 2
    assert env_lock.main(["write", *drift]) == 2  # never overwritten silently
    assert out.read_text() == text


def test_sizing_file_replaces_the_summary_sizing():
    import json as _json
    sizing = _json.loads((render.REPO / "m8" / "sizing_4dec.json").read_text())
    summary = passing(s=3, sd_run=0.3, mde=0.08)
    summary["statistics"]["per_run_diffs"] = [[0.1]]
    out = render.apply_sizing(summary, sizing)
    assert out["statistics"]["sigma_delta"] == 0.221 and out["statistics"]["sd_run"] == 0.200
    assert out["statistics"]["per_run_diffs"] == [[0.1]]
    assert summary["statistics"]["sd_run"] == 0.3  # the input is not changed
    bad = dict(sizing, seeds=[1, 2, 3])
    with pytest.raises(render.RenderError):
        render.apply_sizing(summary, bad)
