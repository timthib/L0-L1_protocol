"""Task books: the per-task payloads scoring jobs are built from.

- A D1 entry holds D1 only (series up to 2025-06-30) and the D1_eval, D1_sel and D1_score
  windows. The per-fold runs use D1 entries only; they never load D0.
- A D0 entry holds D1 and D0 and one window, "d0": D0's 12 monthly origins, fit on all of D1
  minus the gap (the last H steps of D1). Only the D0 batch and the synthetic rehearsal load them.
- The T_eval rehearsal uses `standin_d0`: D1_score standing in for D0 (no D0 is read).

Entries are plain dicts: {"name", "series", "horizon", "train_end", "task": {"m", "frequency"},
"windows", "n_d1"}. A job is an entry plus {"op", "model"}.
"""

from __future__ import annotations

import shutil
from datetime import datetime
from pathlib import Path

from harness.series import Origin, Series, Window
from testphase.scorer import series_payload, window_payload


class DataError(RuntimeError):
    pass


def job(entry: dict, op: str, model: dict) -> dict:
    return {"op": op, "model": model, "series": entry["series"], "horizon": entry["horizon"],
            "train_end": entry["train_end"], "task": entry["task"], "windows": entry["windows"]}


def _stamp(text: str) -> datetime:
    from data.lib.windows import UTC

    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


# --- D1 entries from the snapshot (server) ---------------------------------------------------------

def d1_entry_from_train_task(task) -> dict:
    """From a `pilot.bank.TrainTask` (D1 only, as the search loads it)."""
    return {
        "name": task.task,
        "series": series_payload(task.series),
        "horizon": int(task.horizon),
        "train_end": int(task.train_end),
        "task": {"m": int(task.m), "frequency": str(task.frequency)},
        "windows": {"eval": window_payload(task.windows["D1_eval"]),
                    "sel": window_payload(task.windows["D1_sel"]),
                    "score": window_payload(task.windows["D1_score"])},
        "n_d1": len(task.series.values),
    }


def load_d1_books(tasks_by_role: dict[str, tuple[str, ...]], scratch: Path):
    """D1 of every task, with the search's own checks (origin counts against windows.json, the
    agent-visible parquet hashes against manifest.json, the MASE scale). Returns
    ({role: {task: TrainTask}}, {task: D1 entry}, public summaries)."""
    from pilot.bank import load_d1_task

    held: dict[str, dict] = {}
    entries: dict[str, dict] = {}
    public: list[dict] = []
    try:
        for role, tasks in tasks_by_role.items():
            held[role] = {}
            for name in tasks:
                item, summary = load_d1_task(name, scratch / role)
                held[role][name] = item
                entries[name] = d1_entry_from_train_task(item)
                public.append(dict(summary, role=role))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    for key, why in (("origins_table_match", "D1 origin counts differ from data/spec/windows.json"),
                     ("agent_hash_match", "agent-visible D1 parquet hashes differ from manifest.json"),
                     ("scale_ok", "MASE scale below 1e-8 after m = 1")):
        bad = sorted({row["task"] for row in public if not row[key]})
        if bad:
            raise DataError(f"{why}: {bad}")
    return held, entries, public


# --- D1 + D0 entries (one code path for the snapshot and for synthetic series) ---------------------

def entries_from_index(name: str, spec, index: list[datetime], values: list[float | None], *,
                       disruption: bool) -> tuple[dict, dict, dict]:
    """Split a full series (D1 start .. 2026-06-30) with `data.lib.windows.build_windows`.

    Returns (D1 entry, D0 entry, public counts). The D0 window is fit on all of D1 minus the gap:
    its fit_end is the D1 step H + 1 from the end, and every D0 origin lies after D1.
    """
    from data.lib.windows import build_windows

    if len(index) != len(values):
        raise DataError(f"{name}: index and values differ in length")
    built = build_windows(index, spec, disruption=disruption)
    pos = {t: i for i, t in enumerate(index)}
    n = int(built["n_d1"])
    horizon = int(spec.H)

    def win(wname: str, label: str) -> Window:
        body = built["windows"][wname]
        origins = tuple(Origin(pos[_stamp(o["timestamp"])], bool(o["scored"])) for o in body["origins"])
        return Window(label, pos[_stamp(body["fit_end"])], origins)

    d1_windows = {"eval": win("D1_eval", "D1_eval"), "sel": win("D1_sel", "D1_sel"),
                  "score": win("D1_score", "D1_score")}
    d0 = win("D0", "D0")
    for w in d1_windows.values():
        if any(o.index + horizon > n for o in w.origins):
            raise DataError(f"{name}: a D1 window reaches D0")
    if d0.fit_end != n - horizon - 1:
        raise DataError(f"{name}: the D0 fit does not end H steps before the end of D1")
    if any(o.index < n for o in d0.origins):
        raise DataError(f"{name}: a D0 origin lies inside D1")
    train_end = int(built["cuts"]["train_end"]) - 1
    task = {"m": int(spec.m), "frequency": str(spec.frequency)}
    d1_series = Series(list(values[:n]), list(index[:n]))
    full = Series(list(values), list(index))
    d1_entry = {"name": name, "series": series_payload(d1_series), "horizon": horizon, "train_end": train_end,
                "task": task, "windows": {k: window_payload(w) for k, w in d1_windows.items()}, "n_d1": n}
    d0_entry = {"name": name, "series": series_payload(full), "horizon": horizon, "train_end": train_end,
                "task": task, "windows": {"d0": window_payload(d0)}, "n_d1": n,
                "d0_fit_end": int(d0.fit_end)}
    counts = {w: {"n_origins": built["windows"][w]["n_origins"], "n_scored": built["windows"][w]["n_scored"]}
              for w in ("D1_eval", "D1_sel", "D1_score", "D0")}
    return d1_entry, d0_entry, {"task": name, "n_d1": n, "n_d0": int(built["n_d0"]), "counts": counts}


def standin_d0(d1_entry: dict) -> dict:
    """Rehearsal 1: D1_score stands in for D0. Same job shape as a D0 entry; no D0 is read."""
    out = dict(d1_entry)
    out["windows"] = {"d0": d1_entry["windows"]["score"]}
    out["d0_fit_end"] = int(d1_entry["windows"]["score"]["fit_end"])
    out["standin"] = True
    return out


def _full_values(spec, parsed: dict, index: list[datetime]) -> list[float | None]:
    """The value rule of `pilot.bank._d1_series_rows`, over the whole index."""
    from data.build_snapshot import _aggregate

    aggregated = _aggregate(parsed["points"])
    covered = set(parsed.get("covered_months") or [])
    values: list[float | None] = []
    for stamp in index:
        if stamp in aggregated:
            values.append(aggregated[stamp][0])
        elif parsed.get("structural_absent"):
            values.append(None)
        elif parsed.get("zero_fill"):
            values.append(0.0)
        elif covered and stamp.strftime("%Y%m") in covered:
            values.append(0.0)
        else:
            values.append(None)
    return values


def load_full_task(name: str, *, windows_spec: Path | None = None) -> tuple[dict, dict, dict]:
    """D1 and D0 of one task from the snapshot, for the D0 batch only.

    Checks that the D1 part equals what the search loaded (`pilot.bank._d1_series_rows`), and that
    the D0 origin counts equal `data/spec/windows.json`.
    """
    import json

    from data.build_snapshot import PARSERS
    from data.lib.windows import TASKS, full_index
    from pilot.bank import WINDOWS_SPEC, _d1_series_rows

    spec = TASKS[name]
    parsed = PARSERS[name]()
    business = [p["timestamp"] for p in parsed["points"]] if parsed.get("business_days") else None
    index = full_index(spec, business)
    values = _full_values(spec, parsed, index)
    d1_index, d1_rows = _d1_series_rows(spec, parsed)
    n = len(d1_index)
    if index[:n] != d1_index or [r["value"] for r in d1_rows] != values[:n]:
        raise DataError(f"{name}: the D1 part of the full series differs from the search's D1")
    d1_entry, d0_entry, public = entries_from_index(name, spec, index, values, disruption=name == "FLUNET")
    table = json.loads(Path(windows_spec or WINDOWS_SPEC).read_text(encoding="utf-8"))["tasks"][name]["windows"]
    for wname in ("D1_eval", "D1_sel", "D1_score", "D0"):
        want = (table[wname]["n_origins"], table[wname]["n_scored"])
        got = (public["counts"][wname]["n_origins"], public["counts"][wname]["n_scored"])
        if want != got:
            raise DataError(f"{name}: {wname} origin counts differ from data/spec/windows.json")
    return d1_entry, d0_entry, public
