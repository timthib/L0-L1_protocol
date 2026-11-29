"""L0 writes hashed framework directories from the shared starting context."""

from __future__ import annotations

from pathlib import Path

from agents.context import starting_context
from agents.frameworks import fallback_framework, parse_frameworks, write_framework
from agents.llm import GatewayClient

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
    "n: 2\n"
    "t_1: 6\n"
    "<<<END>>>\n"
    "name is letters, digits, underscore, or hyphen. "
    "The Python defines run(api, budget, seed) and does not name a forecasting method. "
    "n is between 2 and 6. t_1 is between 6 and 20."
)


def context_for(spec: dict) -> str:
    return starting_context(
        task=spec["task"],
        frequency=spec["frequency"],
        horizon=spec["H"],
        m=spec["m"],
        calendar=spec["calendar"],
    )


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
    """One L0 call. History and the report are omitted when the arm does not show them."""
    messages = [{"role": "system", "content": context_for(spec)}]
    user = [WRITE_INSTRUCTION.format(n=n)]
    if history:
        user.append("Frameworks you wrote earlier:\n" + history)
    if report:
        user.append("Report, T_train only:\n" + report)
    messages.append({"role": "user", "content": "\n\n".join(user)})
    content, tokens = client.complete(messages, seed=seed, max_tokens=2500)
    raw_dir = dest.parent / "l0_completions"
    raw_dir.mkdir(parents=True, exist_ok=True)
    (raw_dir / f"call-{client.calls}.txt").write_text(content, encoding="utf-8")
    parsed = parse_frameworks(content, n)
    rows = []
    for index in range(n):
        if index < len(parsed):
            item = dict(parsed[index])
            item["source"] = "llm"
        else:
            item = fallback_framework(index + 1)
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
                "source": item["source"],
            }
        )
    return rows, tokens


def final_report_text(client: GatewayClient, spec: dict, visible_report: str, seed: int) -> tuple[str, int]:
    messages = [
        {"role": "system", "content": context_for(spec)},
        {
            "role": "user",
            "content": (
                "Write the final report from this T_train material only. "
                "Cover the initial strategy, what was tested, and what failed. "
                "Do not mention any other bank.\n\n" + visible_report
            ),
        },
    ]
    return client.complete(messages, seed=seed, max_tokens=400)
