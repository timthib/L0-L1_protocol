"""One tiny run of each arm.

One outer iteration, n = 2, one task, S = 1, and a scripted L1. Each arm
stops at 20 LLM calls. Series values are not printed. A tie within 1e-6
keeps the three costs separate and equal, and the earlier framework is elected.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from agents.costs import ResourceSpend
from agents.gpu import pick_free_gpu
from agents.llm import PINNED_MODEL, GatewayClient
from agents.taskview import build_synthetic, load_task_spec
from arms.driver import INDEPENDENT, L0_ARM, NO_FEEDBACK, run_arm
from harness.budget import LLM_PARALLELISM, LlmGate

PYTHON = "/share/timotheethibault-nfs/miniconda3/bin/python3.14"
REPO = Path(__file__).resolve().parents[1]
WINDOWS = REPO / "data" / "spec" / "windows.json"
RUNS = Path("/share/timotheethibault-local/l0l1/m4-runs")
CALL_CAP = 20
PUBLIC = (
    "arm",
    "run_id",
    "task",
    "llm_calls",
    "spend",
    "frameworks",
    "submits",
    "tie",
    "ranked",
    "elected",
    "final_report_sha256",
    "readback",
    "cost_matched",
    "child_can_widen_affinity",
    "uid_drop",
    "sandbox_uid",
    "gpu_index",
)


def probe_gateway(log_path: Path) -> dict:
    """One real forwarded call. The prompt and the key stay out of the log we print."""
    client = GatewayClient("m4-gateway-probe", call_cap=1, gate=LlmGate(LLM_PARALLELISM))
    _content, _tokens = client.complete(
        [{"role": "user", "content": "Reply with the single word ready."}],
        seed=1,
        max_tokens=16,
    )
    del _content, _tokens
    if not log_path.exists():
        raise SystemExit("gateway log is missing")
    record = json.loads(log_path.read_text(encoding="utf-8").strip().splitlines()[-1])
    if record.get("upstream") != "dashscope":
        raise SystemExit("gateway upstream was not dashscope")
    if record.get("prompt_tokens") is None and record.get("total_tokens") is None:
        raise SystemExit("gateway log has no token count")
    return {
        "upstream": record.get("upstream"),
        "status": record.get("status"),
        "model": record.get("model"),
        "prompt_tokens": record.get("prompt_tokens"),
        "completion_tokens": record.get("completion_tokens"),
        "total_tokens": record.get("total_tokens"),
        "pinned": PINNED_MODEL,
        "gate_width": LLM_PARALLELISM,
    }


def _public(summary: dict) -> dict:
    return {key: summary[key] for key in PUBLIC}


def main() -> int:
    log_path = Path(sys.argv[1]) if len(sys.argv) > 1 else RUNS / "gateway" / "usage.jsonl"
    gpu = pick_free_gpu()
    probe = probe_gateway(log_path)
    sys.stdout.write(json.dumps({"probe": probe, "gpu": gpu}) + "\n")
    task = load_task_spec(WINDOWS, "ARXIV")
    built = build_synthetic(task)
    gate = LlmGate(LLM_PARALLELISM)
    common = {
        "task": task,
        "built": built,
        "repo": REPO,
        "run_root": RUNS,
        "python": PYTHON,
        "gpu_index": gpu["index"],
        "seed": 1,
    }
    l0 = run_arm(L0_ARM, client=GatewayClient("m4-l0", call_cap=CALL_CAP, gate=gate), **common)
    no_feedback = run_arm(
        NO_FEEDBACK, client=GatewayClient("m4-nofeedback", call_cap=CALL_CAP, gate=gate), **common
    )
    paired = ResourceSpend(**l0["spend"])
    independent = run_arm(
        INDEPENDENT,
        client=GatewayClient("m4-independent", call_cap=CALL_CAP, gate=gate),
        paired=paired,
        **common,
    )
    summaries = [l0, no_feedback, independent]
    sys.stdout.write(json.dumps([_public(summary) for summary in summaries], indent=2) + "\n")
    if not _run_holds(summaries):
        return 1
    return 0


def _run_holds(summaries: list[dict]) -> bool:
    """Two complete LLM frameworks, uid 999, an election, and matched resources."""
    for summary in summaries:
        frameworks = summary["frameworks"]
        if len(frameworks) < 2 or any(item["source"] != "llm" for item in frameworks):
            return False
        if summary["elected"] is None:
            return False
        if summary["uid_drop"] is not True or summary["sandbox_uid"] != 999:
            return False
        if any(not item.get("ok") for item in summary["readback"]):
            return False
        if len(summary["readback"]) < 2:
            return False
    matched = summaries[-1]["cost_matched"]
    if not isinstance(matched, dict):
        return False
    return bool(matched.get("tokens") and matched.get("gpu_seconds") and matched.get("cpu_core_seconds"))


if __name__ == "__main__":
    sys.exit(main())
