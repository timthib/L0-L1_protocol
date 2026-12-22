"""A deterministic stand-in for the gateway and the uid-999 sandbox. No network, no data."""

from __future__ import annotations

import hashlib
import re
import threading

from harness.scoring import FAILURE_S

N_RE = re.compile(r"Write exactly (\d+) frameworks")


def _u(*parts) -> float:
    """A stable number in [0, 1) from the parts."""
    h = hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()
    return int(h[:12], 16) / float(1 << 48)


class Crash(RuntimeError):
    """Simulates the launcher process dying (not an API error)."""


class GatewayError(RuntimeError):
    """Same class name as agents.llm.GatewayError: the gateway gave up after its own retries."""


class FakeClient:
    def __init__(self, backend: "FakeBackend", run_id: str, gate, call_cap: int) -> None:
        self.backend = backend
        self.run_id = run_id
        self.gate = gate
        self.call_cap = call_cap
        self.calls = 0
        self.tokens = 0

    def complete(self, messages, seed, max_tokens):
        with self.backend.lock:
            if self.backend.l0_failures > 0:
                self.backend.l0_failures -= 1
                raise GatewayError(503)

        def send():
            self.backend._enter()
            try:
                return self._reply(messages, seed)
            finally:
                self.backend._leave()

        content, used = self.gate.run(send)
        self.calls += 1
        self.tokens += used
        return content, used

    def _reply(self, messages, seed):
        user = messages[-1]["content"]
        with self.backend.lock:
            self.backend.l0_messages.setdefault(self.run_id, []).append(user)
        m = N_RE.search(user)
        if m is None:  # the final report call
            return ("Final report. Strategy: varied prompts. J_sel: 0.123 on T_train. "
                    "Nothing from T_eval was seen.\nWhat failed: long prompts.\n"), 700
        n = int(m.group(1))
        blocks = []
        for _ in range(n):
            with self.backend.lock:
                self.backend.fw_counter += 1
                k = self.backend.fw_counter
            t_1 = 6 + int(_u("t1", self.run_id, k) * 3)
            blocks.append(
                f"<<<FRAMEWORK fw{k}>>>\n<<<PY>>>\ndef run(api, budget, seed):\n"
                f"    return api.run_l1(budget, seed)  # variant {k}\n"
                f"<<<PROMPTS>>>\nTry approach number {k}.\n<<<CONFIG>>>\nn: 2\nt_1: {t_1}\n<<<END>>>"
            )
        return "\n".join(blocks), 2000 * n


class FakeBackend:
    def __init__(self, *, infra_failures: dict | None = None, crash_after: int | None = None,
                 wrong_model: bool = False, l1_delay: float = 0.0, l0_failures: int = 0) -> None:
        self.l0_failures = l0_failures
        self.lock = threading.Lock()
        self.fw_counter = 0
        self.l0_messages: dict[str, list[str]] = {}
        self.l1_calls: dict[tuple, int] = {}
        self.score_calls: dict[tuple, int] = {}
        self.infra_failures = dict(infra_failures or {})  # (task, seed) -> remaining failing attempts
        self.crash_after = crash_after
        self.wrong_model = wrong_model
        self.l1_delay = l1_delay
        self.in_flight = 0
        self.peak = 0
        self.l1_total = 0

    def _enter(self):
        with self.lock:
            self.in_flight += 1
            self.peak = max(self.peak, self.in_flight)

    def _leave(self):
        with self.lock:
            self.in_flight -= 1

    def make_client(self, run_id, gate, call_cap):
        return FakeClient(self, run_id, gate, call_cap)

    def run_l1(self, req: dict) -> dict:
        self._enter()
        try:
            if self.l1_delay:
                import time

                time.sleep(self.l1_delay)
            key = (req["bank"], req["framework_hash"], req["task"], req["seed"])
            with self.lock:
                self.l1_total += 1
                if self.crash_after is not None and self.l1_total > self.crash_after:
                    raise Crash("simulated launcher crash")
                self.l1_calls[key] = self.l1_calls.get(key, 0) + 1
                fail_key = (req["task"], req["seed"])
                failing = self.infra_failures.get(fail_key, 0)
                if failing:
                    self.infra_failures[fail_key] = failing - 1
            if self.wrong_model:
                return {"stop": "model_id", "model": "deepseek-v4.1", "tokens": 10, "iterations": [],
                        "iterations_completed": 0}
            t_1 = int(req["t_1"])
            iterations = []
            for it in range(1, t_1 + 1):
                if failing and it == 2:
                    iterations.append({"iteration": it, "check": "fail", "check_error": "api:URLError",
                                       "api_error": "URLError", "code": "", "tokens": 0})
                    continue
                ok = _u("pass", req["framework_hash"], req["task"], req["seed"], it) < 0.7
                code = (f"# {req['framework_hash'][:8]} {req['task']} {req['seed']} it{it}\n"
                        "def fit(history):\n    return None\n"
                        "def predict(history, origin):\n    return [0.0] * history.horizon\n") if ok else ""
                iterations.append({"iteration": it, "check": "pass" if ok else "fail",
                                   "check_error": "" if ok else "invalid_output", "code": code, "tokens": 900})
            return {
                "status": "pass" if any(i["check"] == "pass" for i in iterations) else "fail",
                "code": "", "tokens": 900 * t_1, "llm_calls": t_1, "tool_calls": 4 * t_1, "t_1": t_1,
                "iterations_completed": t_1, "iterations": iterations, "returned": True,
                "run_l1_called": True, "cpu_core_seconds": 20.0 + t_1, "gpu_seconds": 0.0,
                "wall_s": 1.0, "stop": None, "error": None, "sandbox_uid": 999,
            }
        finally:
            self._leave()

    def score(self, *, fold, bank, task, code, op):
        key = (fold, task, hashlib.sha256(code.encode()).hexdigest(), op)
        with self.lock:
            self.score_calls[key] = self.score_calls.get(key, 0) + 1
        s_sel = -0.6 + 0.9 * _u("sel", task, code)
        if op == "sel":
            return {"s_sel": s_sel, "error": "", "wall_s": 0.1, "cpu_core_seconds": 0.2}
        s_score = s_sel - 0.1 + 0.2 * _u("score", task, code)
        return {"s_score": s_score, "s_eval": s_sel + 0.05, "s_sel": s_sel, "bit_identical": True,
                "error": "", "wall_s": 0.3, "cpu_core_seconds": 0.6}


__all__ = ["FakeBackend", "Crash", "FAILURE_S"]
