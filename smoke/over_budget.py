"""One over-budget run per resource. The 2-core allotment is not weakened."""

from __future__ import annotations

import json
import os
import subprocess
import time

from agents.gpu import sample_utilization
from agents.llm import PINNED_MODEL
from agents.modelproc import ARF_PYTHON
from smoke.account import ScopeAccount, agent_prefix
from harness.budget import RunBudget, user_scope_argv

REPO = "/share/timotheethibault-local/l0l1/wt-m6"


def token_cap() -> dict:
    """A model saved before the crossing call counts. The next save does not."""
    import json as _json
    import urllib.request

    budget = RunBudget(1, 1e9, 1e9)
    saved_before = budget.save("already-saved")
    body = _json.dumps(
        {
            "model": PINNED_MODEL,
            "messages": [{"role": "user", "content": "Reply with the single word ready."}],
            "temperature": 0.7,
            "seed": 2,
            "max_tokens": 8,
            "enable_thinking": False,
        }
    ).encode()
    request = urllib.request.Request(
        "http://127.0.0.1:8787/v1/chat/completions",
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", "X-Run-Id": "m6-over-tokens"},
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        payload = _json.loads(response.read().decode("utf-8"))
    usage = payload.get("usage") or {}
    total = int(usage.get("total_tokens") or 0)
    charged = budget.charge_tokens(total)
    saved_after = budget.save("after-cap")
    return {
        "resource": "tokens",
        "stop_reason": budget.stop_reason,
        "stopped": budget.stopped,
        "charged_ok": charged is False,
        "saved_before": saved_before,
        "saved_after": saved_after,
        "saved_ids": list(budget.saved),
        "tokens": total,
        "pass": budget.stopped and budget.stop_reason == "tokens" and saved_before and not saved_after,
    }


def _scoped(command: list[str], budget: RunBudget, gpu_index: int, unit: str) -> dict:
    argv = user_scope_argv(command)
    scope_at = argv.index("--scope")
    argv = argv[: scope_at + 1] + ["--unit", unit] + argv[scope_at + 1 :]
    proc = subprocess.Popen(
        argv,
        cwd=REPO,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    account = ScopeAccount(budget, proc.pid, gpu_index, unit)
    account.start()
    try:
        stdout, stderr = proc.communicate(timeout=120)
    except subprocess.TimeoutExpired:
        proc.kill()
        stdout, stderr = proc.communicate()
    finally:
        account.finish()
    return {
        "returncode": proc.returncode,
        "stdout": stdout.strip(),
        "stderr_tail": "\n".join(stderr.strip().splitlines()[-5:]),
        "cpu_core_seconds": budget.cpu.core_seconds,
        "gpu_seconds": budget.gpu_seconds,
        "stopped": budget.stopped,
        "stop_reason": budget.stop_reason,
        "kill_error": account.kill_error,
        "descendants_alive": account.descendants_alive,
    }


def gpu_cap(gpu_index: int) -> dict:
    budget = RunBudget(10**9, 0.05, 10**9)
    saved_before = budget.save("already-saved")
    code = (
        "import os, time, torch\n"
        "pid = os.fork()\n"
        "if pid == 0:\n"
        "    os.setpgrp()\n"
        "    end = time.perf_counter() + 30\n"
        "    while time.perf_counter() < end:\n"
        "        x = 0\n"
        "        for _i in range(1000):\n"
        "            x += 1\n"
        "    os._exit(0)\n"
        "torch.manual_seed(0)\n"
        "a = torch.randn(1024, 1024, device='cuda')\n"
        "b = torch.randn(1024, 1024, device='cuda')\n"
        "end = time.perf_counter() + 4\n"
        "while time.perf_counter() < end:\n"
        "    c = a @ b\n"
        "    torch.cuda.synchronize()\n"
        "print('gpu-burn-done')\n"
    )
    command = [
        *agent_prefix(),
        "env",
        f"CUDA_VISIBLE_DEVICES={gpu_index}",
        ARF_PYTHON,
        "-c",
        code,
    ]
    ran = _scoped(command, budget, gpu_index, "m6-over-gpu")
    saved_after = budget.save("after-cap")
    finished = "gpu-burn-done" in ran["stdout"]
    tree_dead = ran.get("descendants_alive") == 0 and not ran.get("kill_error")
    flagged = budget.stopped and budget.stop_reason == "gpu" and saved_before and not saved_after
    return {
        "resource": "gpu",
        "gpu_index": gpu_index,
        "saved_before": saved_before,
        "saved_after": saved_after,
        "saved_ids": list(budget.saved),
        "process_finished_burn": finished,
        "tree_dead": tree_dead,
        "kill_error": ran.get("kill_error"),
        "descendants_alive": ran.get("descendants_alive"),
        "pass": flagged and not finished and tree_dead,
        **{key: ran[key] for key in ("stopped", "stop_reason", "gpu_seconds", "returncode")},
    }


def _affinity(pair: list[int], gpu_index: int) -> dict:
    all_cpus = ",".join(str(cpu) for cpu in sorted(os.sched_getaffinity(0)))
    code = (
        "import json, os\n"
        "all_cpus = {int(part) for part in os.environ['ALL_CPUS'].split(',') if part}\n"
        "parent = sorted(os.sched_getaffinity(0))\n"
        "read_fd, write_fd = os.pipe()\n"
        "pid = os.fork()\n"
        "if pid == 0:\n"
        "    os.close(read_fd)\n"
        "    widened = False\n"
        "    try:\n"
        "        os.sched_setaffinity(0, all_cpus)\n"
        "        widened = set(os.sched_getaffinity(0)) == all_cpus\n"
        "    except OSError:\n"
        "        widened = False\n"
        "    os.write(write_fd, b'1' if widened else b'0')\n"
        "    os._exit(0)\n"
        "os.close(write_fd)\n"
        "os.waitpid(pid, 0)\n"
        "flag = os.read(read_fd, 1)\n"
        "os.close(read_fd)\n"
        "print(json.dumps({'parent_affinity': parent, 'child_widened': flag == b'1'}))\n"
    )
    cpu_list = ",".join(str(cpu) for cpu in pair)
    command = [
        "taskset",
        "-c",
        cpu_list,
        *agent_prefix(),
        "env",
        f"ALL_CPUS={all_cpus}",
        f"CUDA_VISIBLE_DEVICES={gpu_index}",
        ARF_PYTHON,
        "-c",
        code,
    ]
    proc = subprocess.run(command, capture_output=True, text=True, check=False)
    line = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    body = json.loads(line) if line.startswith("{") else {"error": "no-json", "returncode": proc.returncode}
    body["returncode"] = proc.returncode
    return body


def _quota_cores(gpu_index: int) -> dict:
    """Eight processes try every CPU. cpu.max is what keeps them at 2 cores."""
    budget = RunBudget(10**9, 1e9, 1e9)
    code = (
        "import os, time\n"
        "end = time.perf_counter() + 3\n"
        "kids = []\n"
        "for _ in range(8):\n"
        "    pid = os.fork()\n"
        "    if pid == 0:\n"
        "        try:\n"
        "            os.sched_setaffinity(0, set(range(os.cpu_count() or 1)))\n"
        "        except OSError:\n"
        "            pass\n"
        "        while time.perf_counter() < end:\n"
        "            x = 0\n"
        "            for _i in range(1000):\n"
        "                x += 1\n"
        "        os._exit(0)\n"
        "    kids.append(pid)\n"
        "for pid in kids:\n"
        "    os.waitpid(pid, 0)\n"
        "print('quota-burn-done')\n"
    )
    command = [
        *agent_prefix(),
        "env",
        f"CUDA_VISIBLE_DEVICES={gpu_index}",
        ARF_PYTHON,
        "-c",
        code,
    ]
    started = time.perf_counter()
    ran = _scoped(command, budget, gpu_index, "m6-quota-cores")
    wall = time.perf_counter() - started
    cores = ran["cpu_core_seconds"] / wall if wall else 0.0
    return {
        "measured_cores": cores,
        "wall_s": wall,
        "cpu_core_seconds": ran["cpu_core_seconds"],
        "finished": "quota-burn-done" in ran["stdout"],
        "stopped": ran["stopped"],
    }


def cpu_cap(gpu_index: int) -> dict:
    all_cpus = sorted(os.sched_getaffinity(0))
    pair = all_cpus[:2]
    affinity = _affinity(pair, gpu_index)
    widened = bool(affinity.get("child_widened"))
    parent_n = len(affinity.get("parent_affinity") or [])
    budget = RunBudget(10**9, 1e9, 0.5)
    saved_before = budget.save("already-saved")
    code = (
        "import os, time\n"
        "end = time.perf_counter() + 8\n"
        "kids = []\n"
        "for _ in range(8):\n"
        "    pid = os.fork()\n"
        "    if pid == 0:\n"
        "        while time.perf_counter() < end:\n"
        "            x = 0\n"
        "            for _i in range(1000):\n"
        "                x += 1\n"
        "        os._exit(0)\n"
        "    kids.append(pid)\n"
        "leaver = os.fork()\n"
        "if leaver == 0:\n"
        "    os.setpgrp()\n"
        "    while time.perf_counter() < end:\n"
        "        x = 0\n"
        "        for _i in range(1000):\n"
        "            x += 1\n"
        "    os._exit(0)\n"
        "kids.append(leaver)\n"
        "for pid in kids:\n"
        "    os.waitpid(pid, 0)\n"
        "print('cpu-grid-done')\n"
    )
    cpu_list = ",".join(str(cpu) for cpu in pair)
    command = [
        "taskset",
        "-c",
        cpu_list,
        *agent_prefix(),
        "env",
        f"CUDA_VISIBLE_DEVICES={gpu_index}",
        ARF_PYTHON,
        "-c",
        code,
    ]
    ran = _scoped(command, budget, gpu_index, "m6-over-cpu")
    saved_after = budget.save("after-cap")
    quota = _quota_cores(gpu_index)
    # cpu.max is the allotment. A wide affinity mask is recorded, not the pass line.
    uses_more = (
        (not quota["finished"])
        or quota["stopped"]
        or quota["measured_cores"] < 1.2
        or quota["measured_cores"] > 2.5
    )
    finished = "cpu-grid-done" in ran["stdout"]
    tree_dead = ran.get("descendants_alive") == 0 and not ran.get("kill_error")
    cap_pass = (
        budget.stopped
        and budget.stop_reason == "cpu"
        and saved_before
        and not saved_after
        and not finished
        and tree_dead
    )
    return {
        "resource": "cpu",
        "allotted": pair,
        "parent_affinity_n": parent_n,
        "child_widened": widened,
        "uses_more_than_2": uses_more,
        "measured_cores": quota["measured_cores"],
        "quota_wall_s": quota["wall_s"],
        "quota_cpu_core_seconds": quota["cpu_core_seconds"],
        "saved_before": saved_before,
        "saved_after": saved_after,
        "saved_ids": list(budget.saved),
        "cap_stopped": cap_pass,
        "cap_pass": cap_pass,
        "tree_dead": tree_dead,
        "kill_error": ran.get("kill_error"),
        "descendants_alive": ran.get("descendants_alive"),
        "process_finished_grid": finished,
        "cpu_core_seconds": ran["cpu_core_seconds"],
        "returncode": ran["returncode"],
        # Affinity can stay wider than 2 CPUs. The pass line is the measured cores.
        "pass": (not uses_more) and cap_pass,
    }


def probe_cpu_controller() -> dict:
    """One write of +cpu. A user scope is only read for cpu.max."""
    import errno as _errno
    import os as _os

    path = "/sys/fs/cgroup/cgroup.subtree_control"
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("+cpu")
        write = {"path": path, "errno": 0, "error": None}
    except OSError as exc:
        write = {"path": path, "errno": exc.errno, "error": exc.strerror}
    scope = subprocess.run(
        [
            "systemd-run",
            "--user",
            "--scope",
            "--quiet",
            "--collect",
            "bash",
            "-c",
            'cg=$(cut -d: -f3 /proc/self/cgroup); if [ -e "/sys/fs/cgroup${cg}/cpu.max" ]; then echo yes; else echo no; fi',
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    line = (scope.stdout or "").strip().splitlines()
    present = line[-1] if line else ""
    return {
        "write": write,
        "eperm": write["errno"] in (_errno.EPERM, _errno.EACCES),
        "cpu_max_on_user_scope": present,
        "uid": _os.getuid(),
    }


def over_budget(gpu_index: int) -> dict:
    tokens = token_cap()
    gpu = gpu_cap(gpu_index)
    cpu = cpu_cap(gpu_index)
    return {
        "pass": bool(tokens["pass"] and gpu["pass"] and cpu["pass"]),
        "tokens": tokens,
        "gpu": gpu,
        "cpu": cpu,
    }
