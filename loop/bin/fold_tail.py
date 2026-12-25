#!/usr/bin/env python3
"""Read-only: what are a fold's last unfinished units doing? (FOLD env, default 2)

Prints, for the live `testphase run --fold F`:
- its thread count and the kernel wait state of each thread (wchan), counted;
- every live descendant process: age, user scope (m9-t<F>.. = an L1 run, m9-sc-<op> = scoring), module;
- unit work dirs of that fold with no unit doc yet: age of the newest file in them and file count
  (names of the work dirs only, never file contents);
- if py-spy is installed: a non-blocking stack dump of the fold's python (function names only),
  which says whether a thread sits in run_l1's retry sleep, in an L1 sandbox, or in scoring.

Writes nothing. Never reads D0, test data or score values (only unit keys from the docs).
Run on the server:  ssh nics "FOLD=2 <python> -" < loop/bin/fold_tail.py
"""
import json, os, re, shutil, subprocess, time

R = "/share/timotheethibault-local/l0l1"
T = f"{R}/m11c"
F = int(os.environ.get("FOLD", "2"))
now = time.time()
HZ = os.sysconf("SC_CLK_TCK")
BOOT = None
try:
    for ln in open("/proc/stat"):
        if ln.startswith("btime"):
            BOOT = int(ln.split()[1])
except OSError:
    pass


def stat(p):
    try:
        s = open(f"/proc/{p}/stat").read().rsplit(")", 1)[1].split()
        return int(s[1]), int(s[19])  # ppid, starttime (ticks)
    except Exception:
        return 0, 0


def cmd(p):
    try:
        return [x.decode(errors="replace") for x in open(f"/proc/{p}/cmdline", "rb").read().split(b"\0") if x]
    except OSError:
        return []


pids = [int(p) for p in os.listdir("/proc") if p.isdigit()]
run = [p for p in pids if (lambda c: "testphase" in c and "run" in c and "--fold" in c
                           and c[c.index("--fold") + 1] == str(F))(cmd(p))]
print(f"fold {F}: live testphase run pids {run or 'none'}")
children = {}
for p in pids:
    children.setdefault(stat(p)[0], []).append(p)

for rp in run:
    tids = os.listdir(f"/proc/{rp}/task")
    w = {}
    for t in tids:
        try:
            k = open(f"/proc/{rp}/task/{t}/wchan").read().strip() or "running"
        except OSError:
            k = "?"
        w[k] = w.get(k, 0) + 1
    print(f"pid {rp}: {len(tids)} threads; wchan counts {dict(sorted(w.items()))}")
    todo, desc = [rp], []
    while todo:
        q = todo.pop()
        for c in children.get(q, []):
            desc.append(c); todo.append(c)
    print(f"pid {rp}: {len(desc)} live descendant processes")
    for d in sorted(desc):
        c = cmd(d)
        st = stat(d)[1]
        age = (now - (BOOT + st / HZ)) / 60 if BOOT else -1
        scope = next((x for x in c if re.match(r"m9-(t\d|sc-)", x)), "")
        mod = c[c.index("-m") + 1] if "-m" in c and c.index("-m") + 1 < len(c) else (c[0] if c else "?")
        print(f"   pid {d} age {age:.1f} min scope {scope or '-'} module {mod}")

# unit keys that already have a doc
done = set()
ud = f"{T}/fold{F}/units"
for root, _, files in os.walk(ud):
    for n in files:
        if n.endswith(".json"):
            try:
                u = json.load(open(os.path.join(root, n))).get("unit") or {}
                done.add(f"{u.get('run_id')}-{u.get('name')}-{u.get('task')}-s{u.get('seed')}")
            except Exception:
                pass
print(f"fold {F}: {len(done)} unit docs")
wd = f"{T}/work"
open_dirs = []
for n in os.listdir(wd) if os.path.isdir(wd) else []:
    if not re.search(rf"-f{F}-", n) or n in done:
        continue
    newest, cnt = 0.0, 0
    for root, _, files in os.walk(os.path.join(wd, n)):
        for x in files:
            try:
                newest = max(newest, os.stat(os.path.join(root, x)).st_mtime); cnt += 1
            except OSError:
                pass
    try:
        newest = max(newest, os.stat(os.path.join(wd, n)).st_mtime)
    except OSError:
        pass
    open_dirs.append((newest, n, cnt))
stale = [d for d in open_dirs if now - d[0] > 600]
print(f"fold {F}: {len(open_dirs)} work dirs without a unit doc, {len(stale)} untouched for over 10 min")
for newest, n, cnt in sorted(open_dirs)[:12]:  # oldest first: a stale dir = an L1 call that ended in an exception
    line = f"   {n}: newest file {(now - newest) / 60:.1f} min ago, {cnt} files"
    pj = os.path.join(wd, n, "progress.json")
    if os.path.exists(pj):
        try:
            st = os.stat(pj)
            line += f"; progress.json uid {st.st_uid} mode {oct(st.st_mode & 0o777)} readable_by_me {os.access(pj, os.R_OK)}"
        except OSError as e:
            line += f"; progress.json stat {type(e).__name__}"
    print(line)
print(f"me: uid {os.getuid()}")

if shutil.which("py-spy") and run:
    for rp in run:
        try:
            out = subprocess.run(["py-spy", "dump", "--nonblocking", "--pid", str(rp)],
                                 capture_output=True, text=True, timeout=60).stdout
            print(f"py-spy pid {rp}: frames (function names only):")
            for block in out.split("\nThread ")[1:]:
                names = re.findall(r"^\s+(\w+) \(", block, re.M)
                if any(k in names for k in ("run_l1", "score", "_with_retry", "_scope", "wait")):
                    print("   ", " <- ".join(names[:8]))
        except Exception as e:
            print(f"py-spy failed: {type(e).__name__}")
else:
    print("py-spy not installed or no run pid")
try:
    print("loadavg", open("/proc/loadavg").read().split()[:3])
except OSError:
    pass
