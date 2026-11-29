"""Shared record type for parsers. Values are never logged from here."""

from __future__ import annotations

from datetime import datetime


def record(timestamp: datetime, value: float | None, source_status: str, structural: bool = False) -> dict:
    return {
        "timestamp": timestamp,
        "value": value,
        "source_status": source_status,
        "structural": structural,
    }
