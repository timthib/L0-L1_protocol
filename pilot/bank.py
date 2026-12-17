"""D1 loader: the M7 pilot's Fold 1 T_train, and any single task for the M9 search.

Keeps only the D1 portion (< 2025-07-01T00:00:00Z) of a task. D0 timestamps are refused.
`load_train_task` is the pilot entry (Fold 1 T_train only). `load_d1_task` is the generic
entry used by `experiment/bank.py`, which decides which tasks a fold may load (T_train for
the search, T_eval for the election, never T_test).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from data.build_snapshot import PARSERS, _aggregate, _write_parquet
from data.lib.windows import (
    D0_START,
    D1_END_DATE,
    DISRUPTION_END,
    DISRUPTION_START,
    SCALE_FLOOR,
    TASKS,
    TaskCalendar,
    _origins_in_span,
    choose_m_and_scale,
    disruption_hits,
    daily_index,
    hourly_index,
    percentage_cuts,
    weekly_index,
)
from harness.features import calendar_names
from harness.series import Origin, Series, Window

UTC = timezone.utc
SNAPSHOT = Path("/share/timotheethibault-local/l0l1/snapshot")
MANIFEST = SNAPSHOT / "manifest.json"
WINDOWS_SPEC = Path(__file__).resolve().parents[1] / "data" / "spec" / "windows.json"

FOLD_1_TRAIN: tuple[str, ...] = ("ARXIV", "ENERGINET", "GIOS", "TREASURY", "ZENODO")


@dataclass
class TrainTask:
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


def _d1_index(spec: TaskCalendar, business_days: list[datetime] | None = None) -> list[datetime]:
    if spec.frequency == "hourly":
        return hourly_index(spec.d1_start, D1_END_DATE)
    if spec.frequency == "daily":
        return daily_index(spec.d1_start, D1_END_DATE)
    if spec.frequency == "weekly":
        return weekly_index(spec.d1_start, D1_END_DATE)
    if spec.frequency == "business-daily":
        if not business_days:
            raise ValueError(f"{spec.task}: business-daily needs observed dates")
        seen = sorted(
            {
                d.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
                for d in business_days
            }
        )
        return [d for d in seen if spec.d1_start <= d < D0_START]
    raise ValueError(f"unknown frequency {spec.frequency}")


def _d1_series_rows(spec: TaskCalendar, parsed: dict) -> tuple[list[datetime], list[dict]]:
    d1_points = [
        p
        for p in parsed["points"]
        if p["timestamp"].astimezone(UTC).replace(microsecond=0) < D0_START
    ]
    business = [p["timestamp"] for p in d1_points] if parsed.get("business_days") else None
    index = _d1_index(spec, business)
    aggregated = _aggregate(d1_points)
    covered = set(parsed.get("covered_months") or [])
    rows = []
    for stamp in index:
        if stamp >= D0_START:
            raise RuntimeError("D0 timestamp entered D1 loader")
        if stamp in aggregated:
            value, structural, status = aggregated[stamp]
        elif parsed.get("structural_absent"):
            value, structural, status = None, True, "validated"
        elif parsed.get("zero_fill"):
            value, structural, status = 0.0, False, "validated"
        elif covered and stamp.strftime("%Y%m") in covered:
            value, structural, status = 0.0, False, "validated"
        else:
            value, structural, status = None, False, "validated"
        # Same rule as data/build_snapshot.py, so the agent-visible parquet hash matches.
        disruption = spec.task == "FLUNET" and DISRUPTION_START <= stamp <= DISRUPTION_END
        rows.append(
            {
                "timestamp": stamp,
                "value": value,
                "is_structural_gap": bool(structural and value is None),
                "in_disruption_period": disruption,
                "source_status": status,
            }
        )
    return index, rows


def build_d1_windows(d1_index: list[datetime], spec: TaskCalendar, *, disruption: bool | None = None) -> dict:
    """D1 windows only. FLUNET origins whose forecast window hits the declared disruption
    period are not scored (methodology, series rules), as in data/lib/windows.build_windows."""
    if disruption is None:
        disruption = spec.task == "FLUNET"
    if not d1_index:
        raise ValueError(f"{spec.task}: empty D1 index")
    if any(t >= D0_START for t in d1_index):
        raise ValueError(f"{spec.task}: D0 timestamp present in D1 index")
    n = len(d1_index)
    c1, c2, c3 = percentage_cuts(n)
    spans = {
        "D1_train": (0, c1, 0),
        "D1_eval": (c1, c2, spec.H),
        "D1_sel": (c2, c3, spec.H),
        "D1_score": (c3, n, spec.H),
    }
    windows = {}
    for name, (a, b, gap) in spans.items():
        origin_pos = _origins_in_span(
            d1_index, a + gap, b, spec.H, spec.stride, spec.frequency == "hourly"
        )
        origins = []
        for p in origin_pos:
            targets = d1_index[p : p + spec.H]
            scored = name != "D1_train"
            if disruption and disruption_hits(targets):
                scored = False
            origins.append(
                {
                    "timestamp": targets[0].strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "scored": scored,
                }
            )
        windows[name] = {
            "start": d1_index[a].strftime("%Y-%m-%dT%H:%M:%SZ") if a < n else None,
            "end": d1_index[b - 1].strftime("%Y-%m-%dT%H:%M:%SZ") if b > a else None,
            "origins": origins,
            "n_origins": len(origins),
            "n_scored": sum(1 for o in origins if o["scored"]),
        }
    windows["D1_train"]["fit_end"] = windows["D1_train"]["end"]
    windows["D1_eval"]["fit_end"] = windows["D1_train"]["end"]
    windows["D1_sel"]["fit_end"] = windows["D1_eval"]["end"]
    windows["D1_score"]["fit_end"] = windows["D1_sel"]["end"]
    return {
        "cuts": {"train_end": c1, "eval_end": c2, "sel_end": c3},
        "windows": windows,
    }


def _window_obj(name: str, built: dict, stamps: dict[datetime, int]) -> Window:
    body = built["windows"][name]
    fit_end = stamps[_parse_stamp(body["fit_end"])]
    origins = tuple(
        Origin(stamps[_parse_stamp(origin["timestamp"])], bool(origin["scored"]))
        for origin in body["origins"]
    )
    return Window(name, fit_end, origins)


def load_train_task(task: str, scratch: Path) -> tuple[TrainTask, dict]:
    if task not in FOLD_1_TRAIN:
        raise ValueError(f"Task {task} is not in Fold 1 T_train {FOLD_1_TRAIN}")
    return load_d1_task(task, scratch)


def load_d1_task(task: str, scratch: Path) -> tuple[TrainTask, dict]:
    """D1 of one task: series, D1_eval/D1_sel/D1_score windows, and public checks.

    The caller decides whether this task may be loaded (experiment/bank.py). Nothing at or
    after D0_START is kept; a D0 timestamp in the D1 index raises.
    """
    if task not in TASKS:
        raise ValueError(f"unknown task {task}")
    spec = TASKS[task]
    parsed = PARSERS[task]()
    index, d1_rows = _d1_series_rows(spec, parsed)
    built = build_d1_windows(index, spec)
    train_values = [row["value"] for row in d1_rows[: built["cuts"]["train_end"]]]
    m_used, scale, m_note = choose_m_and_scale(train_values, spec)

    agent_hash_match = True
    if MANIFEST.exists():
        expected = manifest_hashes()
        scratch.mkdir(parents=True, exist_ok=True)
        agent_path = scratch / f"{task}-agent.parquet"
        eval_end = _parse_stamp(built["windows"]["D1_eval"]["end"])
        try:
            _write_parquet(agent_path, [row for row in d1_rows if row["timestamp"] <= eval_end])
            agent_hash = _sha256(agent_path)
        finally:
            agent_path.unlink(missing_ok=True)
        agent_hash_match = agent_hash == expected.get(f"agent_visible/{task}.parquet")

    stamps = {stamp: i for i, stamp in enumerate(index)}
    windows = {
        name: _window_obj(name, built, stamps)
        for name in ("D1_eval", "D1_sel", "D1_score")
    }
    eval_last = max(origin.index + spec.H - 1 for origin in windows["D1_eval"].origins)
    series = Series([row["value"] for row in d1_rows], [row["timestamp"] for row in d1_rows])
    if any(stamp >= D0_START for stamp in series.timestamps):
        raise RuntimeError("D0 timestamp entered D1 loader")
    if eval_last >= windows["D1_sel"].origins[0].index:
        raise RuntimeError("the agent prefix reaches D1_sel")

    held = TrainTask(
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
    table = json.loads(WINDOWS_SPEC.read_text(encoding="utf-8"))["tasks"][task]["windows"]
    counts = {}
    match = True
    for name in ("D1_eval", "D1_sel", "D1_score"):
        w = built["windows"][name]
        counts[name] = {"origins": w["n_origins"], "scored": w["n_scored"]}
        if table[name]["n_origins"] != w["n_origins"] or table[name]["n_scored"] != w["n_scored"]:
            match = False
    public = {
        "task": task,
        "frequency": spec.frequency,
        "H": spec.H,
        "m": spec.m,
        "m_used": m_used,
        "scale_ok": held.scale_ok,
        "n_d1_rows": len(d1_rows),
        "counts": counts,
        "origins_table_match": match,
        "agent_hash_match": agent_hash_match,
        "d0_loaded": False,
    }
    return held, public


def load_fold1_train(scratch: Path) -> tuple[dict[str, TrainTask], list[dict]]:
    held: dict[str, TrainTask] = {}
    public: list[dict] = []
    for name in FOLD_1_TRAIN:
        item, summary = load_train_task(name, scratch)
        held[name] = item
        public.append(summary)
    return held, public
