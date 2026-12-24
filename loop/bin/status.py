"""Read-only status of the m9c search and the test phase. Prints counts and names only, never a score."""
import collections, glob, json, os, sys, time

R = "/share/timotheethibault-local/l0l1"
M = R + "/m9c-runs"
G = R + "/m12/launch_gate.log"
T = R + "/m11c"
print("date", time.strftime("%F %T %z"))
st = json.load(open(M + "/status.json"))
by = collections.Counter((s.get("fold"), s.get("state")) for s in st.values())
for f in (1, 2, 3):
    print(f"fold {f}:", {k[1]: v for k, v in sorted(by.items(), key=str) if k[0] == f})
print("not done f1/f2:", sorted(r for r, s in st.items() if s.get("fold") in (1, 2) and s.get("state") != "done"))
print("markers:", [f for f in (1, 2, 3) if os.path.exists(f"{M}/fold_{f}.done")])
l1 = glob.glob(M + "/runs/*/l1/*/*/*.json")
now = time.time()
print("l1_docs", len(l1), "newer_15min", sum(now - os.path.getmtime(p) < 900 for p in l1))
s = os.statvfs(R)
print("disk_avail_G", s.f_bavail * s.f_frsize // 2**30)
if os.path.exists(G):
    last = open(G, errors="replace").read().strip().splitlines()[-1:]
    print("gate_age_h", round((now - os.path.getmtime(G)) / 3600, 2), "last", last)
print("testphase_lock", os.path.exists(T + "/testphase.lock.json"),
      "freezes", sorted(os.path.basename(p) for p in glob.glob(T + "/freeze/*")),
      "fold_done", sorted(p.split("/")[-2] for p in glob.glob(T + "/fold*/done.json")),
      "d0_done", os.path.exists(T + "/d0_batch.done.json"))
