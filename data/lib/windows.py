"""Forecast windows, origins, and the MASE scale.

Decisions (also listed in the report):

- The 50/70/85 percent cuts are ``int(n * fraction)`` on the D1 index.
  The gap of H index steps sits at the start of D1_eval, D1_sel and
  D1_score. It is not removed from the percentage cuts.
- An origin is the first forecast timestamp. Its H targets are that
  timestamp and the next H-1 index steps. History for a fit ends at
  ``fit_end`` and does not include the origin.
- Inside a window the first origin is the first index step at or after the
  scored start (after the gap) that is a legal origin time: 00:00 UTC for
  hourly series, and every step otherwise. Further origins step by the
  stride. The stride is not phased from the series start.
- Hourly timestamps and 00:00 origins are UTC.
- D0 origins are one per month from 2025-07 through 2026-06: the first
  index timestamp of that month whose H targets lie inside D0. They do
  not use the D1 stride. The gap before D0 is the last H steps of D1,
  excluded from the D0 fit.
- A FluNet origin is not scored when any target falls in 2020-W10
  through 2021-W26 (Monday labels 2020-03-02 through 2021-06-28).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

UTC = timezone.utc

D1_END_DATE = datetime(2025, 6, 30, tzinfo=UTC)
D0_START = datetime(2025, 7, 1, tzinfo=UTC)
D0_END_DATE = datetime(2026, 6, 30, tzinfo=UTC)
DISRUPTION_START = datetime(2020, 3, 2, tzinfo=UTC)
DISRUPTION_END = datetime(2021, 6, 28, tzinfo=UTC)
SCALE_FLOOR = 1e-8


@dataclass(frozen=True)
class TaskCalendar:
    task: str
    frequency: str
    H: int
    stride: int
    m: int
    d1_start: datetime
    expected_eval: str
    expected_sel: str
    expected_score: str


def _d(year: int, month: int, day: int, hour: int = 0) -> datetime:
    return datetime(year, month, day, hour, tzinfo=UTC)


TASKS: dict[str, TaskCalendar] = {
    "ENERGINET": TaskCalendar("ENERGINET", "hourly", 24, 120, 24, _d(2023, 1, 1), "about 37", "about 27", "about 27"),
    "IRCEL": TaskCalendar("IRCEL", "hourly", 24, 120, 24, _d(2023, 1, 1), "about 37", "about 27", "about 27"),
    "RIVM": TaskCalendar("RIVM", "hourly", 24, 120, 24, _d(2023, 1, 1), "about 37", "about 27", "about 27"),
    "GIOS": TaskCalendar("GIOS", "hourly", 24, 120, 24, _d(2023, 1, 1), "about 37", "about 27", "about 27"),
    "XVPCA": TaskCalendar("XVPCA", "hourly", 24, 120, 24, _d(2023, 1, 1), "about 37", "about 27", "about 27"),
    "STACKEX": TaskCalendar("STACKEX", "daily", 7, 7, 7, _d(2022, 1, 1), "35", "26", "26"),
    "ARXIV": TaskCalendar("ARXIV", "daily", 7, 7, 7, _d(2022, 1, 1), "35", "26", "26"),
    "ZENODO": TaskCalendar("ZENODO", "daily", 7, 7, 7, _d(2022, 1, 1), "35", "26", "26"),
    "TOR": TaskCalendar("TOR", "daily", 7, 7, 7, _d(2022, 1, 1), "35", "26", "26"),
    "LYFT": TaskCalendar("LYFT", "daily", 7, 7, 7, _d(2022, 1, 1), "35", "26", "26"),
    "MUENCHEN_RAD": TaskCalendar("MUENCHEN_RAD", "daily", 7, 7, 7, _d(2022, 1, 1), "35", "26", "26"),
    "WATERINFO_VL": TaskCalendar("WATERINFO_VL", "daily", 7, 7, 7, _d(2022, 1, 1), "35", "26", "26"),
    "TREASURY": TaskCalendar("TREASURY", "business-daily", 5, 5, 5, _d(2023, 2, 14), "22", "16-17", "16-17"),
    "BFE": TaskCalendar("BFE", "weekly", 4, 4, 52, _d(2015, 1, 1), "26", "19", "19"),
    "FLUNET": TaskCalendar("FLUNET", "weekly", 4, 4, 52, _d(2010, 1, 1), "about 30", "about 29", "about 29"),
}


def hourly_index(start: datetime, end_date: datetime) -> list[datetime]:
    end = end_date.replace(hour=23)
    out = []
    t = start
    step = timedelta(hours=1)
    while t <= end:
        out.append(t)
        t += step
    return out


def daily_index(start: datetime, end_date: datetime) -> list[datetime]:
    out = []
    t = start.replace(hour=0)
    end = end_date.replace(hour=0)
    step = timedelta(days=1)
    while t <= end:
        out.append(t)
        t += step
    return out


def weekly_index(start: datetime, end_date: datetime) -> list[datetime]:
    """Mondays on or after ``start``, through the last Monday on or before ``end_date``."""
    t = start.replace(hour=0)
    while t.weekday() != 0:
        t += timedelta(days=1)
    end = end_date.replace(hour=0)
    out = []
    while t <= end:
        out.append(t)
        t += timedelta(days=7)
    return out


def month_starts() -> list[datetime]:
    out = []
    y, m = D0_START.year, D0_START.month
    while (y, m) <= (D0_END_DATE.year, D0_END_DATE.month):
        out.append(_d(y, m, 1))
        m += 1
        if m == 13:
            y += 1
            m = 1
    return out


def percentage_cuts(n: int) -> tuple[int, int, int]:
    c1 = int(n * 0.50)
    c2 = int(n * 0.70)
    c3 = int(n * 0.85)
    c2 = max(c2, c1)
    c3 = max(c3, c2)
    c3 = min(c3, n)
    return c1, c2, c3


def _origins_in_span(index: list[datetime], start: int, end: int, H: int, stride: int, hourly: bool) -> list[int]:
    """First legal origin at or after ``start``, then every ``stride`` steps.

    A legal hourly origin is 00:00 UTC. Every index step is legal otherwise.
    The H targets ``index[p : p + H]`` must lie inside ``[start, end)`` of the
    window, which is guaranteed by ``p >= start`` and ``p + H <= end``.
    """
    if start >= end:
        return []
    p = start
    if hourly:
        while p < end and index[p].hour != 0:
            p += 1
    out = []
    while p + H <= end:
        out.append(p)
        p += stride
    return out


def disruption_hits(targets: list[datetime]) -> bool:
    return any(DISRUPTION_START <= t <= DISRUPTION_END for t in targets)


def build_windows(index: list[datetime], spec: TaskCalendar, *, disruption: bool) -> dict:
    """Split ``index`` into D1 and D0 and list origins.

    ``index`` must be the full grid from the D1 start through the end of D0,
    in order, one step per timestamp.
    """
    if not index:
        raise ValueError(f"{spec.task}: empty index")
    d1 = [t for t in index if t < D0_START]
    d0 = [t for t in index if t >= D0_START]
    if not d1 or not d0:
        raise ValueError(f"{spec.task}: D1 or D0 portion is empty")
    n = len(d1)
    c1, c2, c3 = percentage_cuts(n)
    spans = {
        "D1_train": (0, c1, 0),
        "D1_eval": (c1, c2, spec.H),
        "D1_sel": (c2, c3, spec.H),
        "D1_score": (c3, n, spec.H),
    }
    windows = {}
    for name, (a, b, gap) in spans.items():
        origin_pos = _origins_in_span(d1, a + gap, b, spec.H, spec.stride, spec.frequency == "hourly")
        origins = []
        for p in origin_pos:
            targets = d1[p : p + spec.H]
            scored = name != "D1_train"
            reason = "training window is not scored" if name == "D1_train" else ""
            if disruption and disruption_hits(targets):
                scored = False
                reason = "forecast window intersects FLUNET 2020-W10 to 2021-W26"
            origins.append(
                {
                    "timestamp": targets[0].strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "scored": scored,
                    "reason": reason,
                }
            )
        gap_end = d1[a + gap - 1] if gap and a + gap <= n else None
        windows[name] = {
            "start": d1[a].strftime("%Y-%m-%dT%H:%M:%SZ") if a < n else None,
            "end": d1[b - 1].strftime("%Y-%m-%dT%H:%M:%SZ") if b > a else None,
            "gap_steps": gap,
            "gap_end": gap_end.strftime("%Y-%m-%dT%H:%M:%SZ") if gap_end else None,
            "n_steps": b - a,
            "origins": origins,
            "n_origins": len(origins),
            "n_scored": sum(1 for o in origins if o["scored"]),
        }
    # Fit-end: last timestamp a fit may use.
    windows["D1_train"]["fit_end"] = windows["D1_train"]["end"]
    windows["D1_eval"]["fit_end"] = windows["D1_train"]["end"]
    windows["D1_sel"]["fit_end"] = windows["D1_eval"]["end"]
    windows["D1_score"]["fit_end"] = windows["D1_sel"]["end"]
    fit_pos = n - spec.H - 1
    windows["D0"] = _d0_window(d0, spec, disruption)
    windows["D0"]["fit_end"] = d1[fit_pos].strftime("%Y-%m-%dT%H:%M:%SZ") if fit_pos >= 0 else None
    return {
        "task": spec.task,
        "frequency": spec.frequency,
        "H": spec.H,
        "stride": spec.stride,
        "m": spec.m,
        "d1_start": d1[0].strftime("%Y-%m-%dT%H:%M:%SZ"),
        "d1_end": d1[-1].strftime("%Y-%m-%dT%H:%M:%SZ"),
        "d0_start": d0[0].strftime("%Y-%m-%dT%H:%M:%SZ"),
        "d0_end": d0[-1].strftime("%Y-%m-%dT%H:%M:%SZ"),
        "n_d1": n,
        "n_d0": len(d0),
        "cuts": {"train_end": c1, "eval_end": c2, "sel_end": c3},
        "windows": windows,
    }


def _d0_window(d0: list[datetime], spec: TaskCalendar, disruption: bool) -> dict:
    by_month: dict[tuple[int, int], list[int]] = {}
    for i, t in enumerate(d0):
        by_month.setdefault((t.year, t.month), []).append(i)
    origins = []
    for month in month_starts():
        positions = by_month.get((month.year, month.month), [])
        chosen = None
        for p in positions:
            if p + spec.H <= len(d0):
                chosen = p
                break
        if chosen is None:
            continue
        targets = d0[chosen : chosen + spec.H]
        scored = True
        reason = ""
        if disruption and disruption_hits(targets):
            scored = False
            reason = "forecast window intersects FLUNET 2020-W10 to 2021-W26"
        origins.append(
            {
                "timestamp": targets[0].strftime("%Y-%m-%dT%H:%M:%SZ"),
                "scored": scored,
                "reason": reason,
            }
        )
    return {
        "start": d0[0].strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end": d0[-1].strftime("%Y-%m-%dT%H:%M:%SZ"),
        "gap_steps": 0,
        "gap_end": None,
        "n_steps": len(d0),
        "origins": origins,
        "n_origins": len(origins),
        "n_scored": sum(1 for o in origins if o["scored"]),
    }


def full_index(spec: TaskCalendar, business_days: list[datetime] | None = None) -> list[datetime]:
    if spec.frequency == "hourly":
        return hourly_index(spec.d1_start, D0_END_DATE)
    if spec.frequency == "daily":
        return daily_index(spec.d1_start, D0_END_DATE)
    if spec.frequency == "weekly":
        return weekly_index(spec.d1_start, D0_END_DATE)
    if spec.frequency == "business-daily":
        if business_days is None:
            raise ValueError("TREASURY index requires the published reporting days")
        start = spec.d1_start
        end = D0_END_DATE.replace(hour=23, minute=59)
        days = sorted({t.replace(hour=0, minute=0, second=0, microsecond=0) for t in business_days})
        return [t for t in days if start <= t <= end]
    raise ValueError(spec.frequency)


def mase_scale(train_values: list[float | None], m: int) -> float | None:
    """In-sample MAE of seasonal naive. Missing pairs are ignored."""
    if m < 1 or len(train_values) <= m:
        return None
    total = 0.0
    count = 0
    for i in range(m, len(train_values)):
        cur = train_values[i]
        prev = train_values[i - m]
        if cur is None or prev is None:
            continue
        total += abs(cur - prev)
        count += 1
    if count == 0:
        return None
    return total / count


def choose_m_and_scale(train_values: list[float | None], spec: TaskCalendar) -> tuple[int, float | None, str]:
    """Return ``(m_used, scale, note)``. A scale below 1e-8 is recomputed at m=1."""
    m = spec.m
    note = "frequency rule"
    if spec.frequency == "weekly" and len(train_values) < 3 * 52:
        m = 1
        note = "weekly history shorter than 3*52, m=1"
    scale = mase_scale(train_values, m)
    if scale is not None and scale < SCALE_FLOOR and m != 1:
        scale = mase_scale(train_values, 1)
        m = 1
        note = "scale below 1e-8, recomputed with m=1"
    return m, scale, note
