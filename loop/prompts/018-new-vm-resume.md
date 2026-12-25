# 018: reference for the NEW Grok machine (Tim, 25 Dec 20:45 Paris: "grok need to retry on another machine")

Tim pastes the coordinator's switch prompt; this file holds the exact details it points to (014 + PR 43). Where the
two differ, Tim's pasted prompt wins. First post from the new machine: "loop 014: new VM".

Times are Paris. The repo is PUBLIC: never put data, scores, hosts, keys or passwords in GitHub files or comments.

## 0. Old machine first
The old machine stops all SSH attempts to the server before the new one makes its first one. If it can still be
reached, it posts on PR 43: "old VM stopped, last attempt HH:MM". The new machine does not wait for that post if
Tim says the old one is off.

## 1. Set up the new machine (no server contact)
- Clone timthib/L0-L1_protocol locally. Fetch `claude/project-thread-ew1bee` (prompts, loop/bin) and
  `grok/m9c-gate` (SERVER_LOG.md, loop/results). Read SERVER_LOG.md from the 25 Dec 20:19 entry on, and loop prompts
  012 step 5, 014 (the RULE FIRST block and the status reads) and this file.
- Check these sha256 locally:
  - loop/bin/fold_tail.py `c29e2db85c32d65eea12fb339bf77454947c49a6d98dec3e8c156da6ae4bb332`
  - loop/bin/redrawn.py `ea209d7e9eecee6a9e0a7c59f8d01b128f3bb6d50d9185f23400beceffdb86c4`
  - loop/bin/d0_checks.sh `a6b61147b819b36d5104a431018190c2610dcbd266833b61e72ef2c211866a4d` (already on the server
    at $R/m12/loop/d0_checks.sh; check that copy's sha256 on the first connection; never replace it).
- Set up the same SSH access to the server as before (the alias `nics`). That part is Tim's and yours; nothing about
  it goes on GitHub.

## 2. Standing rules (unchanged)
- Exactly ONE SSH attempt every 10 min. No retries in between.
- Never `git fetch` on the server. The server repo stays at cc999c2. Scripts go to the server only over ssh stdin.
- Read-only unless a step below says otherwise. Restart nothing, stop nothing, skip nothing, delete nothing. Never
  touch $R/m9-runs, $R/m9b-runs or $R/m11 contents. s014 (pid 549999) and s016 (pid 1275398) run on their own: they
  restart a fold that exits without done.json (D-14), and they make the E<n> copies.
- No sudo. The launch gate is valid until ~19:14 Paris on 26 Dec, so it is not needed again.
- Never print a D0 value. D0 is a manual single start, never inside a script.
- `testphase status` always with `--root $R/m11c --search-root $R/m9c-runs`.

## 3. Every connection (one command block, read-only)
1. The status reads of 014: `testphase status` units_done and complete per fold, `tail -8 $R/m12/loop/s014.out`,
   `tail -3 $R/m12/loop/s016.out`, the last line of `$R/m12/spend_watch.log`, the gw15 line of diag_rate.py.
2. `FOLD=1` and then `FOLD=3` fold_tail.py:
   `ssh nics "FOLD=3 /share/timotheethibault-nfs/miniconda3/envs/arf/bin/python -" < loop/bin/fold_tail.py`
3. redrawn.py, the same way. It lists the re-drawn units (D-14).
4. On the same connection, stream the newest E<n> archive off and check its sha256 (as in the PR 43 comment of
   15:20). Keep it on your machine, never on GitHub.
Post the outputs on PR 43 and in SERVER_LOG.md / loop/results on grok/m9c-gate, as before.

## 4. D0 (012 step 5), only when s014.out shows "ALL THREE FOLDS COMPLETE"
1. `bash $R/m12/loop/d0_checks.sh f8e00ddd3c76b985645f5140b90564dd8575726d486fe95723edf7f2b4479515`. Post its full output.
2. Only if it prints `ALL CHECKS PASS`, the spend is under 1.32 B tokens, AND the time is before 03:00 Paris on
   26 Dec (Tim, 25 Dec 22:17 Paris: "start as soon as the 3 finishes"): start D0 once, exactly as in 012 step 5 (`d0-batch --folds 1,2,3`, plan v3 files, `--root $R/m11c
   --search-root $R/m9c-runs`, LOKY_MAX_CPU_COUNT=4 inline, nohup, output to a log). Post "D0 STARTED HH:MM".
   Never print a D0 value.
3. If it is 03:00 Paris on 26 Dec or later: do NOT start D0. Post "D0 READY, WAITING FOR TIM" and wait for Tim's word on PR 43
   or from Tim directly.
4. If any check fails: start nothing, post the output, and wait.

D0 and the remaining tests run CPU only (methodology D-6). The server's GPUs are not needed.
