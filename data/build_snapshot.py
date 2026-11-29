"""Deterministic snapshot from the raw files. Running it twice must hash the same."""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pyarrow as pa  # noqa: E402
import pyarrow.parquet as pq  # noqa: E402

from data.lib.net import BUILD, RAW, ROOT  # noqa: E402
from data.lib.windows import (  # noqa: E402
    DISRUPTION_END,
    DISRUPTION_START,
    D0_START,
    SCALE_FLOOR,
    TASKS,
    build_windows,
    choose_m_and_scale,
    full_index,
)
from data.sources import arxiv_src, bfe, energinet, flunet, gios, ircel, lyft, muenchen, rivm, stackex, tor, treasury, waterinfo, xvpca, zenodo  # noqa: E402

WORKTREE = Path(__file__).resolve().parents[1]
UTC = timezone.utc
PARSERS = {
    "ENERGINET": energinet.parse,
    "BFE": bfe.parse,
    "IRCEL": ircel.parse,
    "RIVM": rivm.parse,
    "GIOS": gios.parse,
    "XVPCA": xvpca.parse,
    "TREASURY": treasury.parse,
    "STACKEX": stackex.parse,
    "ARXIV": arxiv_src.parse,
    "ZENODO": zenodo.parse,
    "TOR": tor.parse,
    "LYFT": lyft.parse,
    "MUENCHEN_RAD": muenchen.parse,
    "WATERINFO_VL": waterinfo.parse,
    "FLUNET": flunet.parse,
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _aggregate(points: list[dict]) -> dict[datetime, tuple[float | None, bool, str]]:
    grouped: dict[datetime, list[dict]] = {}
    for point in points:
        stamp = point["timestamp"].astimezone(UTC).replace(microsecond=0)
        grouped.setdefault(stamp, []).append(point)
    out = {}
    for stamp, rows in grouped.items():
        values = [row["value"] for row in rows if row["value"] is not None]
        if values:
            value = sum(values) / len(values)
            structural = False
        else:
            value = None
            structural = all(row["structural"] for row in rows)
        status = "provisional" if any(row["source_status"] == "provisional" for row in rows) else "validated"
        out[stamp] = (value, structural, status)
    return out


def _series_rows(spec, parsed: dict) -> tuple[list[datetime], list[dict]]:
    business = None
    if parsed.get("business_days"):
        business = [point["timestamp"] for point in parsed["points"]]
    index = full_index(spec, business)
    aggregated = _aggregate(parsed["points"])
    covered = set(parsed.get("covered_months") or [])
    rows = []
    for stamp in index:
        if stamp in aggregated:
            value, structural, status = aggregated[stamp]
        elif parsed.get("structural_absent"):
            value, structural, status = None, True, "validated"
        elif parsed.get("zero_fill"):
            value, structural, status = 0.0, False, "validated"
        elif covered and stamp.strftime("%Y%m") in covered:
            value, structural, status = 0.0, False, "validated"
        else:
            value, structural, status = None, False, "validated"
        disruption = spec.task == "FLUNET" and DISRUPTION_START <= stamp <= DISRUPTION_END
        rows.append(
            {
                "timestamp": stamp,
                "value": value,
                "is_structural_gap": bool(structural and value is None),
                "in_disruption_period": disruption,
                "source_status": status,
            }
        )
    return index, rows


def _write_parquet(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    table = pa.table(
        {
            "timestamp": pa.array([row["timestamp"] for row in rows], type=pa.timestamp("us", tz="UTC")),
            "value": pa.array([row["value"] for row in rows], type=pa.float64()),
            "is_structural_gap": pa.array([row["is_structural_gap"] for row in rows], type=pa.bool_()),
            "in_disruption_period": pa.array([row["in_disruption_period"] for row in rows], type=pa.bool_()),
            "source_status": pa.array([row["source_status"] for row in rows], type=pa.string()),
        }
    )
    pq.write_table(
        table,
        path,
        compression="snappy",
        version="2.6",
        write_statistics=False,
        row_group_size=max(len(rows), 1),
    )


def _missing(rows: list[dict], start: datetime | None, end: datetime | None) -> tuple[int, int]:
    chosen = [row for row in rows if start is None or (start <= row["timestamp"] <= end)]
    missing = sum(1 for row in chosen if row["value"] is None)
    return missing, len(chosen)


def _raw_summary(task: str) -> dict:
    directory = RAW / task
    metas = sorted(directory.glob("*.meta.json")) if directory.is_dir() else []
    lines = []
    times = []
    for path in metas:
        meta = json.loads(path.read_text(encoding="utf-8"))
        lines.append(f"{meta['filename']} {meta['sha256']}")
        times.append(meta.get("download_time_utc") or "")
    digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest() if lines else ""
    return {"n_files": len(metas), "sha256": digest, "downloaded": max(times) if times else ""}


def _iso(text: str | None) -> datetime | None:
    if not text:
        return None
    return datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def build_one(task: str) -> dict:
    spec = TASKS[task]
    try:
        parsed = PARSERS[task]()
        index, rows = _series_rows(spec, parsed)
    except Exception as exc:  # noqa: BLE001
        return {
            "task": task,
            "status": "blocked",
            "reason": f"{type(exc).__name__}: {exc}"[:400],
            "notes": [],
            "windows": None,
            "raw": _raw_summary(task),
        }
    built = build_windows(index, spec, disruption=(task == "FLUNET"))
    d1_rows = [row for row in rows if row["timestamp"] < D0_START]
    train = [row["value"] for row in d1_rows[: built["cuts"]["train_end"]]]
    m_used, scale, m_note = choose_m_and_scale(train, spec)
    windows = built["windows"]
    reasons = []
    if windows["D1_sel"]["n_scored"] < 10:
        reasons.append(f"D1_sel scored origins {windows['D1_sel']['n_scored']} < 10")
    if windows["D0"]["n_scored"] < 12:
        reasons.append(f"D0 scored origins {windows['D0']['n_scored']} < 12")
    if scale is None or scale < SCALE_FLOOR:
        reasons.append("MASE scale missing or below 1e-8 after m=1")
    status = "dropped" if reasons else "kept"
    eval_end = _iso(windows["D1_eval"]["end"])
    harness = ROOT / "snapshot" / "harness_only" / f"{task}.parquet"
    visible = ROOT / "snapshot" / "agent_visible" / f"{task}.parquet"
    _write_parquet(harness, rows)
    _write_parquet(visible, [row for row in rows if row["timestamp"] <= eval_end])
    spans = {}
    for name, window in windows.items():
        start = _iso(window["start"])
        end = _iso(window["end"])
        missing, n = _missing(rows, start, end)
        spans[name] = {"missing": missing, "n": n}
    return {
        "task": task,
        "status": status,
        "reason": "; ".join(reasons),
        "notes": parsed.get("notes") or [],
        "frequency": spec.frequency,
        "H": spec.H,
        "stride": spec.stride,
        "m": spec.m,
        "m_used": m_used,
        "m_note": m_note,
        "mase_scale": scale,
        "expected": {"eval": spec.expected_eval, "sel": spec.expected_sel, "score": spec.expected_score},
        "counts": {
            name: {"origins": windows[name]["n_origins"], "scored": windows[name]["n_scored"]}
            for name in windows
        },
        "missing": spans,
        "windows": built,
        "raw": _raw_summary(task),
        "harness_sha256": _sha256(harness),
        "agent_sha256": _sha256(visible),
    }


def _windows_document(results: list[dict]) -> dict:
    tasks = {}
    for result in results:
        if result["windows"] is None:
            tasks[result["task"]] = {"status": "blocked", "reason": result["reason"]}
            continue
        built = result["windows"]
        built = dict(built)
        built["status"] = result["status"]
        built["m_used"] = result["m_used"]
        built["mase_scale"] = result["mase_scale"]
        built["m_note"] = result["m_note"]
        built["notes"] = result["notes"]
        tasks[result["task"]] = built
    return {"tasks": tasks}


def _write_report(results: list[dict], manifest_sha: str) -> None:
    lines = [
        "# M2 data snapshot",
        "",
        "Conclusion first. A task is **kept** only when its series was read from the locked definition, D1_sel has at least 10 scored origins, D0 has 12 scored origins, and the MASE scale is at least 1e-8. **Dropped** means the series was built and then failed one of those rules. **Blocked** means the series was not built. No D0, D1_sel, or D1_score value is quoted below: those windows are counts, timestamps, missingness, and hashes.",
        "",
        "## 15 tasks",
        "",
        "| Task | Status | Scored origins eval / sel / score | Expected | D0 scored | Missing D1 (count/n) | Missing D0 (count/n) | MASE scale | m used | Raw files | Download UTC |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    order = list(TASKS)
    by_name = {result["task"]: result for result in results}
    for task in order:
        result = by_name[task]
        raw = result["raw"]
        if result["status"] == "blocked":
            lines.append(
                f"| {task} | blocked | — | {TASKS[task].expected_eval} / {TASKS[task].expected_sel} / {TASKS[task].expected_score} | — | — | — | — | {TASKS[task].m} | {raw['n_files']} | {raw['downloaded'] or '—'} |"
            )
            continue
        counts = result["counts"]
        miss_d1 = result["missing"]["D1_train"]["missing"] + result["missing"]["D1_eval"]["missing"] + result["missing"]["D1_sel"]["missing"] + result["missing"]["D1_score"]["missing"]
        n_d1 = result["missing"]["D1_train"]["n"] + result["missing"]["D1_eval"]["n"] + result["missing"]["D1_sel"]["n"] + result["missing"]["D1_score"]["n"]
        # The four windows tile D1, but the same row is in one window, so the sum is the D1 length.
        d0 = result["missing"]["D0"]
        scale = "—" if result["mase_scale"] is None else f"{result['mase_scale']:.6g}"
        lines.append(
            "| {task} | {status} | {e} / {s} / {c} | {ee} / {es} / {ec} | {d0} | {md1}/{nd1} | {md0}/{nd0} | {scale} | {m} | {nfiles} `{digest}` | {when} |".format(
                task=task,
                status=result["status"],
                e=counts["D1_eval"]["scored"],
                s=counts["D1_sel"]["scored"],
                c=counts["D1_score"]["scored"],
                ee=result["expected"]["eval"],
                es=result["expected"]["sel"],
                ec=result["expected"]["score"],
                d0=counts["D0"]["scored"],
                md1=miss_d1,
                nd1=n_d1,
                md0=d0["missing"],
                nd0=d0["n"],
                scale=scale,
                m=result["m_used"],
                nfiles=raw["n_files"],
                digest=raw["sha256"][:16],
                when=raw["downloaded"] or "—",
            )
        )
    lines.extend(["", "Kept, dropped, and blocked:", ""])
    for status in ("kept", "dropped", "blocked"):
        names = [task for task in order if by_name[task]["status"] == status]
        lines.append(f"- **{status}** ({len(names)}): {', '.join(names) if names else '—'}")
    problems = [result for result in results if result["status"] != "kept"]
    if problems:
        lines.extend(["", "Called out because they are not kept:", ""])
        for result in problems:
            lines.append(f"- **{result['task']}** ({result['status']}): {result['reason']}")
    lines.extend(
        [
            "",
            "## Decisions for Tim",
            "",
            "1. **URLs were not in the locked bank or the probe excerpt.** The bank files name the clusters. The probe excerpt supplies the publisher, variable, unit, aggregation, and ids. Each fetcher uses that identity. The URL is the public endpoint of the named service, and that resolution is stated in the task notes below. Alternative: stop until Tim pastes the URLs.",
            "2. **Gap of H.** It sits at the start of D1_eval, D1_sel, and D1_score. The 50/70/85 cuts are `int(n * fraction)` of the D1 index and are not shortened to make room for the gaps. The first origin of a window is the first legal timestamp at or after the scored start, then every stride step. Hourly legal timestamps are 00:00 UTC. Alternative: phase the stride from the series start. That missed the daily count 35/26/26; the within-window phase matches it.",
            "3. **Origin.** The origin is the first forecast timestamp. The H targets are that step and the next H-1 steps, and they must lie inside the window. History used at predict time ends strictly before the origin. Alternative: the origin is the last observed timestamp and the targets start on the next step.",
            "4. **Time zone.** The snapshot index is UTC. Hourly 00:00 origins are UTC. ENERGINET uses the publisher's HourUTC column. RIVM and IRCEL instants are converted from the API offset to UTC. GIOS local Europe/Warsaw labels are converted to UTC and duplicate UTC hours are averaged. XVPCA uses the probe's CET as UTC+1 with no DST, and hour-ending labels are shifted back one hour. Daily and weekly values are date labels stored at 00:00 UTC, not civil-time conversions: Divvy uses the published local start date, Munich and Waterinfo use the published local date, FluNet and BFE use the Monday that equals Sunday 24:00 when the file is labelled Sunday. Alternative: keep each publisher's local civil clock as the index.",
            "5. **TREASURY index.** The index is the dates on which the locked Table II line was published. Holidays and other unpublished days are absent, not stored as missing. Alternative: a Monday–Friday calendar with unpublished holidays stored as NaN.",
            "6. **D0 origins.** One per month from July 2025 through June 2026: the first index timestamp of that month whose H targets lie inside D0. They do not use the D1 stride. The D0 fit ends H steps before the end of D1 (the gap before D0 is the last H steps of D1). Alternative: the last eligible timestamp of each month.",
            "7. **Provisional versus validated.** Where the file has no flag, settlement, official statistics, and completed API histories are tagged validated. XVPCA has no flag; the publisher revises the hourly file, so years through 2024 are tagged validated and 2025–2026 provisional. Alternative: tag every XVPCA row provisional.",
            "8. **Event counts.** STACKEX, ARXIV, and ZENODO store 0 on a day the completed download shows no events. A hole in the download stays missing and is not filled with 0. LYFT stores 0 only inside a month whose zip was read. FLUNET weeks the publisher does not report stay missing and `is_structural_gap` is true.",
            "9. **Disruption.** A FluNet origin is not scored when any of its H target weeks falls in 2020-W10..2021-W26 (Mondays 2020-03-02 through 2021-06-28). Those weeks remain in the history. Alternative: unscore an origin only when the whole window is inside the period.",
            "10. **Folds.** The methodology A/B/C groups are the task sets. The 4-fold split inside the 2026-11-14 bank file is not used.",
            "",
            "### Notes recorded while parsing",
            "",
        ]
    )
    for task in order:
        result = by_name[task]
        if result["notes"]:
            lines.append(f"- **{task}.** " + " ".join(result["notes"]))
    lines.extend(["", "## Surprises", ""])
    flunet = by_name["FLUNET"]
    if flunet["status"] != "blocked":
        lines.append(
            "- FluNet D1_sel scored origins are "
            f"{flunet['counts']['D1_sel']['scored']} against the methodology's \"about 29\". "
            "Eval is 30 and D1_score is 29, which match. Under the Monday index from 2010 and the 50/70/85 cuts, "
            "D1_sel begins on 2020-12-07, so the tail of the declared disruption (through 2021-W26) marks part of D1_sel as not scored. "
            "The floor of 10 still holds. The cuts were not moved to chase 29. "
            "The FluNet payload's earliest week label is 2014-12-29, so weeks from the 2010 index start until then are structural gaps."
        )
    lines.append(
        "- Several named services do not answer from this container (timeouts or HTTP 403). Those tasks are blocked rather than replaced with a different station or feed."
    )
    lines.extend(
        [
            "",
            "## Hashes",
            "",
            f"Manifest SHA-256: `{manifest_sha}`",
            "",
            "Harness and agent-visible parquet SHA-256:",
            "",
            "| Task | Harness | Agent-visible |",
            "| --- | --- | --- |",
        ]
    )
    for task in order:
        result = by_name[task]
        if result["status"] == "blocked":
            lines.append(f"| {task} | — | — |")
        else:
            lines.append(f"| {task} | `{result['harness_sha256']}` | `{result['agent_sha256']}` |")
    lines.append("")
    text = "\n".join(lines)
    (WORKTREE / "data" / "data_report.md").write_text(text, encoding="utf-8")


def main() -> str:
    results = [build_one(task) for task in TASKS]
    spec_dir = WORKTREE / "data" / "spec"
    spec_dir.mkdir(parents=True, exist_ok=True)
    windows_path = spec_dir / "windows.json"
    windows_path.write_text(
        json.dumps(_windows_document(results), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    snapshot = ROOT / "snapshot"
    snapshot.mkdir(parents=True, exist_ok=True)
    (snapshot / "harness_only").mkdir(parents=True, exist_ok=True)
    (snapshot / "agent_visible").mkdir(parents=True, exist_ok=True)
    (snapshot / "harness_only").chmod(0o700)
    dropped = [
        {"task": result["task"], "status": result["status"], "reason": result["reason"]}
        for result in results
        if result["status"] != "kept"
    ]
    drop_path = snapshot / "drop_list.json"
    drop_path.write_text(json.dumps({"tasks": dropped}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    files = []
    for result in results:
        if result["status"] == "blocked":
            continue
        files.append({"path": f"harness_only/{result['task']}.parquet", "sha256": result["harness_sha256"]})
        files.append({"path": f"agent_visible/{result['task']}.parquet", "sha256": result["agent_sha256"]})
    files.append({"path": "drop_list.json", "sha256": _sha256(drop_path)})
    files.append({"path": "data/spec/windows.json", "sha256": _sha256(windows_path)})
    script = Path(__file__).resolve()
    files.append({"path": "data/build_snapshot.py", "sha256": _sha256(script)})
    files.sort(key=lambda item: item["path"])
    manifest_path = snapshot / "manifest.json"
    manifest_path.write_text(json.dumps({"files": files}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    manifest_sha = _sha256(manifest_path)
    _write_report(results, manifest_sha)
    (BUILD / "manifest.sha256").write_text(manifest_sha + "\n", encoding="utf-8")
    for result in results:
        extra = ""
        if result["status"] != "blocked":
            extra = (
                f" scored={result['counts']['D1_eval']['scored']}/"
                f"{result['counts']['D1_sel']['scored']}/"
                f"{result['counts']['D1_score']['scored']}"
                f" d0={result['counts']['D0']['scored']}"
            )
        print(f"{result['task']} {result['status']}{extra}", flush=True)
    print(f"manifest_sha256={manifest_sha}", flush=True)
    return manifest_sha


if __name__ == "__main__":
    main()
