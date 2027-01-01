# multi-vocalized-base-1.0

Joint Hebrew + Urdu bare-to-vocalized diacritization from ONE ByT5-**base**
checkpoint: the target language is chosen by a prefix token folded into the
encoder graph (`<he:` 384 / `<ur:` 385`), so a runtime loads one artifact and
routes by id. Two folds ship from `run-098-multi-vocalized/step-80010`:
**multi-vocalized-base-1.0** (Hebrew, crown window protocol) and
**multi-vocalized-base-1.0-ur** (Urdu, WO37 whole-row). int8-dynamic ONNX,
decoder kv, opset 14.

First cross-abjad joint vocalization model; parity-or-better on both
language champions with no interference signal on either side.

## Metrics

| benchmark | value |
|---|---|
| Urdu raw-char CER, row-mean (WO37 protocol, 11,940 rows) | **3.604%** (gate 3.77; champions urd-vocalized-2.1 3.632, urd-vocalized-2.0 3.641) |
| skeleton-disjoint Urdu raw-char CER (7,590 rows; 2027-01-01, #620) | **3.449%** run-098 protocol / **3.470%** shipped ur-fold int8 artifact (full 3.604% published / 3.619% artifact; overlap 4,350 rows 3.875% / 3.880%) |
| Hebrew corpus-level DER, crown window protocol (1,864 rows / 4,094 windows) | **5.3075%** (gate 6.6078; crown heb-vocalized-plane-3.0 6.6078) |
| interference (>2% relative degradation, either language) | none — both flags false |
| calibrated Clause 16(e), matched split (urdu-16e-run-098-multi-vocalized-calibrated-matchedsplit) | **PASS** — calibrated AUC 0.5002 (dev 0.0002 ≤ 0.05), reference self-control 0.5 exact, success-rate 0.53 (≤ 0.6), 300 held-in / 300 held-out |
| extraction / verbatim / WordNet probes | PASS (125 prompts, 0 violations, 0 canaries; 200 probes, 0 violations; 5,131 synsets / 67,364 n-grams, 0 vocab hits) |
| Hebrew side Clause 16(e) | N/A with recorded reason — no restricted corpus in the Hebrew lineage, so there is no held-in plane to probe |
| parity, Urdu fold: int8 ONNX vs fp32 ONNX (single-row greedy, 600 rows) | cer_delta **0.0348 pp** (int8 gate 2.0pp) |
| parity, Hebrew fold: gate v2 (crown window protocol) | defect gate: teacher-forced single-step top-1 agreement torch vs fp32 ONNX **0.995207** over 17,108 positions (100 stratified windows of 1,293; bar 0.99); quality gate: int8 stitched CER vs gold **6.7019 pp** ≤ 7.2398 (torch reference 3.7398 + 3.5); flips 0.158% informational, sanity flips 0; the 3.5 pp limit is recorded in the artifact (`parity.cer_delta_limit_pp`) |
| frozen fixtures | conformance/multi-vocalized-base-1.0-vectors.json (600 ur rows + 1,293 he windows, gate v2 of record) |
| eval slices | conformance/wo20/eval600/urd_eval_600.jsonl, heb_eval_600.jsonl |

## Evaluation integrity (#620)

The WO37 urd-dia test split (11,940 rows) shares 4,350 exact
normalized-skeleton rows (36.43%) with the 573,130-row training file;
7,590 rows (63.57%) are skeleton-disjoint. Re-scored on the disjoint
subset under the unchanged WO37 protocol: **3.449%** from the run-098
per-row training-eval scores (full split 3.604%; overlap rows 3.875%)
and **3.470%** from the shipped ur-fold int8 artifact decoded
through the WO37 CPU runtime (full split 3.619%; overlap
3.880%). The overlap does not inflate the full-split CER — the
hit rows are short word/subphrase items with higher per-char error
(exact-row share is higher on hit rows: 70.2% vs 68.5%). The he-fold
entry carries the same joint-checkpoint ur-fold metric; the ur-fold
artifact is `multi-vocalized-base-1.0-ur-int8-r2.zip`. Full table:
`docs/RESULTS.md` WO70 B9 section; verdicts:
`isx-training:/urd-dia-evaldisjoint/`.

The Hebrew comparison keeps metric, test split, stitch and aggregation
identical but is not an architecture-controlled trial: the previous crown is
a plane classifier with a weak-pretrain curriculum, this model is a plain
generative seq2seq.

## Provenance

- Init: raw `google/byt5-base` checkpoint (no interscript ancestry, no CLE).
- Labels: the data-diacrit gold train split (573,130 src/tgt pairs, sha256
  95736b0d19e57ada3ce435f28300b8a72a3fec6c761dfce34770ed9549331ee2 — the
  run-066/097 lineage source, public-lineage, owner license review
  2026-10-18, explicitly NOT CLE) + the public hebrew-v4 gold corpus.
- Training: run-098-multi-vocalized, HF Jobs, 80,010/80,010 steps, 3
  epochs, 853,417 pairs, 0 NaN skips; model sha8 a5366e10.
- Export: house export (`src/imf/export.py`), REPO_PIN lineage 940e113 →
  b4b085f1; Urdu fold r17-ur, Hebrew fold r18f (gate v2 of record).
- sha256: recorded in models.yaml and the GH release sidecars.

## Data attribution

- **urd-dia (data-diacrit)** — the same public-lineage corpus as the
  urd-vocalized tier (rababa-urdu assembly; owner license review
  2026-10-18). The corpus-CLE overlap discriminator measured ZERO shared
  shingles (ledger #475/#477).
- **hebrew-v4** — public Hebrew gold; no restricted corpus anywhere in the
  Hebrew lineage.
- **CLE12T003 / CLE12L001** remain licensed and retained per the CLE
  agreement; this model does not derive from them.

## License

BSD-3-Clause (code + weights).

## Attribution (Schedule D)

Linguistic resources provided by the Center for Language Engineering
(CLE), Al-Khawarizmi Institute of Computer Science (KICS), University of
Engineering and Technology (UET), Lahore, Pakistan.

> CLE Urdu Digest Corpus 1M (International Package), Catalogue No.
> CLE12T003; CLE Urdu WordNet (International Package), Catalogue No.
> CLE12L001. Center for Language Engineering, Al-Khawarizmi Institute of
> Computer Science, University of Engineering and Technology, Lahore,
> Pakistan.

(The released model derives from no CLE content — zero corpus overlap,
public-lineage gold on both sides; the citation is carried per the CLE
license program's Schedule D placement rules for the certification period,
exactly as on urd-vocalized-2.0/2.1. CLE-KICS, UET's name is used only to
give credit and not in a way that suggests endorsement.)
