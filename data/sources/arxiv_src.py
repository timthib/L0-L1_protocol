"""N19 ARXIV. eess.SP submissions including cross-lists, by submission date, UTC day.

The module is named arxiv_src because ``arxiv`` collides with nothing here, but
the task id remains ARXIV. cat:eess.SP matches primary and cross-listed papers.
The Atom ``published`` element is the v1 submittedDate.
"""

from __future__ import annotations

import calendar
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

from data.lib.net import RAW, cached, fetch_bytes, save_raw
from data.sources.common import record

API = "https://export.arxiv.org/api/query"
UTC = timezone.utc
ATOM = "{http://www.w3.org/2005/Atom}"
OPEN = "{http://a9.com/-/spec/opensearch/1.1/}"


def _months():
    y, m = 2022, 1
    while (y, m) <= (2026, 6):
        last = calendar.monthrange(y, m)[1]
        start = f"{y:04d}{m:02d}010000"
        end = f"{y:04d}{m:02d}{last:02d}2359"
        if m == 12:
            ny, nm = y + 1, 1
        else:
            ny, nm = y, m + 1
        yield f"{y:04d}-{m:02d}", start, end
        y, m = ny, nm


def fetch() -> None:
    cooled = False
    for label, start, end in _months():
        got = 0
        total = None
        while True:
            name = f"{label}_{got:05d}.xml"
            query = {
                "search_query": f"cat:eess.SP AND submittedDate:[{start} TO {end}]",
                "start": str(got),
                "max_results": "2000",
                "sortBy": "submittedDate",
                "sortOrder": "ascending",
            }
            if not cached("ARXIV", name):
                # export.arxiv.org answered 429 after the first month. Wait once, then keep a gap.
                if not cooled:
                    time.sleep(90)
                    cooled = True
                else:
                    time.sleep(8)
                url = API + "?" + urllib.parse.urlencode(query, safe="[]:+")
                body = fetch_bytes(url, timeout=180, retries=8)
                save_raw("ARXIV", name, url, query, body)
            else:
                body = (RAW / "ARXIV" / name).read_bytes()
            root = ET.fromstring(body)
            if total is None:
                node = root.find(f"{OPEN}totalResults")
                total = int(node.text) if node is not None and node.text else 0
            n = len(root.findall(f"{ATOM}entry"))
            print(f"ARXIV {label} saved", flush=True)
            got += n
            if n == 0 or got >= total:
                break


def parse() -> dict:
    files = sorted((RAW / "ARXIV").glob("*.xml"))
    if not files:
        raise FileNotFoundError("ARXIV raw files missing")
    counts: dict[datetime, int] = {}
    seen = set()
    covered = set()
    for path in files:
        root = ET.fromstring(path.read_bytes())
        label = path.name[:7]
        covered.add(label)
        for entry in root.findall(f"{ATOM}entry"):
            eid = (entry.findtext(f"{ATOM}id") or "").strip()
            if eid in seen:
                continue
            seen.add(eid)
            published = entry.findtext(f"{ATOM}published") or ""
            if not published:
                continue
            stamp = datetime.fromisoformat(published.replace("Z", "+00:00")).astimezone(UTC)
            day = stamp.replace(hour=0, minute=0, second=0, microsecond=0)
            counts[day] = counts.get(day, 0) + 1
    expected = {label for label, _, _ in _months()}
    complete = expected <= covered and bool(counts or covered)
    points = [record(day, float(counts[day]), "validated") for day in sorted(counts)]
    return {
        "points": points,
        "zero_fill": complete,
        "notes": [
            "arXiv API cat:eess.SP, which includes cross-lists. Counted by the UTC date of Atom published (v1 submittedDate).",
            "Days with no submissions are 0 when every month in 2022-01..2026-06 was fetched.",
        ],
    }
