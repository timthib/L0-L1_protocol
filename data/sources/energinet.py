"""E01 ENERGINET. Energi Data Service, DK1 GrossConsumptionMWh.

Identity is from the probe excerpt (the bank file does not give the dataset
name). HourUTC is the UTC start of the hour; HourDK is Danish local time.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone

from data.lib.net import RAW, cached, fetch_bytes, save_raw, url_with_query
from data.sources.common import record

BASE = "https://api.energidataservice.dk/dataset/ProductionConsumptionSettlement"
UTC = timezone.utc


def _chunks():
    """The service caps a response at 10_000 rows, so each request is one quarter."""
    start = datetime(2023, 1, 1, tzinfo=UTC)
    end = datetime(2026, 7, 1, tzinfo=UTC)
    cursor = start
    while cursor < end:
        month = ((cursor.month - 1) // 3) * 3 + 1
        quarter_start = datetime(cursor.year, month, 1, tzinfo=UTC)
        next_month = month + 3
        year = cursor.year + (1 if next_month > 12 else 0)
        next_month = next_month if next_month <= 12 else next_month - 12
        quarter_end = datetime(year, next_month, 1, tzinfo=UTC)
        if quarter_end > end:
            quarter_end = end
        yield quarter_start, quarter_end
        cursor = quarter_end


def fetch() -> None:
    for start, end in _chunks():
        label = start.strftime("%Y%m")
        name = f"quarter_{label}.json"
        query = {
            "start": start.strftime("%Y-%m-%dT%H:%M"),
            "end": end.strftime("%Y-%m-%dT%H:%M"),
            "filter": '{"PriceArea":["DK1"]}',
            "columns": "HourUTC,HourDK,PriceArea,GrossConsumptionMWh",
            "sort": "HourUTC",
            "limit": "10000",
        }
        if not cached("ENERGINET", name):
            url = url_with_query(BASE, query)
            body = fetch_bytes(url, timeout=120, retries=6)
            save_raw("ENERGINET", name, url, query, body)
            payload = json.loads(body)
        else:
            payload = json.loads((RAW / "ENERGINET" / name).read_text(encoding="utf-8"))
        n = len(payload.get("records") or [])
        print(f"ENERGINET {label} rows={n}", flush=True)
        if n >= 10000:
            raise RuntimeError(f"ENERGINET quarter {label} hit the 10000-row cap")
        time.sleep(3)


def parse() -> dict:
    from data.lib.net import RAW
    points = []
    pages = sorted((RAW / "ENERGINET").glob("quarter_*.json"))
    if not pages:
        raise FileNotFoundError("ENERGINET raw pages missing")
    for path in pages:
        payload = json.loads(path.read_text(encoding="utf-8"))
        for row in payload.get("records") or []:
            if row.get("PriceArea") != "DK1":
                continue
            stamp = datetime.fromisoformat(row["HourUTC"])
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=UTC)
            else:
                stamp = stamp.astimezone(UTC)
            raw = row.get("GrossConsumptionMWh")
            value = None if raw is None else float(raw)
            points.append(record(stamp, value, "validated"))
    return {
        "points": points,
        "notes": [
            "URL resolved from the probe name Energi Data Service ProductionConsumptionSettlement.",
            "Stored on HourUTC. HourDK is Danish local time and is kept only in the raw file.",
            "Settlement series has no provisional flag; every hour is tagged validated.",
        ],
    }
