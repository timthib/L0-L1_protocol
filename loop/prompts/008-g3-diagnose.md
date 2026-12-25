# 008: why is G3 slow? (read-only; do not stop G3)

G3 with 1 thread has run over 40 min on an idle server. Off the server the same command takes about 100 s and writes
about 10,200 files under rehearsal/synthetic (search ~6,000, then m11: scores ~2,850, analysis_registry ~1,060, refs 30,
hw1_registry ~75, fold1-3 ~55 each). Collect, read-only, and post in one comment:
```
S=$R/m11c/rehearsal/synthetic
date; nproc; uptime; free -g | head -2
for d in $S/search $S/m11 $S/m11/scores $S/m11/refs $S/m11/fold1 $S/m11/fold2 $S/m11/fold3 $S/m11/analysis_registry; do echo "$d $(find $d -type f 2>/dev/null | wc -l)"; done
find $S -type f -newermt '-10 minutes' | wc -l
P3=$(pgrep -f 'rehearse-synthetic' | head -1); echo pid $P3
ps -o pid,stat,pcpu,pmem,etime,time,nlwp -p $P3
cat /proc/$P3/status | grep -E 'State|Threads|voluntary'
cat /proc/$P3/io 2>/dev/null
top -b -n1 -o %CPU | head -25
tail -60 $R/m11c/synthetic.stacks
env -i cat /proc/$P3/environ | tr '\0' '\n' | grep -E 'THREADS|PYTHONPATH'
$P -c "import lightgbm, numpy, sklearn; print(lightgbm.__version__, numpy.__version__, sklearn.__version__)"
df -h $R/m11c /share/timotheethibault-nfs | tail -2
```
Then sample twice, 60 s apart: `ps -o pcpu,time,stat -p $P3` and the file count under $S, so the rate is visible.
Do not stop or restart G3. Do not change anything. Post the outputs (counts and system data only), then wait for 009.
