---
license: other
license_name: bsd-3-clause-with-data-dependency
license_link: https://github.com/interscript/interscript-models/blob/main/cards/urd-diac-base-1.0.md
language:
  - ur
tags:
  - diacritization
  - byt5
  - imf
  - urdu
metrics:
  - cer
---
# urd-diac-base-1.0

Urdu diacritization, base tier (run-066): byt5-base seq2seq on the
full 573,130-pair urdu-diacrit corpus. IMF v1 **fp16**.

## Metrics (full 11,940-row test split, raw char CER, row-mean)

CER **3.57** (urd-diac-1.0 small tier: 3.77 baseline) — gate PASSED.
Word accuracy 69.8%.

Evaluation-integrity re-evaluation (#620): the WO37 urd-dia test split
(11,940 rows) shares 4,350 exact normalized-skeleton rows (36.43%) with
the 573,130-row training file; 7,590 rows (63.57%) are skeleton-disjoint.
Re-scored on the disjoint subset under the unchanged WO37 protocol
(shipped fp16 artifact, WO37 CPU runtime decode): **3.417%**
(full 11,940-row split 3.562%, reproducing the 3.57 torch gate;
overlap rows 4,350 rows 3.814%). The overlap does not inflate the full-split CER — the
hit rows are short word/subphrase items with higher per-char error (see
`docs/RESULTS.md` WO70 B9 section; verdicts
`isx-training:/urd-dia-evaldisjoint/`).

## Artifact parity (WO51 contract)

Single-row greedy decode, the runtime's actual decode mode: ONNX
artifact CER **3.64** — identical to torch on **500/500 rows**
(agreement 1.0; three-way bf16/fp32/ORT agreement 1.0). Batched
decode without an attention mask is outside the artifact contract
(CONFORMANCE.md).

## Conformance

The shipped runtime reproduces all 12 frozen vectors byte-exactly
(`conformance/urd-diac-base-vectors.json`).

## Data / license

Weights depend on the original training-data license (the urdu-diacrit
corpus; provenance in `corpora/PROVENANCE.md`, owner-approved ship
decision 2026-10-18). Code and weights: BSD-3-Clause.
