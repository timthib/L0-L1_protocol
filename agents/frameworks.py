"""A framework directory and its hash.

framework.py defines run(api, budget, seed). prompts and config.yaml sit
beside it. The hash covers those three files and nothing else.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

FILES = ("framework.py", "prompts.md", "config.yaml")
NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
RUN_RE = re.compile(r"(?m)^def run\(api, budget, seed\):")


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
    """Complete frameworks only. A block needs <<<END>>> and run(api, budget, seed)."""
    delimited = _parse_delimited(text, n)
    if delimited:
        return delimited
    return _parse_json(text, n)


def _parse_delimited(text: str, n: int) -> list[dict]:
    parsed = []
    for chunk in text.split("<<<FRAMEWORK ")[1:]:
        name, _, rest = chunk.partition(">>>")
        name = name.strip().split()[0] if name.strip() else ""
        # A cut completion has no closing marker. It does not count.
        if "<<<END>>>" not in rest:
            continue
        code = _between(rest, "<<<PY>>>", "<<<PROMPTS>>>")
        prompts = _between(rest, "<<<PROMPTS>>>", "<<<CONFIG>>>")
        config_text = _between(rest, "<<<CONFIG>>>", "<<<END>>>")
        config = _config_lines(config_text)
        if not NAME_RE.fullmatch(name) or not RUN_RE.search(code):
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
    return parsed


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


def _parse_json(text: str, n: int) -> list[dict]:
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return []
    try:
        document = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return []
    rows = document.get("frameworks") if isinstance(document, dict) else None
    if not isinstance(rows, list):
        return []
    parsed = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        name = str(row.get("name") or "")
        code = str(row.get("framework_py") or "")
        prompts = str(row.get("prompts") or "")
        config = row.get("config") if isinstance(row.get("config"), dict) else {}
        if not NAME_RE.fullmatch(name) or not RUN_RE.search(code):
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
    return parsed


def history_text(rows: list[dict]) -> str:
    """Earlier frameworks as the next L0 call sees them: the three files and the hash."""
    blocks = []
    for row in rows:
        folder = Path(row["path"])
        blocks.append(
            "\n".join(
                [
                    f"framework: {row['name']}",
                    f"framework_hash: {row['framework_hash']}",
                    "framework.py:",
                    (folder / "framework.py").read_text(encoding="utf-8").rstrip("\n"),
                    "prompts:",
                    (folder / "prompts.md").read_text(encoding="utf-8").rstrip("\n"),
                    "config.yaml:",
                    (folder / "config.yaml").read_text(encoding="utf-8").rstrip("\n"),
                ]
            )
        )
    if not blocks:
        return ""
    return "\n\n".join(blocks) + "\n"
