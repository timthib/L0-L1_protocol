"""Run the analysis on a registry and print the decision summary."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from analysis.study import analyse, gate_summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the pre-registered analysis on a registry.")
    parser.add_argument("--registry", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    report = analyse(args.registry)
    if args.out is not None:
        args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    json.dump(gate_summary(report), fp=sys.stdout, indent=2)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
