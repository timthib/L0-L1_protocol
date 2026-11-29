"""Registry. Identity is copied at save time. Retrieval checks the content hash."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path


@dataclass(frozen=True)
class Identity:
    run: str
    step: int
    framework: str
    framework_hash: str
    task: str
    bank: str
    seed: int
    checkpoint: int
    t_c: int
    model: str
    iteration_built: int
    parent: str
    content_hash: str
    bit_identical: bool | None = None


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def content_hash(payload: dict) -> str:
    return hashlib.sha256(_canonical(payload)).hexdigest()


class Registry:
    def __init__(self, root: Path) -> None:
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self._records: dict[tuple, Identity] = {}
        self._payloads: dict[tuple, dict] = {}

    def save_model(self, fields: dict, payload: dict) -> Identity:
        """Copy the caller's fields now. Later edits of that dict do not apply."""
        frozen_fields = dict(fields)
        digest = content_hash(payload)
        frozen_payload = json.loads(_canonical(payload))
        identity = Identity(
            run=str(frozen_fields["run"]),
            step=int(frozen_fields["step"]),
            framework=str(frozen_fields["framework"]),
            framework_hash=str(frozen_fields["framework_hash"]),
            task=str(frozen_fields["task"]),
            bank=str(frozen_fields["bank"]),
            seed=int(frozen_fields["seed"]),
            checkpoint=int(frozen_fields["checkpoint"]),
            t_c=int(frozen_fields["t_c"]),
            model=str(frozen_fields["model"]),
            iteration_built=int(frozen_fields["iteration_built"]),
            parent=str(frozen_fields["parent"]),
            content_hash=digest,
            bit_identical=frozen_fields.get("bit_identical"),
        )
        key = self._key(identity)
        if key in self._records:
            raise ValueError("a model identity is immutable once saved")
        self._records[key] = identity
        self._payloads[key] = frozen_payload
        self._write(identity, frozen_payload)
        return identity

    def record_rerun(self, identity: Identity, bit_identical: bool) -> Identity:
        """Set the re-run flag once. Every other field stays as it was saved."""
        key = self._key(identity)
        current = self._records[key]
        if current.bit_identical is not None:
            raise ValueError("bit-identical is written once")
        updated = Identity(**{**asdict(current), "bit_identical": bit_identical})
        self._records[key] = updated
        self._write(updated, self._payloads[key])
        return updated

    def get(
        self,
        *,
        run: str,
        step: int,
        framework: str,
        task: str,
        seed: int,
        checkpoint: int,
        model: str,
    ) -> Identity:
        for identity in self._records.values():
            if (
                identity.run == run
                and identity.step == step
                and identity.framework == framework
                and identity.task == task
                and identity.seed == seed
                and identity.checkpoint == checkpoint
                and identity.model == model
            ):
                if not self.verify(identity):
                    raise ValueError("content hash does not match the saved payload")
                return identity
        raise KeyError("model not in the registry")

    def snapshot(
        self,
        *,
        run: str,
        step: int,
        framework: str,
        task: str,
        seed: int,
        t_c: int,
    ) -> list[Identity]:
        """Models of this run built up to and including iteration t(c)."""
        found = [
            identity
            for identity in self._records.values()
            if identity.run == run
            and identity.step == step
            and identity.framework == framework
            and identity.task == task
            and identity.seed == seed
            and identity.iteration_built <= t_c
        ]
        return sorted(found, key=lambda item: (item.iteration_built, item.model))

    def verify(self, identity: Identity) -> bool:
        payload = self._payloads[self._key(identity)]
        return content_hash(payload) == identity.content_hash

    def _key(self, identity: Identity) -> tuple:
        return (
            identity.run,
            identity.step,
            identity.framework,
            identity.task,
            identity.seed,
            identity.checkpoint,
            identity.model,
        )

    def _write(self, identity: Identity, payload: dict) -> None:
        path = self.root / f"{identity.run}-{identity.model}-{identity.checkpoint}.json"
        path.write_text(
            json.dumps({"identity": asdict(identity), "payload": payload}, sort_keys=True),
            encoding="utf-8",
        )
