"""Read-only audit: is any resumed run repeating L1 work?  Usage: python -I docs_audit.py <M> <since: 'YYYY-mm-dd HH:MM' local>
For each fold 1/2 run: state, iterations recorded (itNN.json) and finished (itNN.done.json), T_train docs per iteration
vs expected (frameworks x tasks x seeds), T_eval docs, docs newer than <since>, and docs that belong to NO recorded
framework (REPEAT_SUSPECT; must be 0). Also orphan L0 trees (parked, never scored). Writes nothing."""
import json, os, sys, time, glob
from collections import Counter
M, since = sys.argv[1], sys.argv[2]
t_since = time.mktime(time.strptime(since, "%Y-%m-%d %H:%M"))
status = json.load(open(os.path.join(M, "status.json")))
tot = Counter()
print("run state it_rec it_done train_docs/expected eval_docs new_since suspect orphans tokens_after_last_it")
for rd in sorted(glob.glob(os.path.join(M, "runs", "m9*-f[12]-*"))):
    rid = os.path.basename(rd)
    meta = json.load(open(os.path.join(rd, "run_meta.json")))
    per = len(meta["t_train"]) * len(meta["seeds"])
    known, exp, it_rec, it_done, tokens = {}, 0, 0, 0, None
    for p in sorted(glob.glob(os.path.join(rd, "iterations", "it[0-9][0-9].json"))):
        it_rec += 1
        for f in json.load(open(p))["frameworks"]:
            known[f"{f['framework_hash'][:16]}-{f['name']}"] = 1
            exp += per
    for p in sorted(glob.glob(os.path.join(rd, "iterations", "it[0-9][0-9].done.json"))):
        it_done += 1
        tokens = json.load(open(p))["spend_after"]["tokens"]
    train = glob.glob(os.path.join(rd, "l1", "T_train", "*", "*.json"))
    evald = glob.glob(os.path.join(rd, "l1", "T_eval", "*", "*.json"))
    suspect = sum(1 for p in train + evald if os.path.basename(os.path.dirname(p)) not in known)
    new = sum(1 for p in train + evald if os.path.getmtime(p) >= t_since)
    orph = len(glob.glob(os.path.join(rd, "orphans", "*", "*")))
    st = status.get(rid, {}).get("state", "?")
    print(rid, st, it_rec, it_done, f"{len(train)}/{exp}", len(evald), new, suspect, orph, tokens)
    tot.update(train=len(train), expected=exp, eval=len(evald), new=new, suspect=suspect)
print("TOTAL", dict(tot))
print("REPEAT_SUSPECT", tot["suspect"], "(must be 0); train docs above expected:", max(0, tot["train"] - tot["expected"]))
