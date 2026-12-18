"""`run` and `d0-batch`: what they refuse, what they write, and that no D0 value is printed."""

from __future__ import annotations

import json
import re

import pytest

from testphase import __main__ as cli
from testphase.backend import InProcessScorer
from testphase.d0batch import check_ready, d0_batch
from testphase.freeze import FreezeError, freeze
from testphase.lockfile import tree_sha256, write_lock
from testphase.phase import run_fold, write_units
from testphase.rehearse import SYNTHETIC, TEVAL, report_path
from testphase.runner import ScoreStore
from testphase.synthetic import SyntheticL1
from testphase.tests.conftest import all_tasks
from testphase.util import Refused, mask_numbers, read_json

PLAN_HASH = "p" * 64


def _write_lock(root):
    for kind in (TEVAL, SYNTHETIC):
        path = report_path(root, kind)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"status": "pass", "tree_sha256": tree_sha256(), "tasks_per_bank": None}))
    return write_lock(root, plan_hash=PLAN_HASH, require_clean=False,
                      reports={k: report_path(root, k) for k in (TEVAL, SYNTHETIC)})


def _args(cfg, *extra):
    return ["--root", str(cfg.root), "--search-root", str(cfg.search_root), *extra]


@pytest.fixture
def plan_ok(monkeypatch):
    import testphase.lockfile as L

    monkeypatch.setattr(L, "plan_verify", lambda *a, **k: PLAN_HASH)


# --- run ----------------------------------------------------------------------------------------

def test_run_fold_refuses_an_unfrozen_fold(cfg, entries):
    l1 = SyntheticL1()
    with pytest.raises(FreezeError):
        run_fold(cfg, 1, l1, InProcessScorer(), entries[0], log=lambda _m: None)
    assert l1.requests == []


def test_run_cli_refuses_when_the_plan_does_not_verify(cfg, monkeypatch, capsys):
    import testphase.lockfile as L

    def refuse(*_a, **_k):
        raise Refused("`python -m m8.hash_plan verify` refused: no lock")

    monkeypatch.setattr(L, "plan_verify", refuse)
    freeze(cfg, 1)
    assert cli.main(["run", "--fold", "1", *_args(cfg)]) == 2
    assert "hash_plan" in capsys.readouterr().err


def test_run_cli_refuses_without_the_testphase_lock(cfg, plan_ok, capsys):
    freeze(cfg, 1)
    assert cli.main(["run", "--fold", "1", *_args(cfg)]) == 2
    assert "lock" in capsys.readouterr().err


def test_run_cli_refuses_without_the_freeze(cfg, plan_ok, monkeypatch, capsys):
    _write_lock(cfg.root)
    called = []
    monkeypatch.setattr(cli, "_d1_for", lambda *a: called.append(a))
    assert cli.main(["run", "--fold", "1", *_args(cfg)]) == 2
    assert "not frozen" in capsys.readouterr().err
    assert not called  # refused before any data was loaded


def test_run_fold_list_and_done(ran_cfg):
    for fold in (1, 2):
        units = read_json(ran_cfg.fold_dir(fold) / "units.json")["units"]
        done = read_json(ran_cfg.fold_dir(fold) / "done.json")
        assert done["n_units"] == len(units)
        purposes = {p for u in units for p in u["purposes"]}
        assert purposes == {"elected", "rq4", "rq3"}
        roles = {u["role"] for u in units}
        assert roles == {"T_test", "T_train", "T_eval"}
        for u in units:
            assert u["seed"] == 1000 * fold + 100 * u["run_index"] + 1  # S = 1
        assert not (ran_cfg.root / "scores" / "d0").exists()


def test_the_section_10_list_cannot_change(ran_cfg):
    from testphase.plan import unit_from_dict

    doc = read_json(ran_cfg.fold_dir(1) / "units.json")
    units = [unit_from_dict(u) for u in doc["units"]][1:]
    with pytest.raises(Refused):
        write_units(ran_cfg, 1, units, doc["freeze_index_sha256"])


# --- d0-batch -----------------------------------------------------------------------------------

def test_d0_batch_refuses_until_every_active_fold_is_complete(ran_cfg):
    with pytest.raises(Refused, match="fold 3"):
        check_ready(ran_cfg, (1, 2, 3))
    with pytest.raises(Refused, match="folds 1-3"):
        check_ready(ran_cfg, (1, 3))
    (ran_cfg.fold_dir(2) / "done.json").unlink()
    with pytest.raises(Refused, match="fold 2"):
        check_ready(ran_cfg, (1, 2))


def test_d0_batch_fallback_runs_once_and_logs_no_value(ran_cfg, entries):
    d1, d0, _public = entries
    store = ScoreStore(ran_cfg.root / "scores", InProcessScorer(), ran_cfg, lambda _s: None)
    lines: list[str] = []
    summary = d0_batch(ran_cfg, (1, 2), store, d0, d1, all_tasks=all_tasks(), log=lines.append)
    assert summary["d7_fold3_dropped"] is True
    assert summary["registry_records"] > 0 and summary["analysis_load"]["references"] == 15
    assert "s_d0" not in json.dumps(summary)
    # Every D0 value the batch wrote: none may appear in what it logged.
    values = set()
    for path in (ran_cfg.root / "analysis_registry").glob("*.json"):
        value = json.loads(path.read_text())["payload"].get("s_d0")
        if isinstance(value, float):
            values.add(value)
    assert values
    text = "\n".join(lines)
    assert not any(repr(v) in text or f"{v:.3f}" in text for v in values)
    # The fit for every D0 score ended H steps before the end of D1.
    for path in (ran_cfg.root / "scores" / "d0").rglob("*.d0.json"):
        res = read_json(path)
        if res.get("fit_length") is not None:
            entry = d0[path.parent.name]
            assert res["fit_length"] == entry["n_d1"] - entry["horizon"]
    with pytest.raises(Refused, match="already ran"):
        d0_batch(ran_cfg, (1, 2), store, d0, d1, all_tasks=all_tasks(), log=lines.append)


def test_d0_batch_cli_refuses_before_loading_d0(ran_cfg, plan_ok, monkeypatch, capsys):
    import testphase.data as data

    _write_lock(ran_cfg.root)
    monkeypatch.setattr(data, "load_full_task", lambda *_a, **_k: pytest.fail("D0 was loaded"))
    assert cli.main(["d0-batch", "--folds", "1,2,3", *_args(ran_cfg)]) == 2
    err = capsys.readouterr().err
    assert "fold" in err and not re.search(r"\d+\.\d+", err)


def test_d0_batch_cli_masks_every_number(cfg, monkeypatch, capsys):
    def boom(_args):
        raise RuntimeError("s_d0 was 0.8123456 for task 7 and -1.5e-3")

    monkeypatch.setattr(cli, "_d0_batch", boom)
    assert cli.main(["d0-batch", *_args(cfg)]) == 1
    out = capsys.readouterr()
    text = out.err + out.out
    assert "RuntimeError" in text and "task 7" in text  # counts and names stay readable
    assert not re.search(r"\d\.\d|\d[eE][-+]?\d", text)


def test_mask_numbers():
    assert mask_numbers("x 0.5 and -12 and 3e-4, 1.25E+2, .75") == "x # and -12 and #, #, #"
