You are setting up and running milestone M1 ("Check the biggest risks first") of a research study. Read `milestones.md` (M1) and, in `methodology.md`, the sections "The agents' interface", "Harness checks before scoring", "Smoke test" and "B.6 Budget, compute and schedule" before doing anything. The methodology is validated: do not change it. Your job is to find out, by measurement, whether the machine, the LLM endpoint and the sandbox can support the plan, and to leave behind the setup that later milestones will reuse.

## Where you are

You work inside the lab's LXC container (RTX 3090, Ubuntu, internal IP 10.1.3.43), as Tim's user, with sudo. Another agent is building the data snapshot (milestone M2) on the same machine at the same time. Do not touch `$ROOT/data/` or `$ROOT/snapshot/` contents, except for the permission step described below.

Shared layout (create what is missing; `<USERNAME>` is Tim's lab username, find it with `whoami`, and verify the exact name of the private local disk under `/share/`):

```
ROOT=/share/<USERNAME>-local/l0l1
$ROOT/repo/                     this git repository
$ROOT/data/                     M2's raw downloads and build (do not touch)
$ROOT/snapshot/agent_visible/   data the agents may read (M2 writes it)
$ROOT/snapshot/harness_only/    data only the harness may read (M2 writes it)
$ROOT/work/                     agent work directories, one per run
$ROOT/registry/                 the harness registry
```

## Hard rules for this machine

- Never install or upgrade NVIDIA drivers or CUDA drivers. Watch apt dependencies that would pull one in.
- Never run `apt-get upgrade`, `full-upgrade` or `dist-upgrade`. Installing a single named package with `apt-get install <pkg>` is fine.
- Do not modify the kernel or kernel modules.
- Keep all files on the private local disk (`/share/<USERNAME>-local`), never on NFS paths or `/share/public-local` (wiped weekly).
- Never write the API key, passwords or private keys into the repository, logs or reports. The key is in the environment variable `DASHSCOPE_API_KEY`; if it is not set, stop and ask Tim.
- If `AGENT_GPU_GUIDE.md` is present in the repository root, read it and follow it; it overrides anything here about the machine.
- Ask Tim before any action that is hard to undo outside the items listed below.

## What to probe, in this order

### 1. Container inventory
Record: OS version, kernel, `nvidia-smi` (GPUs visible, driver, memory, other tenants' processes), CPU cores, RAM and the container's memory limit, free disk on the private local disk, Python and conda availability, whether cgroup v2 is mounted and which controllers are delegated to the container (`/sys/fs/cgroup/cgroup.controllers`, `cgroup.subtree_control`), whether `systemd-run` works.

### 2. The LLM endpoint
The pinned model is `deepseek-v4-flash-0731` on Alibaba Model Studio, Singapore region. Use its OpenAI-compatible API; verify the base URL in Model Studio's documentation (expected: `https://dashscope-intl.aliyuncs.com/compatible-mode/v1`).

1. One call. Record the `model` field returned: it must be the dated snapshot, not an alias. Record the `usage` fields (prompt, completion, cached tokens if reported).
2. Whether `temperature=0.7` and a `seed` parameter are accepted (the methodology assumes seed is best effort only).
3. Concurrency ramp with small calls (about 200 tokens in, 50 out): 1, 10, 25, 50, 75 parallel, about 40 calls per level. For each level: success rate, p50 and p95 latency, error types, any HTTP 429 and its `Retry-After` or rate-limit headers.
4. Realistic calls: prompts of about 8,000 tokens with about 1,000 output tokens, at 25 and then 50 parallel, about 50 calls each. Same measurements, plus throughput in tokens per second.
5. Keep the total probe cost under about 2 USD. Stop the ramp at the first level where more than 5% of calls fail, and report that level.

### 3. Resource limits per L1 run
The budget caps three resources per L1 run: LLM tokens, GPU-seconds and CPU core-seconds, plus a fixed CPU allotment (planning value 2 cores) and a memory cap (planning value 4 GB). Find a method that works here:

- **Preferred:** one cgroup v2 group per run with `cpu.max`, `memory.max`, and `cpu.stat` read by a supervisor. Test with a CPU-burning child process tree (several processes, more threads than cores): the group must stay at 2 cores, `cpu.stat` must count all children, and the supervisor must be able to kill the whole tree when a core-second cap is reached.
- **Fallback, if cgroups are not delegated:** `taskset` for the allotment, `prlimit --cpu` per process, and process-tree accounting with `psutil` (including children that exit early). Show that a child cannot escape by forking.
- **GPU-seconds per process:** test whether `nvidia-smi --query-accounted-apps` works (accounting mode may need the host), whether `nvidia-smi --query-compute-apps` shows this container's PIDs (PID namespaces often hide them), and whether NVML per-process utilisation sampling (`pynvml`) works. Report which method gives per-process GPU time and its precision. If none does, propose the best approximation and say so plainly.

### 4. The sandbox
Create two system users: `l0l1agent` (runs L0 and L1) and `l0l1harness` (runs the harness). Then make these three statements true and prove each from the agent user's side:

1. **No hidden data.** `l0l1agent` can read `$ROOT/snapshot/agent_visible/` and cannot list or read `$ROOT/snapshot/harness_only/`, `$ROOT/registry/` or Tim's home.
2. **No network except the LLM.** The recommended design is a small LLM gateway run by `l0l1harness` on `127.0.0.1:<port>`. It forwards to the Model Studio endpoint, adds the API key itself (so the agent user never holds the key), and logs token usage per run ID; later milestones will enforce the token cap there. Then an `iptables` rule with the owner match (`-m owner --uid-owner l0l1agent`) allows only loopback to the gateway port and rejects everything else, DNS included. Test that the owner match works in this LXC container. If it does not, try a network namespace, and report what works.
3. **Writes only to its own work directory.** `l0l1agent` can write to `$ROOT/work/<run_id>/` and nowhere else that matters (repo, snapshot, registry, other runs' work directories).

Probe from the agent side, as `l0l1agent`:
- read a harness-only file (must fail);
- `curl https://www.example.com` and a direct call to the Model Studio endpoint (must fail);
- a call through the gateway (must succeed, with tokens logged);
- a write outside its work directory (must fail).

If M2 has not written the snapshot yet, test with placeholder files. Then write `setup/apply_permissions.sh`, which sets the final owners and modes on `$ROOT/snapshot/` so it can be re-run after M2 finishes. Do not run it on M2's real files without Tim's go-ahead. Make every rule re-appliable after a container restart (`setup/apply_firewall.sh`), since iptables rules do not persist on their own.

## What to leave behind

- `setup/probes/`: every probe script, runnable again with one command each.
- `setup/gateway/`: the LLM gateway (minimal, with token logging per run ID), if you built it.
- `setup/apply_permissions.sh` and `setup/apply_firewall.sh`.
- `setup/risk_probe_report.md`, written for Tim, who wants the conclusion first. Start with a go / no-go table (item, result, measured number, what it changes in the plan). Then for each item: what you ran, what you saw, and the decision Tim has to make, if any. Include the numbers B.6 needs: usable parallelism, latency per realistic call, tokens per second, and the CPU-limit and GPU-accounting methods that work.

Commit the scripts and the report on a new branch `m1-risk-probes` in the repository. Do not push and do not merge. Never commit the API key, gateway logs containing prompts, or anything from `$ROOT/snapshot/`.

## When to stop and ask Tim

- The API key is missing, or the returned `model` is an alias rather than the dated snapshot.
- Fewer than about 25 parallel realistic calls succeed reliably.
- Neither cgroups nor the fallback can cap CPU per process tree.
- The firewall or gateway design cannot be made to hold.
- Anything would require a driver, kernel or system-wide upgrade.
