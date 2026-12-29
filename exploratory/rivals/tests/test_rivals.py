"""The rival run on the test phase's fake search: lists, runs, D0 summary, no value printed."""

from __future__ import annotations

import json

from exploratory.rivals import rivals as X


def _roots(ran_cfg, tmp_path):
    return X.Roots(root=tmp_path / "x1", m11=ran_cfg.root, search=ran_cfg.search_root)


def test_lists_cover_every_rival_and_reuse_test_phase_units(ran_cfg, tmp_path):
    roots = _roots(ran_cfg, tmp_path)
    for fold in (1, 2):
        new, reused, elected, cands = X.fold_lists(roots, fold)
        assert cands
        n_rivals = sum(len(c["names"]) - 1 for c in cands.values())
        assert len(new) + len(reused) == n_rivals * 5 * ran_cfg.s
        assert all(u.role == "T_test" and u.purposes == ("rival",) and not u.rq2 for u in new)
        names = {(u.run_id, u.name) for u in new + reused}
        assert not names & {(r, c["elected"]) for r, c in cands.items()}
        assert len(elected) == len(cands) * 5 * ran_cfg.s


def test_run_then_d0_summary(ran_cfg, tmp_path, entries, capsys):
    from testphase.backend import InProcessScorer
    from testphase.runner import ScoreStore
    from testphase.synthetic import SyntheticL1

    d1, d0, _ = entries
    roots = _roots(ran_cfg, tmp_path)
    before = sorted(p.as_posix() for p in ran_cfg.root.rglob("*"))
    for fold in (1, 2):
        canary = X.run_fold(roots, fold, SyntheticL1(), InProcessScorer(), d1, limit=1, sleep=lambda _s: None,
                            log=lambda _m: None)
        assert canary["done"] <= 1 or canary["new_units"] == 0
        out = X.run_fold(roots, fold, SyntheticL1(), InProcessScorer(), d1, sleep=lambda _s: None, log=lambda _m: None)
        assert out["complete"], out["failures"][:3]
    # restarting changes nothing and runs nothing
    again = X.run_fold(roots, 1, SyntheticL1(), InProcessScorer(), d1, sleep=lambda _s: None, log=lambda _m: None)
    assert again["ran_now"] == 0 and again["complete"]
    store = ScoreStore(roots.root / "scores", InProcessScorer(), X.tp_cfg(roots.root, roots.search))
    s = X.d0_and_summary(roots, store, d0, folds=(1, 2), log=lambda _m: None)
    assert s["runs"] and set(s["arms"]) <= {"l0", "no_feedback", "independent"}
    for r in s["runs"].values():
        assert 0.0 <= r["pi_frame"] <= 1.0
        assert r["regret"] >= 0.0
        assert len(r["candidates"]) == 2
    assert json.loads((roots.root / "rivals_summary.json").read_text())["label"].startswith("EXPLORATORY")
    # the test-phase root was only read
    assert sorted(p.as_posix() for p in ran_cfg.root.rglob("*")) == before
    try:
        X.d0_and_summary(roots, store, d0, folds=(1, 2), log=lambda _m: None)
        raise AssertionError("a second D0 step must refuse")
    except RuntimeError:
        pass
