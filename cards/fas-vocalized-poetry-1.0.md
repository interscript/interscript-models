# fas-vocalized-poetry-1.0

Persian poetry-register vocalization (Arab → Arab diacritization) from
ByT5-base, initialized from the `fas-vocalized-base-1.0` crown lineage
and trained on the vocalized Ganjoor poetry corpus (215,067 rows). The
WO17 two-model register line: this specialist ships BESIDE the crown
`fas-vocalized-base-1.0` — the crown stays the general model; per-input
routing is a later owner decision. int8-dynamic ONNX, decoder kv,
opset 14.

## Metrics

| benchmark | value |
|---|---|
| pinned Ganjoor poetry eval, row-mean raw CER (3,497 verses) | **0.148401** (gate ≤ 0.151375; word_acc 0.048041; baseline 0.3367; register-arm 0.1655; run-099 precedent 0.151375) |
| clean docs instrument (7,621 rows), informational | 0.199303 (the crown stays the general model) |
| Ganjoor held-out shard 7 (5,000 rows) | 0.037071 (word_acc 0.4698) |
| parity, int8 ONNX vs fp32 ONNX (single-row greedy, 600 rows) | cer_delta **0.0184 pp** (int8 gate 2.0pp) |
| gate v2 (WO95 precedent; flip gate FAIL root cause) | defect: teacher-forced single-step top-1 agreement torch vs fp32 ONNX **1.0** (0/38,872 positions; bar 0.99); int8 teacher-forced 0.994546 (212/38,872), every flip at margin < p10 (confident flip rate 0.0); quality: int8 CER 15.4767 ≤ 15.4951 + 3.5 (torch ref) |
| frozen fixtures | conformance/fas-vocalized-poetry-1.0-vectors.json (600 rows) |

## Provenance

- Init: `/ckpt/run-078-fas-diac-base/best` (the `fas-vocalized-base-1.0`
  crown lineage).
- Training: `run-101-fas-poetry-specialist` — vocalized Ganjoor poetry
  only (215,067 rows, fas-ganjoor shards 0–6; holdout exclusion 0 rows
  dropped), crown recipe (3 epochs, bs 16×2, MAXLEN 256).
- License: BSD-3-Clause; poetry corpus Ganjoor — CC BY-SA 3.0
  (site-stated) — share-alike: the weights carry the copyleft
  dependency note (the tashkeela lane).
- Record: `docs/RESULTS.md#wo99-fas-vocalized-poetry-10-ship-poetry-register-specialist-beside-the-crown-2026-12-22`
  (interscript-models).
