"""Where L1 runs and scoring jobs execute.

Server: L1 runs through `experiment.server.ServerBackend.run_l1` (uid 999, the gateway, the
same caps and hang guard as the search, CPU only under D-6); scoring jobs run `testphase.scorer`
in the same uid-999 scopes (2 cores, 4 GB). Tests and the synthetic rehearsal: a fake L1 and the
scorer in-process.
"""

from __future__ import annotations

import json
import os

from testphase.scorer import failed, run_job


class InProcessScorer:
    """Runs `testphase.scorer.run_job` in this process. For trusted or synthetic code only."""

    def __init__(self) -> None:
        self.calls: dict[str, int] = {}

    def score(self, job: dict) -> dict:
        self.calls[job["op"]] = self.calls.get(job["op"], 0) + 1
        return run_job(job)


class SandboxScorer:
    """Runs `python -m testphase.scorer` as uid 999 through the search backend's scope."""

    INFRA_STDERR = ("Failed to start transient scope", "Failed to connect to bus", "uid drop",
                    "UidDropFailed", "sudo:", "a password is required")

    def __init__(self, server_backend) -> None:
        self.server = server_backend

    def score(self, job: dict) -> dict:
        from experiment.search import InfraError

        op = job["op"]
        seq, gpu, cpus = self.server._slot()  # noqa: SLF001 - same slots as the search's scoring
        out, err = self.server._scope("testphase.scorer", json.dumps(job), f"m11-sc-{op}", gpu, cpus, seq)  # noqa: SLF001
        if err is not None:
            raise InfraError(err["infra_error"])
        meta = {"cpu_core_seconds": round(float(out["budget"].cpu.core_seconds), 4),
                "wall_s": round(out["wall_s"], 4)}
        if out["timed_out"]:
            return dict(failed(op, "ScoreTimeout"), **meta)
        if out["proc"].returncode != 0:
            if any(s in out["stderr"] for s in self.INFRA_STDERR):
                raise InfraError("scoring sandbox failed to start")
            return dict(failed(op, f"Exit_{out['proc'].returncode}"), **meta)
        lines = out["stdout"].strip().splitlines()
        try:
            body = json.loads(lines[-1])
        except (IndexError, ValueError):
            return dict(failed(op, "BadJSON"), **meta)
        return dict(body, **meta)


def cpu_only_environment() -> None:
    """Methodology D-6: no GPU visible to anything the test phase starts."""
    os.environ["CUDA_VISIBLE_DEVICES"] = ""


def server_backends(templates_by_fold: dict):
    """(L1 backend, scorer, closer) on the server. CPU only; there is no option to show a GPU."""
    from experiment.server import ServerBackend

    cpu_only_environment()
    server = ServerBackend(templates_by_fold, cpu_only=True)
    if not server.cpu_only:
        raise RuntimeError("the test phase runs CPU only (D-6)")
    return server, SandboxScorer(server), server.close
