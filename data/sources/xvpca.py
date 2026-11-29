"""N11 XVPCA. Manlleu 08112003, hourly mean NO2. Hour-ending local labels.

The automatic-network table is tasf-thgu. Columns 01h..24h are hour-ending,
so the stored instant is the previous hour, on a fixed UTC+1 clock (the
probe says local time CET).
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from data.lib.net import RAW, cached, fetch_bytes, save_raw
from data.sources.common import record

UTC = timezone.utc
CET = timezone(timedelta(hours=1))
URL = (
    "https://analisi.transparenciacatalunya.cat/resource/tasf-thgu.json"
    "?codi_eoi=08112003&$where=nom_contaminant='NO2'&$limit=50000"
)


def fetch() -> None:
    name = "manlleu_no2.json"
    if cached("XVPCA", name):
        print("XVPCA cached", flush=True)
        return
    body = fetch_bytes(URL, timeout=180, retries=2)
    save_raw("XVPCA", name, URL, {"codi_eoi": "08112003", "nom_contaminant": "NO2"}, body)
    print(f"XVPCA bytes={len(body)}", flush=True)


def parse() -> dict:
    path = RAW / "XVPCA" / "manlleu_no2.json"
    if not path.is_file():
        raise FileNotFoundError(path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, list) or not payload:
        raise RuntimeError("XVPCA response is empty")
    points = []
    for row in payload:
        code = str(row.get("codi_eoi") or row.get("codi_eoi".upper()) or "")
        if code and code != "08112003":
            continue
        pollutant = str(row.get("nom_contaminant") or row.get("contaminant") or "").upper()
        if pollutant and "NO2" not in pollutant:
            continue
        date_text = str(row.get("data") or row.get("fecha") or "")[:10]
        if not date_text:
            continue
        day = datetime.fromisoformat(date_text).replace(tzinfo=CET)
        for hour in range(1, 25):
            key = f"{hour:02d}h"
            if key not in row and f"h{hour:02d}" in row:
                key = f"h{hour:02d}"
            if key not in row:
                continue
            raw = row.get(key)
            # hour-ending NN -> start NN-1, CET = UTC+1 fixed
            start_local = day + timedelta(hours=hour - 1)
            stamp = start_local.astimezone(UTC)
            value = None if raw in (None, "") else float(raw)
            year = stamp.year
            status = "validated" if year <= 2024 else "provisional"
            points.append(record(stamp, value, status))
    if not points:
        raise RuntimeError("XVPCA parse produced no NO2 hours for 08112003")
    return {
        "points": points,
        "notes": [
            "Dataset tasf-thgu, station 08112003, pollutant NO2. 01h..24h are hour-ending labels; the timestamp is the previous hour.",
            "CET is applied as UTC+1 with no DST, matching the probe wording 'local time CET'.",
            "The file has no validation flag. Years through 2024 are tagged validated; 2025 and 2026 are tagged provisional.",
        ],
    }
