"""Shared fixtures: a small fake search (the real M9 runner on `experiment/tests/fakes.FakeBackend`),
synthetic series with a fake D0, and test-phase configs on copies of it. No API, no data, no D0."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from testphase.config import TPConfig

R, S, OUTER_I = 1, 1, 2


def all_tasks() -> tuple[str, ...]:
    from experiment.bank import load_groups

    return tuple(sorted(t for members in load_groups().values() for t in members))


@pytest.fixture(scope="session")
def entries():
    from testphase.synthetic import synthetic_entries

    d1, d0, public = synthetic_entries(all_tasks())
    return d1, d0, public


@pytest.fixture(scope="session")
def search_template(tmp_path_factory) -> Path:
    from testphase.synthetic import build_search

    root = tmp_path_factory.mktemp("search") / "search"
    build_search(root, r=R, s=S, outer_i=OUTER_I, tasks_per_bank=1)
    return root


def make_cfg(base: Path, search: Path) -> TPConfig:
    return TPConfig(root=base / "m11", search_root=search, r=R, s=S, parallel_gate=4, score_parallel=4,
                    infra_retries=0, infra_backoff_s=(0.0,))


@pytest.fixture
def cfg(tmp_path, search_template) -> TPConfig:
    """A fresh copy of the fake search and an empty test-phase root."""
    search = tmp_path / "search"
    shutil.copytree(search_template, search)
    return make_cfg(tmp_path, search)


@pytest.fixture(scope="session")
def ran_folds(tmp_path_factory, search_template, entries):
    """Folds 1 and 2 frozen and run (fake L1, real scoring). Copy before writing to it."""
    from testphase.backend import InProcessScorer
    from testphase.freeze import freeze
    from testphase.phase import run_fold
    from testphase.synthetic import SyntheticL1

    base = tmp_path_factory.mktemp("ran")
    search = base / "search"
    shutil.copytree(search_template, search)
    c = make_cfg(base, search)
    d1, _d0, _public = entries
    for fold in (1, 2):
        freeze(c, fold)
        out = run_fold(c, fold, SyntheticL1(), InProcessScorer(), d1, sleep=lambda _s: None, log=lambda _m: None)
        assert out["complete"], out["result"]["failures"][:3]
    return base


@pytest.fixture
def ran_cfg(tmp_path, ran_folds) -> TPConfig:
    """A writable copy of `ran_folds`. The freeze records name the search root, so the copy keeps
    the same absolute search path by pointing at the original (read only in these tests)."""
    shutil.copytree(ran_folds / "m11", tmp_path / "m11")
    return make_cfg(tmp_path, ran_folds / "search")
