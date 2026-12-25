# fold_rate read-only diagnosis

Times are Paris.

## Run 16:56 Paris
Local fetch of claude/project-thread-ew1bee: e2a83be1ec50778c27dc58d00d221f4b969f0471. Highest prompt 017. No prompt above 017.
fold_rate.py sha256 6457674539a86279dfcf805b63b15c3962f11d2c1aa2173cb473f9a571f14fc0. Hash matched.
One SSH attempt at 16:56:31 Paris. Succeeded. SSH exit 0 at 16:56:40 Paris.
No git fetch on the server. Nothing written on the server. Usual status reads not run. Archive not streamed.
No line omitted. Output has counts, timings, and task names only. No score or D0 value.
```
now 2026-12-25T15:56:38Z  since 2026-12-25T15:27:53Z  (28.8 min)
live testphase run pids: {2275618: 'fold1', 2275624: 'fold2'}
fold1: finished since 2026-12-25T15:27:53Z: 119  (248/h)
   l1_wall_s: median 37.0 p90 183.4 max 375.4
   iterations: median 8 p90 10 max 18
   llm_calls: median 8 p90 12 max 20
   cpu_core_s: median 8.8 p90 125.1 max 237.3
   first finish +6.3 min, last +28.6 min, longest gap 1.5 min
   tasks: {'ARXIV': 3, 'BFE': 4, 'ENERGINET': 5, 'FLUNET': 12, 'GIOS': 6, 'IRCEL': 18, 'LYFT': 16, 'MUENCHEN_RAD': 5, 'RIVM': 17, 'STACKEX': 4, 'TOR': 12, 'TREASURY': 3, 'WATERINFO_VL': 5, 'XVPCA': 6, 'ZENODO': 3}
   work dirs touched in last 10 min: 0
   run1.log error-like lines in last 400: 0
fold2: finished since 2026-12-25T15:27:53Z: 104  (217/h)
   l1_wall_s: median 53.2 p90 160.4 max 329.4
   iterations: median 8 p90 12 max 19
   llm_calls: median 8 p90 14 max 20
   cpu_core_s: median 17.9 p90 89.5 max 410.7
   first finish +4.4 min, last +28.7 min, longest gap 2.3 min
   tasks: {'ARXIV': 7, 'BFE': 6, 'ENERGINET': 6, 'FLUNET': 7, 'GIOS': 9, 'IRCEL': 6, 'LYFT': 6, 'MUENCHEN_RAD': 7, 'RIVM': 6, 'STACKEX': 6, 'TOR': 6, 'TREASURY': 11, 'WATERINFO_VL': 6, 'XVPCA': 6, 'ZENODO': 9}
   work dirs touched in last 10 min: 0
   run2.log error-like lines in last 400: 0
fold3: no units dir
loadavg ['189.56', '186.07', '170.60'] nproc 128
```
Nothing restarted. w_cap not written. w_set not written. No sudo. D0 not started. G7 not run.
