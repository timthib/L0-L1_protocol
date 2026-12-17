"""Fold-priority scheduling and the per-fold marker (methodology D-7). Fakes only, no API."""

from __future__ import annotations

import json
import threading

from experiment import config as C
from experiment import runner
from experiment.runner import Launcher, PriorityRunPool, code_info, fold_marker_path, run_priority
from experiment.tests.fakes import FakeBackend
from experiment.tests.test_search import launch, small_cfg


def _start_order(log):
    return [rid for event, rid in log if event == "started"]


def _fold(rid: str) -> int:
    return int(rid.split("-f")[1].split("-")[0])


def test_priority_key_is_fold_then_arm_class_then_run_index():
    keys = {
        (f, arm, r): run_priority(f, arm, r)
        for f in (1, 2, 3) for arm in C.ARMS for r in range(1, 9)
    }
    for (f, arm, r), key in keys.items():
        # every independent run of fold f outranks every run of fold f + 1
        if arm == "independent" and f < 3:
            assert all(key < keys[(f + 1, a, q)] for a in C.ARMS for q in range(1, 9))
        # within a fold, L0 and no-feedback runs outrank independent runs
        if arm != "independent":
            assert all(key < keys[(f, "independent", q)] for q in range(1, 9))
    assert run_priority(1, "l0", 2) < run_priority(1, "no_feedback", 3)
    assert run_priority(1, "no_feedback", 1) < run_priority(1, "l0", 2)


def test_pool_starts_the_smallest_key_not_the_first_queued():
    started = []
    release = threading.Event()
    with PriorityRunPool(1) as pool:
        blocker = pool.submit((0,), release.wait)  # holds the only worker while the queue fills
        futs = [pool.submit(key, started.append, name) for key, name in
                (((2, 0, 1), "f2-l0"), ((2, 0, 2), "f2-nf"), ((1, 1, 1), "f1-ind"), ((1, 0, 3), "f1-l0-r3"))]
        release.set()
    assert blocker.result() is True
    assert all(f.done() for f in futs)
    assert started == ["f1-l0-r3", "f1-ind", "f2-l0", "f2-nf"]


def test_pool_passes_exceptions_through_the_future():
    with PriorityRunPool(2) as pool:
        fut = pool.submit((1,), lambda: 1 / 0)
    assert isinstance(fut.exception(), ZeroDivisionError)


def test_fold1_independent_runs_start_before_fold2_remaining_runs(tmp_path):
    cfg = small_cfg(tmp_path / "root", folds=(1, 2), r=2, s=1, outer_i=1, tasks_per_bank=1,
                    max_concurrent_runs=2)
    launcher, summary = launch(cfg, FakeBackend())
    assert summary["runs_done"] == 12, summary["runs_not_done"]
    log = launcher.schedule_log
    order = _start_order(log)
    assert sorted(order) == sorted(j.run_id for j in launcher.jobs)  # each run started exactly once

    ind_f1 = [cfg.run_id(1, "independent", r) for r in cfg.runs]
    checked = 0
    for ind in ind_f1:
        queued_at = log.index(("queued", ind))
        started_before = {rid for event, rid in log[:queued_at] if event == "started"}
        waiting_f2 = [j.run_id for j in launcher.jobs if j.fold == 2 and j.run_id not in started_before]
        for rid in waiting_f2:
            assert order.index(ind) < order.index(rid), (ind, rid, order)
            checked += 1
    # Not vacuous: fold 2's runs were already queued, ahead of fold 1's independent runs, when
    # those were queued (first in, first out would have started them first).
    assert checked > 0
    first_ind_queue = min(log.index(("queued", i)) for i in ind_f1)
    assert all(log.index(("queued", cfg.run_id(2, a, r))) < first_ind_queue
               for a in ("l0", "no_feedback") for r in cfg.runs)
    assert summary["folds_done"] == [1, 2]


def test_first_in_first_out_would_break_the_fold_order(tmp_path, monkeypatch):
    """The same launch with a constant key (FIFO) starts fold 2 before fold 1's independent runs."""
    monkeypatch.setattr(runner, "run_priority", lambda fold, arm, run_index: ())
    cfg = small_cfg(tmp_path / "root", folds=(1, 2), r=2, s=1, outer_i=1, tasks_per_bank=1,
                    max_concurrent_runs=2)
    launcher, summary = launch(cfg, FakeBackend())
    assert summary["runs_done"] == 12
    order = _start_order(launcher.schedule_log)
    first_ind = min(order.index(cfg.run_id(1, "independent", r)) for r in cfg.runs)
    assert any(_fold(rid) == 2 for rid in order[:first_ind])


def test_fold_done_marker_written_when_every_run_of_the_fold_finished(tmp_path):
    cfg = small_cfg(tmp_path / "root", folds=(1, 2), r=1, s=1, outer_i=1, tasks_per_bank=1)
    launcher, summary = launch(cfg, FakeBackend())
    assert summary["runs_done"] == 6
    for fold in (1, 2):
        marker = fold_marker_path(cfg.root, fold)
        assert marker == cfg.root / f"fold_{fold}.done"
        doc = json.loads(marker.read_text())
        assert doc["fold"] == fold
        assert set(doc["runs"]) == {cfg.run_id(fold, arm, 1) for arm in C.ARMS}
        for rid, entry in doc["runs"].items():
            res = json.loads((cfg.root / "runs" / rid / "result.json").read_text())
            assert entry["elected_framework_hash"] == res["elected_framework_hash"]
            assert len(entry["result_sha256"]) == 64


def test_no_marker_for_an_unfinished_fold_and_resume_writes_it(tmp_path):
    cfg = small_cfg(tmp_path / "root", s=1, outer_i=1, tasks_per_bank=1)
    first = FakeBackend(crash_after=4)
    _, s1 = launch(cfg, first)
    assert s1["runs_done"] < 3
    assert not fold_marker_path(cfg.root, 1).exists()
    assert s1["folds_done"] == []
    second = FakeBackend()
    second.fw_counter = first.fw_counter
    _, s2 = launch(cfg, second)
    assert s2["runs_done"] == 3, s2["runs_not_done"]
    assert fold_marker_path(cfg.root, 1).exists()
    assert not set(first.l1_calls) & set(second.l1_calls)  # resume reran no finished L1 run


def test_resume_over_a_finished_fold_keeps_or_restores_the_marker(tmp_path):
    cfg = small_cfg(tmp_path / "root", s=1, outer_i=1, tasks_per_bank=1)
    launch(cfg, FakeBackend())
    marker = fold_marker_path(cfg.root, 1)
    before = marker.read_text()
    # a relaunch over a complete fold reruns nothing and leaves the marker as it was
    again = FakeBackend()
    launcher, s2 = launch(cfg, again)
    assert s2["runs_done"] == 3 and again.l1_total == 0 and again.l0_messages == {}
    assert marker.read_text() == before
    assert sorted(_start_order(launcher.schedule_log)) == sorted(j.run_id for j in launcher.jobs)
    # the marker is lost (say, a partial copy back): the next relaunch writes it again
    marker.unlink()
    third = FakeBackend()
    _, s3 = launch(cfg, third)
    assert s3["runs_done"] == 3 and third.l1_total == 0
    assert json.loads(marker.read_text())["runs"] == json.loads(before)["runs"]


def test_launcher_uses_the_priority_pool(tmp_path):
    cfg = small_cfg(tmp_path / "root", arms=("l0",), s=1, outer_i=1, tasks_per_bank=1)
    launcher = Launcher(cfg, FakeBackend(), code_info(None, None, None), sleep=lambda s: None)
    launcher.run()
    assert isinstance(launcher.run_pool, PriorityRunPool)
