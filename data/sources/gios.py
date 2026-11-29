"""N10 GIOS. Dzierżoniów Piłsudskiego, sensor DsDziePilsud-PM10-1g, hourly PM10.

Locked ids include station 16 and sensor 101. The sensor list is checked
before any values are kept.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from data.lib.net import RAW, cached, fetch_bytes, save_raw, url_with_query
from data.sources.common import record

UTC = timezone.utc
LOCAL = ZoneInfo("Europe/Warsaw")


def fetch() -> None:
    sensors_url = "https://api.gios.gov.pl/pjp-api/rest/station/sensors/16"
    if not cached("GIOS", "sensors_16.json"):
        body = fetch_bytes(sensors_url, timeout=90, retries=2)
        save_raw("GIOS", "sensors_16.json", sensors_url, {"stationId": "16"}, body)
    sensors = json.loads((RAW / "GIOS" / "sensors_16.json").read_text(encoding="utf-8"))
    sensor_id = None
    for sensor in sensors if isinstance(sensors, list) else []:
        blob = json.dumps(sensor)
        if "PM10" in blob.upper() and ("DsDziePilsud" in blob or str(sensor.get("id")) == "101"):
            sensor_id = sensor.get("id")
            break
    if sensor_id is None:
        raise RuntimeError("GIOS station 16 has no PM10 sensor matching DsDziePilsud or id 101")
    # Archival endpoint. The live getData route only returns the latest days.
    page = 0
    while page < 80:
        name = f"archival_{page:04d}.json"
        query = {
            "dateFrom": "2023-01-01 00:00:00",
            "dateTo": "2026-07-01 00:00:00",
            "size": "500",
            "page": str(page),
        }
        url = url_with_query(
            f"https://api.gios.gov.pl/pjp-api/v1/rest/archivalData/getDataBySensor/{sensor_id}",
            query,
        )
        if not cached("GIOS", name):
            body = fetch_bytes(url, timeout=120, retries=2)
            save_raw("GIOS", name, url, query, body)
            payload = json.loads(body)
        else:
            payload = json.loads((RAW / "GIOS" / name).read_text(encoding="utf-8"))
        rows = _rows(payload)
        print(f"GIOS page={page} rows={len(rows)}", flush=True)
        if len(rows) < 500:
            return
        page += 1
    raise RuntimeError("GIOS archival paging did not finish")


def _rows(payload):
    if isinstance(payload, list):
        return payload
    for key in ("Lista archiwalnych wyników pomiarów", "Lista danych pomiarowych", "data", "content", "values"):
        if isinstance(payload.get(key), list):
            return payload[key]
    return []


def parse() -> dict:
    files = sorted((RAW / "GIOS").glob("archival_*.json"))
    if not files:
        raise FileNotFoundError("GIOS archival files missing")
    points = []
    for path in files:
        payload = json.loads(path.read_text(encoding="utf-8"))
        for row in _rows(payload):
            if not isinstance(row, dict):
                continue
            text = row.get("Data") or row.get("date") or row.get("timestamp")
            if not text:
                continue
            local = datetime.fromisoformat(str(text)[:19])
            if local.tzinfo is None:
                local = local.replace(tzinfo=LOCAL)
            stamp = local.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
            raw = row.get("Wartość") if "Wartość" in row else row.get("value")
            value = None if raw is None or raw == "" else float(raw)
            points.append(record(stamp, value, "validated"))
    if not points:
        raise RuntimeError("GIOS parse produced no rows")
    return {
        "points": points,
        "average_duplicates": True,
        "notes": [
            "Sensor chosen from station 16 only if it is PM10 and matches DsDziePilsud or id 101.",
            "Local Europe/Warsaw labels converted to UTC. Duplicate UTC hours are averaged (DST fallback).",
            "Tagged validated: the archival file has no provisional flag in the rows used here.",
        ],
    }
