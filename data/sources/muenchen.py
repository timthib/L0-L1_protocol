"""S05 MUENCHEN_RAD. Munich open data, Hirschgarten / Birketweg, Tageswerte gesamt."""

from __future__ import annotations

import csv
import io
import json
import re
from datetime import datetime, timezone

from data.lib.net import RAW, cached, fetch_bytes, save_raw
from data.sources.common import record

UTC = timezone.utc


def _is_station(name: str) -> bool:
    text = name.casefold()
    return "birketweg" in text and "hirsch" in text


def fetch() -> None:
    for year in range(2022, 2027):
        package = f"daten-der-raddauerzaehlstellen-muenchen-{year}"
        meta_name = f"package_{year}.json"
        url = "https://opendata.muenchen.de/api/3/action/package_show?id=" + package
        if not cached("MUENCHEN_RAD", meta_name):
            body = fetch_bytes(url, timeout=90)
            save_raw("MUENCHEN_RAD", meta_name, url, {"id": package}, body)
        payload = json.loads((RAW / "MUENCHEN_RAD" / meta_name).read_text(encoding="utf-8"))
        resources = ((payload.get("result") or {}).get("resources") or [])
        for resource in resources:
            title = resource.get("name") or ""
            if "tages" not in title.casefold():
                continue
            link = resource.get("url")
            if not link:
                continue
            slug = re.sub(r"[^A-Za-z0-9._-]+", "_", title)[:80]
            name = f"{year}_{slug}.csv"
            if cached("MUENCHEN_RAD", name):
                continue
            body = fetch_bytes(link, timeout=90)
            save_raw("MUENCHEN_RAD", name, link, {"name": title}, body)
        print(f"MUENCHEN_RAD year={year} resources_seen={len(resources)}", flush=True)


def _day(text: str) -> datetime:
    text = text.strip()
    for fmt in ("%Y-%m-%d", "%Y.%m.%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(text[:10], fmt).replace(tzinfo=UTC)
        except ValueError:
            continue
    raise ValueError("date")


def _legend_names_hirsch(year: int) -> bool:
    path = RAW / "MUENCHEN_RAD" / f"package_{year}.json"
    if not path.is_file():
        return False
    notes = json.dumps(json.loads(path.read_text(encoding="utf-8")), ensure_ascii=False).casefold()
    return "hirsch" in notes and "birketweg" in notes


def parse() -> dict:
    points = []
    names = set()
    files = sorted((RAW / "MUENCHEN_RAD").glob("*.csv"))
    if not files:
        raise FileNotFoundError("MUENCHEN_RAD csv files missing")
    for path in files:
        raw = path.read_bytes()
        text = raw.decode("utf-8-sig")
        sample = text.splitlines()[0] if text else ""
        delimiter = ";" if sample.count(";") >= sample.count(",") else ","
        reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
        if reader.fieldnames:
            reader.fieldnames = [name.strip() for name in reader.fieldnames]
        fields = {name.casefold(): name for name in (reader.fieldnames or [])}
        station_col = fields.get("zaehlstelle") or fields.get("zählstelle")
        total_col = fields.get("gesamt")
        date_col = fields.get("datum")
        if not (station_col and total_col and date_col):
            raise RuntimeError(f"{path.name} is missing datum/zaehlstelle/gesamt")
        year_ok = _legend_names_hirsch(int(path.name[:4])) if path.name[:4].isdigit() else False
        for row in reader:
            station = row.get(station_col) or ""
            names.add(station)
            short = station.casefold().strip() == "hirsch" and year_ok
            if not (_is_station(station) or short):
                continue
            try:
                day = _day(row.get(date_col) or "")
            except ValueError:
                continue
            raw_value = (row.get(total_col) or "").strip().replace(",", ".")
            value = None if raw_value == "" else float(raw_value)
            points.append(record(day, value, "validated"))
    if not points:
        raise RuntimeError(
            "MUENCHEN_RAD found no Hirsch*Birketweg rows. Station names in the files are not the locked station."
        )
    return {
        "points": points,
        "notes": [
            "Tageswerte column gesamt. The CSV key is the short name Hirsch.",
            "Each year's package notes list that counter as Hirsch HLP (Birketweg), which is the locked station. Rows are kept only when those notes contain both words.",
            "URL is the Munich open-data CKAN package for each year. Missing days stay missing, not zero.",
        ],
    }
