#!/usr/bin/env python3
"""Read-only (D-14, loop 019): for the 3 fold-3 units fixed by 019, print the mtime of each moved-aside progress.json
(under $R/m12/d14_moved) and, once the unit doc exists, what was recorded: l1 status, stop, error,
iterations_completed, llm_calls, wall_s, finished_utc. No scores, no code, no data values.
Run on the server:  ssh nics "<python> -" < loop/bin/d14_three.py
"""
import glob, json, os, time

R = "/share/timotheethibault-local/l0l1"
UNITS = [("m9-f3-no_feedback-r8", "sigma_damped_trend", "FLUNET", 3801),
         ("m9-f3-no_feedback-r8", "sigma_damped_trend", "FLUNET", 3803),
         ("m9-f3-no_feedback-r8", "sigma_damped_trend", "IRCEL", 3801)]


def t(ts):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


for run, name, task, seed in UNITS:
    d = f"{run}-{name}-{task}-s{seed}"
    print(f"{d}:")
    for p in sorted(glob.glob(f"{R}/m12/d14_moved/{d}/progress.json.*")):
        st = os.stat(p)
        print(f"   moved file {os.path.basename(p)} mtime {t(st.st_mtime)} size {st.st_size}")
    w = f"{R}/m11c/work/{d}/progress.json"
    if os.path.exists(w):
        st = os.stat(w)
        print(f"   work progress.json mtime {t(st.st_mtime)} uid {st.st_uid} readable {os.access(w, os.R_OK)}")
    docs = glob.glob(f"{R}/m11c/fold3/units/{run}/*-{name}/{task}-s{seed}.json")
    if not docs:
        print("   unit doc: none yet")
    for p in docs:
        doc = json.load(open(p))
        l1 = doc.get("l1") or {}
        keep = {k: l1.get(k) for k in ("status", "stop", "error", "iterations_completed", "llm_calls", "wall_s")}
        print(f"   unit doc finished_utc {doc.get('finished_utc')} l1 {keep}")
