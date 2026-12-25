#!/usr/bin/env python3
"""Read-only: list the test-phase units that failed in a `testphase run` and were run again on resume (D-14).

For each fold, reads every summary JSON object that `testphase run` printed in m11c/run<F>.log (fields fold,
complete, result.failures / failures, reference_errors) and prints each failed unit key with its error class,
the number of the exit it appeared in, and whether a unit doc exists now (with its finished_utc). No scores:
from a unit doc only the "unit" key fields and finished_utc are read.

Also greps the search logs under m9c-runs for PermissionError lines (count per file, first 3 lines cut to 160 chars).
Run on the server:  ssh nics "<python> -" < loop/bin/redrawn.py
"""
import glob, json, os, re

R = "/share/timotheethibault-local/l0l1"
T = f"{R}/m11c"


def summaries(path):
    try:
        lines = open(path, errors="replace").read().splitlines()
    except OSError:
        return []
    out, buf, depth = [], [], 0
    for ln in lines:
        if not buf and not ln.startswith("{"):
            continue
        buf.append(ln)
        depth += ln.count("{") - ln.count("}")
        if depth <= 0:
            try:
                obj = json.loads("\n".join(buf))
                if isinstance(obj, dict) and ("failures" in obj or "result" in obj):
                    out.append(obj)
            except ValueError:
                pass
            buf, depth = [], 0
    return out


def doc_index(fold):
    idx = {}
    for root, _, files in os.walk(f"{T}/fold{fold}/units"):
        for n in files:
            if n.endswith(".json"):
                try:
                    d = json.load(open(os.path.join(root, n)))
                    u = d.get("unit") or {}
                    idx[(u.get("run_id"), u.get("name"), u.get("task"), u.get("seed"))] = d.get("finished_utc")
                except Exception:
                    pass
    return idx


for f in (1, 2, 3):
    objs = summaries(f"{T}/run{f}.log")
    fails = []
    for i, o in enumerate(objs, 1):
        fl = o.get("failures") or (o.get("result") or {}).get("failures") or []
        for x in fl:
            fails.append((i, x.get("unit"), x.get("error")))
        print(f"fold {f} exit {i}: complete {o.get('complete')} failures {len(fl)} reference_errors {o.get('reference_errors')}")
    if not fails:
        print(f"fold {f}: no failed units in run{f}.log")
        continue
    idx = doc_index(f)
    for i, unit, err in fails:
        key = tuple(unit) if isinstance(unit, list) else None
        fin = idx.get(key) if key else None
        if key and fin is None:
            key2 = (key[0], key[1], key[2], int(key[3])) if len(key) == 4 else key
            fin = idx.get(key2)
        print(f"   fold {f} exit {i}: {unit} first_error {err} doc_now {'yes ' + str(fin) if fin else 'no'}")

print("search logs: PermissionError lines")
hits = 0
for p in sorted(glob.glob(f"{R}/m9c-runs/**/*.log", recursive=True)) + sorted(glob.glob(f"{R}/m12/*.log")):
    try:
        bad = [ln for ln in open(p, errors="replace") if "PermissionError" in ln]
    except OSError:
        continue
    if bad:
        hits += 1
        print(f"   {p[len(R):]}: {len(bad)}")
        for ln in bad[:3]:
            print("      ", ln.strip()[:160])
print(f"search logs with PermissionError: {hits}")
