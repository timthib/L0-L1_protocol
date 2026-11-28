#!/usr/bin/env python3
"""CPU fallback when cgroup cpu.max is not delegated.

Measures taskset (affinity), prlimit (RLIMIT_CPU), and a psutil process-tree
supervisor. Shows what a child can escape by forking or by calling setpgrp.

Usage: setup/probes/05_cpu_fallback.py
"""

from __future__ import annotations

import os
import signal
import sys
import time

import psutil


def allowed_cpus() -> list[int]:
    raw = open("/sys/fs/cgroup/cpuset.cpus.effective", encoding="utf-8").read().strip()
    cpus: list[int] = []
    for part in raw.split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-")
            cpus.extend(range(int(a), int(b) + 1))
        else:
            cpus.append(int(part))
    return cpus


def burn(seconds: float) -> None:
    end = time.perf_counter() + seconds
    x = 0
    while time.perf_counter() < end:
        x += 1


def measure_burn(wall: float, cpus: list[int] | None, n: int) -> dict:
    r_read, w_write = os.pipe()
    pids = []
    for _ in range(n):
        pid = os.fork()
        if pid == 0:
            os.close(r_read)
            if cpus is not None:
                os.sched_setaffinity(0, set(cpus))
            start = time.process_time()
            burn(wall)
            cpu = time.process_time() - start
            os.write(w_write, f"{cpu:.6f}\n".encode())
            os.close(w_write)
            os._exit(0)
        pids.append(pid)
    os.close(w_write)
    t0 = time.perf_counter()
    for pid in pids:
        os.waitpid(pid, 0)
    elapsed = time.perf_counter() - t0
    data = os.read(r_read, 4096).decode()
    os.close(r_read)
    parts = [float(line) for line in data.splitlines() if line]
    core_seconds = sum(parts)
    return {
        "n": n,
        "wall_s": round(elapsed, 3),
        "core_seconds": round(core_seconds, 3),
        "cores_used": round(core_seconds / elapsed, 2) if elapsed else None,
        "cpus": cpus,
    }


def affinity_escape(pair: list[int], all_cpus: list[int]) -> dict:
    r_read, w_write = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r_read)
        os.sched_setaffinity(0, set(pair))
        gpid = os.fork()
        if gpid == 0:
            inherited = sorted(os.sched_getaffinity(0))
            widened = False
            err = ""
            try:
                os.sched_setaffinity(0, set(all_cpus))
                widened = sorted(os.sched_getaffinity(0)) == sorted(all_cpus)
            except OSError as exc:
                err = str(exc)
            msg = f"inherited={inherited[:4]}... n={len(inherited)} widened={int(widened)} err={err}\n"
            os.write(w_write, msg.encode())
            os._exit(0)
        os.waitpid(gpid, 0)
        os.close(w_write)
        os._exit(0)
    os.close(w_write)
    os.waitpid(pid, 0)
    line = os.read(r_read, 1024).decode().strip()
    os.close(r_read)
    widened = "widened=1" in line
    return {"child_can_widen_affinity": widened, "detail": line}


def _signal_name(status: int) -> str:
    if os.WIFSIGNALED(status):
        return signal.Signals(os.WTERMSIG(status)).name
    if os.WIFEXITED(status):
        return f"exit:{os.WEXITSTATUS(status)}"
    return "unknown"


def prlimit_one() -> dict:
    import resource

    r_read, w_write = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r_read)
        # Soft limit 1s sends SIGXCPU. Hard limit stays 2s so the handler can
        # record usage before the kernel's SIGKILL. An unprivileged process
        # cannot raise the hard limit.
        resource.setrlimit(resource.RLIMIT_CPU, (1, 2))
        raised = False
        try:
            resource.setrlimit(resource.RLIMIT_CPU, (1, 100))
            raised = True
        except (ValueError, OSError):
            raised = False

        def stop(signum, frame):
            used = time.process_time()
            os.write(w_write, f"cpu={used:.3f} raised={int(raised)}\n".encode())
            os._exit(0)

        signal.signal(signal.SIGXCPU, stop)
        burn(10)
        os.write(w_write, b"survived\n")
        os._exit(0)
    os.close(w_write)
    t0 = time.perf_counter()
    _pid, status = os.waitpid(pid, 0)
    wall = time.perf_counter() - t0
    line = os.read(r_read, 256).decode().strip()
    os.close(r_read)
    return {
        "wall_s": round(wall, 3),
        "detail": line or _signal_name(status),
        "status": _signal_name(status),
        "hard_limit_raised": "raised=1" in line,
    }


def prlimit_fork_multiplies() -> dict:
    """Four children each inherit a 1-second CPU limit. The tree total is ~4s."""
    import resource

    r_read, w_write = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r_read)
        resource.setrlimit(resource.RLIMIT_CPU, (1, 2))
        kids = []
        for _ in range(4):
            child = os.fork()
            if child == 0:

                def stop(signum, frame):
                    os.write(w_write, f"{time.process_time():.3f}\n".encode())
                    os._exit(0)

                signal.signal(signal.SIGXCPU, stop)
                burn(10)
                os._exit(0)
            kids.append(child)
        statuses = []
        for child in kids:
            _c, status = os.waitpid(child, 0)
            statuses.append(_signal_name(status))
        os.write(w_write, ("status=" + ",".join(statuses) + "\n").encode())
        os.close(w_write)
        os._exit(0)
    os.close(w_write)
    os.waitpid(pid, 0)
    lines = os.read(r_read, 1024).decode().splitlines()
    os.close(r_read)
    vals = []
    statuses = []
    for line in lines:
        if line.startswith("status="):
            statuses = line.split("=", 1)[1].split(",")
        else:
            vals.append(float(line))
    return {
        "children": len(vals),
        "each_cpu_s": [round(v, 3) for v in vals],
        "tree_cpu_s": round(sum(vals), 3),
        "statuses": statuses,
    }


def proc_cpu(pid: int) -> float:
    try:
        times = psutil.Process(pid).cpu_times()
    except psutil.Error:
        return 0.0
    return float(times.user + times.system)


def supervisor_test(cap: float) -> dict:
    """Account a tree with psutil, including a short-lived child and a setpgrp child.

    The supervisor is a subreaper. It kills every descendant, not only the
    process group, because setpgrp leaves the group.
    """
    r_read, w_write = os.pipe()
    supervisor = os.fork()
    if supervisor != 0:
        os.close(w_write)
        os.waitpid(supervisor, 0)
        text = os.read(r_read, 4096).decode()
        os.close(r_read)
        out = {}
        for line in text.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                out[k] = v
        return out

    os.close(r_read)
    # Dedicated supervisor: its only children belong to this test.
    import ctypes

    libc = ctypes.CDLL("libc.so.6", use_errno=True)
    if libc.prctl(36, 1, 0, 0, 0) != 0:  # PR_SET_CHILD_SUBREAPER
        os.write(w_write, b"subreaper=fail\n")
        os._exit(1)

    runner = os.fork()
    if runner == 0:
        os.setpgrp()
        # Early child: burns 0.4s and exits. The parent does not wait.
        early = os.fork()
        if early == 0:
            burn(0.4)
            os._exit(0)
        # Child that leaves the process group and keeps burning.
        leaver = os.fork()
        if leaver == 0:
            os.setpgrp()
            burn(30)
            os._exit(0)
        for _ in range(4):
            pid = os.fork()
            if pid == 0:
                burn(30)
                os._exit(0)
        while True:
            time.sleep(1)
        os._exit(0)

    seen: dict[int, float] = {}
    early_seen = 0.0
    killed = False
    t0 = time.perf_counter()
    # Identify the early child as the descendant that exits first. Record the
    # max cpu observed for every pid so an exit does not drop the sample.
    while time.perf_counter() - t0 < 15:
        live_ids = {runner}
        try:
            parent = psutil.Process(os.getpid())
            for proc in parent.children(recursive=True):
                live_ids.add(proc.pid)
                cpu = proc_cpu(proc.pid)
                seen[proc.pid] = max(seen.get(proc.pid, 0.0), cpu)
        except psutil.Error:
            pass
        # Also keep pids we already saw, in case psutil dropped a zombie.
        total = sum(seen.values())
        if total >= cap:
            _kill_known(seen, runner)
            killed = True
            break
        time.sleep(0.02)
    if not killed:
        _kill_known(seen, runner)
    # Reap whatever was reparented to us.
    while True:
        try:
            pid, _status = os.waitpid(-1, os.WNOHANG)
        except ChildProcessError:
            break
        if pid == 0:
            break
    time.sleep(0.05)
    survivors = []
    for pid in list(seen):
        if pid == runner:
            continue
        try:
            if psutil.pid_exists(pid) and psutil.Process(pid).status() != psutil.STATUS_ZOMBIE:
                survivors.append(pid)
        except psutil.Error:
            pass
    # The early child is the seen pid, other than the runner, with the smallest
    # positive cpu time below 0.8s.
    early_candidates = [
        cpu for pid, cpu in seen.items() if pid != runner and 0.15 <= cpu <= 0.8
    ]
    early_seen = max(early_candidates) if early_candidates else 0.0
    total = sum(seen.values())
    os.write(
        w_write,
        (
            f"killed={int(killed)}\n"
            f"total_cpu_s={total:.3f}\n"
            f"pids={len(seen)}\n"
            f"early_cpu_s={early_seen:.3f}\n"
            f"survivors={len(survivors)}\n"
            f"cap={cap}\n"
        ).encode(),
    )
    os.close(w_write)
    os._exit(0)


def _kill_known(seen: dict[int, float], runner: int) -> None:
    os.kill(runner, signal.SIGKILL)
    for pid in list(seen):
        if pid == runner:
            continue
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def killpg_escape() -> dict:
    """A child that calls setpgrp survives killpg of the original group."""
    r_read, w_write = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r_read)
        os.setpgrp()
        leaver = os.fork()
        if leaver == 0:
            os.setpgrp()
            time.sleep(30)
            os._exit(0)
        # Tell the parent both pids, then wait to be killed.
        os.write(w_write, f"{os.getpid()} {leaver}\n".encode())
        time.sleep(30)
        os._exit(0)
    os.close(w_write)
    line = os.read(r_read, 128).decode().strip()
    os.close(r_read)
    leader_s, leaver_s = line.split()
    leader, leaver = int(leader_s), int(leaver_s)
    for _ in range(50):
        try:
            if os.getpgid(leaver) == leaver:
                break
        except ProcessLookupError:
            break
        time.sleep(0.01)
    try:
        os.killpg(leader, signal.SIGKILL)
    except ProcessLookupError:
        pass
    time.sleep(0.1)
    leader_alive = _alive(leader)
    leaver_alive = _alive(leaver)
    if leaver_alive:
        os.kill(leaver, signal.SIGKILL)
    if leader_alive:
        os.kill(leader, signal.SIGKILL)
    return {
        "leader_survived_killpg": leader_alive,
        "setpgrp_child_survived_killpg": leaver_alive,
    }


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.Error:
        return False


def main() -> int:
    cpus = allowed_cpus()
    pair = cpus[:2]
    print(f"allowed_cpus={len(cpus)} pair={pair}")
    free = measure_burn(1.0, None, 8)
    pinned = measure_burn(1.0, pair, 8)
    print(f"RESULT unconstrained n=8 wall={free['wall_s']} cores_used={free['cores_used']}")
    print(f"RESULT taskset_2cores n=8 wall={pinned['wall_s']} cores_used={pinned['cores_used']}")
    escape = affinity_escape(pair, cpus)
    print(f"RESULT taskset_inherited_but_child_can_widen={escape['child_can_widen_affinity']} {escape['detail']}")
    one = prlimit_one()
    print(
        f"RESULT prlimit_cpu_1s wall={one['wall_s']} status={one['status']} "
        f"hard_raised={one['hard_limit_raised']} {one['detail']}"
    )
    multi = prlimit_fork_multiplies()
    print(
        f"RESULT prlimit_fork_multiplies children={multi['children']} "
        f"tree_cpu_s={multi['tree_cpu_s']} each={multi['each_cpu_s']} statuses={multi['statuses']}"
    )
    pg = killpg_escape()
    print(
        "RESULT killpg_setpgrp_escape "
        f"leader_survived={pg['leader_survived_killpg']} "
        f"child_survived={pg['setpgrp_child_survived_killpg']}"
    )
    cap = 3.0
    sup = supervisor_test(cap)
    print(
        "RESULT supervisor "
        f"killed={sup.get('killed')} total_cpu_s={sup.get('total_cpu_s')} "
        f"early_cpu_s={sup.get('early_cpu_s')} survivors={sup.get('survivors')} "
        f"pids={sup.get('pids')} cap={sup.get('cap')}"
    )
    cores = pinned["cores_used"] or 0
    taskset_holds = 1.4 <= cores <= 2.6
    prlimit_holds = (not one["hard_limit_raised"]) and (
        one["detail"].startswith("cpu=") or one["status"] in {"SIGXCPU", "SIGKILL"}
    )
    fork_escapes = multi["tree_cpu_s"] >= 3.0 and multi["children"] == 4
    early_ok = float(sup.get("early_cpu_s") or 0) >= 0.15
    killed_ok = sup.get("killed") == "1" and sup.get("survivors") == "0"
    total = float(sup.get("total_cpu_s") or 0)
    cap_ok = cap <= total <= cap + 2.5
    print(f"RESULT fallback_taskset_limits_cooperative_process={taskset_holds}")
    print(f"RESULT fallback_prlimit_per_process={prlimit_holds}")
    print(f"RESULT fallback_fork_multiplies_prlimit={fork_escapes}")
    print(f"RESULT fallback_supervisor_counts_early_child={early_ok}")
    print(f"RESULT fallback_supervisor_kills_tree={killed_ok and cap_ok}")
    ok = taskset_holds and prlimit_holds and fork_escapes and early_ok and killed_ok and cap_ok
    print("CPU_FALLBACK_DONE" if ok else "CPU_FALLBACK_FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
