"""N18 STACKEX. New gis.stackexchange.com questions per UTC day, from the API."""

from __future__ import annotations

import json
import time
import urllib.parse
from datetime import datetime, timezone

from data.lib.net import RAW, cached, fetch_bytes, save_raw
from data.sources.common import record

API = "https://api.stackexchange.com/2.3"
UTC = timezone.utc


def _filter_id() -> str:
    path = RAW / "STACKEX" / "filter.txt"
    if path.is_file():
        return path.read_text(encoding="utf-8").strip()
    query = {
        "base": "none",
        "unsafe": "false",
        "include": ".items;.has_more;.quota_remaining;.backoff;question.creation_date;question.question_id",
    }
    url = API + "/filters/create?" + urllib.parse.urlencode(query)
    body = fetch_bytes(url, timeout=60)
    payload = json.loads(body)
    filt = payload["items"][0]["filter"]
    (RAW / "STACKEX").mkdir(parents=True, exist_ok=True)
    path.write_text(filt + "\n", encoding="utf-8")
    save_raw("STACKEX", "filter_create.json", url, query, body)
    return filt


def _months():
    """Anonymous calls cannot request page > 25, so each calendar month is its own walk."""
    year, month = 2022, 1
    while (year, month) <= (2026, 6):
        start = datetime(year, month, 1, tzinfo=UTC)
        if month == 12:
            end = datetime(year + 1, 1, 1, tzinfo=UTC)
            nxt = (year + 1, 1)
        else:
            end = datetime(year, month + 1, 1, tzinfo=UTC)
            nxt = (year, month + 1)
        yield start.strftime("%Y-%m"), int(start.timestamp()), int(end.timestamp())
        year, month = nxt


def fetch() -> None:
    filt = _filter_id()
    for label, start, end in _months():
        page = 1
        while page <= 25:
            name = f"win_{label}_{page:02d}.json"
            query = {
                "site": "gis",
                "fromdate": str(start),
                "todate": str(end),
                "order": "asc",
                "sort": "creation",
                "pagesize": "100",
                "page": str(page),
                "filter": filt,
            }
            if not cached("STACKEX", name):
                url = API + "/questions?" + urllib.parse.urlencode(query)
                body = fetch_bytes(url, timeout=90, retries=4)
                save_raw("STACKEX", name, url, query, body)
                payload = json.loads(body)
            else:
                payload = json.loads((RAW / "STACKEX" / name).read_text(encoding="utf-8"))
            if payload.get("error_id") or payload.get("error_message"):
                raise RuntimeError(f"STACKEX error {payload.get('error_id')}: {payload.get('error_name')}")
            if payload.get("backoff"):
                time.sleep(int(payload["backoff"]) + 1)
            print(
                f"STACKEX {label} page={page} has_more={payload.get('has_more')} quota={payload.get('quota_remaining')}",
                flush=True,
            )
            if payload.get("quota_remaining") == 0 and payload.get("has_more"):
                raise RuntimeError("STACKEX quota exhausted before the last page")
            if not payload.get("has_more"):
                break
            page += 1
            time.sleep(0.5)
        else:
            raise RuntimeError(f"STACKEX {label} still has more pages at the anonymous page limit of 25")


def parse() -> dict:
    pages = sorted((RAW / "STACKEX").glob("win_*.json"))
    if not pages:
        raise FileNotFoundError("STACKEX monthly windows missing")
    counts: dict[datetime, int] = {}
    seen = set()
    by_month: dict[str, list] = {}
    for path in pages:
        label = path.name.split("_")[1]
        by_month.setdefault(label, []).append(path)
        payload = json.loads(path.read_text(encoding="utf-8"))
        for item in payload.get("items") or []:
            qid = item.get("question_id")
            if qid in seen:
                continue
            seen.add(qid)
            created = int(item["creation_date"])
            day = datetime.fromtimestamp(created, tz=UTC).replace(hour=0, minute=0, second=0, microsecond=0)
            counts[day] = counts.get(day, 0) + 1
    expected = {label for label, _, _ in _months()}
    missing_months = sorted(expected - set(by_month))
    open_months = []
    for label, paths in by_month.items():
        last = json.loads(sorted(paths)[-1].read_text(encoding="utf-8"))
        if last.get("has_more"):
            open_months.append(label)
    if missing_months or open_months:
        raise RuntimeError(
            "STACKEX download is incomplete "
            f"(missing months={len(missing_months)}, open months={len(open_months)}). "
            "The anonymous API allows about 300 requests a day, 100 questions a page, "
            "and refuses page>25. gis.stackexchange.com over 2022-01..2026-06 needs more "
            "pages than that quota, so the series was not finished and is not zero-filled."
        )
    points = [record(day, float(counts[day]), "validated") for day in sorted(counts)]
    return {
        "points": points,
        "zero_fill": True,
        "notes": [
            "Count of questions by creation_date, UTC day, site=gis. Days with no questions are 0 when every month finished.",
            "The anonymous API refuses page > 25, so the walk is one calendar month at a time.",
            "URL is the Stack Exchange API named in the probe excerpt.",
        ],
    }
