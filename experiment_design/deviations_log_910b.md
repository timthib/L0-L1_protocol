# Deviations log (post-lock; append-only)

## D1. Secure deletion of sealed-row plaintext (2026-11-14 22:18:12 UTC+8)
- Method: `shred -u -z -n 3` (3 random passes, zero pass, unlink) on ext4 /dev/vdb. Caveat: ext4 journaling and the virtual disk may retain blocks, so shred is best-effort.
- Deleted: /home/box/quarantine_sealed/799914_original.txt, sha256 b100003174494cc6a43e468a31a0781a642e92969dc28acbe89c4317450b2787 (original terminal log containing sealed Helsinki LIDO-TIKU rows). The user holds an off-machine encrypted copy.
- Deleted: /tmp/lido_schema.txt, sha256 5bc84bdb4f9c7060650290fb771f3ae2488df7bbfc9d13dcf72bfb680fc53342 (LIDO-TIKU OpenAPI schema; no observations).
- Kept (date-only metadata, no values): terminals/799914.txt (stripped, ffafb633…6b34), quarantine_sealed/MANIFEST.txt, probe_logs/headroom_v8_A1_access_routes.json, ts_task_bank_v8_A1.md.
- Not on the box: two leaking responses exist only in the agent transcript (platform-side).
- Authorised by the user, 2026-11-14 22:17 UTC+8.
