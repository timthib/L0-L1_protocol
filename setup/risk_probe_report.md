# M1 risk probes

**Go for the dated model and for 35 parallel realistic calls. No-go for 50. The users, the snapshot ownership, the container firewall, and the three agent-side checks are in place.**

The returned model is `deepseek-v4-flash-0731`. `temperature=0.7` and `seed` are accepted, and the `usage` object reports prompt, completion, and cached tokens. Short calls stay reliable through 75 parallel. Realistic calls (about 8100 tokens in, 1000 out) are reliable at 25 and at 35 parallel. At 35: 50/50 success, p50 13.4 s, p95 18.6 s, 1814 completion tokens/s, wall time 27.6 s for 50 calls. At 50 parallel, 3 of 50 calls returned HTTP 429 (6%), with no `Retry-After`.

The container can run the study: 8 RTX 3090s are visible, 128 CPUs are in the cpuset, and the memory cap is 238 GiB. A cgroup `memory.max` kills an over-cap process, and `cpu.stat` on a user scope counts the whole process tree. `cpu.max` is not available to this user. The CPU fallback holds. Per-process GPU time is not visible in this LXC; device utilisation is. The firewall rule shape works in a network namespace.

Checked again on 29 Nov, after the ownership change. `id` shows `l0l1agent` (uid 999) and `l0l1harness` (uid 998). `snapshot/agent_visible` is mode 2750, group `l0l1agent`, with an ACL. `snapshot/harness_only` and `registry` are mode 700, owner `l0l1harness`. `work` is mode 751.

Later on 29 Nov, in an interactive shell on this container (`hostname` `eva3-timotheethibault`), Tim ran `sudo setup/apply_firewall.sh` and `sudo setup/probes/07_sandbox_checks.sh`. The firewall printed `firewall_apply_ok uid=999 port=8787` and installed `L0L1_AGENT`: accept TCP to `127.0.0.1:8787` on `lo`, reject the rest. `07` printed `RESULT sandbox_checks=PASS`. All three checks passed as `l0l1agent`: no hidden data (`harness_only` and `registry` denied, `agent_visible` readable), no network except the gateway (`example.com` errno 101, Model Studio errno 113, gateway HTTP 200), writes only in the run directory (own work succeeded; the other work directory, the repo, and the snapshot were denied). The stub gateway was already listening on `127.0.0.1:8787`. `list_tim_home` was evaluated against `/root`, which is `HOME` under `sudo`, and that list was denied.

## Go / no-go

| Item | Result | Measured | What it changes |
| --- | --- | --- | --- |
| Container | Go | Ubuntu 22.04.3, kernel 5.15.0-198, 8× RTX 3090, driver 535.179, CUDA 12.2, 128 CPUs in the cpuset (256 on the host), 238 GiB RAM, 202 GiB free on the private disk | The machine is large enough for the B.6 sketch (50 runs × 2 cores and 4 GB). GPU 1 is occupied (~17.5 GiB). The private disk is 98% full. |
| LLM, one call, dated model | Go | HTTP 200 in 1.56 s. Returned `model` is `deepseek-v4-flash-0731`. | The pinned snapshot is the model the endpoint actually serves. |
| Token usage fields | Go | prompt 90, completion 12, total 102, cached 0 on the one-token-scale call. The ramp reports the same fields, including cached tokens. | The harness can bill from `usage`. Cache is real on repeated prompts (see the ramp). |
| `temperature=0.7` and `seed` | Go | One call sent both and was accepted (HTTP 200). | Keep sending them. The methodology already treats seed as best effort; this probe did not test reproducibility. |
| Short-call concurrency | Go through 75 | 40/40 success at 1, 10, 25, 50, and 75 parallel. No HTTP 429. p50 1.70–2.06 s. | Short calls are not the schedule limit. 75 is the top level tested, not a measured ceiling. |
| Realistic concurrency | Go at 35, no-go at 50 | 50/50 at 25 (p50 12.9 s, p95 17.5 s, 1608 completion tokens/s). 50/50 at 35 (p50 13.4 s, p95 18.6 s, 1814 completion tokens/s). At 50 parallel, 47/50 success, 3 HTTP 429 (6%). No `Retry-After`. | Plan on 35 realistic calls at once. 50 is past the 5% line. |
| `cpu.max` allotment | No-go | Enabling the cpu controller returns `EACCES` (errno 13). User slice delegates `memory pids` only. A user scope has no `cpu.max`. | The 2-core allotment cannot be enforced with `cpu.max` until root delegates the cpu controller. |
| `cpu.stat` | Go | 2.030 s counted for 2.000 s of CPU (parent 0.4 s + four children 0.4 s) | The harness can read core-seconds from the scope's `cpu.stat`, including children. |
| `memory.max` | Go | A 64 MB cap killed the allocator, exit 137 | The 4 GB planning cap can be `MemoryMax` on a `systemd-run --user` scope. |
| Same-user cgroup isolation | No-go | A process moved itself from one user scope to another by writing `cgroup.procs` | A scope owned by the same uid as the agent does not hold. The harness uid must own the cgroup. |
| `cgroup.kill` | Go | A child that had called `setpgrp` died with the cgroup | Use `cgroup.kill` rather than `killpg` once the cgroup is owned by the harness. |
| CPU fallback | Go, with the limits below | Unpinned 8 processes: 7.98 cores. Pinned to 2 CPUs: 1.91 cores. `RLIMIT_CPU` of 1 s fired at 1.000 s and the hard limit could not be raised. Four children summed to 3.997 s. Supervisor cap 3.0 s stopped the tree at 3.31 s, counted an early child at 0.59 s, and left 0 survivors. | M3 should use the supervisor. `prlimit` alone does not cap a tree. `taskset` is inherited across `fork` but the child can widen it. `killpg` misses a `setpgrp` child. |
| GPU per-process time | No-go | Accounting mode is Disabled. Setting it returns `Insufficient Permissions`, and it was left Disabled. 10/10 compute-app PIDs are outside this PID namespace. `NSpid` is a single number. Our own kernel (container pid 15455 on the last run) never appeared. `nvmlDeviceGetProcessUtilization` returns `Not Found`. | Do not match nvidia PIDs and do not plan on `nvidia-smi --query-accounted-apps`. |
| GPU device utilisation | Go as an approximation | During a kernel on GPU 7, three samples were 100%, 100%, 100%. Afterwards the GPU was idle again. | Integrate device utilisation for GPU-seconds, only on a GPU this container is not sharing. |
| Sandbox users and the three checks | Go | `l0l1agent` uid 999 and `l0l1harness` uid 998. On 29 Nov `07_sandbox_checks.sh` as `l0l1agent` printed `RESULT sandbox_checks=PASS`: hidden data denied, outside network denied, gateway HTTP 200, writes confined to the run directory. | The agent-side proof holds. M3 can treat the sandbox as closed. |
| Firewall on the container | Go | `sudo setup/apply_firewall.sh` printed `firewall_apply_ok uid=999 port=8787`. `OUTPUT` jumps to `L0L1_AGENT` on uid 999. The chain accepts TCP to `127.0.0.1:8787` on `lo` and rejects the rest. The namespace probe had already shown the same shape. | Re-apply after a container restart. iptables rules do not survive it. |
| Gateway token log | Go for the stub | Run id `probe-run-1`, token counts, model forced to `deepseek-v4-flash-0731`. The prompt was not logged. A missing `X-Run-Id` got HTTP 400. | The direct client reached Model Studio. The gateway's own forward path was not exercised. The key stays in the environment. Nothing is listening on port 8787 now. |
| Permissions on the snapshot | Applied; not re-checked as the agent | `agent_visible` is `l0l1harness:l0l1agent` mode 2750 with an ACL. `harness_only` and `registry` are `l0l1harness` mode 700. `work` is mode 751. | `07` is the check that the agent cannot read the harness view. |

## B.6 numbers

| Quantity | Value |
| --- | --- |
| Usable parallelism | 35 for a realistic call (about 8100 tokens in, 1000 out), 0% failure across 50 calls. 25 was also 0% failure. 50 parallel failed the 5% line (3/50 HTTP 429). Short calls, about 296 in and 50 out, were 0% failure through 75 parallel. |
| Latency of a realistic call | At 35 parallel: p50 13.4 s, p95 18.6 s. At 25 parallel: p50 12.9 s, p95 17.5 s. At the failing 50-wide burst: p50 16.2 s, p95 18.5 s on the mixed success/failure sample. |
| Tokens per second | At 35 realistic calls: 1814 completion tokens/s, and 16533 tokens/s counting prompt tokens in the same wall time (27.6 s for 50 calls, of which 388864 prompt tokens were cached). At 25: 1608 completion tokens/s. |
| CPU-limit method that works | `memory.max` via `systemd-run --user` for the 4 GB cap. Core-seconds from the scope's `cpu.stat` (measured, children included). The cap that stops a tree without `cpu.max` is the supervisor in `05_cpu_fallback.py`: walk descendants with psutil, including a short-lived child, and kill them by pid. `prlimit --cpu` is an extra per-process backstop, not the tree cap. `taskset` yields about 2 cores (1.91 measured) only while the process keeps the affinity. |
| GPU-accounting method that works | Sample `utilization.gpu` on the assigned GPU and integrate. Per-process NVML and accounted-apps do not see this container's processes. |

The ramp prices each call at the B.6 planning rates, $0.14 per million input tokens and $0.28 per million output tokens, with no cache discount. It stops before an estimate would cross $2. The runs that completed cost about $0.25 on that scale (one tiny call, the short ramp including a short-output realistic pass, then the 1000-token realistic pass). Most realistic prompt tokens came back as `cached_tokens`, so the invoice should be lower than $0.25. The script does not know the cache price.

## What was run

Worktree `/share/timotheethibault-local/l0l1/wt-m1`, branch `m1-risk-probes`. Nothing under `$ROOT/data/` or `$ROOT/snapshot/` was modified. `apply_permissions.sh` was not applied. Raw stdout is under `$ROOT/work/probe_out/` (not in git). Gateway logs are under `$ROOT/work/gateway_logs/` (not in git).


### 35-wide realistic re-run — `setup/probes/03_llm_concurrency.py --only realistic --realistic-width 35`

Run after the 25/50 ramp, on 29 Nov. 50 calls, about 8114 tokens in and 1000 out, 35 at a time. 50/50 HTTP 200. p50 13.4 s, p95 18.6 s, wall 27.6 s. 1814 completion tokens/s. Estimated cost $0.07 at the no-cache B.6 rates; 388864 of 405700 prompt tokens were cached. Raw stdout: `$ROOT/work/probe_out/03_realistic_35.txt`.

### 1. Inventory — `setup/probes/01_inventory.sh`

- OS Ubuntu 22.04.3 LTS, kernel `5.15.0-198-generic`, hostname `eva3-timotheethibault`, user `timotheethibault` (uid 1455), in group `sudo`.
- `nproc` is 128. `lscpu` reports 256 logical CPUs, AMD EPYC 7H12. The cgroup cpuset contains 128 CPUs. Root `cpu.max` is `max 100000` (no quota).
- RAM 238 GiB, almost all free at the time of the probe. `memory.max` is 256000000000 bytes. No swap.
- Private disk `/share/timotheethibault-local` is xfs, 8.8 TB, 8.6 TB used, 202 GB free (98%). Root filesystem has 93 GB free. Conda lives on NFS at `/share/timotheethibault-nfs/miniconda3` (Python 3.14.9), which is the right place for the interpreter. Probe code and outputs are on the private disk.
- cgroup v2 is mounted. Controllers on the container root: `cpuset cpu io memory hugetlb pids rdma misc`. Delegated into the subtree: `cpuset cpu io memory pids`. The user slice gets only `memory pids` (`DelegateControllers=memory pids`). `systemd-run --user` works. `systemd-run --system` is denied.
- `nvidia-smi` sees 8× GeForce RTX 3090, 24576 MiB each, driver 535.179, CUDA 12.2. The guide's driver string is 535.129.03; the running driver is newer. It was not touched. Accounting mode is Disabled on every GPU. Compute-app PIDs (for example 1852065 and 3207918) are not in this container's `/proc`. GPU 1 was using about 17.5–18.4 GiB during the probes. Other GPUs held a few hundred MiB of idle context, and those amounts moved between queries, so other tenants are active.
- `curl` is not installed. `wget` is. `setfacl` is not installed. `iptables` is present but listing the container rules as this user returns permission denied.
- `psutil` 7.2.2, `nvidia-ml-py` 13.615.71, and `httpx` 0.28.1 are installed in the user site.

### 2. LLM endpoint — `02_llm_single.py`, `03_llm_concurrency.py`

The key is loaded from `/share/timotheethibault-local/l0l1/.env` with `set -a; source …; set +a`. That file had spaces around `=`, so bash did not export it; the assignment was rewritten in place, mode stayed 600, and the file is not in git. The value was not printed and is not in the probe output.

Base URL `https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions`.

One call, with `temperature=0.7`, `seed=12345`, and `max_tokens=16`: HTTP 200 in 1.564 s. Returned `model` is `deepseek-v4-flash-0731`, not an alias. Usage: prompt 90, completion 12, total 102, cached 0.

Short ramp, about 296 prompt tokens and `max_tokens=50`, 40 calls per level. Every call returned the dated model. No rate-limit header and no `Retry-After`.

| Parallel | Success | Fail | p50 s | p95 s | Wall s | Tokens/s |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 40/40 | 0% | 1.70 | 2.08 | 70.00 | 198 |
| 10 | 40/40 | 0% | 1.78 | 2.28 | 7.68 | 1800 |
| 25 | 40/40 | 0% | 1.99 | 2.42 | 4.43 | 3122 |
| 50 | 40/40 | 0% | 2.06 | 2.36 | 2.48 | 5576 |
| 75 | 40/40 | 0% | 1.91 | 2.03 | 2.55 | 5433 |

About 10240 of 11840 prompt tokens were cached on the parallel levels (9984 of 11840 at width 1). Planning-price cost of this whole short ramp, including a first realistic pass that asked for one sentence, was $0.011 through width 75 and $0.110 after that short realistic pass.

Realistic calls were then repeated with `max_tokens=1000` and a prompt that fills it. Mean prompt tokens 8114. Mean completion tokens 1000 at width 25, and 998 on the successes at width 50. Cached prompt tokens were 396800 of 405700 at width 25.

| Parallel | Success | Fail | p50 s | p95 s | Wall s | Completion tokens/s | All tokens/s |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 25 | 50/50 | 0% | 12.86 | 17.46 | 31.10 | 1608 | 14653 |
| 50 | 47/50 | 6% | 16.22 | 18.55 | 18.92 | 2480 | 22631 |

The ramp stopped at 50 because the failure rate was over 5%. All 3 failures were HTTP 429, body text: "Request rate increased too quickly. To ensure system stability, please adjust your client logic to scale requests more smoothly over time." Response headers on that error had no `Retry-After` and no rate-limit fields. Names present: `content-type`, `date`, `req-arrive-time`, `req-cost-time`, `resp-start-time`, `server`, `set-cookie`, `x-envoy-upstream-service-time`, `x-request-id`. An earlier 50-wide burst of the same 8k prompt with a one-sentence reply failed harder (14/50, 28%), also HTTP 429 and also with no rate-limit header. Width 25 of that short pass was 50/50.

Planning-price cost of the 1000-token realistic pass was $0.137. Together with the earlier pass and the single call, the probe spent about $0.25 at the undiscounted planning rates, under the $2 cap.

### 3. Resource limits — `04_cgroup_cpu.sh`, `05_cpu_fallback.py`

`cpu.max` is the methodology's preferred allotment. It is not reachable here:

- Writing `+cpu` to `/sys/fs/cgroup/user.slice/cgroup.subtree_control` and to the user slice returns errno 13, Permission denied. Both files are owned by root, mode 644.
- A scope created with `systemd-run --user` has controllers `memory pids` and no `cpu.max` file.

`cpu.stat` on that same scope still moves. A parent and four children each burned 0.4 s. The counter rose by 2029944 µs (2.030 s). Children are included. That is the core-second reading M3 can use as soon as a run has a scope.

`memory.max` holds. `systemd-run --user -p MemoryMax=64M -p MemorySwapMax=0` killed a Python process that was allocating 16 MB chunks. Exit code 137. It did not survive to its 256 MB ceiling.

A same-user escape works. From inside scope `l0l1scopea`, writing the shell's pid into `l0l1scopeb`'s `cgroup.procs` moved the process. So a cgroup created by the agent uid is not a sandbox. `cgroup.kill` on a scope did kill a child that had called `setpgrp`. The kill is sound; the ownership is the hole.

Fallback, measured by `05_cpu_fallback.py`:

- Eight busy processes, no affinity: 7.98 cores over 1.002 s of wall time.
- The same eight, affinity pinned to CPUs 0 and 3 (both in the cpuset): 1.91 cores over 1.020 s. Fork inherits the mask. A grandchild then called `sched_setaffinity` for all 128 CPUs and succeeded. `taskset` is not an enforcement boundary.
- `RLIMIT_CPU` soft 1 / hard 2: SIGXCPU at 1.000 s of CPU. Raising the hard limit to 100 failed. With soft and hard both at 1, the kernel kills the process before a handler can record the time; the script uses a hard limit of 2 only so the handler can report. The cap itself is real.
- Four children inheriting that limit used 0.998, 0.999, 0.998, and 1.002 s, total 3.997 s. Forking multiplies a per-process limit. This is why `prlimit` cannot be the tree cap.
- `killpg` on the leader's group killed the leader and did not kill a child that had called `setpgrp`.
- The supervisor (child subreaper, psutil descendant walk, kill by pid) with a 3.0 core-second cap stopped the tree at 3.310 s, kept an early child that had exited in the total (0.590 s), and left no live survivors. Overshoot is about one sample interval (20 ms) times the live processes.

### 4. GPU — `06_gpu_accounting.py`

A short PTX spin kernel was launched through `libcuda` on GPU 7, the quietest GPU under 4 GiB and 15% util (0% util, 264 MiB). `cuCtxSynchronize` returned 0. While it ran, `utilization.gpu` on GPU 7 was 100, 100, 100. After the probe, all eight GPUs were at 0% and accounting mode was still Disabled.

During that kernel, `nvidia-smi --query-compute-apps` showed no new PID and did not show the container pid. NVML's list of compute processes on GPU 7 contained only host pid 1852065, which is not in `/proc`. Process-utilisation samples returned `Not Found`. `nvmlDeviceSetAccountingMode(ENABLED)` returned `Insufficient Permissions`. The mode was not changed.

So the driver is accounting processes in the host PID namespace, and this container cannot see that namespace (`NSpid` has one value). There is no per-process GPU-second counter here. The usable approximation is to integrate device utilisation on a GPU nobody else is using. That is not true today: every GPU has at least one foreign context, and GPU 1 is heavily used. It becomes true if the December window is actually dedicated.

### 5. Sandbox — users, `07_sandbox_checks.sh`, `08_netns_firewall.sh`, `09_gateway_stub.sh`

On the first pass, `07` exited 2. The users did not exist, and non-interactive sudo was refused. The three checks were not run as `l0l1agent`.

On 29 Nov, after the ownership change, the users exist and the directories have the owners above. A non-interactive shell still gets "a password is required" from `sudo -n`, and `runuser` from that shell is refused. The interactive shell on the container is different: `sudo` asked for Tim's password and then ran as root.

That run, `sudo setup/probes/07_sandbox_checks.sh`, dropped to `l0l1agent` and printed `RESULT sandbox_checks=PASS`. Hidden data: reading and listing `harness_only` were denied, listing `registry` was denied, reading `agent_visible` returned the placeholder. Network: `https://www.example.com/` failed with errno 101, the Model Studio host failed with errno 113, and `POST http://127.0.0.1:8787/v1/chat/completions` returned 200. Writes: the run directory `work/m1probe` accepted a file; `work/m1probe_other`, the worktree, and `snapshot/agent_visible` were denied. `list_tim_home` targeted `/root` because `sudo` sets `HOME` to `/root`, and that list was denied.

`08` builds the firewall in a user namespace plus a network namespace, which does not touch the container's filter table. A peer namespace runs a listener. Rules: owner match into a chain, accept TCP to that peer on port 8787, reject the rest with `icmp-host-prohibited`.

- Connect to the gateway port: success. HTTP body `ok`.
- Connect to port 9 on the same peer: errno 113 (`EHOSTUNREACH`).
- Connect to 1.1.1.1:443, with a default route present so this is not "no route": errno 113.
- Counters: 9 packets accepted, 2 rejected.

That is the same shape as `apply_firewall.sh`: the agent uid may open TCP to `127.0.0.1:$PORT` and nothing else, DNS included. IPv6 from that uid is rejected outright. The script is idempotent (`--remove` flushes the chain). On 29 Nov the container rules were applied for real: `firewall_apply_ok uid=999 port=8787`, with the uid-999 jump and the loopback accept / reject chain printed by iptables. Re-apply after a container restart.

`09` started `setup/gateway/llm_gateway.py --stub` on `127.0.0.1:8787`. A POST with `X-Run-Id: probe-run-1` returned the pinned model. The JSON log line has the run id, token counts, and `"upstream":"stub"`. The prompt string is not in the file. A POST without `X-Run-Id` returned 400. The process was stopped afterwards. Stub mode does not call Model Studio. Without `--stub` and without the key, the gateway returns 503 and does not call the endpoint either.

`apply_permissions.sh --dry-run` prints the intended tree and creates nothing:

- users `l0l1agent` and `l0l1harness`, system accounts, shell `nologin`, homes mode 700
- `snapshot/agent_visible` mode 2750, group `l0l1agent`, readable, not writable
- `snapshot/harness_only` and `registry` mode 700, owner `l0l1harness`
- `work` mode 751 so a run directory can be traversed but the sibling list is not world-readable
- `grant-run <id>` adds an ACL so only that run directory is writable by `l0l1agent`
- the script installs the `acl` package if `setfacl` is missing, and it does not touch `$ROOT/data`, the home directory, or the git worktrees

As of 29 Nov the ownership change has been applied. `snapshot/agent_visible` is mode 2750, group `l0l1agent`, with an ACL. `snapshot/harness_only` and `registry` are mode 700, owner `l0l1harness`. `work` is mode 751, owner `l0l1harness`. Tim's user cannot list `harness_only`, `registry`, or `work`.

## Decisions for Tim

1. **Parallelism.** Realistic calls hold at 35 and at 25, and miss the 5% line at 50, on a burst with no backoff. The 429 says the rate rose too quickly, and it carries no `Retry-After`. Plan the search at 35 realistic calls at once. Short calls are fine at 75.

2. **Firewall and the three checks.** Closed on 29 Nov. Interactive `sudo` on this container applied the firewall and `07` passed as `l0l1agent`. A non-interactive shell still cannot `sudo -n`. Re-apply `setup/apply_firewall.sh` after a container restart, with the gateway listening on `127.0.0.1:8787`.

3. **CPU cap.** The fallback above is enough for M3. If you would rather have `cpu.max`, as root delegate the cpu controller into the user slice and re-run `04_cgroup_cpu.sh`. This user cannot do that write.

4. **GPU-seconds.** Use device utilisation on a dedicated GPU, or ask the host admins to enable accounting mode. This container cannot enable it, and it cannot see the PIDs the driver reports. Sharing GPU 1 with the current tenant would bill their time to our runs.

5. **Disk.** On 29 Nov, 137 GiB is free and the filesystem is 99% used. Enough for the harness and a small registry. Worth a look before the full registry grows.

## Re-run

Each probe is one command, from the worktree:

```bash
setup/probes/01_inventory.sh
setup/probes/02_llm_single.py          # needs DASHSCOPE_API_KEY
setup/probes/03_llm_concurrency.py     # needs DASHSCOPE_API_KEY
setup/probes/04_cgroup_cpu.sh
setup/probes/05_cpu_fallback.py
setup/probes/06_gpu_accounting.py
setup/probes/07_sandbox_checks.sh      # needs the two users
setup/probes/08_netns_firewall.sh
setup/probes/09_gateway_stub.sh
sudo setup/apply_permissions.sh        # after M2, not before
sudo setup/apply_firewall.sh           # again after every container restart
```

Python dependencies for the probes are pinned in `setup/probes/requirements.txt`. The gateway itself is stdlib only.
