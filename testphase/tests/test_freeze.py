"""M10: the retrieval check passes on an untouched search and stops on any hash miss."""

from __future__ import annotations

import json

import pytest

from testphase.freeze import FreezeError, freeze, freeze_path, retrieval_check, verify_freeze
from testphase.util import read_json


def _run_dir(cfg, fold=1, arm="l0"):
    return cfg.search_root / "runs" / f"m9tiny-f{fold}-{arm}-r1"


def _first(paths):
    paths = sorted(paths)
    assert paths, "fixture has no such file"
    return paths[0]


def test_freeze_passes_and_is_repeatable(cfg):
    report = freeze(cfg, 1)
    assert report["status"] == "pass"
    assert report["counts"]["registry_records"] > 0 and report["counts"]["saved_objects"] > 0
    assert len(report["runs"]) == 3  # one run per arm (R = 1)
    again = freeze(cfg, 1)
    assert again["index_sha256"] == report["index_sha256"]
    assert verify_freeze(cfg, 1)["index_sha256"] == report["index_sha256"]


def test_freeze_needs_every_run_with_its_seeds(cfg):
    from dataclasses import replace

    report = retrieval_check(replace(cfg, s=3), 1)
    assert report["status"] == "fail"
    assert any("seeds" in p for p in report["problems"])
    report = retrieval_check(replace(cfg, r=2), 1)
    assert any("run directories" in p for p in report["problems"])


def _tamper_saved_object(cfg):
    path = _first(_run_dir(cfg).glob("saved/*/framework/framework.py"))
    path.write_text(path.read_text() + "\n# edited\n")


def _tamper_registry(cfg):
    path = _first(_run_dir(cfg).glob("registry/*__selected.json"))
    doc = json.loads(path.read_text())
    doc["payload"]["s_score"] = 0.5  # the stored content hash no longer matches
    path.write_text(json.dumps(doc))


def _tamper_result(cfg):
    path = _run_dir(cfg) / "result.json"
    doc = read_json(path)
    doc["elected"] = next(n for n in doc["handed_over"] if n != doc["elected"])
    path.write_text(json.dumps(doc))


def _remove_l1_doc(cfg):
    path = _first((_run_dir(cfg) / "l1").rglob("*.json"))
    path.unlink()


@pytest.mark.parametrize("tamper", [_tamper_saved_object, _tamper_registry, _tamper_result, _remove_l1_doc])
def test_freeze_stops_on_a_miss(cfg, tamper):
    tamper(cfg)
    with pytest.raises(FreezeError):
        freeze(cfg, 1)
    assert not freeze_path(cfg, 1).exists()
    assert (cfg.root / "freeze" / "fold1.failed.json").is_file()
    # The other folds are not touched by the edit.
    assert freeze(cfg, 2)["status"] == "pass"


def test_verify_freeze_sees_a_later_edit(cfg):
    freeze(cfg, 1)
    _tamper_saved_object(cfg)
    # The saved object's framework hash no longer matches its directory.
    with pytest.raises(FreezeError):
        verify_freeze(cfg, 1)


def test_a_changed_search_after_freeze_is_recorded(cfg):
    freeze(cfg, 1)
    path = _run_dir(cfg) / "result.json"
    doc = read_json(path)
    doc["note"] = "edited"
    path.write_text(json.dumps(doc))
    with pytest.raises(FreezeError):
        verify_freeze(cfg, 1)
    with pytest.raises(FreezeError):
        freeze(cfg, 1)


def test_unfrozen_fold_refuses(cfg):
    with pytest.raises(FreezeError):
        verify_freeze(cfg, 3)
