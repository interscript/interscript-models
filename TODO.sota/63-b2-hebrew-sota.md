# WO63 — B2: Hebrew to external SOTA (DER < 5, int8 < 6)

Status: PLANNED · BLOCKED-OWNER (data-supply asks, drafts in WO43/WO17)
Goal: ReNikud-protocol DER < 5; int8 artifact < 6 (from 8.18).
Method: plane scale-up (large arm) once data lands; learned-IPA v0
feature layer (r30/31 lines); knesset v6 weak-pretrain (Dicta
machine-label provenance per memory); VRR alongside DER.
Acceptance: external protocol numbers, protocol package published (B9).

## Evaluation-integrity note (issue #623, 2027-01-01)

The crown eval split `hebrew-v4/test.jsonl` (1,864 rows) overlaps
`hebrew-v4/train.jsonl` (50,433 rows): 46 exact normalized rows (2.47%),
38 window-hit rows (55 40-char windows); overlap-free subset **1,784
rows** (exact-free 1,818). Clean-subset rows (unchanged protocols;
`docs/RESULTS.md` "WO70 B9 — Hebrew crown eval overlap"): 
`heb-vocalized-plane-3.0` 6.6078 → **6.7185** (clean-exact 6.6362);
`multi-vocalized-base-1.0` he fold 5.3075 → **5.4206** (5.3364);
`heb-vocalized-plane-2.0` 8.18 → **8.3225** (artifact re-measure
8.1966); `heb-vocalized-plane-1.0` 12.48 → **12.5464** (artifact
re-measure 12.4232; gold-window replay 12.6449). The "from 8.18" baseline and the DER < 5 / int8 < 6
goal stay full-split numbers until the owner re-baselines on the clean
subset. The legacy models named in #623 (`heb-vocalized-1.0`, `-1.1`,
`-int8static-1.1`, `heb-vocalized-small-1.0`) are measured on older
splits that overlap hebrew-v4 train much more heavily (5,095-example
split: 1,502 exact = 29.48%; s46 greedy 16.44 → clean-exact 21.21 /
overlap-free 21.45; `nakdimon/test-imf`: 46 exact, overlap-free 1,783).
