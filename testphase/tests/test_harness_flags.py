"""The test phase runs harness v2 (proposed D-8): L1 job flags and the scorer's model loader."""

from __future__ import annotations

from testphase.backend import with_harness_flags
from testphase.config import HARNESS_V2
from testphase.scorer import build_model


class _T:
    def __init__(self):
        self.agent_job_base = {"GIOS": {"horizon": 24}}
        self.score_job_base = {"GIOS": {}}


def test_l1_jobs_carry_the_flags_and_originals_stay():
    orig = {1: {"T_test": _T()}}
    out = with_harness_flags(orig)
    assert out[1]["T_test"].agent_job_base["GIOS"] == {"horizon": 24, "harness_v2": HARNESS_V2,
                                                       "record_failed_code": True}
    assert orig[1]["T_test"].agent_job_base["GIOS"] == {"horizon": 24}


def test_scorer_loads_code_under_v2():
    assert HARNESS_V2 is True
    code = "import math\nclass A:\n    pass\ndef fit(h): pass\ndef predict(h, o): return [math.pi] * h.horizon\n"
    model = build_model({"code": code}, 7, "daily")
    assert callable(model.predict)


def test_lock_pins_the_harness_files_outside_testphase():
    from testphase.lockfile import EXTRA_PINNED, tree_files

    files = tree_files()
    for name in EXTRA_PINNED:
        assert name in files
    assert any(k.startswith("testphase/") for k in files)
