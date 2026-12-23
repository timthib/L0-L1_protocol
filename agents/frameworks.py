"""A framework directory and its hash.

framework.py defines run(api, budget, seed). prompts and config.yaml sit
beside it. The hash covers those three files and nothing else.
"""

from __future__ import annotations

import ast
import hashlib
import json
import re
from pathlib import Path

FILES = ("framework.py", "prompts.md", "config.yaml")
NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def check_framework_code(code: str) -> str | None:
    """Why framework.py cannot run, or None if it can.

    run must be a top-level function the harness can call as run(api, budget, seed); type
    hints and other parameter names are fine (F19). The module must call api.run_l1 somewhere:
    a framework that never does builds no model and scores -log 2 on every run, so it is
    turned back before its L1 runs are paid for (saving S3).
    """
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return f"framework.py does not parse (line {exc.lineno}: {exc.msg})"
    run = next((node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == "run"), None)
    if run is None:
        return "framework.py has no top-level def run(api, budget, seed)"
    if isinstance(run, ast.AsyncFunctionDef):
        return "run must be a plain def, not async def"
    args = run.args
    positional = len(args.posonlyargs) + len(args.args)
    required = positional - len(args.defaults)
    kw_required = [a for a, d in zip(args.kwonlyargs, args.kw_defaults) if d is None]
    takes_three = (positional >= 3 or args.vararg is not None) and required <= 3
    if not takes_three or kw_required:
        return "run must take exactly the three arguments (api, budget, seed)"
    if not _calls_run_l1(tree):
        return "framework.py never calls api.run_l1(budget, seed), so it would build no model"
    return None


def _calls_run_l1(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr == "run_l1":
            return True
        if isinstance(node, ast.Name) and node.id == "run_l1":
            return True
        if isinstance(node, ast.Constant) and node.value == "run_l1":
            return True  # getattr(api, "run_l1")
    return False


def directory_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for name in FILES:
        payload = (root / name).read_bytes()
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update(payload)
        digest.update(b"\0")
    return digest.hexdigest()


def write_framework(root: Path, framework_py: str, prompts: str, config: dict) -> str:
    root.mkdir(parents=True, exist_ok=True)
    if "def run" not in framework_py:
        raise ValueError("framework.py must define run")
    (root / "framework.py").write_text(framework_py, encoding="utf-8")
    (root / "prompts.md").write_text(prompts, encoding="utf-8")
    lines = [f"{key}: {config[key]}" for key in sorted(config)]
    (root / "config.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return directory_hash(root)


def parse_frameworks(text: str, n: int) -> list[dict]:
    """Complete frameworks only. A block needs <<<END>>> and a callable run(api, budget, seed)."""
    return parse_frameworks_detailed(text, n)[0]


def parse_frameworks_detailed(text: str, n: int) -> tuple[list[dict], list[dict]]:
    """(accepted, rejected). Each rejected item has a name (may be empty) and a reason the
    next L0 call is told (F19)."""
    accepted, rejected = _parse_delimited(text, n)
    if accepted or rejected:
        return accepted, rejected
    return _parse_json(text, n)


def _parse_delimited(text: str, n: int) -> tuple[list[dict], list[dict]]:
    parsed: list[dict] = []
    rejected: list[dict] = []
    for chunk in text.split("<<<FRAMEWORK ")[1:]:
        name, _, rest = chunk.partition(">>>")
        name = name.strip().split()[0] if name.strip() else ""
        if "<<<PY>>>" not in rest:
            continue  # a mention of the marker in prose, not a block
        # A cut completion has no closing marker. It does not count.
        if "<<<END>>>" not in rest:
            rejected.append({"name": name, "reason": "the block has no <<<END>>> (the reply was cut)"})
            continue
        # G1 (23 Dec): a missing marker used to leave an empty section that was accepted, so a
        # framework with an empty prompt was stored and then copied. Every marker must be there,
        # in order, and the prompt must hold text.
        rest = _config_alias(rest)
        missing = _missing_marker(rest)
        if missing:
            rejected.append({"name": name, "reason": f"the block has no {missing} marker"})
            continue
        code = _between(rest, "<<<PY>>>", "<<<PROMPTS>>>")
        prompts = _between(rest, "<<<PROMPTS>>>", "<<<CONFIG>>>")
        config_text = _between(rest, "<<<CONFIG>>>", "<<<END>>>")
        config = _config_lines(config_text)
        if not NAME_RE.fullmatch(name):
            rejected.append({"name": name, "reason": "the name must be 1-64 letters, digits, _ or -"})
            continue
        if not prompts.strip():
            rejected.append({"name": name, "reason": EMPTY_PROMPTS_REASON})
            continue
        problem = check_framework_code(code)
        if problem:
            rejected.append({"name": name, "reason": problem})
            continue
        parsed.append(
            {
                "name": name,
                "framework_py": code.strip() + "\n",
                "prompts": prompts.strip() + "\n",
                "config": config,
            }
        )
        if len(parsed) == n:
            break
    return parsed, rejected


EMPTY_PROMPTS_REASON = "the <<<PROMPTS>>> section is empty; write the text the framework gives its loop"
MARKERS = ("<<<PY>>>", "<<<PROMPTS>>>", "<<<CONFIG>>>", "<<<END>>>")


def _config_alias(rest: str) -> str:
    """G1 call-2: L0 closed the prompt with the line "config.yaml:" (the label the old history
    showed) instead of <<<CONFIG>>>. Read that line as the marker when the marker is absent."""
    if "<<<CONFIG>>>" in rest or "<<<PROMPTS>>>" not in rest:
        return rest
    head, _, tail = rest.partition("<<<PROMPTS>>>")
    lines = tail.split("\n")
    for i in range(len(lines) - 1, -1, -1):
        if lines[i].strip() == "config.yaml:":
            lines[i] = "<<<CONFIG>>>"
            return head + "<<<PROMPTS>>>" + "\n".join(lines)
    return rest


def _missing_marker(rest: str) -> str | None:
    """The first marker that is absent or out of order in one block."""
    at = 0
    for marker in MARKERS:
        found = rest.find(marker, at)
        if found < 0:
            return marker
        at = found + len(marker)
    return None


def content_key(item: dict) -> tuple:
    """What makes two frameworks the same: the three files as they would be written."""
    config = item.get("config") or {}
    return (str(item.get("framework_py") or "").strip(), str(item.get("prompts") or "").strip(),
            tuple(sorted((str(k), str(v)) for k, v in config.items())))


def _between(text: str, start: str, end: str) -> str:
    begin = text.find(start)
    if begin < 0:
        return ""
    begin += len(start)
    stop = text.find(end, begin)
    if stop < 0:
        return ""
    return text[begin:stop]


def _config_lines(text: str) -> dict:
    config = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            continue
        if value.isdigit():
            config[key] = int(value)
        else:
            config[key] = value
    return config


def _parse_json(text: str, n: int) -> tuple[list[dict], list[dict]]:
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return [], []
    try:
        document = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return [], []
    rows = document.get("frameworks") if isinstance(document, dict) else None
    if not isinstance(rows, list):
        return [], []
    parsed = []
    rejected = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name") or "")
        code = str(row.get("framework_py") or "")
        prompts = str(row.get("prompts") or "")
        config = row.get("config") if isinstance(row.get("config"), dict) else {}
        if not NAME_RE.fullmatch(name):
            rejected.append({"name": name, "reason": "the name must be 1-64 letters, digits, _ or -"})
            continue
        problem = check_framework_code(code)
        if problem:
            rejected.append({"name": name, "reason": problem})
            continue
        if not prompts.strip():
            rejected.append({"name": name, "reason": EMPTY_PROMPTS_REASON})
            continue
        parsed.append(
            {
                "name": name,
                "framework_py": code,
                "prompts": prompts,
                "config": {str(key): config[key] for key in config},
            }
        )
        if len(parsed) == n:
            break
    return parsed, rejected


def history_text(rows: list[dict]) -> str:
    """Earlier frameworks as the next L0 call sees them: the three files and the hash."""
    blocks = []
    for row in rows:
        folder = Path(row["path"])
        # G1 (23 Dec): shown in the same block format L0 must write, so copying the layout of
        # an earlier framework gives a well-formed block.
        blocks.append(
            "\n".join(
                [
                    f"framework_hash: {row['framework_hash']}",
                    f"<<<FRAMEWORK {row['name']}>>>",
                    "<<<PY>>>",
                    (folder / "framework.py").read_text(encoding="utf-8").rstrip("\n"),
                    "<<<PROMPTS>>>",
                    (folder / "prompts.md").read_text(encoding="utf-8").rstrip("\n"),
                    "<<<CONFIG>>>",
                    (folder / "config.yaml").read_text(encoding="utf-8").rstrip("\n"),
                    "<<<END>>>",
                ]
            )
        )
    if not blocks:
        return ""
    return "\n\n".join(blocks) + "\n"
