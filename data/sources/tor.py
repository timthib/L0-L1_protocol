"""W01 TOR. Tor Metrics userstats-relay-country, country=all, daily users."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

from data.lib.net import RAW, cached, fetch_bytes, save_raw
from data.sources.common import record

URL = (
    "https://metrics.torproject.org/userstats-relay-country.csv"
    "?start=2022-01-01&end=2026-06-30&country=all"
)
UTC = timezone.utc


def fetch() -> None:
    name = "userstats-relay-country.csv"
    if cached("TOR", name):
        print("TOR cached", flush=True)
        return
    body = fetch_bytes(URL, timeout=90, retries=3)
    save_raw("TOR", name, URL, {"start": "2022-01-01", "end": "2026-06-30", "country": "all"}, body)
    print(f"TOR bytes={len(body)}", flush=True)


def parse() -> dict:
    path = RAW / "TOR" / "userstats-relay-country.csv"
    if not path.is_file():
        raise FileNotFoundError(path)
    points = []
    lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")]
    reader = csv.DictReader(io.StringIO("\n".join(lines)))
    if not reader.fieldnames:
        raise RuntimeError("TOR csv has no header")
    fields = {name.casefold(): name for name in reader.fieldnames}
    date_col = fields.get("date")
    users_col = fields.get("users")
    country_col = fields.get("country")
    if not date_col or not users_col:
        raise RuntimeError("TOR csv is missing date or users")
    for row in reader:
        if country_col and (row.get(country_col) or "").strip() not in ("", "all", "??"):
            # country=all is a single series; ignore any other country rows
            if (row.get(country_col) or "").strip().lower() != "all":
                continue
        day = datetime.fromisoformat((row.get(date_col) or "")[:10]).replace(tzinfo=UTC)
        raw = (row.get(users_col) or "").strip()
        value = None if raw == "" else float(raw)
        points.append(record(day, value, "validated"))
    if not points:
        raise RuntimeError("TOR parse produced no rows")
    return {
        "points": points,
        "notes": [
            "Tor Metrics userstats-relay-country, country=all, the series named in the probe excerpt.",
        ],
    }
