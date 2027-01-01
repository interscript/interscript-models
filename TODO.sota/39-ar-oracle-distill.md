# WO39 — AR oracle-distillation: capture the measured ensemble ceiling in one model

## Motivation

WO35 closed with run-047-large-strip e6 at WikiNews first-alt
**3.5607 WER / 1.4588 DER** (gap to QCRI frontier 2.70: **0.86**).
The 3-way oracle over {run-029 specialist, run-040 base-strip,
run-047 large-strip} measures a **2.9861/1.2828** ceiling —
complementarity is real (−0.57 WER available), but runtime routing
is closed (threshold <2, WO28) and the frontier sits BELOW the
ceiling. The standard way to capture an ensemble's complementarity
in a single shippable model: **oracle-distillation** — relabel
training rows with the per-row best arm (edit distance to silver),
then continue-train the best single arm on those targets.

Secondary effect: QCRI silver is BiLSTM-labeled (noisy). Where arms
disagree, the oracle pick filters label noise toward the
model-consensus∩silver intersection — the target is cleaner than
silver itself.

## Stages

1. **Relabel (a100-large, ~10-14 GPU-h)** — `distill_oracle_hf.py`:
   reproduce run-047's corpus exactly (MIX=qcri, R8_GOLD=none,
   PSEUDO_CAP=900K, seed 7 article shuffle, WINDOW=600,
   STRIP_ALT primary-reading targets), take the first 300K shuffled
   rows, greedy-decode each src with all three arms (bs 32 large /
   64 base, bf16, max_new_tokens=1200), write
   `arm-preds.jsonl` {src, silver, p029, p040, p047} + oracle pick
   (min char-edit-distance to stripped silver; ties → p047) →
   `oracle-targets.jsonl`. Report: disagreement rate, per-arm CER,
   **oracle-train CER** (the distill label ceiling).
2. **Continue-train (a100-large, ~10-14h)** —
   `continue_oracle_train_hf.py`: from run-047/best (the e6 leg),
   +2 epochs, lr 3e-5 cosine (200 warmup), bs 8×accum 2, bf16,
   WINDOW=600 protocol; in-job eval = run-047's exact surfaces
   (Sadeed default + WikiNews multiref RAW and first-alt corrected
   protocol, project_haraqat on stitched windows).
3. **Gate**: WikiNews first-alt WER < **3.5607** (must beat its own
   teacher). Stretch: ≤ 2.70 (frontier parity → SHIP).
   Abort: ≥ 3.56 → distillation on train-corpus picks does not
   transfer; record NEGATIVE and park (QCRI full-silver ask remains
   the owner lever).
4. **Ship chain (if gate passes)**: export int8 IMF (the
   use_external_data_format=False pin), ORT parity vs torch on 300
   WikiNews windows, staged zip — release name is the owner's call.

## Fleet notes

- Stage 1 waits for the a100 slot (e12 student continuation occupies
  one; mdeberta-en-resume the other — ≤2 big-GPU budget, WO-modal
  memory). Launch on e12 completion if e12 PASSES its gate; if e12
  misses AND the 500h slice is ready, teacher v4 (WO36 stage 3)
  goes first — HE has the wider absolute gap.
- run-047/best contains two 4.9GB `.tmp*` upload remnants — never
  delete (global law); they are inert.
- No LLM teachers anywhere (memory law): all labels here derive from
  our own trained arms + the QCRI silver corpus.

## Cost

≈ 20-28 GPU-h total (relable 10-14 + train 10-14). Under every
prior arm's budget; no new data, no new infra.

## Stage-1 COMPLETE (2026-10-18, resume9)

290,575 rows consolidated in minutes once the consolidation levenshtein
moved to the C wheel (the pure-python loop needed ~56h vs the 23h
timeout — resume6/8 died exactly there). Stats:

- arm CER vs silver: p047 0.72% · p040 0.74% · p029 0.82%
- disagreement 31.4% — the oracle's opportunity space
- **oracle CER 0.54%** (−25% vs best single arm); picks: p047 87%,
  p040 11%, p029 2%

**Stage-2 LAUNCHED THROUGH THE SPINE** (job 6ad494b9): the ara recipe's
sft stage planned it (O_* envs, both mounts) and the Runner's budget
guard cleared it — the first dogfooded launch; hand-typed job commands
retire here. Gate: first-alt WER < 3.5607; stretch ≤ 2.70.

## FINAL (2026-10-19): stage-2 REJECTED — ara canonical unchanged

oepoch-1 dual-surface eval (the training itself converged, loss 0.002;
eval initially crashed on missing pandas — rerun eval-only):

- SadeedDiac-25: Total DER **8.32** (gate: hold r7's 2.29) — identity
  COLLAPSE
- WikiNews-2024 multiref: RAW 9.95 WER / 9.06 DER; first-alt
  **3.97 WER** (gate < 3.5607) — MISS

The stage-1 oracle was real (0.54% relabel CER) but continue-training
on the relabeled 290K subset regressed both surfaces — domain-narrowed
distillation destroyed general calibration. Same family of negative as
fas stage-2. **ara canonical: ara-diac-2.0 (shipped, DER 2.29); the
oracle-distillation lever is now data-closed for BOTH ara and fas.**

Ops scars recorded: spine deps gap (fixed, #303), eval-only rerun
pattern (eval_oepoch1.py), eval extras belong in recipe deps.

## WO39 re-launch — pre-registration (2027-01-01, issue #584)

Owner approval recorded on #584 (2026-12-31, "approve all": GPU launch
gate; budget ~2-3 GPU-days). Pre-registered BEFORE any GPU launch on
2027-01-01; code and this record are mirrored at
`isx-training:/wo39-relaunch/code/` and `.../PREREGISTRATION.md`.

### Pre-launch audit: the WO35/WO39 artifacts are recovered, not lost

The #584 premise (run-055 checkpoints lost to bucket eviction,
2026-10-30) no longer holds at launch time — the bucket serves the
WO35/WO39-era artifacts again (headers + small files verified via
HfFileSystem; the full eval re-verification runs in job
`wo39-eval-baseline`):

| artifact | path (isx-training:/) | size (B) | identity check |
|---|---|---|---|
| run-055/e6 init (the 3.5607 arm) | `run-047-large-strip/best` | model.safetensors 4,912,795,416 | `wikinews_multiref_firstalt.json` = 3.5607/1.4588 (run-055 verdict); `step-54000` (6-epoch leg) present |
| WO35 arm p040 (base-strip, 4.0034) | `run-040-strip-alt/best` | 2,326,643,632 | `wikinews_multiref_firstalt.json` = 4.0034/1.5457 |
| WO35 arm p029 (news specialist) | `run-029-news-specialist/best` | 2,326,643,632 | `wikinews_multiref.json` = 10.032/8.9521 |
| r7 PyTorch checkpoint (ara-diac-2.0 lineage) | `r7-best` (+ release `teachers-arabic-v1` `run-007-news`) | 2,326,643,632 | init of run-029/run-040 (`_name_or_path` = /ckpt/r7-best); #622 rerun DER 2.2881 |
| WO39 stage-1 per-arm preds (290,575 rows) | `run-065-oracle-distill/arm-preds.jsonl` | 440,270,490 | sha256 7445808a…; 3-arm stats rebuild EXACT (rows, disagreement 0.3141, arm CER 0.72/0.74/0.82%, oracle 0.54%, picks 252,768 / 32,589 / 5,218) |
| WO39 stage-1 oracle targets (3-arm) | `run-065-oracle-distill/oracle-targets.jsonl` | 156,514,828 | recorded run-065 artifact |
| Option-B 2-arm relabel (r7+r6, 200K) | `run-086-oracle-relabel/` | — | recorded run-086 artifact; verdict run-087: raw multiref WER 14.0919, Sadeed DER 7.2471 |

Consequence: the re-derivation of the checkpoints from recipes is not
needed to obtain the WO39 init or the arms — the exact recorded
artifacts are used directly (strictly more faithful than a re-train).

### Deviation register (pre-registered before launch)

- **D1 — r7 re-train dropped (recovered checkpoint + wrong surface).**
  TODO.sota/64's "Definitive path" listed `r7 re-train + 2-arm relabel
  + continue-train`. Both legs of that plan are superseded by the
  audit: (a) the r7 PyTorch checkpoint is recovered (`r7-best`;
  released in `teachers-arabic-v1`), so no re-train is needed; (b) the
  r7-lineage Option-B relabel and fresh student were measured on
  2026-11-02 (run-086/087): raw multiref WER 14.0919 (green vs r7
  17.3794, stretch 10.1262 missed) and Sadeed DER 7.2471 — that
  lineage cannot meet the WO39 acceptance bar (first-alt WER < 3.5607
  on WikiNews-2024), which belongs to the WO35 stripped-corpus
  lineage (run-029/040/047/055). The re-launch therefore runs in the
  WO39 lineage with the recovered init.
- **D2 — 2-arm relabel rebuilt from the recorded per-arm predictions.**
  run-065's 3-arm relabel is the recorded stage-1 artifact; the
  re-launch uses a 2-arm relabel built from its per-arm predictions
  without re-decoding (CPU job `wo39-relabel-2arm`, 12.4 s, job
  6b3745908ed4b5948fa2c842). Pre-registered pair rule: evaluate all
  three two-arm subsets; select the lowest oracle CER on the 290,575
  rows; ties prefer the pair containing p047, then fewer non-primary
  picks. Result: **p047+p040** (oracle CER 0.0058; p047 256,911 /
  p040 33,664 picks), vs 0.0059 (p047+p029) and 0.0067 (p040+p029);
  recorded 3-arm oracle CER 0.0054. Targets:
  `wo39-relaunch/relabel-2arm/oracle-targets.jsonl` (156,516,287 B,
  sha256 1040e262…, 290,575 rows).
- **D3 — stage-2 schedule: repair, not verbatim repeat.** The recorded
  stage-2 recipe (`continue_oracle_train_hf.py`: init run-047/best,
  +2 epochs, lr 3e-5 cosine 200 warmup, bs 8xaccum 2 = 36,322
  optimizer steps) was already measured NEGATIVE in run-065 (2026-10-19:
  first-alt 3.9657 WER / 1.6539 DER; Sadeed 8.32 DER). Repeating it
  verbatim repeats a recorded negative. Two arms are pre-registered:
  - **C1 (continue-train, gentle)**: init = recovered e6
    (`run-047-large-strip/best`); data = 2-arm oracle targets; 1 epoch;
    lr 1e-5; warmup 200; cosine; bs 8xaccum 2 (18,160 optimizer
    steps); bf16; WINDOW=600; shuffle seed 43. ~6.3h on a100-large.
  - **C2 (large from scratch on oracle labels)**: init =
    `google/byt5-large` (run-047 recipe); same targets; 4 epochs;
    lr 5e-5; warmup 500; cosine; bs 16xaccum 2 (36,320 optimizer
    steps); bf16; WINDOW=600; shuffle seed 42. ~23.7h on a100-large.
    The run-087 evidence (fresh student on oracle targets beat its
    source arm on the target surface: 14.09 vs r7 17.38) motivates the
    oracle labels being used at base-training time instead of as a
    converged-model continuation.
- **D4 — windowing/durability**: HF Jobs are launched with
  `--timeout 4h`, a 3h10m graceful time limit, step checkpoints every
  2,000 optimizer steps (keep last 2; HF checkpoint + optimizer
  state), resume from the latest complete step checkpoint (optimizer
  restored, cosine schedule position replayed). This is an
  operational deviation only; the training recipe (data, batch,
  accumulation, schedule) is unchanged.

### Unchanged protocols and acceptance

- **WikiNews-2024 multiref, first-alternative WER** (356 rows): input
  diacritics stripped, WINDOW=600 word-boundary split, greedy decode
  (max_new_tokens 1200, batch 32, bf16 autocast), haraqat projection;
  predictions' `/` alternates stripped to the first choice; EvalDiac
  port scorer (`eval_wikinews_multiref.py`), skip_last=False. Raw
  protocol WER/DER reported alongside.
- **SadeedDiac-25 DER**: Misraj evaluator, zero-skip, haraqat
  projection, `gt_missing_diacritic_is_error=False`; reported under
  both the WO39 in-job protocol (WINDOW=600, batch 32, max_length 600,
  max_new_tokens 1200 — the run-047/055/065 loop) and the published
  teacher protocol (1400-byte windows, batch 8, max_length 1600,
  max_new_tokens 3200 — the #622 loop).
- **WO81 VRR** alongside DER/WER: word-level valid-reading-rate
  (`sadeedbench/vrr.py`, declared lexicon = `tashkeela-full`
  train-001..003 from `Interscript/arabic-r8`, 309,508 skeletons;
  row convention = zip(src arabic words, pred arabic words); valid iff
  exact vocalized form is a licensed reading). Also reported for the
  released headline `ara-vocalized-2.0` (r7) on SadeedDiac-25.
- **Gate**: first-alt WER < **3.5607** on WikiNews-2024 (stretch
  <= **2.70**); Sadeed DER reported (no ship gate; no released
  model/version changes). No LLM teacher labels (all labels derive
  from the training corpus + our own trained arms).
- **Artifacts**: results with provenance/job ids under
  `isx-training:/wo39-relaunch/` (eval verdicts, manifests, job ids);
  docs/PRs/issues carry counts only, no corpus text.

### Budget

C1 ~6.3 GPU-h + C2 ~23.7 GPU-h + baseline/re-launch evals ~2-3 GPU-h
= ~32-33 GPU-h = ~1.4 GPU-days on a100-large — inside the ~2-3 GPU-day
budget. Contingent extensions (recorded before any extra launch):
C2 -> 6 epochs (run-055-style continuation, +18,160 steps ~12h) only
if e4 is within reach of the gate; C1 -> a second epoch at lr 5e-6 only
if C1 e1 improves on 3.5607 without losing Sadeed calibration.
