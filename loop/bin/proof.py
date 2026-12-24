"""Proof that a resume redoes no saved L1 work.
snap: record every readable L1 doc and its mtime.  prove: MISSING and CHANGED must both be 0."""
import glob, json, os, sys

mode, root, snap = sys.argv[1:4]
if mode == "snap":
    files, bad = {}, 0
    for p in glob.glob(root + "/runs/*/l1/*/*/*.json"):
        try:
            json.load(open(p, encoding="utf-8")); files[p] = os.path.getmtime(p)
        except Exception:
            bad += 1
    json.dump(files, open(snap, "w"))
    print("SNAP", len(files), "UNREADABLE", bad)
    sys.exit(1 if bad else 0)
before = json.load(open(snap))
missing = sum(not os.path.exists(p) for p in before)
changed = sum(os.path.exists(p) and os.path.getmtime(p) != m for p, m in before.items())
now = len(glob.glob(root + "/runs/*/l1/*/*/*.json"))
print("CHECKED", len(before), "MISSING", missing, "CHANGED", changed, "NEW", now - len(before) + missing)
sys.exit(0 if missing == 0 and changed == 0 else 1)
