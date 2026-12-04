# Provenance: job scripts kept verbatim

Exact scripts of record for jobs whose artifacts or verdicts are cited in
`docs/RESULTS.md`. They are preserved as run (no refactor, no cleanup) so a
verdict can be re-traced to the code that produced it. The repo-level
`scripts/wo95_ship_export_hf.py` is the pre-gate-v2 lineage; the shipped
WO95 artifacts come from the two export scripts below.

| script | job | artifacts folder (private bucket `rhtse/jobs-artifacts`) | produced |
|---|---|---|---|
| `wo95/ship_export_r17_ur.py` (sha256 `64320505a4e86068…`) | `wo95-ship-export-r17-ur` `6b0d8ad16c5d61fff191721b` | `20261130T144003-wo95x17ur/` | `multi-vocalized-base-1.0-ur` (ur fold) |
| `wo95/ship_export_r18f.py` (sha256 `384fb9c73bb20185…`) | `wo95-ship-export-r18f` `6b1015e42568543f63dcef43` | `20261202T125802-wo95x18f-v2/` | `multi-vocalized-base-1.0` (he fold), gate v2 |
| `wo95/drift_experiment_exp5.py` (sha256 `6a18f944f286f72a…`) | `wo95-drift-exp5` `6b10ccba2568543f63de6162` | `20261203T015808-wo95-drift5/` | WO95 first-divergence characterization (job log is the record; the result file did not sync off the volume) |
| `ivrb/crossval_job.sh` + `ivrb/crossval_hf.py` | IVRB §9.4 crossval | `ivrb-crossval/` | `crossval-records.json` (7/7 systems, agreement 1.0) |
| `cle/cle_split_by_file.py` | CLE17T015 tagger run-001 `6b1032fc219d723235d4432a` | CLE private area | the pinned by-file split (sha256 asserted before training) |

Each job read its script from its `/data` mount (the artifacts folder above),
so the folder is the primary copy; this directory is the repo mirror. The
`ivrb/` and `cle/` scripts were re-created from the session's tool history
after a scratch wipe; the `wo95/` scripts were copied back from the job
mounts and are byte-exact.
