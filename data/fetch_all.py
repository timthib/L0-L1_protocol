"""Download raw files for every series. A failure is recorded and the others continue."""

from __future__ import annotations

import json
import sys
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data.lib.net import BUILD  # noqa: E402
from data.sources import arxiv_src, bfe, energinet, flunet, gios, ircel, lyft, muenchen, rivm, stackex, tor, treasury, waterinfo, xvpca, zenodo  # noqa: E402

JOBS = [
    ("ENERGINET", energinet.fetch),
    ("BFE", bfe.fetch),
    ("IRCEL", ircel.fetch),
    ("RIVM", rivm.fetch),
    ("GIOS", gios.fetch),
    ("XVPCA", xvpca.fetch),
    ("TREASURY", treasury.fetch),
    ("STACKEX", stackex.fetch),
    ("ARXIV", arxiv_src.fetch),
    ("ZENODO", zenodo.fetch),
    ("TOR", tor.fetch),
    ("LYFT", lyft.fetch),
    ("MUENCHEN_RAD", muenchen.fetch),
    ("WATERINFO_VL", waterinfo.fetch),
    ("FLUNET", flunet.fetch),
]


def main() -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    status = {}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(fn): name for name, fn in JOBS}
        for future in as_completed(futures):
            name = futures[future]
            try:
                future.result()
                status[name] = {"ok": True, "error": ""}
                print(f"FETCH OK {name}", flush=True)
            except Exception as exc:  # noqa: BLE001
                status[name] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:500]}
                print(f"FETCH FAIL {name}: {status[name]['error']}", flush=True)
                traceback.print_exc()
    (BUILD / "fetch_status.json").write_text(json.dumps(status, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
