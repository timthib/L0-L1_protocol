"""Rebuild each kept task in memory and check it against the snapshot hashes.

Temp parquet files are deleted in the same call. Series values are not returned
to the report and are not printed.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from data.build_snapshot import PARSERS, _series_rows, _write_parquet
from data.lib.windows import D0_START, TASKS, build_windows, choose_m_and_scale, disruption_hits
from harness.features import calendar_names
from harness.scoring import SCALE_FLOOR
from harness.series import Origin, Series, Window

UTC = timezone.utc
SNAPSHOT = Path("/share/timotheethibault-local/l0l1/snapshot")
MANIFEST = SNAPSHOT / "manifest.json"
DROP_LIST = SNAPSHOT / "drop_list.json"
WINDOWS = Path(__file__).resolve().parents[1] / "data" / "spec" / "windows.json"


@dataclass
class HeldTask:
    task: str
    series: Series
    train_end: int
    eval_last: int
    windows: dict[str, Window]
    m: int
    m_used: int
    frequency: str
    horizon: int
    scale_ok: bool
    m_note: str
    spec: dict


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _parse_stamp(text: str) -> datetime:
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def manifest_hashes() -> dict[str, str]:
    document = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {row["path"]: row["sha256"] for row in document["files"]}


def manifest_file_sha256() -> str:
    return _sha256(MANIFEST)


def drop_list_tasks() -> list[str]:
    document = json.loads(DROP_LIST.read_text(encoding="utf-8"))
    return list(document.get("tasks") or [])


def _window(name: str, built: dict, stamps: dict[datetime, int]) -> Window:
    body = built["windows"][name]
    fit_end = stamps[_parse_stamp(body["fit_end"])]
    origins = tuple(
        Origin(stamps[_parse_stamp(origin["timestamp"])], bool(origin["scored"]))
        for origin in body["origins"]
    )
    return Window(name, fit_end, origins)


def _scored_disruption_hits(index: list[datetime], built: dict, horizon: int) -> int:
    hits = 0
    stamps = {stamp: i for i, stamp in enumerate(index)}
    for name in ("D1_eval", "D1_sel", "D1_score", "D0"):
        for origin in built["windows"][name]["origins"]:
            if not origin["scored"]:
                continue
            pos = stamps[_parse_stamp(origin["timestamp"])]
            targets = index[pos : pos + horizon]
            if disruption_hits(targets):
                hits += 1
    return hits


def load_task(task: str, scratch: Path) -> tuple[HeldTask, dict]:
    """One task. ``public`` has counts, hashes, and pass flags only."""
    spec = TASKS[task]
    parsed = PARSERS[task]()
    index, rows = _series_rows(spec, parsed)
    built = build_windows(index, spec, disruption=(task == "FLUNET"))
    d1_rows = [row for row in rows if row["timestamp"] < D0_START]
    train_values = [row["value"] for row in d1_rows[: built["cuts"]["train_end"]]]
    m_used, scale, m_note = choose_m_and_scale(train_values, spec)
    expected = manifest_hashes()
    scratch.mkdir(parents=True, exist_ok=True)
    harness_path = scratch / f"{task}-harness.parquet"
    agent_path = scratch / f"{task}-agent.parquet"
    eval_end = _parse_stamp(built["windows"]["D1_eval"]["end"])
    try:
        _write_parquet(harness_path, rows)
        _write_parquet(agent_path, [row for row in rows if row["timestamp"] <= eval_end])
        harness_hash = _sha256(harness_path)
        agent_hash = _sha256(agent_path)
    finally:
        harness_path.unlink(missing_ok=True)
        agent_path.unlink(missing_ok=True)
    stamps = {stamp: i for i, stamp in enumerate(index)}
    windows = {
        name: _window(name, built, stamps)
        for name in ("D1_eval", "D1_sel", "D1_score", "D0")
    }
    eval_last = max(origin.index + spec.H - 1 for origin in windows["D1_eval"].origins)
    series = Series([row["value"] for row in rows], [row["timestamp"] for row in rows])
    if eval_last >= windows["D1_sel"].origins[0].index:
        raise RuntimeError("the agent prefix reaches D1_sel")
    held = HeldTask(
        task=task,
        series=series,
        train_end=built["cuts"]["train_end"] - 1,
        eval_last=eval_last,
        windows=windows,
        m=spec.m,
        m_used=m_used,
        frequency=spec.frequency,
        horizon=spec.H,
        scale_ok=scale is not None and scale >= SCALE_FLOOR,
        m_note=m_note,
        spec={
            "task": task,
            "frequency": spec.frequency,
            "H": spec.H,
            "m": spec.m,
            "calendar": list(calendar_names(spec.frequency)),
        },
    )
    table = json.loads(WINDOWS.read_text(encoding="utf-8"))["tasks"][task]["windows"]
    counts = {}
    match = True
    for name, window in built["windows"].items():
        counts[name] = {"origins": window["n_origins"], "scored": window["n_scored"]}
        if table[name]["n_origins"] != window["n_origins"] or table[name]["n_scored"] != window["n_scored"]:
            match = False
    missing = {}
    for name, window in built["windows"].items():
        start = _parse_stamp(window["start"]) if window["start"] else None
        end = _parse_stamp(window["end"]) if window["end"] else None
        chosen = [
            row
            for row in rows
            if (start is None or row["timestamp"] >= start) and (end is None or row["timestamp"] <= end)
        ]
        missing[name] = {
            "missing": sum(1 for row in chosen if row["value"] is None),
            "n": len(chosen),
        }
    public = {
        "task": task,
        "frequency": spec.frequency,
        "H": spec.H,
        "m": spec.m,
        "m_used": m_used,
        "m_note": m_note,
        "scale_ok": held.scale_ok,
        "n_rows": len(rows),
        "counts": counts,
        "missing": missing,
        "origins_table_match": match,
        "d1_sel_scored": counts["D1_sel"]["scored"],
        "disruption_scored_hits": _scored_disruption_hits(index, built, spec.H) if task == "FLUNET" else 0,
        "harness_hash_match": harness_hash == expected[f"harness_only/{task}.parquet"],
        "agent_hash_match": agent_hash == expected[f"agent_visible/{task}.parquet"],
        "agent_prefix_stops_before_sel": True,
    }
    return held, public


def load_all(scratch: Path, tasks: list[str] | None = None) -> tuple[dict[str, HeldTask], list[dict]]:
    names = list(TASKS) if tasks is None else tasks
    held: dict[str, HeldTask] = {}
    public: list[dict] = []
    for name in names:
        item, summary = load_task(name, scratch)
        held[name] = item
        public.append(summary)
    return held, public
