"""Records the analysis reads out of a registry.

Identity stays the harness identity. Scores live in the payload, copied at
save time. The status view does not use this module.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class FrameworkRec:
    arm: str
    fold: int
    run_index: int
    name: str
    outer_iteration: int
    position: int
    cost: float
    source: str
    prompts: str
    train_rows: list[dict]
    eval_rows: list[dict]
    n_e: int
    outer_completed: int


@dataclass
class CheckpointRec:
    arm: str
    fold: int
    run_index: int
    framework: str
    task: str
    bank: str
    seed: int
    checkpoint: int
    t_c: int
    model: str
    failed: bool
    s_d0: float | None
    s_d1_score: float | None
    e_after: float | None
    selected: bool
    estimator_classes: tuple[str, ...] = ()


@dataclass
class ReferenceRec:
    task: str
    s_d0: float
    s_d1_score: float


@dataclass
class Study:
    groups: dict[str, list[str]]
    frameworks: list[FrameworkRec] = field(default_factory=list)
    checkpoints: list[CheckpointRec] = field(default_factory=list)
    references: dict[str, ReferenceRec] = field(default_factory=dict)

    def frameworks_of(self, arm: str, fold: int, run_index: int) -> list[FrameworkRec]:
        return [
            item
            for item in self.frameworks
            if item.arm == arm and item.fold == fold and item.run_index == run_index
        ]

    def runs(self, arm: str, fold: int) -> list[int]:
        found = {
            item.run_index
            for item in self.frameworks
            if item.arm == arm and item.fold == fold
        }
        return sorted(found)
