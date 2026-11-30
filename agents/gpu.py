"""Device GPU-seconds. This container has no per-process GPU clock."""

from __future__ import annotations

import subprocess


def query_gpus() -> list[dict]:
    proc = subprocess.run(
        [
            "nvidia-smi",
            "--query-gpu=index,memory.used,utilization.gpu",
            "--format=csv,noheader,nounits",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    rows = []
    for line in proc.stdout.splitlines():
        parts = [part.strip() for part in line.split(",")]
        if len(parts) != 3:
            continue
        rows.append(
            {
                "index": int(parts[0]),
                "memory_used_mib": float(parts[1]),
                "utilization_gpu": float(parts[2]),
            }
        )
    return rows


def pick_free_gpu(rows: list[dict] | None = None, occupied_mib: float = 2000.0) -> dict:
    """Choose a GPU this container is not sharing. GPU 1 was occupied during M1."""
    rows = query_gpus() if rows is None else rows
    if not rows:
        raise RuntimeError("nvidia-smi returned no GPU")
    occupied = [row for row in rows if row["memory_used_mib"] >= occupied_mib]
    free = [row for row in rows if row["memory_used_mib"] < occupied_mib]
    if not free:
        raise RuntimeError("no free GPU")
    chosen = min(free, key=lambda row: (row["memory_used_mib"], row["index"]))
    return {
        "index": chosen["index"],
        "memory_used_mib": chosen["memory_used_mib"],
        "occupied_indexes": [row["index"] for row in occupied],
    }


def sample_utilization(index: int) -> float:
    proc = subprocess.run(
        [
            "nvidia-smi",
            f"--id={index}",
            "--query-gpu=utilization.gpu",
            "--format=csv,noheader,nounits",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return float(proc.stdout.strip().splitlines()[0])
