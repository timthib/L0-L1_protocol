"""A new process loads a registry directory and rebuilds the submitted model."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from harness.registry import Registry, content_hash
from harness.series import Series


def rebuild_and_check(repo: Path, registry_dir: Path, lookup: dict) -> dict:
    if str(repo) not in sys.path:
        sys.path.insert(0, str(repo))
    registry = Registry(registry_dir)
    model_key = lookup["model"]
    identity = registry.get(
        run=model_key["run"],
        step=model_key["step"],
        framework=model_key["framework"],
        task=model_key["task"],
        seed=model_key["seed"],
        checkpoint=model_key["checkpoint"],
        model=model_key["model"],
    )
    payload = _payload(registry_dir, identity)
    if content_hash(payload) != identity.content_hash:
        raise RuntimeError("content hash does not match")
    from agents.l1 import load_submitted

    # The harness the model was built under (v2 from the rerun on); v1 records carry no flag.
    v2 = bool(payload.get("harness_v2", lookup.get("harness_v2", False)))
    model = load_submitted(payload["code"], v2=v2)
    horizon = int(lookup["horizon"])
    period = int(payload["m"])
    series = Series([1.0] * (period + horizon + 2))
    history = series.history(period + 1, horizon)
    model.fit(history)
    forecast = [float(value) for value in model.predict(history, period + 1)]
    framework = registry.get(
        run=lookup["framework_record"]["run"],
        step=lookup["framework_record"]["step"],
        framework=lookup["framework_record"]["framework"],
        task=lookup["framework_record"]["task"],
        seed=lookup["framework_record"]["seed"],
        checkpoint=lookup["framework_record"]["checkpoint"],
        model=lookup["framework_record"]["model"],
    )
    return {
        "ok": len(forecast) == horizon and all(math.isfinite(value) for value in forecast),
        "horizon": len(forecast),
        "model_hash": identity.content_hash,
        "framework_hash": framework.framework_hash,
    }


def _payload(registry_dir: Path, identity) -> dict:
    from urllib.parse import quote

    parts = (
        identity.run,
        str(identity.step),
        identity.framework,
        identity.task,
        str(identity.seed),
        str(identity.checkpoint),
        identity.model,
    )
    name = "__".join(quote(part, safe="-._") for part in parts) + ".json"
    document = json.loads((registry_dir / name).read_text(encoding="utf-8"))
    return document["payload"]


def main() -> int:
    repo, registry_dir, lookup_path = sys.argv[1:4]
    result = rebuild_and_check(Path(repo), Path(registry_dir), json.loads(Path(lookup_path).read_text(encoding="utf-8")))
    sys.stdout.write(json.dumps(result) + "\n")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
