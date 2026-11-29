"""N07 TREASURY. Daily Treasury Statement, Table II, withheld individual/FICA.

The category string and the amount field are from the probe excerpt.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

from data.lib.net import RAW, cached, fetch_bytes, save_raw, url_with_query
from data.sources.common import record

BASE = (
    "https://api.fiscaldata.treasury.gov/services/api/fiscal_service/"
    "v1/accounting/dts/deposits_withdrawals_operating_cash"
)
UTC = timezone.utc
CATEGORY = "Taxes - Withheld Individual/FICA"


def fetch() -> None:
    page = 1
    while True:
        name = f"page_{page:04d}.json"
        query = {
            "filter": (
                "record_date:gte:2023-02-14,record_date:lte:2026-06-30,"
                "transaction_type:eq:Deposits,"
                f"transaction_catg:eq:{CATEGORY}"
            ),
            "sort": "record_date",
            "page[size]": "5000",
            "page[number]": str(page),
        }
        if not cached("TREASURY", name):
            url = url_with_query(BASE, query)
            body = fetch_bytes(url, timeout=120)
            save_raw("TREASURY", name, url, query, body)
            payload = json.loads(body)
        else:
            payload = json.loads((RAW / "TREASURY" / name).read_text(encoding="utf-8"))
        rows = payload.get("data") or []
        meta = payload.get("meta") or {}
        print(f"TREASURY page={page} rows={len(rows)} pages={meta.get('total-pages')}", flush=True)
        total_pages = int(meta.get("total-pages") or 1)
        if page >= total_pages or not rows:
            return
        page += 1


def parse() -> dict:
    points = []
    pages = sorted((RAW / "TREASURY").glob("page_*.json"))
    if not pages:
        raise FileNotFoundError("TREASURY raw pages missing")
    for path in pages:
        payload = json.loads(path.read_text(encoding="utf-8"))
        for row in payload.get("data") or []:
            if row.get("transaction_catg") != CATEGORY:
                continue
            if row.get("transaction_type") not in (None, "Deposits"):
                continue
            day = datetime.fromisoformat(row["record_date"]).replace(tzinfo=UTC)
            raw = row.get("transaction_today_amt")
            value = None if raw in (None, "") else float(raw)
            points.append(record(day, value, "validated"))
    if not points:
        raise RuntimeError("TREASURY filter returned no rows for the locked category")
    return {
        "points": points,
        "business_days": True,
        "notes": [
            "Index is the published reporting days of this Table II line. Days the publisher does not print are absent, not missing.",
            "Amount field transaction_today_amt, millions of US dollars, category from the probe excerpt.",
            "URL resolved from the Fiscal Data deposits_withdrawals_operating_cash dataset named by that field.",
        ],
    }
