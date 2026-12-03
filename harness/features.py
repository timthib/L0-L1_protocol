"""Lags and calendar features shared by the gradient-boosting reference and HW-1.

The columns are fixed. Nothing here reads D1_sel, D1_score, or D0.
"""

from __future__ import annotations

import math
from datetime import datetime


def steps_per_year(frequency: str) -> float:
    if frequency == "hourly":
        return 24 * 365.25
    if frequency == "daily":
        return 365.25
    if frequency == "business-daily":
        return 365.25 * 5 / 7
    if frequency == "weekly":
        return 365.25 / 7
    if frequency == "monthly":
        return 12.0
    if frequency == "quarterly":
        return 4.0
    if frequency == "yearly":
        return 1.0
    raise ValueError(f"unknown frequency {frequency}")


def lag_set(m: int, frequency: str) -> tuple[int, ...]:
    """1, 2, 3, m, 2m. Hourly series also use lag 168. Lag 168 is not the MASE period."""
    lags = [1, 2, 3, m, 2 * m]
    if frequency == "hourly":
        lags.append(168)
    ordered: list[int] = []
    for lag in lags:
        if lag not in ordered:
            ordered.append(lag)
    return tuple(ordered)


def calendar_names(frequency: str) -> tuple[str, ...]:
    names = ["time_index"]
    if frequency == "hourly":
        names.append("hour")
    if frequency in ("hourly", "daily", "business-daily"):
        names.append("dayofweek")
    if frequency != "yearly":
        names.append("month")
    for harmonic in (1, 2):
        names.append(f"sin_m_{harmonic}")
        names.append(f"cos_m_{harmonic}")
    for harmonic in (1, 2):
        names.append(f"sin_year_{harmonic}")
        names.append(f"cos_year_{harmonic}")
    return tuple(names)


def feature_names(m: int, frequency: str) -> tuple[str, ...]:
    return tuple(f"lag_{lag}" for lag in lag_set(m, frequency)) + calendar_names(frequency)


def timestamp_at(timestamps: list[object], origin: int) -> datetime | None:
    """Datetime of the origin being forecast. Other stamps leave the calendar at its default."""
    if origin < 0 or origin >= len(timestamps):
        return None
    stamp = timestamps[origin]
    if isinstance(stamp, datetime):
        return stamp
    return None


def feature_row(
    values: list[float | None],
    origin: int,
    m: int,
    frequency: str,
    timestamp: datetime | None = None,
) -> list[float] | None:
    """Features known at `origin` (the first step being forecast). None if a lag is missing."""
    row: list[float] = []
    for lag in lag_set(m, frequency):
        src = origin - lag
        if src < 0 or src >= len(values) or values[src] is None:
            return None
        row.append(float(values[src]))
    row.append(float(origin))
    row.extend(_calendar_values(origin, m, frequency, timestamp))
    return row


def _calendar_values(
    origin: int, m: int, frequency: str, timestamp: datetime | None
) -> list[float]:
    # An index that is not a clock has no hour, weekday, or month. The same
    # rule as timestamp_at. A bare int must not raise.
    if not isinstance(timestamp, datetime):
        timestamp = None
    hour = timestamp.hour if timestamp is not None else 0
    dayofweek = timestamp.weekday() if timestamp is not None else 0
    month = timestamp.month if timestamp is not None else 1
    values: list[float] = []
    if frequency == "hourly":
        values.append(float(hour))
    if frequency in ("hourly", "daily", "business-daily"):
        values.append(float(dayofweek))
    if frequency != "yearly":
        values.append(float(month))
    for harmonic in (1, 2):
        angle = 2.0 * math.pi * harmonic * origin / m
        values.append(math.sin(angle))
        values.append(math.cos(angle))
    year = steps_per_year(frequency)
    for harmonic in (1, 2):
        angle = 2.0 * math.pi * harmonic * origin / year
        values.append(math.sin(angle))
        values.append(math.cos(angle))
    return values
