"""Low-overhead cgroup scope accounting and shared GPU utilization polling for 35-wide pilot."""

from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path

from harness.budget import Descendant, RunBudget, parse_cpu_stat
from harness.treekill import kill_tree
from smoke.account import _cpu_seconds, _uid

UID = os.getuid()
USER_APP_SLICE = Path(f"/sys/fs/cgroup/user.slice/user-{UID}.slice/user@{UID}.service/app.slice")


class GpuMonitor:
    """Polls nvidia-smi once per 0.5 s for all GPUs instead of once per worker thread."""

    def __init__(self, interval_s: float = 0.5) -> None:
        self.interval_s = interval_s
        self._lock = threading.Lock()
        self._utils: dict[int, float] = {}
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def start(self) -> None:
        if not self._thread.is_alive():
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=2)

    def utilization(self, gpu_index: int) -> float:
        with self._lock:
            return float(self._utils.get(gpu_index, 0.0))

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                proc = subprocess.run(
                    [
                        "nvidia-smi",
                        "--query-gpu=index,utilization.gpu",
                        "--format=csv,noheader,nounits",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=3,
                    check=False,
                )
                if proc.returncode == 0:
                    parsed: dict[int, float] = {}
                    for line in proc.stdout.splitlines():
                        parts = [p.strip() for p in line.split(",")]
                        if len(parts) == 2:
                            try:
                                parsed[int(parts[0])] = float(parts[1])
                            except ValueError:
                                continue
                    with self._lock:
                        self._utils.update(parsed)
            except Exception:
                pass
            self._stop.wait(self.interval_s)


def _scope_cgroup_rel(unit: str) -> str | None:
    candidate = USER_APP_SLICE / f"{unit}.scope"
    if candidate.exists():
        return f"/user.slice/user-{UID}.slice/user@{UID}.service/app.slice/{unit}.scope"
    return None


def _scope_pids(cgroup_rel: str | None) -> list[int]:
    if not cgroup_rel:
        return []
    procs_file = Path("/sys/fs/cgroup") / cgroup_rel.lstrip("/") / "cgroup.procs"
    if not procs_file.exists():
        return []
    try:
        return [int(line) for line in procs_file.read_text(encoding="utf-8").split() if line.strip()]
    except OSError:
        return []


def _scope_descendants(cgroup_rel: str | None) -> list[Descendant]:
    pids = _scope_pids(cgroup_rel)
    return [Descendant(pid, _cpu_seconds(pid)) for pid in pids]


class PilotScopeAccount:
    """Tracks CPU core-seconds and GPU-seconds for one systemd user scope."""

    def __init__(
        self,
        budget: RunBudget,
        root_pid: int,
        gpu_index: int,
        unit: str,
        gpu_monitor: GpuMonitor,
    ) -> None:
        self.budget = budget
        self.root_pid = root_pid
        self.gpu_index = gpu_index
        self.unit = unit
        self.gpu_monitor = gpu_monitor
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.cgroup: str | None = None
        self.seen_uid_999: bool = False
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def finish(self) -> None:
        self.stop.set()
        if self._thread.is_alive():
            self._thread.join(timeout=3)
        self.kill_scope()

    def _remember(self) -> str | None:
        if self.cgroup is not None:
            return self.cgroup
        rel = _scope_cgroup_rel(self.unit)
        if rel is not None:
            self.cgroup = rel
            return rel
        try:
            text = Path(f"/proc/{self.root_pid}/cgroup").read_text(encoding="utf-8")
            for line in text.splitlines():
                if line.startswith("0::") and self.unit in line and ".scope" in line:
                    self.cgroup = line.split("::", 1)[1]
                    return self.cgroup
        except OSError:
            pass
        return None

    def kill_scope(self) -> None:
        locked = self._remember()
        kill_file = USER_APP_SLICE / f"{self.unit}.scope" / "cgroup.kill"
        try:
            if kill_file.exists():
                kill_file.write_text("1")
        except OSError:
            pass
        pids = self.budget.supervisor.kill_pids()
        if self.root_pid not in pids:
            pids.append(self.root_pid)
        try:
            kill_tree(locked, pids)
        except Exception:
            pass

    def _loop(self) -> None:
        prev_gpu = time.monotonic()
        while not self.stop.is_set():
            try:
                locked = self._remember()
                if locked:
                    live = _scope_descendants(locked)
                    if not self.seen_uid_999:
                        for desc in live:
                            if _uid(desc.pid) == 999:
                                self.seen_uid_999 = True
                                break
                    stat_path = Path("/sys/fs/cgroup") / locked.lstrip("/") / "cpu.stat"
                    if stat_path.exists():
                        usage = parse_cpu_stat(stat_path.read_text(encoding="utf-8"))
                        with self.lock:
                            killed = self.budget.note_cpu_stat(usage, live)
                        if killed:
                            self.kill_scope()
                            return
                now = time.monotonic()
                dt = now - prev_gpu
                if dt >= 0.25:
                    util = self.gpu_monitor.utilization(self.gpu_index)
                    prev_gpu = now
                    with self.lock:
                        still_going = self.budget.note_gpu(util, dt)
                    if not still_going:
                        self.kill_scope()
                        return
            except Exception:
                pass
            self.stop.wait(0.15)
