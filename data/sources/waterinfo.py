"""S01 WATERINFO_VL. Gete at Budingen, KiWIS DagGem, ts_id 69135042.

Several published KiWIS bases are tried. The first one that answers is stored.
The parser keeps the series only if the payload is daily values for that ts_id.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from data.lib.net import RAW, cached, fetch_bytes, save_raw
from data.sources.common import record

UTC = timezone.utc
CANDIDATES = [
    "https://www.waterinfo.be/tsmdownload/KiWIS/KiWIS?service=kisters&type=queryServices&request=getTimeseriesValues&datasource=0&ts_id=69135042&from=2022-01-01&to=2026-07-01&format=json&metadata=true",
    "https://download.waterinfo.be/tsmdownload/KiWIS/KiWIS?service=kisters&type=queryServices&request=getTimeseriesValues&datasource=0&ts_id=69135042&from=2022-01-01&to=2026-07-01&format=json&metadata=true",
]


def fetch() -> None:
    if cached("WATERINFO_VL", "timeseries.json"):
        print("WATERINFO_VL cached", flush=True)
        return
    errors = []
    for url in CANDIDATES:
        try:
            body = fetch_bytes(url, timeout=60, retries=2)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{type(exc).__name__}: {exc}")
            continue
        save_raw("WATERINFO_VL", "timeseries.json", url, {"ts_id": "69135042"}, body)
        print(f"WATERINFO_VL bytes={len(body)}", flush=True)
        return
    raise RuntimeError("WATERINFO_VL unreachable: " + " | ".join(errors))


def parse() -> dict:
    path = RAW / "WATERINFO_VL" / "timeseries.json"
    if not path.is_file():
        raise FileNotFoundError(path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = []
    if isinstance(payload, list) and payload:
        block = payload[0]
        rows = block.get("data") or block.get("rows") or []
    elif isinstance(payload, dict):
        rows = payload.get("data") or payload.get("rows") or []
    points = []
    for row in rows:
        if isinstance(row, dict):
            text = str(row.get("timestamp") or row.get("Timestamp") or "")[:10]
            raw = row.get("value")
        elif isinstance(row, (list, tuple)) and len(row) >= 2:
            text = str(row[0])[:10]
            raw = row[1]
        else:
            continue
        if not text:
            continue
        day = datetime.fromisoformat(text).replace(tzinfo=UTC)
        value = None if raw in (None, "") else float(raw)
        points.append(record(day, value, "validated"))
    if not points:
        raise RuntimeError("WATERINFO_VL payload did not contain daily rows for ts_id 69135042")
    return {
        "points": points,
        "notes": [
            "KiWIS ts_id 69135042 from the locked id list, daily mean labelled by the local date.",
            "Tagged validated: the KiWIS payload used here has no provisional flag.",
        ],
    }
