"""Load a harness registry without changing its schema.

Identity is whatever was written at save time. The payload is the copy the
registry stored beside it. A hash mismatch is a broken record.
"""

from __future__ import annotations

from pathlib import Path

from harness.registry import Identity, Registry


def load_rows(root: Path) -> list[tuple[Identity, dict]]:
    registry = Registry(root)
    rows: list[tuple[Identity, dict]] = []
    for identity in registry._records.values():
        if not registry.verify(identity):
            raise ValueError("content hash does not match the saved payload")
        payload = dict(registry._payloads[registry._key(identity)])
        rows.append((identity, payload))
    return rows
