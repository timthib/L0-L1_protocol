"""N09 RIVM. Luchtmeetnet NL10738, hourly mean NO2, start of the hour."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone

from data.lib.net import RAW, cached, fetch_bytes, save_raw, url_with_query
from data.sources.common import record

BASE = "https://api.luchtmeetnet.nl/open_api/stations/NL10738/measurements"
UTC = timezone.utc
WINDOW = {
    "formula": "NO2",
    "start": "2023-01-01T00:00:00Z",
    "end": "2026-07-01T00:00:00Z",
}


def _download_page(page: int) -> None:
    name = f"page_{page:04d}.json"
    if cached("RIVM", name):
        return
    query = dict(WINDOW)
    query["page"] = str(page)
    url = url_with_query(BASE, query)
    body = fetch_bytes(url, timeout=120, retries=6)
    payload = json.loads(body)
    rows = payload.get("data") or []
    if not rows:
        raise RuntimeError(f"RIVM page {page} returned no rows")
    save_raw("RIVM", name, url, query, body)
    print(f"RIVM page={page} rows={len(rows)}", flush=True)
    time.sleep(0.4)


def fetch() -> None:
    # Short date windows came back as one repeated body, so the study window is
    # paged as a whole, one page at a time, to stay under the 429 limit.
    _download_page(1)
    payload = json.loads((RAW / "RIVM" / "page_0001.json").read_text(encoding="utf-8"))
    last = int((payload.get("pagination") or {}).get("last_page") or 1)
    pending = [page for page in range(1, last + 1) if not cached("RIVM", f"page_{page:04d}.json")]
    print(f"RIVM last_page={last} pending={len(pending)}", flush=True)
    for page in pending:
        _download_page(page)
    seen: dict[str, str] = {}
    for page in range(1, last + 1):
        path = RAW / "RIVM" / f"page_{page:04d}.json"
        if not path.is_file():
            raise RuntimeError(f"RIVM page {page} missing after download")
        digest = json.loads(path.with_name(path.name + ".meta.json").read_text(encoding="utf-8"))["sha256"]
        if digest in seen:
            raise RuntimeError(f"RIVM page {page} repeats the body of {seen[digest]}")
        seen[digest] = path.name


def parse() -> dict:
    points = []
    pages = sorted(path for path in (RAW / "RIVM").glob("page_*.json") if not path.name.endswith(".meta.json"))
    if not pages:
        raise FileNotFoundError("RIVM raw pages missing")
    for path in pages:
        payload = json.loads(path.read_text(encoding="utf-8"))
        for row in payload.get("data") or []:
            if row.get("formula") not in (None, "NO2"):
                continue
            stamp = datetime.fromisoformat(row["timestamp_measured_start"])
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=UTC)
            stamp = stamp.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
            raw = row.get("value")
            value = None if raw is None else float(raw)
            points.append(record(stamp, value, "validated"))
    if not points:
        raise RuntimeError("RIVM parse produced no rows")
    return {
        "points": points,
        "notes": [
            "Station NL10738, formula NO2, Luchtmeetnet open API. The API timestamp is converted to UTC.",
            "The file has no provisional flag; hours are tagged validated.",
        ],
    }
