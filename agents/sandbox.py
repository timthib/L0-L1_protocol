"""The L1 process: memory scope, 2-core allotment, tree kill by cgroup.kill.

cpu.max is the 2-core allotment, via CPUQuota=200%. A child can still widen
its affinity mask. The quota keeps the scope at 2 cores of runtime. cgroup.kill
on the user scope also kills a child that has called setpgrp. A failed kill fails
the cap. The scope's cpu.stat is the CPU account.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from pathlib import Path

import psutil

from agents.gpu import sample_utilization
from agents.l1 import ToolSession
from harness.budget import Descendant, RunBudget, parse_cpu_stat, user_scope_argv
from harness.treekill import kill_tree

ALLOTTED_CORES = 2


def child_can_widen_affinity() -> bool:
    """A process may call sched_setaffinity and leave the allotted pair."""
    all_cpus = sorted(os.sched_getaffinity(0))
    if len(all_cpus) < 2:
        return False
    pair = all_cpus[:ALLOTTED_CORES]
    read_fd, write_fd = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(read_fd)
        os.sched_setaffinity(0, set(pair))
        child = os.fork()
        if child == 0:
            widened = False
            try:
                os.sched_setaffinity(0, set(all_cpus))
                widened = sorted(os.sched_getaffinity(0)) == all_cpus
            except OSError:
                widened = False
            os.write(write_fd, b"1" if widened else b"0")
            os._exit(0)
        os.waitpid(child, 0)
        os.close(write_fd)
        os._exit(0)
    os.close(write_fd)
    os.waitpid(pid, 0)
    flag = os.read(read_fd, 1)
    os.close(read_fd)
    return flag == b"1"


class UidDropFailed(RuntimeError):
    """sudo -n to l0l1agent did not happen. The run stops."""


def agent_prefix() -> list[str]:
    """sudo -n to l0l1agent. A password prompt or any other failure stops the run."""
    probe = subprocess.run(
        ["sudo", "-n", "-u", "l0l1agent", "--", "true"],
        capture_output=True,
        text=True,
    )
    if probe.returncode != 0:
        raise UidDropFailed("uid drop to l0l1agent failed")
    return ["sudo", "-n", "-u", "l0l1agent", "--"]


def observed_agent_uid(root_pid: int) -> int | None:
    """Uid of the scripted L1 process under this scope, if it is visible."""
    try:
        root = psutil.Process(root_pid)
        procs = [root, *root.children(recursive=True)]
    except psutil.Error:
        return None
    found = []
    for proc in procs:
        try:
            command = proc.cmdline()
            uid = proc.uids().real
        except psutil.Error:
            continue
        if any("scripted_l1" in part for part in command):
            found.append(uid)
    if not found:
        return None
    return found[-1]


def _cgroup_from_pid(pid: int) -> str | None:
    """The scope cgroup of this process or one of its descendants."""
    try:
        root = psutil.Process(pid)
        procs = [root, *root.children(recursive=True)]
    except psutil.Error:
        return None
    for proc in procs:
        try:
            text = Path(f"/proc/{proc.pid}/cgroup").read_text(encoding="utf-8")
        except OSError:
            continue
        for line in text.splitlines():
            if line.startswith("0::") and ".scope" in line:
                return line.split("::", 1)[1]
    return None


def _descendants(cgroup: str) -> list[Descendant]:
    path = Path("/sys/fs/cgroup") / cgroup.lstrip("/") / "cgroup.procs"
    if not path.exists():
        return []
    found = []
    for line in path.read_text(encoding="utf-8").split():
        pid = int(line)
        try:
            times = psutil.Process(pid).cpu_times()
            cpu = float(times.user + times.system)
        except psutil.Error:
            cpu = 0.0
        found.append(Descendant(pid, cpu))
    return found


def _kill(pids: list[int], cgroup: str | None = None) -> None:
    """Kill the tree. PermissionError propagates and fails the cap."""
    kill_tree(cgroup, pids)


def _clean_env(gpu_index: int, repo: Path) -> dict[str, str]:
    kept = {}
    for key in ("PATH", "HOME", "LANG", "LC_ALL", "USER", "LOGNAME", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS"):
        if key in os.environ:
            kept[key] = os.environ[key]
    kept["PYTHONPATH"] = str(repo)
    kept["PYTHONUNBUFFERED"] = "1"
    kept["CUDA_VISIBLE_DEVICES"] = str(gpu_index)
    kept.pop("DASHSCOPE_API_KEY", None)
    return kept


class ScopeAccount:
    def __init__(self, budget: RunBudget, root_pid: int, gpu_index: int) -> None:
        self.budget = budget
        self.root_pid = root_pid
        self.gpu_index = gpu_index
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.cpu_thread = threading.Thread(target=self._cpu_loop, daemon=True)
        self.gpu_thread = threading.Thread(target=self._gpu_loop, daemon=True)
        self.error: str | None = None
        self.kill_failed = False
        self.descendants_alive: int | None = None
        self.cgroup: str | None = None
        self.cpu_samples = 0

    def start(self) -> None:
        self.cpu_thread.start()
        self.gpu_thread.start()

    def finish(self) -> None:
        self.stop.set()
        self.cpu_thread.join(timeout=5)
        self.gpu_thread.join(timeout=5)

    def _remember_cgroup(self) -> str | None:
        if self.cgroup is None:
            self.cgroup = _cgroup_from_pid(self.root_pid)
        return self.cgroup

    def _stop_tree(self, cgroup: str | None, pids: list[int]) -> None:
        try:
            self.descendants_alive = kill_tree(cgroup, pids)
        except PermissionError:
            self.kill_failed = True
            self.error = "PermissionError"
            self.descendants_alive = None
            raise

    def _cpu_loop(self) -> None:
        while not self.stop.is_set():
            try:
                cgroup = self._remember_cgroup()
                if cgroup:
                    self.cpu_samples += 1
                    stat_path = Path("/sys/fs/cgroup") / cgroup.lstrip("/") / "cpu.stat"
                    if stat_path.exists():
                        usage = parse_cpu_stat(stat_path.read_text(encoding="utf-8"))
                        with self.lock:
                            killed = self.budget.note_cpu_stat(usage, _descendants(cgroup))
                        if killed:
                            self._stop_tree(cgroup, killed)
                            return
            except PermissionError:
                return
            except Exception as exc:
                self.error = type(exc).__name__
            self.stop.wait(0.02)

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
                    cgroup = self._remember_cgroup()
                    pids = [item.pid for item in _descendants(cgroup)] if cgroup else observed_pids(self.root_pid)
                    self._stop_tree(cgroup, pids)
                    return
            except PermissionError:
                return
            except Exception as exc:
                self.error = type(exc).__name__
            self.stop.wait(0.5)


def run_tool_process(
    session: ToolSession,
    *,
    repo: Path,
    python: str,
    unit: str,
    gpu_index: int,
    budget: RunBudget,
    cores: list[int] | None = None,
) -> dict:
    """Run the scripted L1 inside the memory scope and serve its tool calls."""
    pair = cores if cores is not None else sorted(os.sched_getaffinity(0))[:ALLOTTED_CORES]
    cpu_list = ",".join(str(cpu) for cpu in pair)
    prefix = agent_prefix()
    # sudo resets the environment. Pass the repo in, and nothing else the agent does not need.
    inner = [
        *prefix,
        "env",
        f"PYTHONPATH={repo}",
        "PYTHONUNBUFFERED=1",
        f"CUDA_VISIBLE_DEVICES={gpu_index}",
        python,
        "-m",
        "agents.scripted_l1",
    ]
    argv = user_scope_argv(["taskset", "-c", cpu_list, *inner])
    scope_at = argv.index("--scope")
    argv = argv[: scope_at + 1] + ["--unit", unit] + argv[scope_at + 1 :]
    # A fresh scope starts at 0. The meter's first reading is only a baseline,
    # so seed it before the process runs and every later sample counts.
    budget.note_cpu_stat(0, [])
    proc = subprocess.Popen(
        argv,
        cwd=str(repo),
        env=_clean_env(gpu_index, repo),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    account = ScopeAccount(budget, proc.pid, gpu_index)
    account.start()
    assert proc.stdin is not None and proc.stdout is not None
    agent_uid = None
    try:
        for line in proc.stdout:
            if agent_uid is None:
                agent_uid = observed_agent_uid(proc.pid)
                if agent_uid != 999:
                    raise UidDropFailed("uid drop to l0l1agent failed")
            if not line.strip():
                continue
            request = json.loads(line)
            response = session.handle(request)
            proc.stdin.write(json.dumps(response) + "\n")
            proc.stdin.flush()
    finally:
        if agent_uid != 999:
            try:
                _kill(observed_pids(proc.pid), account.cgroup or _cgroup_from_pid(proc.pid))
            except PermissionError:
                account.kill_failed = True
                account.error = "PermissionError"
        proc.stdin.close()
        proc.wait(timeout=30)
        account.finish()
    if agent_uid != 999:
        raise UidDropFailed("uid drop to l0l1agent failed")
    stderr = proc.stderr.read() if proc.stderr is not None else ""
    return {
        "returncode": proc.returncode,
        "stderr_type": _stderr_type(stderr),
        "calls": session.calls,
        "submitted": len(session.submitted),
        "sandbox_uid": 999,
        "uid_drop": True,
        "affinity_cores": pair,
        "child_can_widen_affinity": child_can_widen_affinity(),
        "account_error": account.error,
        "cpu_core_seconds": budget.cpu.core_seconds,
        "gpu_seconds": budget.gpu_seconds,
        "cpu_samples": account.cpu_samples,
    }


def observed_pids(root_pid: int) -> list[int]:
    try:
        root = psutil.Process(root_pid)
        procs = [root, *root.children(recursive=True)]
    except psutil.Error:
        return [root_pid]
    return [proc.pid for proc in procs]


def _stderr_type(stderr: str) -> str | None:
    for line in stderr.splitlines():
        if line.startswith("scripted_l1 "):
            return line.split(" ", 1)[1].strip()
    return None
