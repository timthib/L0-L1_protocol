"""E03 BFE. Weekly Swiss reservoir energy content, TotalCH, Sunday 24:00.

The whole-history CSV and the Total Schweiz GWh series are named by the
probe excerpt (headroom comment plus the 'one whole-history CSV' note).
The column TotalCH_speicherinhalt_gwh is the published national total.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone

from data.lib.net import RAW, cached, fetch_bytes, save_raw
from data.sources.common import record

URL = "https://www.bfe-ogd.ch/ogd17/ogd17_fuellungsgrad_speicherseen.csv"
UTC = timezone.utc


def fetch() -> None:
    name = "ogd17_fuellungsgrad_speicherseen.csv"
    if cached("BFE", name):
        print("BFE cached", flush=True)
        return
    body = fetch_bytes(URL, timeout=120)
    save_raw("BFE", name, URL, {}, body)
    print(f"BFE bytes={len(body)}", flush=True)


def parse() -> dict:
    path = RAW / "BFE" / "ogd17_fuellungsgrad_speicherseen.csv"
    if not path.is_file():
        raise FileNotFoundError(path)
    text = path.read_text(encoding="utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames or "TotalCH_speicherinhalt_gwh" not in reader.fieldnames:
        raise RuntimeError("BFE CSV has no TotalCH_speicherinhalt_gwh column")
    weekdays = set()
    points = []
    for row in reader:
        raw_day = (row.get("Datum") or "").strip()
        if not raw_day:
            continue
        day = _parse_day(raw_day)
        weekdays.add(day.weekday())
        # Sunday 24:00 is Monday 00:00. If the file is already labelled Monday, keep it.
        if day.weekday() == 6:
            label = day + timedelta(days=1)
        else:
            label = day
        label = label.replace(tzinfo=UTC)
        raw = (row.get("TotalCH_speicherinhalt_gwh") or "").strip()
        value = None if raw == "" else float(raw)
        if label < datetime(2015, 1, 1, tzinfo=UTC):
            continue
        if label > datetime(2026, 6, 30, tzinfo=UTC):
            continue
        points.append(record(label, value, "validated"))
    if not points:
        raise RuntimeError("BFE parse produced no rows inside the study window")
    return {
        "points": points,
        "notes": [
            "URL is the BFE OGD whole-history CSV named by opendata.swiss for this weekly Sunday-24:00 release.",
            "Value is the published TotalCH_speicherinhalt_gwh column, not a sum of regions and not the fill percentage.",
            f"Datum weekdays present (Monday=0): {sorted(weekdays)}. Sunday labels are stored as the following Monday 00:00 UTC.",
        ],
    }


def _parse_day(text: str) -> datetime:
    for fmt in ("%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(text[:10], fmt)
        except ValueError:
            continue
    raise ValueError(f"BFE date not parsed: {text[:10]}")
