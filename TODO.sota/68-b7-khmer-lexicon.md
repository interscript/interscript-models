# WO68 — B7: Khmer — Chuon Nath lexicon conditioning (CER < 15)

Status: IN_PROGRESS — 2027-01-01 MekongPhon round (owner-approved,
#579): seed lexicon ingested, retrain run-091-khm-mekong done — gate
FAILED (dev CER 24.25 vs <15; `<ipa>` arm 10.79 → 8.43); the
unchanged 997 dev `<latn>` targets are upstream-corrupted (implied
floor 0.18–0.21), so the next lever is a cleaned latn corpus — see
"B7 MekongPhon round" and "Outcome" below. —
Chuon Nath reading arm TRAINED (2026-10-22,
run-080-khm-lex-2): ByT5-small on 2,935 gold pairs -> dev CER 15.02%
(326 held-out dictionary rows, 8 epochs, descending to the end).
Caveats: dictionary-internal dev (memorization scale), NOT novel-word
performance; SBBIC's 72,048 staged rows are word-only (ipa: null) —
**the open Khmer phoneme supply is exhausted at ~3.3k gold pairs**
(ipa_dic.txt 3,286 lines = the whole local source). The CER < 15
khm-latn target therefore runs through (a) the khm-latn lineage
recovery (Khmer->Latin pairs, different and larger supply) or (b)
owner-gated licensing (SEAlang / full Chuon Nath IPA). GPU finding:
ByT5-small + 2.9k pairs trains to sub-16% in ~7 min — the learner is
never the bottleneck here.
Phase 1 DONE: khm-dict corpus built + pinned (corpora/khm-dict.yaml) —
3,261 gold Chuon-Nath (word→IPA) pairs, 326-row holdout, 72,048 SBBIC
vocab rows; staged at bucket Interscript/isx-training/run-080-khm-lexicon
(size-verified). License LGPL-2.1 recorded; owner note on
LGPL-for-data semantics. NEXT: hit-rate vs the khm-latn eval set (in
the phase-2 job, which mounts it), lexicon-conditioned ByT5 fallback
training, three-way probe.
Goal: khm-latn 27.4 → CER < 15 with hit-rate reported.
Method: build the Chuon Nath-conditioned dataset (headword→reading
pairs, syllabification-aware); lexicon-conditioned ByT5 (retrieval or
prefix conditioning); fp16 zip hygiene (khm fp32 corruption lesson);
conformance fixtures for the new artifact.
Acceptance: gates green; hit-rate + CER on held-out; release via the
strict publish path.


## Lineage recovery (2026-10-25)

khm-latn-1.0 traces to the **secryst project**
(`~/src/interscript/secryst`; README documents
`scripts/export_onnx_byt5.py <hf_checkpoint_dir> khm-latn-byt5.zip`).
The training corpus is re-derivable from the secryst repo's data
pipeline + khmer-dict-spice — the recovery question is now concrete:
pin the exact secryst-era corpus files, run them through
corpora/khm-latn.yaml provenance, and the retrain is unblocked.


## Lineage sources pinned precisely (2026-10-29)

- **khm-latn lineage** (the 27.4 CER model): trains on
  `secryst/data-khmer-translit` — 17,911 word pairs in two parallel CSVs
  (data_kh.csv, data_rom.csv), fetched by the secryst-era
  train_khmer_byt5.py from **raw.githubusercontent (a data-law violation to
  retire)**. The repo carries **no license file** (default copyright) — but
  it is the predecessor project's own repository, so the fix is the owner
  adding a license to it (or blessing the migration of the CSVs into our
  GitHub Releases channel under a license the owner names). No third-party
  negotiation involved.
- **khmer-dict-spice** (local clone confirmed): the DICT/IPA line, NOT the
  latn pairs — ipa_dic.txt (3,286 gold pairs, the exhausted open supply),
  SBBICkm_KH.txt (72,048 words), kh_dictionary.{csv,sqlite},
  trained_chuon_small.txt (a frequency list). LGPL-2.1, already recorded.
- Consequence: **the CER < 15 recovery path needs NO third-party license.**
  The single owner decision is the secryst data repo's license. The
  SEAlang / full Chuon Nath licensing only gates expansion beyond the
  17,911 pairs + 3,286 gold pairs.
- Recovery plan once the license lands: re-release the two CSVs as a pinned
  GitHub Release artifact with sha256 + provenance YAML (retiring the
  raw.githubusercontent fetch), port the Modal training script to HF Jobs
  (--detach, >=4h, step ckpts), retrain ByT5, eval against khm-latn-1.0's
  27.4 CER on the same protocol, ship via the strict publish path if better.


## Lineage recovery VERIFIED by reproduction (2026-10-29)

run-081-khm-latn-recovery (HF job rhtse/6ae32d5e3fb22a235dd5896f, seed 42,
legacy recipe; first attempt CANCELED externally at epoch 4, attempt 2 of 3
completed): held-out 5% test split, 895 rows —

- greedy: EM 58.21%, CER 28.13%
- beam4: EM 58.44%, **CER 27.49%**

Against khm-latn-1.0's 27.42 CER this is reproduction within noise: the
secryst/data-khmer-translit corpus is confirmed as the khm-latn training
lineage, and the provenance pin in corpora/khm-latn.yaml is now verified by
reproduction (the strongest evidence class). Best checkpoint:
bucket Interscript/isx-training/khmer-translit/run-081-recovery/best.

Consequence for the target: recovery is closed, but reproduction at ~27.5
also confirms the corpus ceiling — **CER < 15 requires data expansion**, so
the owner's licensing decision (SEAlang / full Chuon Nath IPA, or a blessed
corpus-release license opening other sources) is now THE B7 blocker.


## Data expansion attempt 1: Wiktionary/kaikki (2026-10-29, launched)

The owner reports SEAlang / full Chuon Nath IPA are not findable/obtainable.
Alternative license-clear expansion paths identified, attempt 1 launched:

- **kaikki/Wiktionary Khmer** (CC BY-SA 4.0, the tha-lexicon-kaikki-1.0
  precedent): the dump exists at
  kaikki.org/dictionary/Khmer/kaikki.org-dictionary-Khmer.jsonl. Job
  run-082-khm-wikt-expansion extracts word->IPA and word->romanization
  pairs for Khmer-script headwords.
- **Self-training expansion** (attempt 2, designed): khm-phonemic-1.0
  (24.5 CER) labels the 72,048 SBBIC words (license-clear, in
  khmer-dict-spice) -> confidence-filtered gold expansion. Caution: the
  noisy-student negative (WO64) was correlated-teacher Arabic — the Khmer
  regime (tiny gold, huge unlabeled) is the case self-training is for;
  confidence filtering + held-out VRR-style validation mandatory.
- FLEURS-Khmer alignment (heavier, parked).

The expansion path makes CER < 15 reachable WITHOUT SEAlang/Chuon Nath.


## Attempt 2 launched: self-training on the license-clear SBBIC list (2026-10-29)

khm-phonemic-1.0 (our shipped 24.5-CER model — not an LLM; the LLM-teacher
law is not implicated) labels the 75,039-word SBBIC list (LGPL-2.1, in
khmer-dict-spice, staged to the training bucket) with IPA readings plus mean
token log-prob confidence (run-082b-khm-sbbic-label, HF job
rhtse/6ae33c0441e90535df78b820). Stage B filters hard on confidence and
retrains; the Khmer regime (tiny gold, huge unlabeled) is the case weak
supervision exists for, with held-out validation mandatory against the WO64
correlated-teacher negative. This path makes CER < 15 reachable without
SEAlang / Chuon Nath.


### Expansion attempt 2 — stage A done, stage B negative (mis-design), B2 in flight (2026-10-30)

SBBIC 75,039-word list labeled with the shipped khm-phonemic-1.0 teacher
(house runtime, checkpointed rotating parts): **73,954 labels** persisted
(bucket khmer-expansion/sbbic-labeled.jsonl, 4.56 MB; 10,046 resume dupes
dropped; 1,038 unique words dropped by the labeler's empty-output guard —
words where the teacher emits nothing; 1.4%, acceptable).

**Stage B NEGATIVE — an artifact of target-convention mismatch** (my
script bug, recorded so it is never re-read as evidence): it trained on
the teacher's Latin romanizations (SBBIC weak labels) but evaluated
against the Chuon Nath IPA holdout. CER 0.735 / EM 0 vs the 0.245
reference measures the Latin-vs-IPA convention gap, not expansion value.
NO_BETTER_THAN_TEACHER from that run carries no information.

**Stage B2 (corrected, running as run-082d-khm-expansion2)**: matched
surface — SBBIC weak Latin labels + the translit corpus train anchor
(exact run-081 protocol: sorted pairs, seed-42 shuffle, 5/5/90), with
translit words dropped from the weak set (contamination control). The
teacher is scored on the IDENTICAL 895-row translit test split in-job
(house runtime on the shipped artifact), so the verdict is
student-vs-teacher on the same rows and surface. Gate: student CER <
teacher CER on that split -> EXPANSION_PAYS. Note the translit test's
anchor CER band is ~27.4 (run-081 reproduction); the teacher's own CER
on the same rows is the number that matters.


**Stage B2 VERDICT: EXPANSION_PAYS** (2026-10-30, run-082d). Matched-surface
result on the translit romanization test split (895 rows, exact run-081
protocol): student CER 40.25% / EM 52.4% vs the phonemic teacher
(khm-phonemic-1.0, same rows in-job) 47.15% / EM 44.6% — the 57K SBBIC
weak labels + 16K translit anchor beat the teacher by 6.9 CER points on
its own surface. Caveat carried forward: this compares against the
PHONEMIC teacher; the khm-latn lineage's own band is 27.4, and the
translit-surface score of a convention-blended model is not a lineage
benchmark.

Attempt 3 (running): the convention-correct experiment — SBBIC labeled
with the SHIPPED khm-latn-1.0 artifact (run-082e-khm-latn-label, 24
CPU processes on a100-large, rotating parts, sha256-verified Release
fetch; plain decoders are batch=1-traced but words are tiny) -> weak
labels in the translit convention -> train byt5-small (weak + translit
train anchor, exact run-081 split) -> gate: student CER < teacher CER
on the identical 895 test rows (the lineage comparison vs 27.4).
Verdict script: train_khm_expansion3.py (stage-b3 outputs under
bucket khmer-latn/).


**Attempt 3 verdict: nominal EXPANSION_PAYS, statistically a TIE** (2026-10-31,
run-082f). All 74,992 unique SBBIC words labeled with the shipped
khm-latn-1.0 (0 empties this pass). Student (byt5-small, 74,992-convention
weak labels + 16,120 translit anchor) vs teacher on the identical 895-row
translit test split:

- student CER 27.079% / EM 59.89%
- teacher CER 27.417% / EM 59.66%  (reproduces the published 27.42
  benchmark exactly — protocol identity verified)

The +0.34 CER delta is within noise at n=895. Interpretation: weak-label
expansion REPLICATES the teacher (the labels are the teacher's own
outputs — training converges to the teacher, including its errors). No
evidence expansion alone reaches the CER<15 B7 target. The line's next
real lever is NEW GOLD, not more teacher output: SEAlang / Chuon Nath
full IPA remain the owner-held data asks (B7 blocker unchanged), since
a second decorrelated latn-convention teacher for agreement-denoising
does not exist today.


## B7 MekongPhon round (2027-01-01, #579) — licence, availability, pre-registration

**Licence — owner-approved (risk accepted).** Audit (2026-12-31):
`byu-matrix-lab/MekongPhon` @ `f80f6c1840c4818b51e05f2e00cded4701a5b662`
carries no LICENSE file (GitHub API licence null; README has no
licence section); the LREC 2026 paper (Shurtz, Richardson & Richardson,
ACL Anthology `2026.lrec-1.129`, pp. 1650–1658) is CC BY 4.0 for the
paper only; the HF model cards (`byumatrixlab/khmer-ipa`,
`lao-ipa-tonal`, `lao-ipa-nontonal`) declare `apache-2.0` for the
weights only, not for data. Owner approval 2027-01-01 on #579: proceed
with the MekongPhon ingest + B7 retrain, accepting the licence/terms
risk (recorded as the `license_review` on the corpus sources).

**What is public.** The paper reports 1,314,779 Khmer + 367,388 Lao
sentence pairs (train/val/test 1,194,923/60,460/60,461) built from a
seed lexicon plus OPUS monolingual text through the greedy lexicon
transliterator. The repository publishes: the seed lexicon
(`data/lexicons/khmer_lexicon.csv`: 8,040 Khmer word→IPA tone-free
pairs — Headley 1977 Cambodian-English dictionary readings via
SEALang), word-level lexicon splits (`khmer_train.csv` 7,940 /
`khmer_eval.csv` 100), a 500-entry qualitative sample, the OPUS mono
download scripts and the pipeline/training scripts. The sentence corpus
and its splits are **not** committed, and `pipeline/convert_khmer.py`
imports an unpublished `clean.KhmerCleaner` module
(`pipeline/lexicon_transliterator.py` is the greedy trie); the
sentence-level artifact is therefore reproducible-but-not-byte-pinned
and is NOT ingested. Ingested artifact: the seed lexicon only.

Upstream sha256 (snapshot 2027-01-01): `khmer_lexicon.csv`
`10b7b2fde9bcedbc300461aa7a4e788581c411de2fbefabeeae30489ac0d4911`
(8,040 rows); `khmer_train.csv` `804c76aa…` (7,940); `khmer_eval.csv`
`3d93a49c…` (100); `khmer_500.csv` `586c7b78…` (500).

**Ingest (`corpora/khm-mekongphon.yaml`).** The seed lexicon is staged
to bucket `Interscript/isx-training/khmer-mekongphon/` (upstream copies
under `upstream/`, manifest `MANIFEST.json`, builder
`scripts/build_khm_mekongphon.py`) as `<ipa> {orth} → {pron_no_tones}`
JSONL. Decontamination is exact word match (the house word-level
rule) against the pinned eval sources — run-090 multi-test 997 +
run-081 latn test 895 (808 lexicon words) and the upstream eval split
(100 words; 9 also in our evals): 899 rows excluded, 7,141 train rows
(`mekongphon-ipa-train.jsonl`), 100 test rows
(`mekongphon-ipa-test.jsonl`).

**Pre-registered recipe + gate (`recipes/khm-phonemic.yaml`,
`corpora/khm-multi.yaml`).**
- training corpus `khm-multi@v1` = run-090 multi-train 18,953 rows +
  MekongPhon decontaminated `<ipa>` train 7,141 rows = 26,094 rows
  (`run-091-khm-mekong/train.jsonl`, sha256 `c2def213…`).
- trainer: the existing WO88 ByT5-small multi-task trainer
  (`train_khm_multi_hf.py`, unchanged): google/byt5-small, 8 epochs,
  BS 32, lr 3e-4 cosine, MAXLEN 256, epoch checkpoints `oepoch-N` on
  the bucket (run `run-091-khm-mekong`, a100-large, detached, 4 h).
- eval: the unchanged 997-row run-090 multi-test split (863 `<latn>` +
  134 `<ipa>` rows; `khm-multi@v1#test`), corpus-level raw-char CER
  (edits / total reference chars), single-row greedy (`num_beams=1`,
  `max_new_tokens=256`) — the run-090 dev protocol; baseline
  `khm-phonemic-1.0` dev CER **24.50**.
- gate: **CER < 0.15** on the 997-row dev split (`cer_max: 0.15`,
  convention corpus-level). The B7 target itself.
- khm-latn: MekongPhon ships IPA targets only — no Latin/romanization
  pairs — so this data supports no direct khm-latn retrain. The
  multi-task `<latn>` arm (863 of the 997 dev rows) is the lineage's
  latn surface; the separate 895-row run-081 latn test (27.42 baseline)
  stays the khm-latn lineage benchmark and is reported only as a
  cross-dataset diagnostic (it shares 796 rows with the multi-train
  `<latn>` split — not a clean claim).


### Outcome (2027-01-01): gate FAIL — MekongPhon `<ipa>` gold generalizes, `<latn>` dev targets are upstream-corrupted

**Retrain `run-091-khm-mekong`** (HF job `6b37450f96fdc27e8a659d65`,
a100-large, existing ByT5-small trainer, 26,094-row mixture, 8 epochs):
dev CER by epoch 0.2654, 0.2504, 0.2455, 0.2464, 0.2438, **0.2425**
(oepoch-5), 0.2426, 0.2432 — best oepoch-5 = **24.25%** vs the
`khm-phonemic-1.0` baseline 24.50% (re-measured 0.2454 under the same
eval script). **Gate cer_max 0.15 FAILED** (`isxml gate khm-phonemic`:
`cer 0.2425 > cer_max 0.15`; license gate PASS via the owner waiver).
Arm detail: `<ipa>` 134 rows 0.1079 -> **0.0843**; `<latn>` 863 rows
0.2633 -> 0.2632. MekongPhon `<ipa>` gains generalize: upstream eval
split (100 rows, excluded from training) 0.1332 -> **0.0580**; whole
seed lexicon (8,040) 0.1527 -> **0.0285**. No export/conformance/
version staged (gate failed; versions are owner decisions).

**Why the gate cannot pass on the unchanged split — latn-target
corruption** (`tools/audit_khm_latn_corruption.py`,
`run-091-khm-mekong/khm-b7-corruption-audit.json`):
- secryst `data-khmer-translit` (17,911 pairs) is misaligned upstream:
  4,945 rows (27.61%) carry a romanization string shared with >= 1
  other word (one string appears for 22 distinct words); against the
  MekongPhon IPA reference, 1,630 of 8,012 overlapping rows (20.34%)
  contradict the word's pronunciation (similarity < 0.45).
- dev `<latn>` arm (863 rows, 7,455 of 8,428 reference chars): 237
  rows (27.46%) corpus-duplicate targets; 81 of 382 IPA-overlap rows
  (21.20%; 24.17% of their ref chars) contradicted. run-081 latn test
  (895): 242 rows (27.04%); 75 of 386 (19.43%).
- **Implied CER floor on the unchanged 997 dev: 0.1824** (baseline
  edits on the 206 rows with prediction-vs-target edit ratio >= 0.5 /
  all dev ref chars) **to 0.2138** (IPA-contradicted `<latn>` ref
  chars / all dev ref chars). The baseline's clean-row CER is 0.0781
  (~5.7 pts of its 0.2633 `<latn>` CER); the rest is target noise.
- Consequence: CER < 15 on this split is unreachable by any retrain.
  The B7 lever is now a **cleaned/rebuilt latn corpus** (fix the
  upstream word->romanization alignment or replace the source) and a
  re-registered eval split — NOT more `<ipa>` data. `khm-latn` is not
  retrainable from MekongPhon directly (IPA targets only).

Records: `docs/RESULTS.md` WO68 B7 section; bucket
`run-091-khm-mekong/{B7_VERDICT.json, eval-baseline090/, eval-run091/,
khm-b7-corruption-audit.json, train-log.txt}`; `khmer-mekongphon/`
MANIFEST. Jobs: train `6b37450f96fdc27e8a659d65`, baseline eval
`6b3743ac96fdc27e8a659bfb`, retrain eval `6b374d788ed4b5948fa2d3d5`.
