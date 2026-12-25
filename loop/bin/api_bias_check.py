"""Read-only: did any SAVED L1 result absorb an API failure as if it were the model's outcome? (loop 017)

By code it cannot: an iteration whose LLM call failed after its 5 in-call retries is marked api_error /
check_error "api:*", experiment.search.l1_infra_failure() then refuses to cache the whole L1 result, and
the unit is retried later (testphase writes no unit doc; the search writes no l1 doc). This checks the data.
Prints counts only: no score, no task value, no D0 field.

usage: python -I api_bias_check.py <R>
"""
import glob
import json
import re
import sys

R = sys.argv[1]


def bad(l1: dict) -> str:
    if l1.get("infra_error"):
        return "infra_error"
    if l1.get("stop") == "model_id":
        return "model_id"
    if l1.get("error") == "no_json" and int(l1.get("iterations_completed") or 0) == 0:
        return "no_json_0"
    for it in l1.get("iterations") or []:
        if it.get("api_error") or str(it.get("check_error") or "").startswith("api:"):
            return "api_iteration"
    return ""


def scan(label: str, pattern: str, pick) -> None:
    n = 0
    hits: dict[str, int] = {}
    unread = 0
    for p in glob.glob(pattern, recursive=True):
        n += 1
        try:
            why = bad(pick(json.load(open(p))))
        except Exception:  # noqa: BLE001
            unread += 1
            continue
        if why:
            hits[why] = hits.get(why, 0) + 1
    print(f"{label}: saved docs {n}, with API failure inside {sum(hits.values())} {hits or ''}, unreadable {unread}")


scan("search l1 docs (m9c-runs)", f"{R}/m9c-runs/runs/*/l1/**/*.json", lambda d: d.get("l1") or {})
for f in (1, 2, 3):
    scan(f"test units fold {f}", f"{R}/m11c/fold{f}/units/**/*.json", lambda d: d.get("l1") or {})

# how often whole units were retried for an API failure (counts of log lines only)
for p in sorted(glob.glob(f"{R}/m11c/run*.log")) + [f"{R}/m9c-runs.launch.log"]:
    try:
        txt = open(p, errors="replace").read()
    except OSError:
        continue
    print(p.split("/")[-1], "InfraError lines", len(re.findall(r"InfraError|infrastructure failure", txt)),
          "Traceback lines", txt.count("Traceback"))
