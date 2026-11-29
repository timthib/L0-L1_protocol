"""T28 FLUNET. WHO FluNet France, INF_ALL, sentinel plus non-sentinel, ISO week Monday."""

from __future__ import annotations

import json
import urllib.parse
from datetime import datetime, timezone

from data.lib.net import RAW, cached, fetch_bytes, save_raw
from data.sources.common import record

BASE = "https://xmart-api-public.who.int/FLUMART/VIW_FNT"
UTC = timezone.utc
KEEP_ORIGINS = {"SENTINEL", "NONSENTINEL", "NON-SENTINEL", "NON_SENTINEL"}


def fetch() -> None:
    skip = 0
    top = 5000
    filt = "COUNTRY_CODE eq 'FRA' and ISO_YEAR ge 2010 and ISO_YEAR le 2026"
    while True:
        name = f"page_{skip:06d}.json"
        query = {"$filter": filt, "$top": str(top), "$skip": str(skip), "$orderby": "ISO_WEEKSTARTDATE"}
        if not cached("FLUNET", name):
            url = BASE + "?" + urllib.parse.urlencode(query)
            body = fetch_bytes(url, timeout=180)
            save_raw("FLUNET", name, url, query, body)
            payload = json.loads(body)
        else:
            payload = json.loads((RAW / "FLUNET" / name).read_text(encoding="utf-8"))
        rows = payload.get("value") or []
        print(f"FLUNET skip={skip} rows={len(rows)}", flush=True)
        if len(rows) < top:
            return
        skip += top


def parse() -> dict:
    pages = sorted((RAW / "FLUNET").glob("page_*.json"))
    if not pages:
        raise FileNotFoundError("FLUNET raw pages missing")
    origins_seen: set[str] = set()
    # week -> list of non-null INF_ALL from sentinel and non-sentinel rows
    buckets: dict[datetime, list[float]] = {}
    for path in pages:
        payload = json.loads(path.read_text(encoding="utf-8"))
        for row in payload.get("value") or []:
            if row.get("COUNTRY_CODE") != "FRA":
                continue
            origin = str(row.get("ORIGIN_SOURCE") or "").upper().replace(" ", "")
            origins_seen.add(origin)
            if origin not in KEEP_ORIGINS:
                continue
            text = str(row.get("ISO_WEEKSTARTDATE") or "")[:10]
            if not text:
                continue
            week = datetime.fromisoformat(text).replace(tzinfo=UTC)
            raw = row.get("INF_ALL")
            if raw is None or raw == "":
                continue
            buckets.setdefault(week, []).append(float(raw))
    points = []
    for week in sorted(buckets):
        values = buckets[week]
        if not values:
            points.append(record(week, None, "validated", True))
        else:
            points.append(record(week, float(sum(values)), "validated", False))
    if not points:
        raise RuntimeError("FLUNET parse produced no France weeks; ORIGIN_SOURCE labels: " + ",".join(sorted(origins_seen)))
    return {
        "points": points,
        "structural_absent": True,
        "notes": [
            "WHO FluMart VIW_FNT, COUNTRY_CODE FRA, INF_ALL summed across SENTINEL and NONSENTINEL rows of the same ISO week.",
            "Weeks the publisher does not report stay missing and are flagged as structural gaps. They are not filled with zero.",
            f"ORIGIN_SOURCE labels seen: {sorted(origins_seen)}.",
            "URL resolved from the FluMart OData service whose JSON shape matches the probe headroom file.",
        ],
    }
