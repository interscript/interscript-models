
## API-route verdict (2026-10-15): all three API routes exhausted

he-wiki allpages-extracts: 1,244 pairs (thin). he-wikisource
categorymembers-extracts: 0 paragraphs (TextExtracts returns empty
with the categorymembers generator on Wikisource — confirmed twice).
The remaining viable route: **Wikisource database dumps**
(dumps.wikimedia.org, raw wikitext preserves niqqud inline, CC
BY-SA) — parse markup offline, no API rate limits. Next-session
item; the fine-tune trainer is ready and waiting on this supply.

## Dump probe (2027-01-01): 469,816-row candidate corpus staged; CC BY-SA owner gate

The dump route WORKS. Dump `hewikisource-20261201-pages-articles.xml.bz2`
(470,131,076 B; sha1 `eba4d4c3…`/sha256 `1ecea077…`/md5 `7c002db7…`;
CC BY-SA 4.0, site `rightsinfo`) streamed in-job (no local data) on
cpu-upgrade. Miner: `scripts/mine_heb_wikisource_dump.py` (probe + mine
modes; tests `tests/test_mine_heb_wikisource_dump.py`, 22 synthetic
tests).

- Thresholds (calibrated on the crown test: density min 0.4783 / p5
  0.5833 / median 0.6765 → 0.55 sits below p5; the WO48 draft's 0.85
  would keep only 4/1,864 rows): sentence unit, Hebrew letters >= 20,
  voc_frac >= 0.55 (share of Hebrew letters carrying >= 1 niqqud mark),
  Hebrew-letter share (excluding combining marks) >= 0.5. Cantillation
  U+0591–U+05AF dropped from targets; `src` = crown skeleton strip
  (18-char HEB_MARKS incl. maqaf; qamats qatan kept).
- Yield: 1,639,737 pages seen · 1,540,914 ns0 · 1,296,745 redirects ·
  28,185 pointed pages cleaned → 3,108,414 sentences → **469,816 kept
  rows / 30,053,872 letters** (avg 64.0 letters/row; 12,694 pages;
  900,408 cantillation marks stripped). Sweep (probe): (20, 0.55) raw
  592,889 / unique 481,810; (8, 0.55) unique 650,229; (40, 0.55) unique
  244,273; (20, 0.7) unique 154,500; (20, 0.85) unique 1,197.
- Dedupe: exact 71,951 + near 36,743 dropped (meteg-insensitive near
  key collapses /ניקוד vs /טעמים subpages). Contamination: 13+16 exact
  and 960+1,482 window (40-char, stride 20, visible input) drops — merged
  index 3,604 exact keys / 13,753 windows from hebrew-v4/test.jsonl
  (1,864 rows) + pinned Nakdimon gold (110 docs; commit 66ec5b6; MIT) —
  1,498 rows, 0.26% of threshold-passing candidates.
- Artifact: `hf://buckets/Interscript/isx-training/heb-wikisource-mined/`
  — 8 shards × 58,727 rows (244,471,465 B), `manifest.json` sha256
  `6d8f3c4697cc5c5662154cf00140a601e7712e19a29c61ce17b33484b80a3a7a`,
  `SHA256SUMS.txt` sha256 `a7f42390…`, `DONE`; `probe/probe.json`
  sha256 `b6ab06f8…` + 60-row reservoir `sample.jsonl` sha256 `79571fb6…`.
  Verify job re-hashed every file from the bucket: 9/9 OK, 469,816 rows,
  0 bad rows. Rows carry `src, tgt, title, pageid, revid` (per-row
  attribution). Jobs: probe `rhtse/6b372c9196fdc27e8a6586a8`, mine
  `rhtse/6b37306c8ed4b5948fa2afbd`, verify `rhtse/6b3733d88ed4b5948fa2b3e3`
  (first diagnostic probe `rhtse/6b3727e98ed4b5948fa2a703`).

**Gate (owner sign-off required; NO training run, nothing published).**
1. Licence: CC BY-SA 4.0 — share-alike/copyleft question for weights
   trained on the corpus (same line as the WO94 Ganjoor record) and
   whether he-wikisource gold supplements the crown lineage
   (hebrew-v4 is LicenseRef-mixed-internal, owner-approved 2026-11-21);
   attribution = per-row title + pageid + revid (page history) + card.
2. GPU for the fine-tune (~8–14 GPU-h per WO48) and the WO48 quality
   gate: nikud DER <= 8.18 on the crown benchmark AND g2p-chain nCER
   < 0.2393.
No `corpora/*.yaml` entry yet — register only after the owner's licence
decision. `docs/RESULTS.md` "WO48b — he-wikisource dump mining probe".

## Crown training on he-wikisource-mined — owner go (2027-01-01) — PRE-REGISTRATION (before dispatch)

Owner approval (issue #642, 2027-01-01, "approve all"): CC BY-SA 4.0
share-alike/attribution consequences for training weights on this corpus
accepted (attribution = per-row title + pageid + revid via page history
+ dataset card; derived weights carry the copyleft dependency note — the
WO94 Ganjoor/tashkeela lane), and ~8–14 GPU-h approved for the crown
fine-tune and the WO48 gates. Corpus registered:
`corpora/heb-wikisource-mined.yaml` (sha-pinned; `CC-BY-SA-4.0` +
`license_review` owner-approved record). No release/tag/version —
publication is owner-held.

Pre-registration (fixed before any training dispatch; trainer
`interscript-train` `train_hebrew_wikisource_sft_hf.py`; run
`run-102-heb-wikisource-sft`):

- **Init:** `/ckpt/run-094-heb-gold-sft/best/model.pt` — the crown
  `heb-vocalized-plane-3.0` torch source. Inventory inherited
  byte-identical from run-093 (`labels.sha` `edd595d96d09`, 180 classes;
  no vocabulary change).
- **Data:** combined gold = `heb-wikisource-mined` (469,816 rows, 8
  shards, manifest sha256 `6d8f3c46…`, SHA256SUMS sha256 `a7f42390…`) +
  `hebrew-v4` train (50,433 rows, sha256 `3b71166c…`) — the
  register-forgetting replay guard of the WO48 recipe. Combined target
  list shuffled (seed 42); last 2,000 held out for loss-only val (crown
  pattern); 4 epochs over the rest. Rows dropped in-job (counted): the
  1450-byte cap, and mined units whose target carries a nikud cluster
  outside the inherited 180-class inventory (dropped — never mapped to a
  wrong label).
- **Recipe (crown gold recipe verbatim):** ByT5-base, AdamW lr 1e-4,
  wd 0.01, cosine, warmup 500, clip 1.0, bf16 autocast + fp32 CE,
  micro-bs 8 × accum 2, K=3 mask-predict, 1400-byte units.
- **In-job integrity (preflight; standalone CPU job
  `6b3743e18ed4b5948fa2c648`, pre-dispatch `preflight.json` sha256
  `17fd8b6e…`; the run-dir file is rewritten by each job's preflight —
  final eval-window copy sha256 `16c0c672…`):**
  pins verified — crown train/test sha256, corpus manifest + SHA256SUMS
  + 8/8 shard sha256, gt.tsv sha256 `b7cd3db9…`, inventory digest, code
  module pins (`nikud_ipa.py` `17a1d9b4…`, `hebrew_stress.py`
  `1abb12be…`, `heb_g2p_bench.py` `08ba846e…`, `nakdimon.py`
  `320590f8…`). Held-out contamination checks KEPT and empty: merged
  visible-input index of `hebrew-v4/test.jsonl` (1,863 exact keys /
  8,246 windows) + pinned Nakdimon gold (110 docs / 11 sources, commit
  `66ec5b6`, MIT, manifest `b2219703…`; 1,741 keys / 5,507 windows) =
  3,604 exact keys / 13,753 windows (the WO48b record); 0 exact + 0
  window hits among the 469,816 mined rows (post-drop residual 0).
  Pre-dispatch audit: 439,737 mined units kept (5,203 dropped 1450-byte
  cap; 24,876 dropped unknown-class; 72 exact-src overlaps with
  hebrew-v4 train recorded informational, not dropped); hebrew-v4 50,303
  gold units; combined 490,040 → train 488,040 (val 2,000); 30,502
  steps/epoch, **122,008 steps over 4 epochs** (~8–12 GPU-h).
- **Gate (owner-approved in #642; unmodified protocols, single-row
  greedy):**
  1. Crown protocol on `hebrew-v4/test.jsonl` (1,864 rows; greedy K=3
     mask-predict, 1400-byte gold windows, original-separator stitching,
     `seq2seq_der` — the run-094 eval of record): **DER ≤ 8.18%**.
  2. phonikud/heb-g2p-benchmark (250 sentences, gt.tsv sha256
     `b7cd3db9…`; WO05/WO07 scoring): plane → `nikud_to_ipa(stress=True)`
     (interscript-py origin/main modules) → benchmark adapter
     (chi/ts/e) → **CER < 0.2393** (the WO05 documented chain baseline).
  Reported alongside (informational): the chain without the stress
  layer, and the init checkpoint (run-094 best) through the identical
  torch chain as control; current crown reference is plane-3.0 DER
  6.6078 / chain 0.1073 (stress) / 0.1950 (no stress).
- **Verdict / disposition:** PASS = both gates pass → stage candidate
  export/conformance only (no release/tag/version — owner-stated later).
  FAIL → recorded negative, crown stays shipped. Kill: non-finite loss
  > 50 skips → ABORT.
- **Execution:** HF Jobs a100-large, detached, `--timeout 4h` windows;
  step-5000 full checkpoints (rolling keep-2) + epoch checkpoints +
  exact-step pause checkpoint; graceful pause at `HEB_TIME_BUDGET_S`
  12600 s (3.5 h) per window; resume from the latest step checkpoint
  until 122,008 steps, then the in-job eval. Artifacts:
  `isx-training:/run-102-heb-wikisource-sft/` (`preflight.json`,
  `inventory.json`, `step-*`/`epoch-*`/`best/`, `verdict.json`,
  `provenance.json`, `EVAL_DONE`).


## Result (2027-01-01): WO48 gate PASSED — crown DER 6.1214% (−0.49pp vs plane-3.0), chain CER 0.1078; candidate STAGED (no release)

`run-102-heb-wikisource-sft` (HF Jobs a100-large; trainer
`interscript-train` `train_hebrew_wikisource_sft_hf.py`, PR #158 +
eval-path fix PR #160; export job `wo48c_export_rc_hf.py`, PR #161):

- **Gate PASS:** crown-protocol DER **6.1214%** (gate ≤ 8.18; crown
  `heb-vocalized-plane-3.0` 6.6078 → **−0.4864pp**) AND phonikud
  heb-g2p-benchmark chain CER **0.1078** (gate < 0.2393; plane-3.0
  0.1073; no-stress chain CER 0.1942 vs WO05 baseline 0.2393, plane-3.0
  0.1950; WER 0.4525). Init-model control through the identical torch
  harness: CER 0.1073 (stress) / 0.1952 (no stress) — reproduces the
  WO07 plane-3.0 shipped-artifact rows (0.1073 / 0.1950).
- **Preflight (all windows):** pins OK; held-out contamination checks
  **empty** (merged index 3,604 exact keys / 13,753 windows = the WO48b
  record; 0 exact + 0 window hits among 469,816 mined rows). Unit funnel:
  439,737 mined units kept (5,203 dropped 1450-byte cap; 24,876 dropped
  unknown-class) + 50,303 hebrew-v4 gold units = 490,040 → train 488,040
  (val 2,000); 122,008 steps over 4 epochs; ~10.9 GPU-h total.
- **Candidate staged (RC lane `heb-vocalized-plane-wo48c`):** export
  job `6b37cb1596fdc27e8a668c60` (2,166 s) — int8-dynamic parity PASS
  (DER delta **+0.0197pp** ≤ 0.25pp on 600 samples; CER delta 0.3201pp,
  170/600 flips informational); int8-static FAIL (+0.5658pp, not staged).
  Zip `heb-vocalized-plane-wo48c-int8dynamic.zip` sha256
  `7c3cd5cd963150aa41cea456b7f54b3de01ddcb678c3d852957498d02eb8a2ae`
  (416,041,372 B); artifact-level unmodified `heb_g2p_bench.py` CER
  **0.1079** (`--stress`) / 0.1945 (no stress). Golden committed
  (`golden/heb-vocalized-plane-wo48c-int8dynamic-golden.jsonl`),
  `conformance/wo48c/manifest.json`, RC artifacts
  `isx-training:/wo48c-rc/` + SHA256SUMS.
- **NO release/tag/version** — publish boundary closed; owner decisions:
  ship version + release, CC BY-SA 4.0 share-alike dependency note on the
  card (attribution he.wikisource.org snapshot 2026-12-01, per-row
  title+pageid+revid), crown supersession.
- **Provenance:** jobs `6b3743e18ed4b5948fa2c648` (preflight CPU),
  `6b37448b8ed4b5948fa2c713` (w1, steps 0→46,548),
  `6b37767f8ed4b5948fa30094` (w2, →93,069),
  `6b37a88696fdc27e8a662c56` (w3, →122,008; post-training metadata
  KeyError after the final checkpoint — state intact),
  `6b37c96396fdc27e8a6688dd` (eval-only resume, 360 s),
  `6b37cb1596fdc27e8a668c60` (export); run-dir `verdict.json` sha256
  `95d9429a…`, `provenance.json` sha256 `b825678c…`; `wo48c-rc/verdict.json`
  sha256 `7a00880f…`, `parity-report.json` sha256 `91469d16…`;
  `docs/RESULTS.md` "WO48c — crown gold SFT on he-wikisource-mined +
  hebrew-v4 replay".
