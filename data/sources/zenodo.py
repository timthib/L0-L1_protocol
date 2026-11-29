"""S10 ZENODO. Daily new records, hits.total for created:[day TO day]."""

from __future__ import annotations

import json
import time
import urllib.parse
from datetime import datetime, timedelta, timezone

from data.lib.net import RAW, cached, fetch_bytes, save_raw
from data.sources.common import record

API = "https://zenodo.org/api/records"
UTC = timezone.utc


def _days():
    day = datetime(2022, 1, 1, tzinfo=UTC)
    end = datetime(2026, 6, 30, tzinfo=UTC)
    while day <= end:
        yield day
        day += timedelta(days=1)


def fetch() -> None:
    for i, day in enumerate(_days(), start=1):
        label = day.strftime("%Y-%m-%d")
        name = f"{label}.json"
        query = {"q": f"created:[{label} TO {label}]", "size": "1"}
        if not cached("ZENODO", name):
            url = API + "?" + urllib.parse.urlencode(query)
            body = fetch_bytes(url, timeout=90)
            save_raw("ZENODO", name, url, query, body)
            time.sleep(0.2)
        if i % 100 == 0:
            print(f"ZENODO days_fetched={i}", flush=True)
    print("ZENODO fetch finished", flush=True)


def _total(payload: dict) -> float:
    hits = payload.get("hits") or {}
    total = hits.get("total")
    if isinstance(total, dict):
        total = total.get("value")
    if total is None:
        raise RuntimeError("ZENODO response has no hits.total")
    return float(total)


def parse() -> dict:
    points = []
    missing = 0
    for day in _days():
        path = RAW / "ZENODO" / f"{day.strftime('%Y-%m-%d')}.json"
        if not path.is_file():
            missing += 1
            continue
        payload = json.loads(path.read_text(encoding="utf-8"))
        points.append(record(day, _total(payload), "validated"))
    if not points:
        raise FileNotFoundError("ZENODO raw files missing")
    return {
        "points": points,
        "zero_fill": missing == 0,
        "notes": [
            "Zenodo REST API hits.total for created:[day TO day], the query in the probe excerpt.",
            "A finished day with total 0 is a real zero. A missing file is left as a hole, not a zero.",
            f"Missing day files: {missing}.",
        ],
    }
