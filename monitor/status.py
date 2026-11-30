"""Read-only status page over a run registry.

Progress per arm, fold and run. Budget burned against the caps. Failure
rate. API errors. Task-bank records are refused, so the page cannot show
held-out numbers.
"""

from __future__ import annotations

import argparse
import html
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from harness.registry import Registry


RUN_KEYS = frozenset(
    {
        "kind",
        "arm",
        "fold",
        "run_index",
        "status",
        "iterations_completed",
        "iterations_planned",
        "tokens",
        "gpu_seconds",
        "cpu_core_seconds",
        "token_cap",
        "gpu_cap",
        "cpu_cap",
        "checkpoints_failed",
        "checkpoints_total",
        "api_errors",
        "elected",
    }
)
ARMS = ("l0", "no_feedback", "independent")
TASK_BANKS = frozenset({"T_train", "T_eval", "T_test"})


class StatusError(RuntimeError):
    """The registry is not a run registry the page is allowed to show."""


def _runs(root: Path) -> list[dict]:
    registry = Registry(root)
    rows = []
    for identity in registry._records.values():
        if identity.bank in TASK_BANKS:
            raise StatusError("the status view does not read task-bank records")
        if identity.bank != "run":
            raise StatusError("the status view only reads run records")
        if not registry.verify(identity):
            raise StatusError("content hash does not match the saved payload")
        payload = dict(registry._payloads[registry._key(identity)])
        extra = set(payload) - RUN_KEYS
        if extra or payload.get("kind") != "run":
            raise StatusError("the status view does not read fields outside the run record")
        rows.append(payload)
    if not rows:
        raise StatusError("the registry has no run records")
    rows.sort(key=lambda row: (ARMS.index(row["arm"]), int(row["fold"]), int(row["run_index"])))
    return rows


def _fraction(spent: float, cap: float) -> float | None:
    if cap <= 0:
        return None
    return spent / cap


def _pct(fraction: float | None) -> str:
    if fraction is None:
        return "n/a"
    return f"{fraction:.1%}"


def _rate(failed: int, total: int) -> str:
    if total <= 0:
        return "n/a"
    return f"{failed} / {total} ({failed / total:.1%})"


def render_status(root: Path) -> str:
    rows = _runs(root)
    by_arm: dict[str, list[dict]] = {arm: [] for arm in ARMS}
    for row in rows:
        by_arm[row["arm"]].append(row)
    failed = sum(int(row["checkpoints_failed"]) for row in rows)
    total = sum(int(row["checkpoints_total"]) for row in rows)
    api_errors = sum(int(row["api_errors"]) for row in rows)
    finished = sum(1 for row in rows if row["status"] == "finished")
    parts = [
        "<!DOCTYPE html>",
        "<html lang='en'><head><meta charset='utf-8'>",
        "<title>Search status</title>",
        "<style>",
        "body{font-family:sans-serif;margin:2rem;color:#1c1c1c}",
        "table{border-collapse:collapse;width:100%;margin:0 0 1.5rem}",
        "th,td{border:1px solid #ccc;padding:0.35rem 0.5rem;text-align:left}",
        "th{background:#f4f4f4}",
        ".hot{background:#fff3cd}",
        "</style></head><body>",
        "<h1>Search status</h1>",
        "<p>Read-only. Progress, budget against the caps, failures, and API errors. "
        "No held-out numbers are shown.</p>",
        "<h2>Summary</h2>",
        "<ul>",
        f"<li>Runs finished: {finished} / {len(rows)}</li>",
        f"<li>Failure rate: {html.escape(_rate(failed, total))}</li>",
        f"<li>API errors: {api_errors}</li>",
        "</ul>",
    ]
    for arm in ARMS:
        parts.append(f"<h2>{html.escape(arm)}</h2>")
        parts.append(_arm_table(by_arm[arm]))
    parts.append("</body></html>")
    return "\n".join(parts)


def _arm_table(rows: list[dict]) -> str:
    head = (
        "<table><thead><tr>"
        "<th>Fold</th><th>Run</th><th>Status</th><th>Iterations</th>"
        "<th>Tokens</th><th>GPU-seconds</th><th>CPU core-seconds</th>"
        "<th>Failures</th><th>API errors</th><th>Elected</th>"
        "</tr></thead><tbody>"
    )
    body = []
    for row in rows:
        fractions = (
            _fraction(float(row["tokens"]), float(row["token_cap"])),
            _fraction(float(row["gpu_seconds"]), float(row["gpu_cap"])),
            _fraction(float(row["cpu_core_seconds"]), float(row["cpu_cap"])),
        )
        hot = (
            row["status"] in {"stalled", "running"}
            or int(row["api_errors"]) > 0
            or any(item is not None and item >= 0.8 for item in fractions)
        )
        cells = [
            str(int(row["fold"])),
            str(int(row["run_index"])),
            str(row["status"]),
            f"{int(row['iterations_completed'])} / {int(row['iterations_planned'])}",
            f"{int(row['tokens'])} / {int(row['token_cap'])} ({_pct(fractions[0])})",
            f"{float(row['gpu_seconds']):.1f} / {float(row['gpu_cap']):.1f} ({_pct(fractions[1])})",
            (
                f"{float(row['cpu_core_seconds']):.1f} / {float(row['cpu_cap']):.1f} "
                f"({_pct(fractions[2])})"
            ),
            _rate(int(row["checkpoints_failed"]), int(row["checkpoints_total"])),
            str(int(row["api_errors"])),
            str(row["elected"]) or "—",
        ]
        cls = " class='hot'" if hot else ""
        rendered = "".join(f"<td>{html.escape(cell)}</td>" for cell in cells)
        body.append(f"<tr{cls}>{rendered}</tr>")
    return head + "".join(body) + "</tbody></table>"


def serve(root: Path, port: int) -> None:
    page = render_status(root)

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path not in {"/", "/status"}:
                self.send_error(404)
                return
            body = page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self) -> None:  # noqa: N802
            self.send_error(405)

        def log_message(self, fmt: str, *args) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.serve_forever()


def main() -> int:
    parser = argparse.ArgumentParser(description="Render the read-only search status page.")
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--render", action="store_true")
    parser.add_argument("--serve", type=int)
    args = parser.parse_args()
    if args.serve is not None:
        serve(args.registry, args.serve)
        return 0
    text = render_status(args.registry)
    if args.render:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
