# fold_tail read-only diagnosis

Times are Paris.

## Run 19:46 Paris
Local fetch of claude/project-thread-ew1bee: 434805eab2cdacd6fd3b66abe761feb8065e924f. Highest prompt 017. No prompt above 017.
fold_tail.py sha256 19b3f10f8abbe88f213e139d918aaf0e31c78a44ccdcdd1726e0c27a44f980fd. Hash matched.
One SSH attempt at 19:46:49 Paris. Succeeded. SSH exit 0 at 19:47:13 Paris.
No git fetch on the server. Nothing written on the server. Status reads ran first on the same connection. Archive streamed after fold_tail.py.
FOLD=2. Full fold_tail.py output:
```
fold 2: live testphase run pids none
fold 2: 1392 unit docs
fold 2: 3 work dirs without a unit doc
   m9-f2-no_feedback-r5-beta-2-GIOS-s2501: newest file 61.1 min ago, 1 files
   m9-f2-l0-r5-alpha-ENERGINET-s2503: newest file 61.0 min ago, 1 files
   m9-f2-independent-r8-beta-ENERGINET-s2802: newest file 58.3 min ago, 1 files
py-spy not installed or no run pid
loadavg ['73.42', '72.23', '73.30']
```
s014.out at the same check: 2026-12-25T18:39:58Z fold 2 test exited without done.json (exit 1 of 3 allowed); waiting 450s for in-flight L1 jobs to end before resuming: 2.
Nothing restarted. w_cap not written. w_set not written. No sudo. D0 not started. G7 not run.

## Run 19:57 Paris
Local fetch of claude/project-thread-ew1bee: 434805eab2cdacd6fd3b66abe761feb8065e924f. Highest prompt 017. No prompt above 017.
fold_tail.py sha256 19b3f10f8abbe88f213e139d918aaf0e31c78a44ccdcdd1726e0c27a44f980fd. Hash matched.
One SSH attempt at 19:58:00 Paris. Succeeded. SSH exit 0 at 19:58:23 Paris.
No git fetch on the server. Nothing written on the server. Status reads and extra reads ran first on the same connection. Archive streamed after fold_tail.py.
s014.out: 2026-12-25T18:47:28Z fold 2 test started W=11 S=16. No second fold 2 exit in the tail.
FOLD=2 full output:
```
fold 2: live testphase run pids [4031894]
pid 4031894: 9 threads; wchan counts {'do_poll.constprop.0': 1, 'futex_wait_queue_me': 8}
pid 4031894: 2 live descendant processes
   pid 4108256 age 0.4 min scope - module testphase.scorer
   pid 4108259 age 0.4 min scope - module testphase.scorer
fold 2: 1394 unit docs
fold 2: 0 work dirs without a unit doc
py-spy not installed or no run pid
loadavg ['88.81', '89.71', '81.65']
```
FOLD=1 full output:
```
fold 1: live testphase run pids [3493439]
pid 3493439: 37 threads; wchan counts {'0': 1, 'do_poll.constprop.0': 10, 'futex_wait_queue_me': 26}
pid 3493439: 27 live descendant processes
   pid 4093399 age 2.3 min scope - module smoke.agent_entry
   pid 4093404 age 2.3 min scope - module smoke.agent_entry
   pid 4097985 age 1.7 min scope - module smoke.agent_entry
   pid 4097989 age 1.7 min scope - module smoke.agent_entry
   pid 4100133 age 1.4 min scope - module smoke.agent_entry
   pid 4100144 age 1.4 min scope - module smoke.agent_entry
   pid 4100167 age 1.4 min scope - module smoke.agent_entry
   pid 4100172 age 1.4 min scope - module smoke.agent_entry
   pid 4100763 age 1.3 min scope - module smoke.agent_entry
   pid 4100777 age 1.3 min scope - module smoke.agent_entry
   pid 4103251 age 1.0 min scope - module smoke.agent_entry
   pid 4103257 age 1.0 min scope - module smoke.agent_entry
   pid 4103994 age 0.9 min scope - module smoke.agent_entry
   pid 4104020 age 0.9 min scope - module smoke.agent_entry
   pid 4105934 age 0.7 min scope - module smoke.agent_entry
   pid 4105938 age 0.7 min scope - module smoke.agent_entry
   pid 4106989 age 0.6 min scope - module agents.modelproc
   pid 4108142 age 0.5 min scope - module smoke.agent_entry
   pid 4108145 age 0.5 min scope - module smoke.agent_entry
   pid 4111306 age 0.1 min scope - module agents.modelproc
   pid 4111330 age 0.1 min scope - module testphase.scorer
   pid 4111339 age 0.1 min scope - module testphase.scorer
   pid 4111525 age 0.1 min scope - module agents.modelproc
   pid 4111791 age 0.0 min scope - module agents.modelproc
   pid 4111959 age 0.0 min scope - module agents.modelproc
   pid 4111995 age 0.0 min scope - module agents.modelproc
   pid 4112026 age 0.0 min scope - module agents.modelproc
fold 1: 1449 unit docs
fold 1: 20 work dirs without a unit doc
   m9-f1-l0-r8-beta-IRCEL-s1803: newest file 15.5 min ago, 1 files
   m9-f1-independent-r8-robust_ensemble-XVPCA-s1802: newest file 0.7 min ago, 0 files
   m9-f1-independent-r8-robust_ensemble-MUENCHEN_RAD-s1801: newest file 0.2 min ago, 1 files
   m9-f1-independent-r8-robust_ensemble-XVPCA-s1801: newest file 0.1 min ago, 1 files
   m9-f1-independent-r8-robust_ensemble-WATERINFO_VL-s1803: newest file 0.1 min ago, 1 files
   m9-f1-independent-r8-robust_ensemble-WATERINFO_VL-s1802: newest file 0.1 min ago, 1 files
   m9-f1-independent-r8-robust_ensemble-XVPCA-s1803: newest file 0.1 min ago, 1 files
   m9-f1-independent-r8-robust_ensemble-WATERINFO_VL-s1801: newest file 0.0 min ago, 1 files
   m9-f1-independent-r8-robust_ensemble-STACKEX-s1803: newest file 0.0 min ago, 1 files
   m9-f1-independent-r8-robust_ensemble-STACKEX-s1801: newest file -0.0 min ago, 1 files
py-spy not installed or no run pid
loadavg ['88.81', '89.71', '81.65']
```
FOLD=3 full output:
```
fold 3: live testphase run pids [3493479]
pid 3493479: 41 threads; wchan counts {'do_poll.constprop.0': 14, 'futex_wait_queue_me': 27}
pid 3493479: 35 live descendant processes
   pid 4082375 age 3.7 min scope - module smoke.agent_entry
   pid 4082378 age 3.7 min scope - module smoke.agent_entry
   pid 4085225 age 3.3 min scope - module smoke.agent_entry
   pid 4085229 age 3.3 min scope - module smoke.agent_entry
   pid 4086500 age 3.2 min scope - module smoke.agent_entry
   pid 4086506 age 3.2 min scope - module smoke.agent_entry
   pid 4107240 age 0.6 min scope - module smoke.agent_entry
   pid 4107247 age 0.6 min scope - module smoke.agent_entry
   pid 4107671 age 0.5 min scope - module smoke.agent_entry
   pid 4107675 age 0.5 min scope - module smoke.agent_entry
   pid 4108604 age 0.4 min scope - module smoke.agent_entry
   pid 4108606 age 0.4 min scope - module smoke.agent_entry
   pid 4108833 age 0.4 min scope - module smoke.agent_entry
   pid 4108839 age 0.4 min scope - module smoke.agent_entry
   pid 4109570 age 0.3 min scope - module agents.modelproc
   pid 4109755 age 0.3 min scope - module smoke.agent_entry
   pid 4109758 age 0.3 min scope - module smoke.agent_entry
   pid 4109910 age 0.3 min scope - module testphase.scorer
   pid 4109932 age 0.3 min scope - module testphase.scorer
   pid 4110378 age 0.2 min scope - module smoke.agent_entry
   pid 4110384 age 0.2 min scope - module smoke.agent_entry
   pid 4110626 age 0.2 min scope - module smoke.agent_entry
   pid 4110631 age 0.2 min scope - module smoke.agent_entry
   pid 4111049 age 0.1 min scope - module agents.modelproc
   pid 4111205 age 0.1 min scope - module testphase.scorer
   pid 4111210 age 0.1 min scope - module testphase.scorer
   pid 4111653 age 0.1 min scope - module agents.modelproc
   pid 4111847 age 0.0 min scope - module agents.modelproc
   pid 4111895 age 0.0 min scope - module agents.modelproc
   pid 4112015 age 0.0 min scope - module smoke.agent_entry
   pid 4112019 age 0.0 min scope - module smoke.agent_entry
   pid 4112126 age 0.0 min scope - module agents.modelproc
   pid 4112133 age 0.0 min scope - module testphase.scorer
   pid 4112136 age 0.0 min scope - module testphase.scorer
   pid 4112140 age 0.0 min scope - module agents.modelproc
fold 3: 626 unit docs
fold 3: 24 work dirs without a unit doc
   m9-f3-l0-r4-beta-MUENCHEN_RAD-s3403: newest file 0.2 min ago, 0 files
   m9-f3-independent-r3-alpha-GIOS-s3301: newest file 0.2 min ago, 1 files
   m9-f3-independent-r3-alpha-ENERGINET-s3301: newest file 0.1 min ago, 1 files
   m9-f3-l0-r4-beta-BFE-s3401: newest file 0.1 min ago, 1 files
   m9-f3-l0-r4-beta-BFE-s3402: newest file 0.1 min ago, 1 files
   m9-f3-l0-r4-beta-BFE-s3403: newest file 0.1 min ago, 1 files
   m9-f3-l0-r4-beta-STACKEX-s3401: newest file 0.0 min ago, 1 files
   m9-f3-l0-r4-beta-MUENCHEN_RAD-s3402: newest file 0.0 min ago, 1 files
   m9-f3-l0-r4-beta-STACKEX-s3402: newest file 0.0 min ago, 0 files
   m9-f3-l0-r4-beta-MUENCHEN_RAD-s3401: newest file 0.0 min ago, 1 files
py-spy not installed or no run pid
loadavg ['88.81', '89.71', '81.65']
```
Fold 2 has 0 work dirs without a unit doc. Fold 1 printed one work dir whose newest file is 15.5 min ago. fold_tail prints only the newest 10 open dirs, so 10 of fold 1's 20 and 14 of fold 3's 24 were not listed.
Nothing restarted. w_cap not written. w_set not written. No sudo. D0 not started. G7 not run.

## Run 20:08 Paris
Local fetch of claude/project-thread-ew1bee: 4d2f6af2c6ed5f5c1a78e0babbb4ed64453f6ee6. Highest prompt 017. No prompt above 017.
fold_tail.py sha256 c29e2db85c32d65eea12fb339bf77454947c49a6d98dec3e8c156da6ae4bb332. Hash matched.
redrawn.py sha256 ea209d7e9eecee6a9e0a7c59f8d01b128f3bb6d50d9185f23400beceffdb86c4. Hash matched.
One SSH attempt at 20:09:00 Paris. Connection failed: timed out during banner exchange. SSH exit 255. Ended 20:09:20 Paris.
Stopped with no retry. fold_tail.py not run. No fold_tail output.
Nothing restarted. w_cap not written. w_set not written. No sudo. D0 not started. G7 not run.

## Run 20:19 Paris
Local fetch of claude/project-thread-ew1bee: 4d2f6af2c6ed5f5c1a78e0babbb4ed64453f6ee6. Highest prompt 017. No prompt above 017.
fold_tail.py sha256 c29e2db85c32d65eea12fb339bf77454947c49a6d98dec3e8c156da6ae4bb332. Hash matched.
One SSH attempt at 20:19:50 Paris. Succeeded. SSH exit 0 at 20:20:14 Paris.
No git fetch on the server. Nothing written on the server. Status reads ran first. Archive streamed after extra reads.
FOLD=1 full output:
```
fold 1: live testphase run pids [3493439]
pid 3493439: 5 threads; wchan counts {'do_poll.constprop.0': 2, 'futex_wait_queue_me': 3}
pid 3493439: 3 live descendant processes
   pid 5139 age 0.2 min scope - module testphase.scorer
   pid 5141 age 0.2 min scope - module testphase.scorer
   pid 6104 age 0.0 min scope - module nvidia-smi
fold 1: 1458 unit docs
fold 1: 12 work dirs without a unit doc, 12 untouched for over 10 min
   m9-f1-l0-r5-delta-RIVM-s1503: newest file 94.6 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f1-l0-r2-gamma_lightgbm-RIVM-s1201: newest file 94.4 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f1-independent-r5-beta-3-RIVM-s1502: newest file 94.4 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f1-no_feedback-r1-gamma-5-RIVM-s1102: newest file 94.3 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f1-no_feedback-r1-gamma-5-ENERGINET-s1103: newest file 94.2 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f1-l0-r3-alpha-ARXIV-s1301: newest file 94.0 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f1-l0-r7-gamma-2-FLUNET-s1702: newest file 67.3 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f1-l0-r7-gamma-2-IRCEL-s1702: newest file 67.1 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f1-l0-r7-gamma-2-RIVM-s1702: newest file 63.9 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f1-l0-r7-gamma-2-GIOS-s1703: newest file 57.3 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f1-l0-r8-beta-IRCEL-s1803: newest file 37.4 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f1-independent-r8-robust_ensemble-XVPCA-s1802: newest file 16.4 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
me: uid 1455
py-spy not installed or no run pid
loadavg ['86.28', '77.14', '71.73']
```
FOLD=3 full output:
```
fold 3: live testphase run pids [4145077]
pid 4145077: 61 threads; wchan counts {'do_poll.constprop.0': 28, 'futex_wait_queue_me': 33}
pid 4145077: 64 live descendant processes
   pid 427 age 1.1 min scope - module smoke.agent_entry
   pid 443 age 1.1 min scope - module smoke.agent_entry
   pid 840 age 1.0 min scope - module testphase.scorer
   pid 853 age 1.0 min scope - module testphase.scorer
   pid 1329 age 0.9 min scope - module smoke.agent_entry
   pid 1333 age 0.9 min scope - module smoke.agent_entry
   pid 1732 age 0.8 min scope - module smoke.agent_entry
   pid 1735 age 0.8 min scope - module smoke.agent_entry
   pid 2663 age 0.6 min scope - module agents.modelproc
   pid 2673 age 0.6 min scope - module smoke.agent_entry
   pid 2676 age 0.6 min scope - module smoke.agent_entry
   pid 3358 age 0.5 min scope - module smoke.agent_entry
   pid 3361 age 0.5 min scope - module smoke.agent_entry
   pid 3710 age 0.4 min scope - module smoke.agent_entry
   pid 3715 age 0.4 min scope - module smoke.agent_entry
   pid 3725 age 0.4 min scope - module smoke.agent_entry
   pid 3731 age 0.4 min scope - module smoke.agent_entry
   pid 4198 age 0.4 min scope - module agents.modelproc
   pid 4347 age 0.3 min scope - module agents.modelproc
   pid 4452 age 0.3 min scope - module smoke.agent_entry
   pid 4459 age 0.3 min scope - module smoke.agent_entry
   pid 4463 age 0.3 min scope - module smoke.agent_entry
   pid 4464 age 0.3 min scope - module smoke.agent_entry
   pid 4612 age 0.3 min scope - module smoke.agent_entry
   pid 4617 age 0.3 min scope - module smoke.agent_entry
   pid 4680 age 0.3 min scope - module agents.modelproc
   pid 4770 age 0.3 min scope - module testphase.scorer
   pid 4773 age 0.3 min scope - module testphase.scorer
   pid 4852 age 0.2 min scope - module agents.modelproc
   pid 5053 age 0.2 min scope - module testphase.scorer
   pid 5061 age 0.2 min scope - module testphase.scorer
   pid 5134 age 0.2 min scope - module agents.modelproc
   pid 5156 age 0.2 min scope - module testphase.scorer
   pid 5218 age 0.2 min scope - module agents.modelproc
   pid 5237 age 0.2 min scope - module testphase.scorer
   pid 5239 age 0.2 min scope - module smoke.agent_entry
   pid 5247 age 0.2 min scope - module smoke.agent_entry
   pid 5337 age 0.2 min scope - module testphase.scorer
   pid 5339 age 0.2 min scope - module testphase.scorer
   pid 5510 age 0.1 min scope - module testphase.scorer
   pid 5514 age 0.1 min scope - module testphase.scorer
   pid 5664 age 0.1 min scope - module smoke.agent_entry
   pid 5683 age 0.1 min scope - module smoke.agent_entry
   pid 5936 age 0.0 min scope - module agents.modelproc
   pid 6003 age 0.0 min scope - module agents.modelproc
   pid 6004 age 0.0 min scope - module agents.modelproc
   pid 6083 age 0.0 min scope - module sudo
   pid 6084 age 0.0 min scope - module sudo
   pid 6087 age 0.0 min scope - module testphase.scorer
   pid 6089 age 0.0 min scope - module ?
   pid 6095 age 0.0 min scope - module sudo
   pid 6096 age 0.0 min scope - module agents.modelproc
   pid 6101 age 0.0 min scope - module agents.modelproc
   pid 6198 age 0.0 min scope - module agents.modelproc
   pid 4185347 age 2.7 min scope - module smoke.agent_entry
   pid 4185351 age 2.7 min scope - module smoke.agent_entry
   pid 4190177 age 1.8 min scope - module smoke.agent_entry
   pid 4190183 age 1.8 min scope - module smoke.agent_entry
   pid 4191870 age 1.5 min scope - module smoke.agent_entry
   pid 4191892 age 1.5 min scope - module smoke.agent_entry
   pid 4192017 age 1.5 min scope - module smoke.agent_entry
   pid 4192020 age 1.5 min scope - module smoke.agent_entry
   pid 4193541 age 1.2 min scope - module smoke.agent_entry
   pid 4193544 age 1.2 min scope - module smoke.agent_entry
fold 3: 739 unit docs
fold 3: 22 work dirs without a unit doc, 0 untouched for over 10 min
   m9-f3-no_feedback-r1-gamma-2-IRCEL-s3103: newest file 3.0 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f3-no_feedback-r1-gamma-2-RIVM-s3103: newest file 2.9 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f3-no_feedback-r1-gamma-2-GIOS-s3103: newest file 2.7 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f3-no_feedback-r1-gamma-2-RIVM-s3101: newest file 2.7 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f3-no_feedback-r1-gamma-2-IRCEL-s3102: newest file 2.6 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f3-independent-r4-daily_robust_arima-STACKEX-s3402: newest file 0.7 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f3-independent-r4-daily_robust_arima-FLUNET-s3401: newest file 0.4 min ago, 0 files
   m9-f3-independent-r4-daily_robust_arima-FLUNET-s3402: newest file 0.4 min ago, 0 files
   m9-f3-independent-r4-daily_robust_arima-MUENCHEN_RAD-s3401: newest file 0.3 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f3-independent-r4-daily_robust_arima-FLUNET-s3403: newest file 0.3 min ago, 0 files
   m9-f3-independent-r4-daily_robust_arima-XVPCA-s3403: newest file 0.2 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
   m9-f3-independent-r4-daily_robust_arima-STACKEX-s3403: newest file 0.2 min ago, 1 files; progress.json uid 999 mode 0o660 readable_by_me False
me: uid 1455
py-spy not installed or no run pid
loadavg ['86.28', '77.14', '71.73']
```
FOLD=2 full output:
```
fold 2: live testphase run pids none
fold 2: 1395 unit docs
fold 2: 0 work dirs without a unit doc, 0 untouched for over 10 min
me: uid 1455
py-spy not installed or no run pid
loadavg ['86.28', '77.14', '71.73']
```
Nothing restarted. w_cap not written. w_set not written. No sudo. D0 not started. G7 not run.

## Run 20:30 Paris
Local fetch of claude/project-thread-ew1bee: 35a5f074a582d234a2f1878bb41c9ed9d0c0f6c2. Highest prompt 017. No prompt above 017.
fold_tail.py sha256 c29e2db85c32d65eea12fb339bf77454947c49a6d98dec3e8c156da6ae4bb332. Hash matched.
One SSH attempt at 20:30:49 Paris. Connection failed: timed out during banner exchange. SSH exit 255. Ended 20:31:09 Paris.
Stopped with no retry. fold_tail.py not run. No fold_tail output.
Nothing restarted. w_cap not written. w_set not written. No sudo. D0 not started. G7 not run.

## Run 20:41 Paris
Local fetch of claude/project-thread-ew1bee: 35a5f074a582d234a2f1878bb41c9ed9d0c0f6c2. Highest prompt 017. No prompt above 017.
fold_tail.py sha256 c29e2db85c32d65eea12fb339bf77454947c49a6d98dec3e8c156da6ae4bb332. Hash matched.
One SSH attempt at 20:41:37 Paris. Connection failed: timed out during banner exchange. SSH exit 255. Ended 20:41:57 Paris.
Stopped with no retry. fold_tail.py not run. No fold_tail output.
Nothing restarted. w_cap not written. w_set not written. No sudo. D0 not started. G7 not run.
