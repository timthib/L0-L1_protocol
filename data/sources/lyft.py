"""T24 LYFT. Divvy trip files, counted by the local start date.

The probe excerpt names the operator's monthly or quarterly trip-level zip
files and the headroom comment counts trips per local start date. The public
index of those files is the Divvy tripdata bucket.
"""

from __future__ import annotations

import csv
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone

from data.lib.net import RAW, cached, fetch_bytes, save_raw
from data.sources.common import record

LISTING = "https://divvy-tripdata.s3.amazonaws.com/"
UTC = timezone.utc


def _wanted(name: str) -> bool:
    match = re.fullmatch(r"(\d{6})-divvy-tripdata\.zip", name)
    if not match:
        return False
    ym = match.group(1)
    return "202201" <= ym <= "202606"


def _listing_names(body: bytes) -> list[str]:
    root = ET.fromstring(body)
    names = []
    for node in root.iter():
        if node.tag.split("}")[-1] != "Key" or not node.text:
            continue
        key = node.text.strip()
        if _wanted(key):
            names.append(key)
    return sorted(set(names))


def fetch() -> None:
    # index.html is a script that loads the bucket XML. The names are in the listing.
    if not cached("LYFT", "listing.xml"):
        body = fetch_bytes(LISTING, timeout=120)
        save_raw("LYFT", "listing.xml", LISTING, {}, body)
    else:
        body = (RAW / "LYFT" / "listing.xml").read_bytes()
    names = _listing_names(body)
    print(f"LYFT zip_names={len(names)}", flush=True)
    if not names:
        raise RuntimeError("LYFT bucket listing has no YYYYMM-divvy-tripdata.zip names for 202201..202606")
    for name in names:
        if cached("LYFT", name):
            continue
        url = f"https://divvy-tripdata.s3.amazonaws.com/{name}"
        blob = fetch_bytes(url, timeout=300)
        save_raw("LYFT", name, url, {}, blob)
        print(f"LYFT saved {name} bytes={len(blob)}", flush=True)


def parse() -> dict:
    counts: dict[datetime, int] = {}
    months = set()
    zips = sorted((RAW / "LYFT").glob("??????-divvy-tripdata.zip"))
    if not zips:
        raise FileNotFoundError("LYFT trip zips missing")
    expected = set()
    year, month = 2022, 1
    while (year, month) <= (2026, 6):
        expected.add(f"{year:04d}{month:02d}")
        month += 1
        if month == 13:
            year += 1
            month = 1
    for path in zips:
        months.add(path.name[:6])
        with zipfile.ZipFile(path) as archive:
            csv_names = [
                n
                for n in archive.namelist()
                if n.lower().endswith(".csv") and "__MACOSX" not in n and not n.split("/")[-1].startswith(".")
            ]
            if not csv_names:
                raise RuntimeError(f"{path.name} has no csv")
            with archive.open(csv_names[0]) as handle:
                text = io.TextIOWrapper(handle, encoding="utf-8-sig", newline="")
                reader = csv.DictReader(text)
                fields = reader.fieldnames or []
                column = "started_at" if "started_at" in fields else "start_time" if "start_time" in fields else None
                if column is None:
                    raise RuntimeError(f"{path.name} has no start timestamp column")
                for row in reader:
                    raw = (row.get(column) or "").strip()
                    if len(raw) < 10:
                        continue
                    day = datetime.fromisoformat(raw[:10]).replace(tzinfo=UTC)
                    counts[day] = counts.get(day, 0) + 1
    missing = sorted(expected - months)
    if missing:
        raise RuntimeError(f"LYFT missing {len(missing)} monthly zip files")
    points = [record(day, float(counts[day]), "validated") for day in sorted(counts)]
    return {
        "points": points,
        "covered_months": sorted(months),
        "notes": [
            "Trips counted by the calendar date of started_at as published (Chicago local, no timezone conversion).",
            "Days inside a downloaded month with no trips are 0. A missing month blocks the series rather than being stored as zeros.",
            "The bucket index.html does not list keys. Names come from the public S3 ListBucket XML.",
        ],
    }
