"""Stop a uid 999 tree when a cap trips.

The scope is created with systemd-run --user by Tim's user. The process
inside it is uid 999, so os.kill from Tim raises EPERM. Writing cgroup.kill
on that scope also kills a child that has called setpgrp. If the process is
not inside a scope Tim can kill, the recorded pids are killed with
sudo -n kill -KILL. A PermissionError is not swallowed.
"""

from __future__ import annotations

import errno
import subprocess
import time
from pathlib import Path


def cgroup_kill_path(cgroup: str | None) -> Path | None:
    if not cgroup or ".scope" not in cgroup:
        return None
    path = Path("/sys/fs/cgroup") / cgroup.lstrip("/") / "cgroup.kill"
    if not path.exists():
        return None
    return path


def _cgroup_pids(cgroup: str) -> list[int]:
    path = Path("/sys/fs/cgroup") / cgroup.lstrip("/") / "cgroup.procs"
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    return [int(line) for line in text.split() if line]


def _state(pid: int) -> str:
    try:
        text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    except OSError:
        return ""
    end = text.rfind(")")
    parts = text[end + 2 :].split()
    if not parts:
        return ""
    return parts[0]


def _alive(pid: int) -> bool:
    """True when the pid is still running. A zombie is not a live descendant."""
    state = _state(pid)
    if not state or "Z" in state:
        return False
    return Path(f"/proc/{pid}").exists()


def live_descendants(cgroup: str | None, pids: list[int]) -> list[int]:
    """Live pids in the scope, plus any recorded pid that is still running.

    setpgrp does not leave the cgroup and does not change the parent, so both
    the scope list and the recorded pids are checked.
    """
    found: set[int] = set()
    if cgroup:
        found.update(_cgroup_pids(cgroup))
    found.update(int(pid) for pid in pids)
    return sorted(pid for pid in found if _alive(pid))


def kill_tree(cgroup: str | None, pids: list[int]) -> int:
    """Kill the tree and return only after no live descendant remains.

    Raises PermissionError when the kill cannot be written or a descendant
    is still alive after the poll. The caller fails the cap.
    """
    recorded = list(pids)
    if cgroup:
        recorded.extend(_cgroup_pids(cgroup))
    path = cgroup_kill_path(cgroup)
    if path is not None:
        # The scope exists. A failed write fails the cap. Do not fall through.
        try:
            path.write_text("1")
        except PermissionError:
            raise
        except OSError as exc:
            if exc.errno == errno.ENOENT:
                pass
            elif exc.errno in (errno.EPERM, errno.EACCES):
                raise PermissionError(exc.strerror) from exc
            else:
                raise
    else:
        targets = [pid for pid in recorded if _alive(pid)]
        if targets:
            proc = subprocess.run(
                ["sudo", "-n", "kill", "-KILL", *[str(pid) for pid in targets]],
                capture_output=True,
                text=True,
                check=False,
            )
            err = ((proc.stderr or "") + (proc.stdout or "")).strip()
            if proc.returncode != 0 and (
                "password" in err.lower()
                or "not permitted" in err.lower()
                or "operation not permitted" in err.lower()
                or proc.returncode != 0
                and any(_alive(pid) for pid in targets)
            ):
                raise PermissionError(err or "sudo kill failed")
    deadline = time.monotonic() + 2.0
    while True:
        live = live_descendants(cgroup, recorded)
        if not live:
            return 0
        if time.monotonic() >= deadline:
            raise PermissionError(f"{len(live)} descendants still live")
        time.sleep(0.05)
