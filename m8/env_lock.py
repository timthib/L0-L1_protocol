"""Write (or check) the Python environment lock file that the test plan hashes (Q-M8-ENVLOCK).

    python -m m8.env_lock write     # once, on nics, as the harness user; then commit the file
    python -m m8.env_lock check     # before launch: the live environment still matches the file

The lock is `conda list --explicit --md5` of the arf environment (exact package URLs and md5s, which
`conda create --file` can rebuild), followed by `pip list --format=freeze` of the same environment as
`# pip: name==version` comment lines, because `--explicit` leaves pip-installed packages out. Comment
lines keep the file a valid conda explicit spec.

The methodology (rule b of the reproducibility check) pins one environment, hashed with the plan. The
M9 runner copies this file's path and SHA-256 into every saved framework object.
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CONDA = Path("/share/timotheethibault-nfs/miniconda3/bin/conda")
ENV = Path("/share/timotheethibault-nfs/miniconda3/envs/arf")
DEFAULT_OUT = Path("experiment_design/arf_env.lock")  # repo-relative, as the plan names it


class EnvLockError(RuntimeError):
    pass


def _run(argv: list[str]) -> str:
    try:
        out = subprocess.run(argv, capture_output=True, text=True, check=True)
    except FileNotFoundError as exc:
        raise EnvLockError(f"{argv[0]} not found: run this on nics") from exc
    except subprocess.CalledProcessError as exc:
        raise EnvLockError(f"{' '.join(argv[:3])} failed: {exc.stderr.strip()[-300:]}") from exc
    return out.stdout


def lock_text(conda: Path = CONDA, env: Path = ENV) -> str:
    explicit = _run([str(conda), "list", "-p", str(env), "--explicit", "--md5"])
    if "@EXPLICIT" not in explicit:
        raise EnvLockError("conda did not return an explicit spec")
    pip = _run([str(env / "bin" / "python"), "-m", "pip", "list", "--format=freeze",
                "--disable-pip-version-check"])
    pip_lines = sorted(line.strip() for line in pip.splitlines() if line.strip() and not line.startswith("#"))
    body = explicit.rstrip("\n") + "\n# pip list --format=freeze of the same environment:\n"
    body += "".join(f"# pip: {line}\n" for line in pip_lines)
    return body


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write(out: Path, text: str) -> str:
    """Write once. An existing file with other content is refused: the plan may already name it."""
    if out.exists():
        old = out.read_text(encoding="utf-8")
        if old != text:
            raise EnvLockError(f"{out} exists with other content; the environment changed since it was "
                               "written. Investigate before hashing; do not overwrite silently.")
        return sha256(old)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return sha256(text)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Write or check the arf environment lock file.")
    p.add_argument("command", choices=("write", "check"))
    p.add_argument("--out", type=Path, default=DEFAULT_OUT, help="repo-relative path (default %(default)s)")
    p.add_argument("--conda", type=Path, default=CONDA)
    p.add_argument("--env", type=Path, default=ENV)
    args = p.parse_args(argv)
    out = args.out if args.out.is_absolute() else REPO / args.out
    try:
        text = lock_text(args.conda, args.env)
        if args.command == "write":
            digest = write(out, text)
        else:
            if not out.is_file():
                raise EnvLockError(f"no lock file at {out}")
            digest = sha256(out.read_text(encoding="utf-8"))
            if digest != sha256(text):
                raise EnvLockError("the live arf environment differs from the lock file")
    except EnvLockError as exc:
        print(f"env_lock {args.command} refused: {exc}", file=sys.stderr)
        return 2
    print(f"{args.out}  sha256 {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
