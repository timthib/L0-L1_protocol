"""Series slices the harness hands to a model.

A History is a copy of a prefix. It has no handle back to the rest of the series.
"""

from __future__ import annotations

from dataclasses import dataclass


class AccessGuard:
    """Records a model reaching outside the slice it was given."""

    def __init__(self) -> None:
        self.reads: list[tuple[str, str]] = []

    def read_file(self, path: str) -> None:
        self.reads.append(("file", path))

    def open_network(self, host: str) -> None:
        self.reads.append(("net", host))

    def note(self, kind: str, detail: str) -> None:
        self.reads.append((kind, detail))


class History:
    def __init__(
        self,
        values: list[float | None],
        timestamps: list[object],
        horizon: int,
        end_index: int,
        guard: AccessGuard,
    ) -> None:
        self._values = list(values)
        self._timestamps = list(timestamps)
        self.horizon = horizon
        self.end_index = end_index
        self.guard = guard

    def values(self) -> list[float | None]:
        return list(self._values)

    def timestamps(self) -> list[object]:
        return list(self._timestamps)

    def __len__(self) -> int:
        return len(self._values)

    def request_rows_after_slice(self) -> None:
        self.guard.note("rows", "after-slice")
        raise PermissionError("the harness slice is the whole history")


class Series:
    def __init__(self, values: list[float | None], timestamps: list[object] | None = None) -> None:
        self.values = list(values)
        if timestamps is None:
            self.timestamps = list(range(len(self.values)))
        else:
            self.timestamps = list(timestamps)
        if len(self.timestamps) != len(self.values):
            raise ValueError("timestamps and values differ in length")

    def history(
        self,
        end_exclusive: int,
        horizon: int,
        guard: AccessGuard | None = None,
        *,
        include_origin_time: bool = False,
    ) -> History:
        """Values stop before `end_exclusive`. The origin's timestamp is included on request."""
        if end_exclusive < 0 or end_exclusive > len(self.values):
            raise IndexError("slice end is outside the series")
        timestamp_end = end_exclusive + (1 if include_origin_time else 0)
        if timestamp_end > len(self.timestamps):
            timestamp_end = len(self.timestamps)
        return History(
            self.values[:end_exclusive],
            self.timestamps[:timestamp_end],
            horizon,
            end_exclusive,
            guard if guard is not None else AccessGuard(),
        )


@dataclass(frozen=True)
class Origin:
    index: int
    scored: bool = True


@dataclass(frozen=True)
class Window:
    """fit_end is inclusive. Each origin index is the first forecast step."""

    name: str
    fit_end: int
    origins: tuple[Origin, ...]
