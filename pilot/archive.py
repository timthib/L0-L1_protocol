"""Archive M7 pilot framework trees and a replay manifest before registries are discarded."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from agents.frameworks import directory_hash

ARCHIVE_DIR_NAME = "archive"
MANIFEST_NAME = "manifest.json"


def _parse_run_dir(name: str) -> tuple[str, int] | None:
    if name.startswith("l0-r") and name[4:].isdigit():
        return "l0", int(name[4:])
    if name.startswith("independent-r") and name[13:].isdigit():
        return "independent", int(name[13:])
    return None


def _t_1_from_config(folder: Path) -> int:
    config = folder / "config.yaml"
    if not config.exists():
        return 10
    for line in config.read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("t_1:"):
            try:
                return int(line.split(":", 1)[1].strip())
            except ValueError:
                break
    return 10


def _archive_folder(folder: Path, frameworks_root: Path, m7_root: Path) -> tuple[str, str]:
    fw_hash = directory_hash(folder)
    dest = frameworks_root / fw_hash
    if not dest.exists():
        shutil.copytree(folder, dest)
    return fw_hash, str(dest.relative_to(m7_root))


def archive_completed_runs(
    m7_root: Path,
    l0_runs: list[dict],
    independent_runs: list[dict],
) -> Path:
    """Archive framework trees from finished pilot JSON while run dirs still exist."""
    archive_root = m7_root / ARCHIVE_DIR_NAME
    frameworks_root = archive_root / "frameworks"
    frameworks_root.mkdir(parents=True, exist_ok=True)
    jobs: list[dict] = []
    missing: list[str] = []

    for arm, runs in (("l0", l0_runs), ("independent", independent_runs)):
        for run in runs:
            run_index = int(run["run_index"])
            run_root = m7_root / f"{arm}-r{run_index}"
            fw_parent = run_root / "frameworks"
            for fw in run.get("frameworks") or []:
                name = str(fw.get("name") or "")
                folder = fw_parent / name if name else None
                if folder is None or not folder.is_dir():
                    want = str(fw.get("framework_hash") or "")
                    if fw_parent.is_dir() and want:
                        for cand in fw_parent.iterdir():
                            if cand.is_dir() and directory_hash(cand) == want:
                                folder = cand
                                break
                if folder is None or not folder.is_dir():
                    missing.append(f"{arm}-r{run_index}/{name or fw.get('framework_hash')}")
                    continue
                fw_hash, archive_path = _archive_folder(folder, frameworks_root, m7_root)
                jobs.append(
                    {
                        "arm": arm,
                        "run_index": run_index,
                        "run_id": f"m7-{arm}-r{run_index}",
                        "iteration": int(fw.get("iteration") or 0),
                        "position": int(fw.get("position") or 0),
                        "name": name or folder.name,
                        "framework_hash": fw_hash,
                        "archive_path": archive_path,
                        "t_1": int(fw.get("t_1") or _t_1_from_config(folder)),
                    }
                )

    if missing:
        # Fail loudly: a silently empty archive cost a full pilot re-run in M7.
        raise RuntimeError(
            f"{len(missing)} framework tree(s) missing at archive time, e.g. {missing[:3]}"
        )
    manifest = {"version": 1, "n_jobs": len(jobs), "jobs": jobs}
    archive_root.mkdir(parents=True, exist_ok=True)
    (archive_root / MANIFEST_NAME).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return archive_root


def archive_m7_runs(m7_root: Path) -> Path:
    """Copy every framework directory under l0-r* / independent-r* into archive/ and write manifest.json."""
    archive_root = m7_root / ARCHIVE_DIR_NAME
    frameworks_root = archive_root / "frameworks"
    frameworks_root.mkdir(parents=True, exist_ok=True)

    jobs: list[dict] = []
    state_dir = m7_root / "state"
    state_sources: list[tuple[str, int, list[dict], Path]] = []
    if state_dir.is_dir():
        for sf in sorted(state_dir.glob("*.json")):
            if sf.name.endswith("-partial.json"):
                continue
            data = json.loads(sf.read_text(encoding="utf-8"))
            stem = sf.stem
            if stem.startswith("l0-r") and stem[4:].isdigit():
                arm, run_index = "l0", int(stem[4:])
            elif stem.startswith("independent-r") and stem[13:].isdigit():
                arm, run_index = "independent", int(stem[13:])
            else:
                rid = str(data.get("run_id") or stem)
                if rid.startswith("m7-l0-r"):
                    arm, run_index = "l0", int(rid.split("-r")[-1])
                elif rid.startswith("m7-independent-r"):
                    arm, run_index = "independent", int(rid.split("-r")[-1])
                else:
                    continue
            run_root = m7_root / f"{arm}-r{run_index}"
            state_sources.append(
                (arm, run_index, list(data.get("frameworks") or []), run_root)
            )

    if state_sources:
        for arm, run_index, frameworks, run_root in state_sources:
            fw_parent = run_root / "frameworks"
            for fw in frameworks:
                rel_name = str(fw.get("name") or "")
                folder = fw_parent / rel_name if rel_name else None
                if folder is None or not folder.is_dir():
                    # fallback: match by hash under frameworks/
                    match = None
                    want = str(fw.get("framework_hash") or "")
                    if fw_parent.is_dir() and want:
                        for cand in fw_parent.iterdir():
                            if not cand.is_dir():
                                continue
                            try:
                                if directory_hash(cand) == want:
                                    match = cand
                                    break
                            except OSError:
                                continue
                    folder = match
                if folder is None or not folder.is_dir():
                    continue
                fw_hash, archive_path = _archive_folder(folder, frameworks_root, m7_root)
                jobs.append(
                    {
                        "arm": arm,
                        "run_index": run_index,
                        "run_id": f"m7-{arm}-r{run_index}",
                        "iteration": int(fw.get("iteration") or 0),
                        "position": int(fw.get("position") or 0),
                        "name": str(fw.get("name") or folder.name),
                        "framework_hash": fw_hash,
                        "archive_path": archive_path,
                        "t_1": int(fw.get("t_1") or _t_1_from_config(folder)),
                    }
                )

    if not jobs:
        for child in sorted(m7_root.iterdir()):
            if not child.is_dir() or child.name == ARCHIVE_DIR_NAME:
                continue
            parsed = _parse_run_dir(child.name)
            if parsed is None:
                continue
            arm, run_index = parsed
            fw_parent = child / "frameworks"
            if not fw_parent.is_dir():
                continue
            for folder in sorted(fw_parent.iterdir()):
                if not folder.is_dir() or not (folder / "framework.py").exists():
                    continue
                fw_hash, archive_path = _archive_folder(folder, frameworks_root, m7_root)
                jobs.append(
                    {
                        "arm": arm,
                        "run_index": run_index,
                        "run_id": f"m7-{arm}-r{run_index}",
                        "iteration": 0,
                        "position": 0,
                        "name": folder.name,
                        "framework_hash": fw_hash,
                        "archive_path": archive_path,
                        "t_1": _t_1_from_config(folder),
                    }
                )

    manifest = {
        "version": 1,
        "n_jobs": len(jobs),
        "jobs": jobs,
    }
    manifest_path = archive_root / MANIFEST_NAME
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return archive_root