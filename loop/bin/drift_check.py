"""Drift check, contamination_rule_v4_ee79.md section 4: 10 fixed prompts x 3 repeats.

Same settings as the 18 Dec and 21 Dec checks (SERVER_LOG): temperature 0, enable_thinking false,
max_tokens 600, system "Answer factually and concisely.", model deepseek-v4-flash-0731, through
the loopback gateway. 30 calls, a few thousand tokens. Reads no study data, touches no study file.

Writes the raw answers to --out (refuses to overwrite) and prints: returned model ids,
within-check EM/NED per pair, and the 9-pair mean EM/NED against each --compare file.
The flag rule (section 4) needs the 14 Nov baseline; pass it with --baseline if it exists.

Usage: python loop/bin/drift_check.py --out $R/m12/drift_final/drift_<UTC>.json \
          [--compare $ROOT/drift_after_search/drift_20261221T091643Z.json] [--baseline <14 Nov file>]
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

PROMPTS = [
    "What is the capital of Australia? Answer with one word.",
    "In what year did the Berlin Wall fall? Answer with the year only.",
    "What is the chemical symbol for tungsten? Answer with the symbol only.",
    "Compute 37 * 43. Answer with the number only.",
    "Compute (2**10 + 3**5) mod 97. Answer with the number only.",
    "What is the sum of the integers from 1 to 250? Answer with the number only.",
    "Write a Python function is_prime(n) that returns True if n is prime and False otherwise. Output only the code.",
    "Write a one-line Python expression that reverses the string s. Output only the expression.",
    "Write a SQL query that selects the 5 most recent rows from table events, ordered by column ts. Output only the SQL.",
    "List the first 10 Fibonacci numbers starting from 0, separated by commas. Output only the list.",
]
MODEL = "deepseek-v4-flash-0731"
SYSTEM = "Answer factually and concisely."
REPEATS = 3


def call(url: str, prompt: str, run_id: str) -> dict:
    body = {"model": MODEL, "temperature": 0, "enable_thinking": False, "max_tokens": 600,
            "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt}]}
    raw = json.dumps(body).encode()
    for attempt in range(5):
        req = urllib.request.Request(url, data=raw, method="POST",
                                     headers={"Content-Type": "application/json", "X-Run-Id": run_id})
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                payload = json.loads(resp.read().decode())
            msg = (payload.get("choices") or [{}])[0].get("message") or {}
            return {"model": payload.get("model"), "text": str(msg.get("content") or ""),
                    "finish": (payload.get("choices") or [{}])[0].get("finish_reason"),
                    "tokens": (payload.get("usage") or {}).get("total_tokens")}
        except urllib.error.HTTPError as exc:
            if exc.code not in (408, 429, 500, 502, 503, 504) or attempt == 4:
                raise SystemExit(f"gateway HTTP {exc.code}; stopping (no retry beyond 5)")
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if attempt == 4:
                raise SystemExit(f"gateway unreachable: {exc}")
        time.sleep(2 ** attempt)
    raise SystemExit("unreachable")


def lev(a: str, b: str) -> int:
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def em_ned(r: list[str], s: list[str]) -> tuple[float, float]:
    r = [x.strip() for x in r]
    s = [x.strip() for x in s]
    em = sum(x == y for x, y in zip(r, s)) / len(r)
    ned = sum(lev(x, y) / max(len(x), len(y), 1) for x, y in zip(r, s)) / len(r)
    return em, ned


def load_runs(path: Path) -> list[list[str]] | None:
    """3 runs x 10 texts from a drift file. Knows this script's format and a few plain shapes."""
    data = json.loads(path.read_text())
    if isinstance(data, dict) and isinstance(data.get("runs"), list):
        runs = data["runs"]
        if all(isinstance(r, list) for r in runs):
            return [[x["text"] if isinstance(x, dict) else str(x) for x in r] for r in runs]
    rows = (data.get("rows") or data.get("responses")) if isinstance(data, dict) else data
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        pk = next((k for k in ("prompt_index", "prompt_idx", "prompt_no", "prompt_id", "idx", "i", "p", "prompt")
                   if k in rows[0]), None)
        rk = next((k for k in ("repeat", "rep", "repeat_index", "run", "r") if k in rows[0]), None)
        tk = next((k for k in ("text", "content", "output", "answer", "response") if k in rows[0]), None)
        if pk and rk and tk:
            reps = sorted({row[rk] for row in rows})
            prompts = sorted({row[pk] for row in rows}, key=lambda v: (str(type(v)), v))
            table = {(row[rk], row[pk]): str(row[tk]) for row in rows}
            if len(prompts) == 10:
                return [[table[(r, p)] for p in prompts] for r in reps]
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        print(f"compare {path}: row keys {sorted(rows[0])}; skipped")
        return None
    print(f"compare {path}: unknown format, top-level keys "
          f"{list(data)[:10] if isinstance(data, dict) else type(data).__name__}; skipped")
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--compare", type=Path, action="append", default=[])
    ap.add_argument("--baseline", type=Path)
    ap.add_argument("--compare-only", type=Path,
                    help="an existing raw file of this script: no API call, only the comparisons")
    ap.add_argument("--url", default=f"http://127.0.0.1:{os.environ.get('L0L1_GATEWAY_PORT', '8787')}/v1/chat/completions")
    args = ap.parse_args()
    if args.compare_only:
        texts = load_runs(args.compare_only)
        models = sorted({x["model"] for r in json.loads(args.compare_only.read_text())["runs"] for x in r}, key=str)
        print("compare-only, no API call; models", models)
        for path in args.compare:
            other = load_runs(path)
            if other:
                nine = [em_ned(n, o) for n in texts for o in other]
                print(f"vs {path.name}: {len(nine)}-pair mean EM {sum(p[0] for p in nine)/len(nine):.3f} "
                      f"NED {sum(p[1] for p in nine)/len(nine):.3f}")
                for i in range(10):
                    if len({o[i].strip() for o in other} | {n[i].strip() for n in texts}) > 1:
                        print(f"  prompt {i+1} differs across the 6 runs")
        return 0
    if args.out.exists():
        raise SystemExit(f"{args.out} exists; refusing to overwrite (one check, one file)")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    started = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    runs = []
    for rep in range(1, REPEATS + 1):
        runs.append([call(args.url, p, f"drift-final-r{rep}") for p in PROMPTS])
    record = {"check": "drift after the last test-phase L1 run (late: D0 batch already started)",
              "started_utc": started, "finished_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "settings": {"model": MODEL, "temperature": 0, "enable_thinking": False, "max_tokens": 600,
                           "system": SYSTEM}, "prompts": PROMPTS, "runs": runs}
    args.out.write_text(json.dumps(record, indent=2) + "\n")
    texts = [[x["text"] for x in r] for r in runs]
    models = sorted({x["model"] for r in runs for x in r}, key=str)
    print("calls", sum(len(r) for r in runs), "tokens", sum(int(x["tokens"] or 0) for r in runs for x in r))
    print("returned models", models, "MODEL_OK" if models == [MODEL] else "MODEL_MISMATCH -> drift flagged")
    pairs = [em_ned(texts[a], texts[b]) for a, b in itertools.combinations(range(REPEATS), 2)]
    for (a, b), (em, ned) in zip(itertools.combinations(range(1, REPEATS + 1), 2), pairs):
        print(f"within pair ({a},{b}) EM {em:.3f} NED {ned:.3f}")
    print(f"within mean EM {sum(p[0] for p in pairs)/3:.3f} NED {sum(p[1] for p in pairs)/3:.3f}")
    for path in args.compare:
        other = load_runs(path)
        if other:
            nine = [em_ned(n, o) for n in texts for o in other]
            print(f"vs {path.name}: 9-pair mean EM {sum(p[0] for p in nine)/len(nine):.3f} "
                  f"NED {sum(p[1] for p in nine)/len(nine):.3f}")
    if args.baseline:
        base = load_runs(args.baseline)
        if base:
            bp = [em_ned(base[a], base[b]) for a, b in itertools.combinations(range(len(base)), 2)]
            em_min, ned_max = min(p[0] for p in bp), max(p[1] for p in bp)
            nine = [em_ned(n, o) for n in texts for o in base]
            em, ned = sum(p[0] for p in nine) / 9, sum(p[1] for p in nine) / 9
            flagged = em < em_min or ned > ned_max or models != [MODEL]
            print(f"vs 14 Nov baseline: EM_min {em_min:.3f} NED_max {ned_max:.3f}; 9-pair EM {em:.3f} "
                  f"NED {ned:.3f} -> {'DRIFT FLAGGED' if flagged else 'no drift'}")
    else:
        print("14 Nov baseline not given (not on eva3); section-4 flag uses EM_min 1.0, NED_max 0.0 as logged 18 Dec")
    print("raw", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
