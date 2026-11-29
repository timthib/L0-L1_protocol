"""HTTP download of raw source files. Responses are stored unchanged."""

from __future__ import annotations

import hashlib
import http.client
import json
import socket
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path("/share/timotheethibault-local/l0l1")
RAW = ROOT / "data" / "raw"
BUILD = ROOT / "data" / "build"
UA = "l0l1-data-snapshot/1.0"

_CTX = ssl.create_default_context()


class _IPv4HTTPSConnection(http.client.HTTPSConnection):
    def connect(self):
        infos = socket.getaddrinfo(self.host, self.port, socket.AF_INET, socket.SOCK_STREAM)
        if not infos:
            raise OSError(f"no IPv4 address for {self.host}")
        # Some names have a blackholed A record. Try each, and do not wait the
        # whole read timeout on a SYN that never gets an answer.
        last: Exception | None = None
        seen = []
        for info in infos:
            address = info[4]
            if address in seen:
                continue
            seen.append(address)
            try:
                sock = socket.create_connection(address, timeout=12)
            except OSError as exc:
                last = exc
                continue
            try:
                sock.settimeout(self.timeout)
                self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
                return
            except Exception as exc:  # noqa: BLE001 — try the next address
                last = exc
                sock.close()
        assert last is not None
        raise last


class _IPv4Handler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_IPv4HTTPSConnection, req, context=_CTX)


_OPENER = urllib.request.build_opener(_IPv4Handler)


def fetch_bytes(url: str, *, timeout: int = 90, headers: dict | None = None, retries: int = 3) -> bytes:
    hdrs = {"User-Agent": UA, "Accept": "*/*", "Connection": "close"}
    if headers:
        hdrs.update(headers)
    last: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(url, headers=hdrs)
        try:
            with _OPENER.open(req, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            last = exc
            # 400/403/404 will not change on retry. 429 needs a long pause.
            if exc.code in (400, 401, 403, 404):
                raise
            delay = 45 * (attempt + 1) if exc.code in (429, 503) else 5 * (attempt + 1)
            time.sleep(delay)
        except Exception as exc:  # noqa: BLE001 — retry then surface the last error
            last = exc
            time.sleep(5 * (attempt + 1))
    assert last is not None
    raise last


def fetch_json(url: str, **kwargs) -> tuple[bytes, object]:
    body = fetch_bytes(url, **kwargs)
    return body, json.loads(body.decode("utf-8"))


def save_raw(task: str, filename: str, url: str, query: dict, content: bytes) -> Path:
    directory = RAW / task
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / filename
    path.write_bytes(content)
    sidecar = {
        "bytes": len(content),
        "download_time_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "filename": filename,
        "query": query,
        "sha256": hashlib.sha256(content).hexdigest(),
        "url": url,
    }
    (directory / f"{filename}.meta.json").write_text(
        json.dumps(sidecar, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path


def cached(task: str, filename: str) -> bool:
    return (RAW / task / filename).is_file() and (RAW / task / f"{filename}.meta.json").is_file()


def url_with_query(base: str, query: dict) -> str:
    return base + ("&" if "?" in base else "?") + urllib.parse.urlencode(query, safe=":,()/-")
