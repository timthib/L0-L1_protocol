"""Read-only rate diagnostic for the test phase (loop 015). Prints operational numbers only.

Never prints a score, a prediction, a task value or any D0 field. From unit docs it reads only
l1.wall_s, l1.llm_calls, l1.tokens, l1.cpu_core_seconds, l1.iterations_completed and the
number of scoring jobs (len of sel_results / score_results), never their contents.

usage: python -I diag_rate.py <R> [gateway_usage_jsonl]
"""
import glob
import json
import os
import statistics as st
import sys
import time
from datetime import datetime, timezone

R = sys.argv[1]
NOW = time.time()


def q(xs, p):
    xs = sorted(x for x in xs if isinstance(x, (int, float)))
    if not xs:
        return None
    return round(xs[min(len(xs) - 1, int(p * (len(xs) - 1) + 0.5))], 1)


# 1. gateway: calls, non-200 share and tokens in the last 15 min, tests (run_id m11-*) vs search
gw = sys.argv[2] if len(sys.argv) > 2 else None
if not gw:
    cands = [p for pat in (R + "/*/gateway/usage.jsonl", R + "/*/*/gateway/usage.jsonl", R + "/gateway*/usage.jsonl",
                           R + "/**/usage.jsonl") for p in glob.glob(pat, recursive=True)]
    cands = sorted(set(cands), key=lambda p: os.path.getmtime(p), reverse=True)
    gw = cands[0] if cands else None
print("gateway_log", gw, "age_s", int(NOW - os.path.getmtime(gw)) if gw else None)
if gw:
    with open(gw, "rb") as fh:
        fh.seek(max(0, os.path.getsize(gw) - 60_000_000))
        lines = fh.read().decode("utf-8", "replace").splitlines()[1:]
    agg = {}
    bad_ts = 0
    for ln in lines:
        try:
            r = json.loads(ln)
            t = datetime.strptime(r["ts"], "%Y-%m-%dT%H:%M:%S%z").timestamp()
        except Exception:  # noqa: BLE001
            bad_ts += 1
            continue
        if NOW - t > 900:
            continue
        g = "test" if str(r.get("run_id", "")).startswith("m11") else "search"
        a = agg.setdefault(g, {"calls": 0, "non200": 0, "tok": 0, "codes": {}})
        k = f"{r.get('status')}/{r.get('upstream', '')}/{r.get('error', '')}"
        a["codes"][k] = a["codes"].get(k, 0) + 1
        a["calls"] += 1
        a["non200"] += int(r.get("status") != 200)
        a["tok"] += int(r.get("total_tokens") or 0)
    for g, a in sorted(agg.items()):
        print(f"gw15 {g}: calls {a['calls']} ({a['calls'] / 15:.1f}/min) non200 {a['non200']} "
              f"({100 * a['non200'] / max(1, a['calls']):.2f}%) tokens {a['tok']}")
        print(f"  codes {g}: " + ", ".join(f"{k}={v}" for k, v in sorted(a["codes"].items(), key=lambda x: -x[1])[:8]))
    tot = sum(a["calls"] for a in agg.values())
    bad = sum(a["non200"] for a in agg.values())
    print(f"gw15 all: calls {tot} non200 {bad} ({100 * bad / max(1, tot):.2f}%) unparsed_lines {bad_ts}")

# 2. unit docs finished in the last 30 / 60 min, per fold (operational fields only)
for f in (1, 2, 3):
    d = f"{R}/m11c/fold{f}/units"
    if not os.path.isdir(d):
        continue
    rows = []
    for p in glob.glob(d + "/**/*.json", recursive=True):
        age = NOW - os.path.getmtime(p)
        if age > 3600:
            continue
        try:
            doc = json.load(open(p))
        except Exception:  # noqa: BLE001
            continue
        l1 = doc.get("l1") or {}
        rows.append((age, l1.get("wall_s"), l1.get("llm_calls"), l1.get("tokens"), l1.get("cpu_core_seconds"),
                     l1.get("iterations_completed"), len(doc.get("sel_results") or {}) + len(doc.get("score_results") or {})))
    last30 = [r for r in rows if r[0] <= 1800]
    print(f"fold{f}: units done last 60 min {len(rows)}, last 30 min {len(last30)}")
    if rows:
        for i, name in ((1, "l1_wall_s"), (2, "llm_calls"), (3, "tokens"), (4, "cpu_core_s"), (5, "iterations"),
                        (6, "scoring_jobs")):
            print(f"  {name}: median {q([r[i] for r in rows], .5)} p90 {q([r[i] for r in rows], .9)}")

# 3. machine
sys.stdout.flush()
la = os.getloadavg()
print("loadavg", [round(x, 1) for x in la], "nproc", os.cpu_count())
sys.stdout.flush()
os.system("ps -eo pcpu,nlwp,args --sort=-pcpu | head -12 | cut -c1-150")
os.system("free -g | head -2")
