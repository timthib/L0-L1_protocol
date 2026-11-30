"""Hard caps on tokens, GPU-seconds, and CPU core-seconds.

CPU core-seconds are the scope's cpu.stat usage_usec, children included.
The tree is stopped by killing every seen descendant by pid. cpu.max is the
2-core allotment, set by CPUQuota=200% on the scope. GPU-seconds integrate device
utilisation. There is no per-process GPU clock. LLM calls run 35 at a time.
The harness's own refit and scoring are not charged.
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import threading
from typing import Callable, Iterator


LLM_PARALLELISM = 35
MEMORY_MAX = "4G"


def parse_cpu_stat(text: str) -> int:
    """Return usage_usec from a cgroup v2 cpu.stat body."""
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[0] == "usage_usec":
            return int(parts[1])
    raise ValueError("cpu.stat has no usage_usec")


@dataclass
class Descendant:
    pid: int
    cpu_seconds: float


class TreeSupervisor:
    """Remember every descendant, including one that has already exited."""

    def __init__(self) -> None:
        self.seen: dict[int, float] = {}

    def observe(self, live: list[Descendant]) -> None:
        for proc in live:
            previous = self.seen.get(proc.pid, 0.0)
            self.seen[proc.pid] = max(previous, proc.cpu_seconds)

    def kill_pids(self) -> list[int]:
        return sorted(self.seen)


class CpuStatMeter:
    """Core-seconds from the scope counter. One number covers the whole tree."""

    def __init__(self) -> None:
        self.core_seconds = 0.0
        self._last: int | None = None

    def update(self, usage_usec: int) -> float:
        if self._last is None:
            self._last = usage_usec
            return self.core_seconds
        delta = usage_usec - self._last
        if delta < 0:
            raise ValueError("cpu.stat moved backwards")
        self._last = usage_usec
        self.core_seconds += delta / 1_000_000
        return self.core_seconds


class RunBudget:
    def __init__(self, token_cap: int, gpu_cap: float, cpu_cap: float) -> None:
        self.token_cap = token_cap
        self.gpu_cap = gpu_cap
        self.cpu_cap = cpu_cap
        self.tokens = 0
        self.gpu_seconds = 0.0
        self.cpu = CpuStatMeter()
        self.supervisor = TreeSupervisor()
        self.saved: list[str] = []
        self.stopped = False
        self.stop_reason: str | None = None
        self._chargeable = True

    @contextmanager
    def uncharged(self) -> Iterator[None]:
        """Harness refits and the reproducibility re-run are not an arm's cost."""
        previous = self._chargeable
        self._chargeable = False
        try:
            yield
        finally:
            self._chargeable = previous

    def charge_tokens(self, count: int) -> bool:
        if count < 0:
            raise ValueError("token counts are non-negative")
        if not self._chargeable:
            return True
        if self.stopped:
            return False
        self.tokens += count
        if self.tokens >= self.token_cap:
            self._stop("tokens")
        return not self.stopped

    def note_gpu(self, utilization_percent: float, dt_seconds: float) -> bool:
        """Integrate device utilisation. No process id: this container cannot see one."""
        if utilization_percent < 0 or dt_seconds < 0:
            raise ValueError("utilisation samples are non-negative")
        if not self._chargeable:
            return True
        if self.stopped:
            return False
        self.gpu_seconds += (utilization_percent / 100.0) * dt_seconds
        if self.gpu_seconds >= self.gpu_cap:
            self._stop("gpu")
        return not self.stopped

    def note_cpu_stat(self, usage_usec: int, live: list[Descendant]) -> list[int] | None:
        """Account from cpu.stat. When the cap is crossed, kill the seen tree by pid."""
        if not self._chargeable:
            return None
        if self.stopped:
            return self.supervisor.kill_pids()
        self.supervisor.observe(live)
        self.cpu.update(usage_usec)
        if self.cpu.core_seconds >= self.cpu_cap:
            self._stop("cpu")
            return self.supervisor.kill_pids()
        return None

    def save(self, model_id: str) -> bool:
        if self.stopped or not self._chargeable:
            return False
        self.saved.append(model_id)
        return True

    def _stop(self, reason: str) -> None:
        self.stopped = True
        self.stop_reason = reason


def enable_cpu_subtree() -> None:
    """Pass the cpu controller to scopes under this user manager.

    The manager's cgroup has the controller. It does not hand it to children
    until subtree_control says so, and the user owns that file.
    """
    import os
    from pathlib import Path

    uid = os.getuid()
    base = Path(f"/sys/fs/cgroup/user.slice/user-{uid}.slice/user@{uid}.service")
    for path in (
        base / "cgroup.subtree_control",
        base / "app.slice" / "cgroup.subtree_control",
    ):
        try:
            path.write_text("+cpu")
        except OSError:
            continue


def user_scope_argv(command: list[str]) -> list[str]:
    """4 GB memory cap and a 2-core cpu.max. CPUQuota=200% is that cap."""
    enable_cpu_subtree()
    return [
        "systemd-run",
        "--user",
        "--scope",
        "-p",
        f"MemoryMax={MEMORY_MAX}",
        "-p",
        "MemorySwapMax=0",
        "-p",
        "CPUQuota=200%",
        "--",
        *command,
    ]


class LlmGate:
    """At most `width` LLM calls in flight. The study width is 35, not 50."""

    def __init__(self, width: int = LLM_PARALLELISM) -> None:
        if width < 1:
            raise ValueError("width must be positive")
        self.width = width
        self._slots = threading.BoundedSemaphore(width)
        self._lock = threading.Lock()
        self.in_flight = 0
        self.peak = 0

    def run(self, fn: Callable[[], object]) -> object:
        self._slots.acquire()
        try:
            with self._lock:
                self.in_flight += 1
                self.peak = max(self.peak, self.in_flight)
            return fn()
        finally:
            with self._lock:
                self.in_flight -= 1
            self._slots.release()
