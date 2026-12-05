"""Singapore Model Studio credit helpers (timezone UTC+8)."""

from __future__ import annotations

import time
from datetime import datetime, timezone, timedelta

CST = timezone(timedelta(hours=8))

# deepseek-v4-flash-0731 Singapore: off-peak 22:00–08:00 CST (per Alibaba pricing page).


def is_off_peak_cst(now: datetime | None = None) -> bool:
    now = now or datetime.now(CST)
    hour = now.hour
    return hour >= 22 or hour < 8


def seconds_until_off_peak(now: datetime | None = None) -> int:
    """Seconds until the next 22:00 CST window if currently peak."""
    now = now or datetime.now(CST)
    if is_off_peak_cst(now):
        return 0
    target = now.replace(hour=22, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return max(0, int((target - now).total_seconds()))


def maybe_wait_off_peak(log_fn=print) -> None:
    """Block until off-peak when M7_OFF_PEAK_ONLY=1 in the environment."""
    import os

    if os.environ.get("M7_OFF_PEAK_ONLY", "").strip() not in {"1", "true", "yes"}:
        return
    wait = seconds_until_off_peak()
    if wait <= 0:
        return
    log_fn(f"[credits] peak pricing — sleeping {wait}s until 22:00 CST off-peak")
    time.sleep(wait)