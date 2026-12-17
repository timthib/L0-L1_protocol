"""ServerBackend logic with the uid-999 scope stubbed out. The real scope (sudo to l0l1agent,
systemd --user, the arf python) only exists on the server; the tiny run checks it there."""

from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from experiment import server
from experiment.search import InfraError, l1_infra_failure
from harness.series import Origin, Series, Window
from pilot.bank import TrainTask
from pilot.runner import TaskTemplates


def _task(name="ARXIV", n=200):
    start = datetime(2022, 1, 1, tzinfo=timezone.utc)
    series = Series([float(i % 7) for i in range(n)], [start + timedelta(days=i) for i in range(n)])
    windows = {
        "D1_eval": Window("D1_eval", 99, tuple(Origin(i) for i in range(107, 135, 7))),
        "D1_sel": Window("D1_sel", 139, tuple(Origin(i) for i in range(147, 168, 7))),
        "D1_score": Window("D1_score", 167, tuple(Origin(i) for i in range(175, 196, 7))),
    }
    return TrainTask(task=name, series=series, train_end=99, eval_last=140, windows=windows, m=7, m_used=7,
                     frequency="daily", horizon=7, scale_ok=True, m_note="", spec={"task": name, "H": 7, "m": 7,
                                                                                    "frequency": "daily"})


class _Budget:
    def __init__(self):
        self.stop_reason = None
        self.cpu = SimpleNamespace(core_seconds=12.5)
        self.gpu_seconds = 0.0
        self.tokens = 0

    def charge_tokens(self, n):
        self.tokens += n


def _backend(monkeypatch, stdout="", stderr="", returncode=0, timed_out=False, err=None):
    sent = {}

    def fake_scope(self, module, stdin_text, unit_prefix, gpu, cpus, seq):
        sent["module"] = module
        sent["job"] = json.loads(stdin_text)
        if err is not None:
            return None, err
        acct = SimpleNamespace(lock=threading.Lock(), seen_uid_999=True)
        return {"proc": SimpleNamespace(returncode=returncode), "budget": _Budget(), "account": acct,
                "timed_out": timed_out, "stdout": stdout, "stderr": stderr, "wall_s": 3.0}, None

    monkeypatch.setattr(server.ServerBackend, "_scope", fake_scope)
    b = server.ServerBackend.__new__(server.ServerBackend)
    b.templates = {1: {"T_train": TaskTemplates({"ARXIV": _task()})}}
    b._lock = threading.Lock()
    b.cpu_only = False  # these tests check GPU assignment; D-6 is tested separately
    b._counter = 0
    b._cpus = [0, 1, 2, 3]
    b.gpus = (0, 2, 3)
    return b, sent


def _req(tmp_path):
    return {"fold": 1, "bank": "T_train", "task": "ARXIV", "seed": 1101, "framework_py": "def run(api, budget, seed):\n",
            "prompts": "p", "t_1": 6, "token_cap": 62000, "run_id": "m9-f1-l0-r1", "work_dir": str(tmp_path / "w"),
            "unit_tag": "f1l0r1"}


def test_l1_job_records_iteration_code_and_shows_d1_eval_only(monkeypatch, tmp_path):
    body = {"status": "pass", "code": "x", "tokens": 5000, "llm_calls": 6, "tool_calls": 20,
            "iterations_completed": 6, "returned": True, "run_l1_called": True,
            "iterations": [{"iteration": 1, "check": "pass", "check_error": "", "code": "x"}]}
    b, sent = _backend(monkeypatch, stdout="noise\n" + json.dumps(body) + "\n")
    res = b.run_l1(_req(tmp_path))
    job = sent["job"]
    assert sent["module"] == "smoke.agent_entry" and job["record_iteration_code"] is True
    assert len(job["series_values"]) == 141  # up to the end of D1_eval: nothing from D1_sel on
    assert res["tokens"] == 5000 and res["cpu_core_seconds"] == 12.5 and res["sandbox_uid"] == 999
    assert l1_infra_failure(res) is None
    assert not (tmp_path / "w").exists()  # scratch removed; framework trees live elsewhere


def test_l1_sandbox_failure_is_infra(monkeypatch, tmp_path):
    b, _ = _backend(monkeypatch, err={"infra_error": "sandbox: uid drop to l0l1agent failed"})
    assert l1_infra_failure(b.run_l1(_req(tmp_path)))
    b, _ = _backend(monkeypatch, stdout="", stderr="Failed to start transient scope unit\n", returncode=1)
    assert l1_infra_failure(b.run_l1(_req(tmp_path)))


def test_l1_hang_guard_is_a_real_outcome(monkeypatch, tmp_path):
    b, _ = _backend(monkeypatch, stdout="", timed_out=True)
    res = b.run_l1(_req(tmp_path))
    assert res["stop"] == "hang_guard" and l1_infra_failure(res) is None


def test_score_ops(monkeypatch):
    b, sent = _backend(monkeypatch, stdout=json.dumps({"s_sel": 0.2, "error": ""}) + "\n")
    out = b.score(fold=1, bank="T_train", task="ARXIV", code="def fit(h): pass\n", op="sel")
    assert sent["module"] == "agents.modelproc" and sent["job"]["op"] == "sel" and out["s_sel"] == 0.2
    assert set(sent["job"]) >= {"sel_window", "score_window", "eval_window", "series"}
    b, _ = _backend(monkeypatch, stdout="", timed_out=True)
    assert b.score(fold=1, bank="T_train", task="ARXIV", code="x", op="score")["error"] == "ScoreTimeout"
    b, _ = _backend(monkeypatch, stderr="sudo: a password is required", returncode=1)
    with pytest.raises(InfraError):
        b.score(fold=1, bank="T_train", task="ARXIV", code="x", op="sel")
    with pytest.raises(InfraError):  # a fold/bank that was not loaded
        b.score(fold=2, bank="T_eval", task="BFE", code="x", op="sel")


def test_runs_only_use_the_allowed_gpus(monkeypatch, tmp_path):
    b, _ = _backend(monkeypatch)
    assert [b._slot()[1] for _ in range(6)] == [0, 2, 3, 0, 2, 3]


def test_cpu_only_is_the_default_and_hides_every_gpu(monkeypatch):
    """Methodology D-6: no GPU is assigned to any L1 run or scoring job."""
    b, _ = _backend(monkeypatch)
    b.cpu_only = True
    seqs = {b._slot()[1] for _ in range(20)}
    assert seqs == {-1}
    import inspect
    assert inspect.signature(server.ServerBackend.__init__).parameters["cpu_only"].default is True

