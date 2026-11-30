"""Scope accounting without psutil.

The arf interpreter can import torch and cannot import psutil. CPU core-seconds
still come from the scope's cpu.stat. Descendants are remembered by pid.
"""

from __future__ import annotations

import os
import subprocess
import threading
import time
from pathlib import Path

from agents.gpu import sample_utilization
from harness.budget import Descendant, RunBudget, parse_cpu_stat
from harness.treekill import kill_tree

AGENT_USER = "l0l1agent"
CLK = os.sysconf("SC_CLK_TCK")


def agent_prefix() -> list[str]:
    probe = subprocess.run(
        ["sudo", "-n", "-u", AGENT_USER, "--", "true"],
        capture_output=True,
        text=True,
    )
    if probe.returncode != 0:
        raise RuntimeError("uid drop to l0l1agent failed")
    return ["sudo", "-n", "-u", AGENT_USER, "--"]


def _cgroup(pid: int) -> str | None:
    try:
        text = Path(f"/proc/{pid}/cgroup").read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        if line.startswith("0::") and ".scope" in line:
            return line.split("::", 1)[1]
    return None


def _cpu_seconds(pid: int) -> float:
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except OSError:
        return 0.0
    end = stat.rfind(")")
    parts = stat[end + 2 :].split()
    if len(parts) < 15:
        return 0.0
    return (int(parts[11]) + int(parts[12])) / CLK


def _descendants(cgroup: str) -> list[Descendant]:
    path = Path("/sys/fs/cgroup") / cgroup.lstrip("/") / "cgroup.procs"
    if not path.exists():
        return []
    found = []
    for line in path.read_text(encoding="utf-8").split():
        pid = int(line)
        found.append(Descendant(pid, _cpu_seconds(pid)))
    return found


def _kill(cgroup: str | None, pids: list[int]) -> int:
    """Kill the tree. PermissionError propagates and fails the cap."""
    return kill_tree(cgroup, pids)


def _cmdline(pid: int) -> list[str]:
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return []
    return [part.decode("utf-8", "replace") for part in raw.split(b"\0") if part]


def _uid(pid: int) -> int | None:
    try:
        text = Path(f"/proc/{pid}/status").read_text(encoding="utf-8")
    except OSError:
        return None
    for line in text.splitlines():
        if line.startswith("Uid:"):
            return int(line.split()[1])
    return None


def _walk(pid: int) -> list[int]:
    listing = subprocess.run(["ps", "-eo", "pid=,ppid="], capture_output=True, text=True, check=False)
    children: dict[int, list[int]] = {}
    for line in listing.stdout.splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        child, parent = int(parts[0]), int(parts[1])
        children.setdefault(parent, []).append(child)
    found = [pid]
    index = 0
    while index < len(found):
        found.extend(child for child in children.get(found[index], []) if child not in found)
        index += 1
    return found


def seen_agent(root_pid: int) -> bool:
    for pid in _walk(root_pid):
        if _uid(pid) == 999 and any("agent_entry" in part for part in _cmdline(pid)):
            return True
    return False


class ScopeAccount:
    def __init__(self, budget: RunBudget, root_pid: int, gpu_index: int, unit: str) -> None:
        self.budget = budget
        self.root_pid = root_pid
        self.gpu_index = gpu_index
        self.unit = unit
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.cpu_thread = threading.Thread(target=self._cpu_loop, daemon=True)
        self.gpu_thread = threading.Thread(target=self._gpu_loop, daemon=True)
        self.cgroup: str | None = None
        self.kill_error: str | None = None
        self.descendants_alive: int | None = None

    def start(self) -> None:
        self.cpu_thread.start()
        self.gpu_thread.start()

    def finish(self) -> None:
        self.stop.set()
        self.cpu_thread.join(timeout=5)
        self.gpu_thread.join(timeout=5)

    def _remember(self) -> str | None:
        if self.cgroup is not None:
            return self.cgroup
        for pid in _walk(self.root_pid):
            cgroup = _cgroup(pid)
            if cgroup and self.unit in cgroup:
                self.cgroup = cgroup
                return cgroup
        return None

    def _stop_tree(self, cgroup: str | None, pids: list[int]) -> None:
        try:
            self.descendants_alive = _kill(cgroup, pids)
        except PermissionError:
            self.kill_error = "PermissionError"
            self.descendants_alive = None
            raise

    def _cpu_loop(self) -> None:
        while not self.stop.is_set():
            try:
                locked = self._remember()
                if locked:
                    stat_path = Path("/sys/fs/cgroup") / locked.lstrip("/") / "cpu.stat"
                    if stat_path.exists():
                        usage = parse_cpu_stat(stat_path.read_text(encoding="utf-8"))
                        with self.lock:
                            killed = self.budget.note_cpu_stat(usage, _descendants(locked))
                        if killed:
                            self._stop_tree(locked, killed)
                            return
            except PermissionError:
                return
            self.stop.wait(0.05)

    def _gpu_loop(self) -> None:
        previous = time.monotonic()
        while not self.stop.is_set():
            try:
                util = sample_utilization(self.gpu_index)
                now = time.monotonic()
                with self.lock:
                    still_going = self.budget.note_gpu(util, now - previous)
                previous = now
                if not still_going:
                    locked = self._remember()
                    pids = [item.pid for item in _descendants(locked)] if locked else [self.root_pid]
                    self._stop_tree(locked, pids)
                    return
            except PermissionError:
                return
            except Exception:
                pass
            self.stop.wait(0.5)
