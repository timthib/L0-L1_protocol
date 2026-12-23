"""G1 (23 Dec 2026): the no-feedback L0 closed its prompts with "config.yaml:" (the label the old
history showed), the parser returned an empty prompt and an empty config, and 16 identical empty
frameworks were accepted. These tests pin the fix."""

from __future__ import annotations

import json
from pathlib import Path

from agents.frameworks import history_text, parse_frameworks_detailed, write_framework
from agents.l0 import WRITE_INSTRUCTION, write_iteration

PY = "def run(api, budget, seed):\n    return api.run_l1(budget, seed)\n"

# Shaped like m9-f1-no_feedback-r1/l0_completions/call-2.txt.
CALL_2 = (
    "<<<FRAMEWORK alpha>>>\n<<<PY>>>\n" + PY + "<<<PROMPTS>>>\n"
    "You are a time series forecasting specialist.\nWrite fit(history) and predict(history, origin).\n"
    "config.yaml:\nt_1: 10\n<<<END>>>\n\n"
    "<<<FRAMEWORK beta>>>\n<<<PY>>>\n" + PY + "<<<PROMPTS>>>\n"
    "You are an expert in statistical forecasting.\n"
    "config.yaml:\nt_1: 8\n<<<END>>>\n"
)


def test_config_label_is_read_as_the_marker_and_the_prompt_is_kept():
    accepted, rejected = parse_frameworks_detailed(CALL_2, 4)
    assert rejected == []
    assert [a["name"] for a in accepted] == ["alpha", "beta"]
    assert "forecasting specialist" in accepted[0]["prompts"]
    assert "config.yaml" not in accepted[0]["prompts"]
    assert accepted[0]["config"] == {"t_1": 10} and accepted[1]["config"] == {"t_1": 8}


def test_missing_marker_or_empty_prompt_is_rejected_with_a_reason():
    no_config = "<<<FRAMEWORK a>>>\n<<<PY>>>\n" + PY + "<<<PROMPTS>>>\ntext\nt_1: 6\n<<<END>>>\n"
    empty = "<<<FRAMEWORK b>>>\n<<<PY>>>\n" + PY + "<<<PROMPTS>>>\n\n<<<CONFIG>>>\nt_1: 6\n<<<END>>>\n"
    no_prompts = "<<<FRAMEWORK c>>>\n<<<PY>>>\n" + PY + "<<<CONFIG>>>\nt_1: 6\n<<<END>>>\n"
    accepted, rejected = parse_frameworks_detailed(no_config + empty + no_prompts, 3)
    assert accepted == []
    reasons = {r["name"]: r["reason"] for r in rejected}
    assert "<<<CONFIG>>>" in reasons["a"]
    assert "empty" in reasons["b"]
    assert "<<<PROMPTS>>>" in reasons["c"]


def test_json_reply_with_an_empty_prompt_is_rejected():
    text = json.dumps({"frameworks": [{"name": "x", "framework_py": PY, "prompts": "", "config": {}}]})
    accepted, rejected = parse_frameworks_detailed(text, 1)
    assert accepted == [] and "empty" in rejected[0]["reason"]


def test_history_uses_the_markers_l0_must_write(tmp_path: Path):
    digest = write_framework(tmp_path / "alpha", PY, "loop text\n", {"t_1": 6})
    history = history_text([{"name": "alpha", "path": str(tmp_path / "alpha"), "framework_hash": digest}])
    for marker in ("<<<FRAMEWORK alpha>>>", "<<<PY>>>", "<<<PROMPTS>>>", "<<<CONFIG>>>", "<<<END>>>"):
        assert marker in history and marker.split()[0].rstrip(">") in WRITE_INSTRUCTION
    assert "config.yaml:" not in history and digest in history
    # A copy of the history block is itself a well-formed framework.
    block = history.split("\n", 1)[1]
    accepted, rejected = parse_frameworks_detailed(block, 1)
    assert [a["name"] for a in accepted] == ["alpha"] and accepted[0]["prompts"] == "loop text\n"


class _Client:
    def __init__(self, replies):
        self.replies, self.calls, self.call_cap, self.seen = list(replies), 0, 10, []
        self.last_finish_reason = "stop"

    def complete(self, messages, seed, max_tokens):
        self.calls += 1
        self.seen.append(messages[-1]["content"])
        return self.replies.pop(0), 5


def test_identical_frameworks_in_one_iteration_are_turned_back(tmp_path: Path):
    block = "<<<FRAMEWORK {n}>>>\n<<<PY>>>\n" + PY + "<<<PROMPTS>>>\n{p}\n<<<CONFIG>>>\nt_1: 6\n<<<END>>>\n"
    first = block.format(n="a", p="same") + block.format(n="b", p="same")
    second = block.format(n="c", p="other")
    client = _Client([first, second])
    spec = {"task": "ARXIV", "frequency": "daily", "H": 7, "m": 7, "calendar": ["time_index"]}
    rows, _ = write_iteration(client, spec, tmp_path / "fw", n=2, seed=1, history=None, report=None)
    assert [r["name"] for r in rows] == ["a", "c"]
    assert "identical to a" in client.seen[1]
