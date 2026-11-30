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
    }


def gpu_cap(gpu_index: int) -> dict:
    budget = RunBudget(10**9, 0.05, 10**9)
    saved_before = budget.save("already-saved")
    code = (
        "import time, torch\n"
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
    flagged = budget.stopped and budget.stop_reason == "gpu" and saved_before and not saved_after
    return {
        "resource": "gpu",
        "gpu_index": gpu_index,
        "saved_before": saved_before,
        "saved_after": saved_after,
        "saved_ids": list(budget.saved),
        "process_finished_burn": finished,
        "pass": flagged and not finished,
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
    uses_more = widened or parent_n > 2
    return {
        "resource": "cpu",
        "allotted": pair,
        "parent_affinity_n": parent_n,
        "child_widened": widened,
        "uses_more_than_2": uses_more,
        "saved_before": saved_before,
        "saved_after": saved_after,
        "saved_ids": list(budget.saved),
        "cap_stopped": budget.stopped and budget.stop_reason == "cpu" and saved_before and not saved_after,
        "cpu_core_seconds": ran["cpu_core_seconds"],
        "returncode": ran["returncode"],
        "pass": (not uses_more) and budget.stopped and budget.stop_reason == "cpu" and saved_before and not saved_after,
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
