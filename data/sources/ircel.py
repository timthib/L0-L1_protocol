"""N05 IRCEL. Arts-Loi 41B001, hourly mean NO2, IRCEL-CELINE SOS.

Locked ids include the timeseries id 6504. The fetch checks that this
timeseries is NO2 before saving values.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from data.lib.net import RAW, cached, fetch_bytes, save_raw
from data.sources.common import record

UTC = timezone.utc
META = "https://geo.irceline.be/sos/api/v1/timeseries/6504"


def fetch() -> None:
    if not cached("IRCEL", "timeseries_6504.json"):
        body = fetch_bytes(META, timeout=90, retries=3)
        save_raw("IRCEL", "timeseries_6504.json", META, {"id": "6504"}, body)
    meta = json.loads((RAW / "IRCEL" / "timeseries_6504.json").read_text(encoding="utf-8"))
    blob = json.dumps(meta).upper()
    if "NO2" not in blob and "NITROGEN DIOXIDE" not in blob:
        raise RuntimeError("IRCEL timeseries 6504 is not identified as NO2 in its metadata")
    for year in (2023, 2024, 2025, 2026):
        end = "2026-07-01T00:00:00Z" if year == 2026 else f"{year + 1}-01-01T00:00:00Z"
        name = f"data_{year}.json"
        if cached("IRCEL", name):
            continue
        url = f"{META}/getData?timespan={year}-01-01T00:00:00Z/{end}"
        body = fetch_bytes(url, timeout=180, retries=3)
        save_raw("IRCEL", name, url, {"timespan": f"{year}/{end}"}, body)
        print(f"IRCEL saved {name} bytes={len(body)}", flush=True)


def _stamp(value) -> datetime:
    if isinstance(value, (int, float)):
        # epoch milliseconds, as in the probe headroom comment
        return datetime.fromtimestamp(float(value) / 1000.0, tz=UTC).replace(minute=0, second=0, microsecond=0)
    text = str(value)
    stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=UTC)
    return stamp.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def parse() -> dict:
    points = []
    files = sorted((RAW / "IRCEL").glob("data_*.json"))
    if not files:
        raise FileNotFoundError("IRCEL data files missing")
    for path in files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        rows = payload.get("values") if isinstance(payload, dict) else payload
        if rows is None and isinstance(payload, dict):
            rows = payload.get("observations") or []
        for row in rows or []:
            if isinstance(row, dict):
                stamp = _stamp(row.get("timestamp") or row.get("time"))
                raw = row.get("value")
            elif isinstance(row, (list, tuple)) and len(row) >= 2:
                stamp = _stamp(row[0])
                raw = row[1]
            else:
                continue
            value = None if raw is None else float(raw)
            points.append(record(stamp, value, "validated"))
    if not points:
        raise RuntimeError("IRCEL parse produced no rows")
    return {
        "points": points,
        "notes": [
            "Timeseries id 6504 from the locked id list, kept only if the metadata names NO2.",
            "Station 41B001. Timestamps stored as UTC. The probe headroom indexed the same instants as UTC+1.",
            "No validation flag in the SOS payload; tagged validated.",
        ],
    }
