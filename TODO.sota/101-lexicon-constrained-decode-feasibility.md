# WO101 — lexicon-constrained decoding (ara/urd/fas): zero-GPU coverage feasibility

**Priority:** P3 (SOTA-2027 candidate) · **Cost:** zero-GPU (streaming
measurement, CPU only) · **Run:** none (feasibility, 2026-12-30) ·
**Owner gate:** any decoder/runtime change, lexicon release asset,
or version/index change.

## Position in the campaign

WO100 §2 (`TODO.sota/100-lit-sweep-2026-12.md`) recorded that
small-model G2P / diacritic-restoration SOTA is moving to decode-side
lexicon/lattice constraints (Dictionary-Constrained G2P
arXiv:2609.19805; Constrained CTC Decoding arXiv:2607.18946; 12-gram
lexicon-lattice decoding; UGTPHON). Issue #549 proposed the same lever
for our shipped byte seq2seq vocalization models (ara / urd / fas) and
named the **first step (zero-GPU feasibility): measure lexicon coverage
of the eval slice** — the share of eval tokens whose undiacritized
skeleton is in a lexicon built from the model's own training corpora.
This file records that measurement and the disposition.

**Disposition (page 1): feasibility complete — arm closed, no decoder
implementation.** Coverage is high on the in-domain news/docs registers
(97–99% tokens for ara/fas; 84.5% for urd), but the rare-word/OOV
slice the pre-registered held-out gate targets has the lowest coverage,
a hard constraint would reject the gold vocalization on 0.3–10% of
covered ID tokens (32–66% on OOD/poetry), the prior constrained-decode
experiment on Arabic was a null, and the lever would add a new lexicon
release asset + four-runtime decode path for no measured gain. Details
and reopen conditions below.

## Method

- **Data**: streamed from HF (HfFileSystem, 16MB block reads; no corpus
  bytes persisted locally) by
  `scripts/sota_feas_lexicon_coverage.py`; zero GPU.
- **Token**: maximal run of Unicode letters (L\*), combining marks
  (M\*) and ZWNJ/ZWJ (digits/punctuation/whitespace are separators).
  All forms are compared after NFC canonical normalization.
- **Skeleton**: the token with the corpus's own source-derivation mark
  set removed:
  - urd (`rababa-urdu` corpus): U+064B–U+0652 (src keeps U+0654/U+0670);
  - fas (`run-076-fas-diac-retrain` and Ganjoor): U+064B–U+0652 +
    U+0670 (WO94 pinned-eval strip set; keeps U+0654 hamza-above);
  - ara (r7 lineage): the trainer's `DIACRITICS_RE`
    (`U+0610–061A, U+064B–065F, U+0670, U+06D6–06ED`).
- **Lexicon**: from the training corpus target side, `skeleton →
  {vocalized form: count}`. Admissible set = the observed forms;
  top-1 = most frequent training form.
- **Metrics** (per eval slice):
  - *token coverage* = covered token occurrences / all word tokens;
  - *type coverage* = covered unique skeletons / unique eval skeletons;
  - *row full coverage* = rows whose every word token is covered;
  - *mark coverage* = diacritic marks sitting on covered tokens / all
    marks (the surface a constraint could govern);
  - *gold-admissible* = among covered occurrences, the share where the
    gold vocalized form is in the lexicon's admissible set (if the gold
    form is not admissible, a hard constraint can only corrupt it);
  - *top-1 form* = share where the most frequent training form equals
    the gold form;
  - *eval-frequency buckets* = coverage by token frequency within the
    eval slice (the rare-word / OOV slice proxy; hapax = freq 1).
- **Corpora and eval slices** (all sha-pinned in their `corpora/` yaml
  or bucket manifests; streamed 2026-12-30):

| lang | model (shipped) | training corpus (lexicon source) | eval slices |
|---|---|---|---|
| ara | `ara-vocalized-2.0` (r7 ByT5-base) / `ara-vocalized-small-2.1` (student, int8) | `Interscript/arabic-r8`: `domain.txt` 500,000 + `replay.txt` 100,000 units (r5) + `news.txt` 13,986 (r7) + `wikinews2014_gold.txt` 400 | SadeedDiac-25 1,200 paragraphs; WikiNews-2024 multi-ref 356 texts (first-alternate, the runtime decode contract) |
| urd | `urd-vocalized-2.1` (run-097 ByT5-small, int8) | `rababa-urdu-cc174b96/data-diacrit/train.jsonl` 573,130 rows | `data-diacrit/test.jsonl` 11,940 rows (WO37 protocol) |
| fas | `fas-vocalized-base-1.0` (run-078 ByT5-base, int8); `fas-vocalized-poetry-1.0` (specialist) | `run-076-fas-diac-retrain/train.jsonl` 445,869 rows (crown); Ganjoor vocalized shards 0–6, 215,067 rows (poetry specialist) | docs test 9,288 rows; clean docs instrument 7,621 rows; Ganjoor poetry eval 3,497 verses |

Data-quality notes: `strip(tgt) == src` holds for 99.92% of urd train
rows (436 mismatches / 573,130) and 99.89% of fas train rows (493 /
445,869) — genuine source/target letter divergences in the upstream
corpora, excluded from gold form matching but not from skeleton
coverage. Arabic evaluation rows align 100% (`DIACRITICS_RE.sub("",
output) == input`). NFC canonicalization changes admissible rates by
<0.3pp (ara Sadeed 97.72% → 97.92%; urd 89.96% → 89.94%; fas eval
non-NFC token share 0.003%, urd 0.25%).

## Lexicon size and ambiguity

| lexicon | rows | skeletons | distinct forms | forms/skeleton (mean / median / p90 / max) | single-form share | trie nodes (skeletons / forms) |
|---|---|---|---|---|---|---|
| ara r7 | 614,386 units (pre-upsample; r7's news×3 / gold×4 repeats add no forms) | 419,408 | 738,416 | 1.76 / 1 / 3 / 42 | 0.656 | 661,558 / 2,006,067 |
| urd | 573,130 | 212,145 | 308,445 | 1.45 / 1 / 2 / 56 | 0.808 | 325,032 / 842,008 |
| fas crown | 445,869 | 65,323 | 85,696 | 1.31 / 1 / 2 / 13 | 0.775 | 140,051 / 248,474 |
| fas poetry specialist | 215,067 | 120,714 | 172,250 | 1.43 / 1 / 2 / 41 | 0.790 | 221,230 / 377,354 |

The lexicon is small (trie size 0.25–2.0M nodes; well under 10MB of
compressed structure), but the **form ambiguity is high**: covered eval
tokens average **9.1 admissible forms (urd)**, **7.0 (ara Sadeed)**,
**4.2 (fas docs)** — a lexicon constraint narrows candidates, it does
not determine the vocalization; context still must choose.

## Coverage of the eval slices

| slice | rows | word tokens | token coverage | type coverage | row full coverage | mark coverage | gold-admissible (covered) | top-1 form (covered) |
|---|---|---|---|---|---|---|---|---|
| ara SadeedDiac-25 (ID) | 1,200 | 51,781 | **97.54%** | 93.76% | 65.4% | 96.81% | **97.92%** | 73.31% |
| ara WikiNews-2024 (OOD) | 356 | 9,106 | 97.13% | 94.90% | 60.4% | 96.66% | **67.95%** | 48.05% |
| urd test (WO37) | 11,940 | 19,742 | **84.52%** | 72.95% | 74.5% | 79.98% | **89.94%** | 61.05% |
| fas docs test | 9,288 | 79,610 | **99.36%** | 95.56% | 95.0% | 98.93% | **99.72%** | 90.53% |
| fas docs clean | 7,621 | 68,444 | **99.25%** | 94.80% | 93.9% | 98.77% | **99.70%** | 90.33% |
| fas Ganjoor poetry (crown lexicon) | 3,497 | 21,443 | 71.25% | 43.86% | 22.5% | 53.51% | **33.96%** | 17.48% |
| fas Ganjoor poetry (specialist lexicon) | 3,497 | 21,443 | 91.41% | 79.08% | 65.7% | 85.08% | **81.87%** | 38.70% |
| fas docs clean (specialist lexicon) | 7,621 | 68,444 | 85.15% | 54.90% | 27.6% | 74.63% | 43.61% | 26.04% |

Rare-word / OOV slice (eval-token frequency buckets; token share /
coverage):

| slice | hapax (freq 1) | freq 2–4 | freq 5–19 | freq 20+ |
|---|---|---|---|---|
| ara SadeedDiac-25 | 21.7% / **91.4%** | 20.9% / 98.0% | 21.5% / 99.4% | 35.9% / 99.9% |
| ara WikiNews-2024 | 29.4% / **93.6%** | 27.5% / 97.5% | 25.8% / 98.9% | 17.3% / 100% |
| urd test | 45.5% / **66.4%** | 22.1% / 99.1% | 18.5% / 100% | 13.9% / 100% |
| fas docs test | 7.7% / **91.6%** | 9.8% / 100% | 20.2% / 100% | 62.3% / 100% |
| fas poetry (crown) | 26.8% / **32.3%** | 21.1% / 67.2% | 23.2% / 86.4% | 28.8% / 98.3% |
| fas poetry (specialist) | 26.8% / **71.2%** | 21.1% / 97.1% | 23.2% / 98.9% | 28.8% / 100% |

## Reading

1. **Coverage is register-dependent.** In-domain news/docs lexicons
   cover 97–99% of tokens (ara, fas) and 84.5% (urd); the Ganjoor
   poetry slice is a different lexicon (crown 71.2% / 33.9%
   gold-admissible; the poetry specialist's own lexicon reaches 91.4%
   coverage but only 81.9% gold-admissible because poetic vocalization
   is heavily ambiguous — mean 7.3 forms per covered token).
2. **The rare-word/OOV slice — the gate's target — is the
   worst-covered.** urd hapax tokens are 45.5% of the eval token mass
   with only 66.4% coverage; ara/fas hapax coverage is 91–94%; poetry
   hapax is 32–71%. Since OOV tokens are by definition unconstrained,
   the decoding lever acts least where the held-out gate expects the
   improvement to concentrate.
3. **A hard constraint cannot be applied safely.** Among covered
   tokens, the gold form is admissible for 99.7% (fas docs) / 97.9%
   (ara Sadeed) / 89.9% (urd) — 0.3–10% of covered ID tokens would be
   forced wrong; on OOD/poetry it is 34–82%. Only a soft rerank over
   admissible ∪ model candidates is viable, and the mean 4–9 admissible
   forms per covered token leaves most of the decision to the model.
4. **The prior measured experiment is a null.** WO34 closed
   "variant-constrained decode" (Arabic hybrid, variant table scoring
   against free greedy): Sadeed DER 5.90 → 5.75 (−0.16pp) and WikiNews
   multiref 13.5268/9.9211 **bit-identical to free decode** — "on every
   in-table word the free-greedy candidate already wins the variant
   scoring" (docs/RESULTS.md `vcd verdict`). The lookup table's OOV
   share (18.1% types on WikiNews; WO33) matches the coverage gap
   measured here.
5. **Cost is not zero.** The issue assumes "no artifact change", but a
   usable lexicon must ship somewhere: a new release asset (trie nodes
   0.25–2.0M; ~738k forms / ~8MB chars for ara) with its own license
   record (ara: owner-approved QCRI dependency note; urd: unresolved
   source license; fas: CC0) and a decode-side implementation in all
   four runtimes plus parity/conformance gates. That is an
   artifact/version decision (owner-held) for a lever whose prior
   measurement moved OOD by zero.

## Disposition

**WO101 closed — arm rejected; no decoder implementation.** The
first-step coverage gate is green on the in-domain registers (so the
issue's single stated gate is not the reason to close), but the full
feasibility record points the same way: rare-word coverage is weakest
where the held-out gate targets it, a hard constraint rejects gold
forms on 0.3–10% of covered ID tokens (and 32–66% OOD/poetry),
ambiguity leaves 4–9 admissible forms per covered token, the prior
constrained-decode experiment on Arabic was bit-identical OOD and
−0.16pp ID, and shipping it requires a new lexicon artifact + four
runtime decode paths.

**Reopen if** (any): a model-output audit on the shipped greedy decode
shows a meaningful share of errors are *out-of-lexicon* forms (not
measured in this WO — the first-step gate did not require a decode
run); an owner asks to ship a lexicon as a release asset for another
purpose (e.g. dictionary fast-path/hybrid, cf. WO03 Thai hybrid); or a
register-specific constrained decode is requested with a fresh
pre-registration.

## Record

- Issue: interscript/interscript-models#549 (closed with this record).
- Script: `scripts/sota_feas_lexicon_coverage.py` (streams HF via
  HfFileSystem; zero GPU; NFC-canonical token forms). Numbers in this
  file are NFC-canonical where the rerun was performed (urd, ara, heb,
  tha) and raw where NFC is negligible (fas: 2 non-NFC tokens of 79,610
  in the docs test).
