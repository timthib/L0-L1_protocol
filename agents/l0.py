"""L0 writes hashed framework directories from the shared starting context."""

from __future__ import annotations

import json
from pathlib import Path

from agents.context import starting_context
from agents.frameworks import content_key, parse_frameworks_detailed, write_framework
from agents.llm import GatewayClient

# Two framework directories did not fit in 2500 completion tokens.
FRAMEWORK_MAX_TOKENS = 8000
# L0's final report (F28: 400 tokens cut most reports short).
FINAL_REPORT_MAX_TOKENS = 1500

WRITE_INSTRUCTION = (
    "Write exactly {n} frameworks. Put them in the reply itself. "
    "Use this block for each one, and no other text:\n"
    "<<<FRAMEWORK alpha>>>\n"
    "<<<PY>>>\n"
    "def run(api, budget, seed):\n"
    "    return api.run_l1(budget, seed)\n"
    "<<<PROMPTS>>>\n"
    "the text the framework gives its loop\n"
    "<<<CONFIG>>>\n"
    "t_1: 6\n"
    "<<<END>>>\n"
    "name is letters, digits, underscore, or hyphen. "
    "The Python defines run(api, budget, seed), calls api.run_l1(budget, seed) once and returns "
    "its result, and does not name a forecasting method. "
    "config.yaml sets t_1, a whole number from 6 to 20."
)


def context_for(spec: dict, n: int | None = None) -> str:
    return starting_context(
        task=spec["task"],
        frequency=spec["frequency"],
        horizon=spec["H"],
        m=spec["m"],
        calendar=spec["calendar"],
        n=n,
    )


def retry_note(*, accepted: list[str], rejected: list[dict], cut: bool) -> str:
    """What the next call in the same iteration is told (F19): what was kept, what was
    turned back and why, and whether the reply was cut at the token limit."""
    lines = []
    if accepted:
        lines.append("Already accepted in this iteration (do not write them again): " + ", ".join(accepted) + ".")
    for item in rejected:
        lines.append(f"Not accepted: {item.get('name') or '(no name)'}: {item['reason']}.")
    if cut:
        lines.append(f"Your last reply was cut at {FRAMEWORK_MAX_TOKENS} tokens. Keep each block shorter.")
    if not lines:
        lines.append("Your last reply held no complete framework block.")
    return "\n".join(lines)


def iteration_user_text(*, n: int, history: str | None, report: str | None, note: str | None = None) -> str:
    """The user turn. History and the report are omitted when the arm does not show them."""
    parts = [WRITE_INSTRUCTION.format(n=n)]
    if history:
        parts.append("Frameworks you wrote earlier:\n" + history)
    if report:
        parts.append("Report, T_train only:\n" + report)
    if note:
        parts.append("About your previous reply in this iteration:\n" + note)
    return "\n\n".join(parts)


def write_iteration(
    client: GatewayClient,
    spec: dict,
    dest: Path,
    *,
    n: int,
    seed: int,
    history: str | None,
    report: str | None,
) -> tuple[list[dict], int]:
    """Complete frameworks only. A short reply is called again, inside the call cap.

    A canned framework is not stored. If the replies stay short, the run fails.
    One call is left for the final report.
    """
    rows: list[dict] = []
    keys: dict[tuple, str] = {}  # content of each framework accepted in this iteration
    tokens = 0
    note: str | None = None
    raw_dir = dest.parent / "l0_completions"
    raw_dir.mkdir(parents=True, exist_ok=True)
    while len(rows) < n:
        if client.calls >= client.call_cap - 1:
            raise RuntimeError("the reply is still short of complete frameworks")
        need = n - len(rows)
        # Stable system prefix first (≥1024 tokens with starting_context) for Singapore implicit cache.
        messages = [
            {"role": "system", "content": context_for(spec, n)},
            {
                "role": "user",
                "content": iteration_user_text(n=need, history=history, report=report, note=note),
            },
        ]
        content, used = client.complete(messages, seed=seed + client.calls, max_tokens=FRAMEWORK_MAX_TOKENS)
        tokens += used
        finish = getattr(client, "last_finish_reason", None)
        (raw_dir / f"call-{client.calls}.txt").write_text(content, encoding="utf-8")
        parsed, rejected = parse_frameworks_detailed(content, need)
        unique = []
        for item in parsed:
            same = keys.get(content_key(item))
            if same is not None:
                # G1 (23 Dec): n frameworks per iteration means n different ones.
                rejected.append({"name": item["name"],
                                 "reason": f"it is identical to {same}; write a different framework"})
                continue
            keys[content_key(item)] = item["name"]
            unique.append(item)
        parsed = unique
        (raw_dir / f"call-{client.calls}.meta.json").write_text(
            json.dumps({"finish_reason": finish, "tokens": int(used), "need": need,
                        "accepted": [item["name"] for item in parsed], "rejected": rejected}, sort_keys=True),
            encoding="utf-8",
        )
        for item in parsed:
            name = item["name"]
            folder = dest / name
            suffix = 2
            while folder.exists():
                folder = dest / f"{name}-{suffix}"
                suffix += 1
            digest = write_framework(folder, item["framework_py"], item["prompts"], item["config"])
            rows.append(
                {
                    "name": folder.name,
                    "path": str(folder),
                    "framework_hash": digest,
                    "source": "llm",
                }
            )
            if len(rows) == n:
                break
        note = retry_note(accepted=[row["name"] for row in rows], rejected=rejected, cut=finish == "length")
    return rows, tokens


def final_report_text(
    client: GatewayClient, spec: dict, visible_report: str, seed: int, *, n: int | None = None
) -> tuple[str, int]:
    messages = [
        {"role": "system", "content": context_for(spec, n)},
        {
            "role": "user",
            "content": (
                "Write the final report from this T_train material only. "
                "Cover the initial strategy, what was tested, and what failed. "
                "Do not mention any other bank.\n\n" + visible_report
            ),
        },
    ]
    return client.complete(messages, seed=seed, max_tokens=FINAL_REPORT_MAX_TOKENS)
