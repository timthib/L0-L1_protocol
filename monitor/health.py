"""Read-only health check for a long job on nics: the M7 seed chain now, the M9 search later.

    python -m monitor.health --root $ROOT --tmux m7-seed-22
    python -m monitor.health --root $ROOT --tmux m7-seed-22 --watch 300   # every 5 min

It reads `m7-runs/seed_chain.log` (or `--log`), `m7-runs/pilot_summary.json` (or `--summary`)
and asks tmux whether the session is alive. It never starts, stops or retries anything, never
calls the API, and never reads data windows. Exit 0 when healthy, 1 when an alert is raised.

Alerts:
- billing: `Arrearage`, `AccessDenied.Unpurchased`, overdue / account standing messages;
- auth: invalid key, HTTP 401;
- endpoint: any `dashscope.aliyuncs.com` URL that is not `dashscope-intl` (Singapore only);
- crash: Python traceback or SyntaxError, or the chain's `exhausted` / non-zero stop;
- api_wait: the chain has waited for the Singapore API more than `--max-waits` times in a row;
- stalled: the log has not changed for `--stale-min` minutes while the job is not finished;
- tmux: the session is gone while the job is not finished.
Rate limits (HTTP 429, Throttling) are counted and reported, not alerted.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

DEFAULT_ROOT = Path("/share/timotheethibault-local/l0l1")

PATTERNS: dict[str, re.Pattern[str]] = {
    "billing": re.compile(r"Arrearage|AccessDenied\.Unpurchased|overdue|good standing|insufficient balance",
                          re.IGNORECASE),
    "auth": re.compile(r"InvalidApiKey|Invalid API-key|HTTP Error 401|\b401 Unauthorized", re.IGNORECASE),
    "rate_limit": re.compile(r"Throttling|HTTP Error 429|\b429 Too Many|rate limit", re.IGNORECASE),
    "crash": re.compile(r"^Traceback \(most recent call last\)|SyntaxError|ModuleNotFoundError", re.MULTILINE),
}
ENDPOINT_RE = re.compile(r"https?://([a-z0-9.-]*dashscope[a-z0-9.-]*\.aliyuncs\.com)", re.IGNORECASE)
SINGAPORE_HOST = "dashscope-intl.aliyuncs.com"
CHAIN_RE = re.compile(r"^\[seed_chain\] (.*)$", re.MULTILINE)


@dataclass
class Health:
    chain_state: str = "unknown"
    chain_last: str = ""
    consecutive_api_waits: int = 0
    counts: dict[str, int] = field(default_factory=dict)
    foreign_endpoints: list[str] = field(default_factory=list)
    log_age_min: float | None = None
    tmux: str = "unknown"
    seeds: list[int] = field(default_factory=list)
    gates: dict = field(default_factory=dict)
    alerts: list[str] = field(default_factory=list)


def chain_state(log_text: str) -> tuple[str, str, int]:
    """State of `pilot/m7_seed_chain.sh` from its log lines, the last line, and trailing API waits."""
    lines = CHAIN_RE.findall(log_text)
    if not lines:
        return "not_started", "", 0
    waits = 0
    for line in reversed(lines):
        if line.startswith("waiting for Singapore API"):
            waits += 1
        else:
            break
    last = lines[-1]
    if "seed gate PASS" in last:
        return "pass", last, waits
    if "reached S=6" in last:
        return "fail_s6", last, waits
    if "exhausted new seeds" in last:
        return "exhausted", last, waits
    if last.startswith("waiting for Singapore API"):
        return "waiting_api", last, waits
    if last.startswith("no archive"):
        return "rebuilding_s3", last, waits
    if last.startswith("extending seed"):
        return "extending", last, waits
    return "running", last, waits


TERMINAL = frozenset({"pass", "fail_s6", "exhausted"})


def scan(log_text: str) -> tuple[dict[str, int], list[str]]:
    counts = {name: len(p.findall(log_text)) for name, p in PATTERNS.items()}
    foreign = sorted({h.lower() for h in ENDPOINT_RE.findall(log_text) if h.lower() != SINGAPORE_HOST})
    return counts, foreign


def tmux_alive(session: str) -> str:
    try:
        res = subprocess.run(["tmux", "has-session", "-t", session], capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    return "alive" if res.returncode == 0 else "gone"


def check(*, log: Path, summary: Path, session: str | None, stale_min: float = 45.0,
          max_waits: int = 6, now: float | None = None, tmux_fn=tmux_alive) -> Health:
    h = Health()
    now = time.time() if now is None else now
    if log.is_file():
        text = log.read_text(encoding="utf-8", errors="replace")
        h.chain_state, h.chain_last, h.consecutive_api_waits = chain_state(text)
        h.counts, h.foreign_endpoints = scan(text)
        h.log_age_min = round((now - log.stat().st_mtime) / 60.0, 1)
    else:
        h.alerts.append(f"log missing: {log}")
    if summary.is_file():
        try:
            doc = json.loads(summary.read_text(encoding="utf-8"))
            h.seeds = list((doc.get("config") or {}).get("seeds") or [])
            h.gates = dict((doc.get("statistics") or {}).get("gates") or {})
        except (json.JSONDecodeError, OSError) as exc:
            h.alerts.append(f"summary unreadable: {exc}")
    if session:
        h.tmux = tmux_fn(session)

    done = h.chain_state in TERMINAL
    if h.counts.get("billing"):
        h.alerts.append(f"billing errors in log: {h.counts['billing']} (Arrearage / Unpurchased)")
    if h.counts.get("auth"):
        h.alerts.append(f"auth errors in log: {h.counts['auth']}")
    if h.foreign_endpoints:
        h.alerts.append(f"non-Singapore endpoint in log: {', '.join(h.foreign_endpoints)}")
    if h.counts.get("crash"):
        h.alerts.append(f"crash in log: {h.counts['crash']} traceback/SyntaxError line(s)")
    if h.chain_state == "exhausted":
        h.alerts.append("chain exhausted seeds without a pass")
    if h.consecutive_api_waits > max_waits:
        h.alerts.append(f"Singapore API unhealthy: {h.consecutive_api_waits} waits in a row (check billing)")
    if not done and h.log_age_min is not None and h.log_age_min > stale_min:
        h.alerts.append(f"log unchanged for {h.log_age_min} min")
    if not done and h.tmux == "gone":
        h.alerts.append(f"tmux session {session} is gone before the chain finished")
    return h


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Read-only health check for the seed chain / search.")
    p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    p.add_argument("--log", type=Path)
    p.add_argument("--summary", type=Path)
    p.add_argument("--tmux", dest="session")
    p.add_argument("--stale-min", type=float, default=45.0)
    p.add_argument("--max-waits", type=int, default=6)
    p.add_argument("--watch", type=int, help="repeat every N seconds")
    args = p.parse_args(argv)
    log = args.log or args.root / "m7-runs" / "seed_chain.log"
    summary = args.summary or args.root / "m7-runs" / "pilot_summary.json"
    while True:
        h = check(log=log, summary=summary, session=args.session,
                  stale_min=args.stale_min, max_waits=args.max_waits)
        print(json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **asdict(h)}), flush=True)
        if not args.watch:
            return 1 if h.alerts else 0
        if h.chain_state in TERMINAL and not h.alerts:
            return 0
        time.sleep(args.watch)


if __name__ == "__main__":
    raise SystemExit(main())
