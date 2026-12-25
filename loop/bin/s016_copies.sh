#!/bin/bash
# 016: live off-server copies while the search and tests run. Every 30 min it archives every file in m9c-runs, m12
# and m11c (not m11c/analysis_registry) that changed since the D1 copy, into export/E<n>_since_D1.tgz.part_*,
# plus a .sha256 file. Cumulative: each E<n> holds all changes since D1, so the newest one alone is enough.
# Parts are built under a temporary name and renamed only when complete, so a pull never gets a half file.
# It never stops or restarts anything, never deletes, and never touches D1_final.tgz.part_aa (the Mac loop uses its date).
#   setsid nohup bash $R/m12/loop/s016_copies.sh > $R/m12/loop/s016.out 2>&1 < /dev/null &
set -u
R=${R:-/share/timotheethibault-local/l0l1}; X=$R/export; REF=$X/D1_final.tgz.part_aa
log(){ echo "$(date -u +%FT%TZ) $*"; }
umask 077
mkdir $R/m12/loop/016.started || { log "016 already started once; exiting"; exit 1; }
[ -f $REF ] || { log "no $REF: cannot tell what changed since D1; exiting"; exit 1; }
N=$(ls $X 2>/dev/null | sed -n 's/^E\([0-9]*\)_since_D1.*/\1/p' | sort -n | tail -1); N=$(( ${N:-0} + 1 ))
for loop in $(seq 1 96); do   # up to 48 h
  T=$X/.tmp_E$N; mkdir -p $T
  cd $R && find m9c-runs m12 m11c -newer $REF -type f -not -path 'm11c/analysis_registry/*' -not -path 'm12/loop/s016.out' > $T/list 2>/dev/null
  nice -n 10 tar czf - -T $T/list 2>/dev/null | split -b 400M - $T/E${N}_since_D1.tgz.part_
  ( cd $T && sha256sum E${N}_since_D1.tgz.part_* > E${N}_since_D1.sha256 )
  mv $T/E${N}_since_D1.* $X/ && rmdir --ignore-fail-on-non-empty $T 2>/dev/null
  log "E$N ready: $(wc -l < $T/list 2>/dev/null || echo ?) files, $(du -ch $X/E${N}_since_D1.tgz.part_* | tail -1 | cut -f1)"
  N=$((N + 1)); sleep ${TICK:-1800}
done
