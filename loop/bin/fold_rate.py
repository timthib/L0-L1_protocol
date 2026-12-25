#!/usr/bin/env python3
"""Read-only: why does one fold's test go slower than another's? Prints, per fold:

- unit docs finished since a given UTC time (default: the last s014 phase line), with l1 wall_s,
  iterations, llm_calls, cpu_core_seconds (median / p90 / max) and the gaps between finishes;
- unit work dirs touched in the last 10 min (units in flight), by fold;
- processes whose cwd is under m11c/work, by fold, split into children of the live
  `testphase run --fold F` and ORPHANS (parent chain does not reach a live test run);
- the last error-looking lines of m11c/run<F>.log.

Writes nothing. Never reads D0, test data or score values (only the "l1" block and timestamps).
Run on the server:  ssh nics "<python> -" < loop/bin/fold_rate.py   (optional: SINCE=2026-12-25T15:27:53Z)
"""
import json, os, re, statistics, sys, time
from datetime import datetime, timezone

R = "/share/timotheethibault-local/l0l1"
T = f"{R}/m11c"


def parse(ts):
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()
    except Exception:
        return None


def since_default():
    try:
        lines = open(f"{R}/m12/loop/s014.out").read().splitlines()
        for ln in reversed(lines):
            if "phase=" in ln:
                return ln.split()[0]
    except OSError:
        pass
    return datetime.fromtimestamp(time.time() - 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def q(xs, p):
    xs = sorted(x for x in xs if isinstance(x, (int, float)))
    if not xs:
        return "-"
    return round(xs[min(len(xs) - 1, int(p * len(xs)))], 1)


SINCE = os.environ.get("SINCE") or since_default()
S0 = parse(SINCE)
now = time.time()
print(f"now {datetime.fromtimestamp(now, timezone.utc):%Y-%m-%dT%H:%M:%SZ}  since {SINCE}  ({(now - S0) / 60:.1f} min)")

# test run pids per fold
runs = {}
for pid in os.listdir("/proc"):
    if not pid.isdigit():
        continue
    try:
        cmd = open(f"/proc/{pid}/cmdline", "rb").read().split(b"\0")
    except OSError:
        continue
    c = [x.decode(errors="replace") for x in cmd if x]
    if "testphase" in c and "run" in c and "--fold" in c:
        try:
            runs[int(pid)] = int(c[c.index("--fold") + 1])
        except (ValueError, IndexError):
            pass
print("live testphase run pids:", {p: f"fold{f}" for p, f in runs.items()} or "none")


def ppid(p):
    try:
        return int(open(f"/proc/{p}/stat").read().rsplit(")", 1)[1].split()[1])
    except Exception:
        return 0


def owner(p):
    seen = 0
    while p > 1 and seen < 64:
        if p in runs:
            return runs[p]
        p = ppid(p); seen += 1
    return None


# processes working in m11c/work
procs = {}
for pid in os.listdir("/proc"):
    if not pid.isdigit():
        continue
    try:
        cwd = os.readlink(f"/proc/{pid}/cwd")
    except OSError:
        continue
    if not cwd.startswith(f"{T}/work/"):
        continue
    wd = cwd[len(f"{T}/work/"):].split("/")[0]
    m = re.match(r"f(\d)-", wd)
    f = m.group(1) if m else "?"
    o = owner(int(pid))
    key = (f, "child" if o is not None else "ORPHAN")
    procs.setdefault(key, set()).add(wd)
for (f, kind), wds in sorted(procs.items()):
    print(f"fold{f} {kind}: {len(wds)} unit work dirs with a live process")

for f in (1, 2, 3):
    d = f"{T}/fold{f}/units"
    if not os.path.isdir(d):
        print(f"fold{f}: no units dir")
        continue
    rows = []
    for root, _, files in os.walk(d):
        for n in files:
            if not n.endswith(".json"):
                continue
            p = os.path.join(root, n)
            try:
                if os.stat(p).st_mtime < S0 - 120:
                    continue
                doc = json.load(open(p))
            except Exception:
                continue
            fin = parse(doc.get("finished_utc", "")) or os.stat(p).st_mtime
            if fin < S0:
                continue
            l1 = doc.get("l1") or {}
            rows.append((fin, l1.get("wall_s"), l1.get("iterations_completed"), l1.get("llm_calls"),
                         l1.get("cpu_core_seconds"), (doc.get("unit") or {}).get("task")))
    rows.sort()
    span_h = max(1e-6, (now - S0) / 3600)
    print(f"fold{f}: finished since {SINCE}: {len(rows)}  ({len(rows) / span_h:.0f}/h)")
    if rows:
        for i, nm in ((1, "l1_wall_s"), (2, "iterations"), (3, "llm_calls"), (4, "cpu_core_s")):
            xs = [r[i] for r in rows]
            print(f"   {nm}: median {q(xs, .5)} p90 {q(xs, .9)} max {q(xs, 1.0)}")
        gaps = [b[0] - a[0] for a, b in zip(rows, rows[1:])]
        print(f"   first finish +{(rows[0][0] - S0) / 60:.1f} min, last +{(rows[-1][0] - S0) / 60:.1f} min, "
              f"longest gap {max(gaps) / 60 if gaps else 0:.1f} min")
        tasks = {}
        for r in rows:
            tasks[r[5]] = tasks.get(r[5], 0) + 1
        print("   tasks:", dict(sorted(tasks.items())))
    wd = f"{T}/work"
    act = 0
    if os.path.isdir(wd):
        for n in os.listdir(wd):
            if n.startswith(f"f{f}-"):
                try:
                    if now - os.stat(os.path.join(wd, n)).st_mtime < 600:
                        act += 1
                except OSError:
                    pass
    print(f"   work dirs touched in last 10 min: {act}")
    lg = f"{T}/run{f}.log"
    try:
        lines = open(lg, errors="replace").read().splitlines()[-400:]
        bad = [ln for ln in lines if re.search(r"error|retry|infra|traceback|exception|refused", ln, re.I)]
        print(f"   run{f}.log error-like lines in last 400: {len(bad)}")
        for ln in bad[-5:]:
            print("     ", ln[:200])
    except OSError:
        print(f"   run{f}.log unreadable")

try:
    print("loadavg", open("/proc/loadavg").read().split()[:3], "nproc", os.cpu_count())
except OSError:
    pass
