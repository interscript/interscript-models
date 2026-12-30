# WO102 — automaton-constrained decode (heb/tha): zero-GPU coverage + automaton-size feasibility

**Priority:** P3 (SOTA-2027 candidate) · **Cost:** zero-GPU (streaming
measurement, CPU only) · **Run:** none (feasibility, 2026-12-30) ·
**Owner gate:** any decoder/runtime change, lexicon release asset,
or version/index change.

## Position in the campaign

WO100 §3 (`TODO.sota/100-lit-sweep-2026-12.md`) recorded constrained
decoding for masked-diffusion / iterative-mask decoders as a formal
2026 line (TWISTER arXiv:2609.35609; constrained diffusion-LM decoding
arXiv:2607.07026; exact constrained decoding via controller-augmented
HMMs arXiv:2606.13850). Issue #550 proposed an automaton-constrained
K-pass decode variant for the "plane family (heb-vocalized-plane / tha
phonemic)" and named the first step (zero-GPU feasibility): **lexicon
coverage of the eval slice + the automaton size** — if coverage is low,
close the arm without a decoder run.

**Disposition (page 1): feasibility complete — arm closed without a
decoder run.** Two findings: (1) a premise correction — among the two
named models only Hebrew is a plane (K-pass mask-predict) artifact;
Thai has no plane model at all (its shipped artifact is byte seq2seq),
and the Thai eval-of-record coverage is low (24.4%); (2) Hebrew
coverage is moderate (87.9% of tokens gold-only, 90.9% with the weak
pretraining corpus; 81.8–85.6% of marks), weakest on the rare-word
slice (59.2–68.9% hapax coverage), and the gold form is outside the
admissible set for 7–8% of covered tokens — a hard constraint would
reject the gold reading there, and the automaton is large enough
(1.74M trie nodes for the weak-augmented language) to be a new release
asset + runtime feature for an unmeasured gain.

## Premise correction: the plane family is Hebrew (+ Arabic), not Thai

`models.yaml` `kind: plane` entries: `ara-vocalized-plane-1.0`,
`ara-vocalized-plane-large-1.0`, `heb-vocalized-plane-1.0/2.0/3.0`.
The shipped Thai vocalization/phonemic models (`tha-phonemic-1.0`
eval-of-record model, `tha-phonemic-small-1.0`, `tha-phonemic-base-1.0`)
are **byte seq2seq** models (ByT5 encoder-decoder; `tha-phonemic-1.0`
is simply a plain-decoder export — its metadata has `decoder: plain`
and no K-pass mask-predict). There is no Thai plane artifact, so an
"automaton-constrained K-pass decode variant" has no Thai decoder to
constrain as shipped. The Thai lexicon measurement is still recorded
below because issue #550 asks for it and because Thai's lexicon-first
doctrine (WO03 hybrid / WO67) is the closest thing to this lever.

## Method

Same measurement machinery as WO101
(`scripts/sota_feas_lexicon_coverage.py`, streamed from HF via
HfFileSystem, NFC canonical form comparison; zero GPU):

- **Hebrew**: crown mark set `_NIQQUD_MARKS` (U+05B0–U+05BC, U+05BD
  meteg, U+05BE maqaf, U+05BF, U+05C1, U+05C2; the corpus keeps U+05C7
  qamats-qatan and U+034F CGJ identically in src and tgt so they stay
  in the skeleton; `strip(tgt) == src` holds for 50,433/50,433 gold
  train rows). Word token = run of letters/marks with maqaf joining
  letters (it is stripped into the skeleton). Lexicon built from:
  - **gold-only**: `Interscript/hebrew-v4` train.jsonl — 50,433 rows
    (the crown gold SFT corpus lineage).
  - **gold+weak**: the same 50,433 rows + `Interscript/he-knesset-v6-weak`
    8 shards — **2,667,695 unique machine-labeled (Dicta) rows**
    (the run-093 trainer capped at 1.5M after a seed-42 shuffle; this
    superset is the upper bound). Weak rows are weak supervision and
    never the eval signal; the eval slice is the 1,864-row
    human-verified `hebrew-v4` test split (the crown protocol set,
    41,177 word tokens).
- **Thai**: no diacritic marks — skeleton = the Thai input word /
  string. Lexicon from `tha-phonemic-v5-train.jsonl` (92,669 rows;
  `word → phonemic`, one form per word: 92,669 skeletons, 92,669
  forms, 100% single-form). Eval slices: the clean v1 test split
  (3,210 word entries — the `tha-phonemic-1.0` eval of record) and the
  Kaikki sentence benchmark (1,219 rows; greedy maximal-munch over the
  training word vocabulary for character coverage).
- **Automaton size**: character-trie nodes over the skeleton set and
  over the admissible vocalized-form language (root included); the
  per-word admissible-form enumeration size is `forms/skeleton`.
- **Gold-admissible**: among covered eval tokens, share whose gold
  vocalized form is one of the lexicon's admissible forms. A hard
  automaton constraint that omits the gold form cannot recover the
  correct output.

## Hebrew — lexicon, automaton size, coverage

Lexicon / automaton size:

| lexicon | rows | skeletons | distinct forms | forms/skeleton (mean / max) | single-form share | trie nodes (skeletons / admissible forms) |
|---|---|---|---|---|---|---|
| gold-only (hebrew-v4 train) | 50,433 | 106,932 | 140,133 | 1.31 / 24 | 0.798 | 212,779 / **589,396** |
| gold+weak (train + knesset-v6) | 2,718,128 | 360,955 | 440,827 | 1.22 / 30 | 0.848 | 647,109 / **1,743,119** |

Coverage of the crown test set (`hebrew-v4` test.jsonl, 1,864 rows /
41,177 word tokens / 150,701 diacritic marks):

| lexicon | token coverage | type coverage | row full coverage | mark coverage | gold-admissible (covered) | top-1 form (covered) | covered mean forms | hapax (25.3% of tokens) coverage |
|---|---|---|---|---|---|---|---|---|
| gold-only | **87.91%** | 69.86% | 43.6% | 81.76% | **93.15%** | 76.54% | 3.51 | **59.24%** |
| gold+weak | **90.93%** | 77.16% | 54.9% | 85.65% | **92.00%** | 63.95% | 3.87 | **68.93%** |

Eval-frequency buckets (token share / coverage):

| lexicon | freq 1 | freq 2–4 | freq 5–19 | freq 20+ |
|---|---|---|---|---|
| gold-only | 25.3% / 59.2% | 21.0% / 92.2% | 22.0% / 99.4% | 31.6% / 100% |
| gold+weak | 25.3% / 68.9% | 21.0% / 94.6% | 22.0% / 99.7% | 31.6% / 100% |

Reading: the weak corpus lifts token coverage from 87.9% to 90.9% and
mark coverage from 81.8% to 85.6%, but it is Dicta machine-labelled:
its forms dominate the training frequencies, so the most-frequent-form
rate drops from 76.5% to 64.0% and gold-admissibility does not improve
(93.2% → 92.0%): 7–8% of covered tokens carry a gold form the lexicon
does not admit. The rare-word slice — the WO102 held-out gate's
target — is the lowest-covered bucket (59–69% of hapax tokens). The
lexicon automaton is compact (589k trie nodes gold-only; 1.74M with
weak) and the per-word candidate enumeration is small (mean 3.5–3.9
forms; 80–85% of skeletons single-form), so the automaton itself is
buildable — the gap is coverage/admissibility, not representation.

## Thai — the shipped model is not a plane; coverage on the eval of record is low

`tha-phonemic-1.0` (ByT5-small, run-080 v6a, plain decoder — the WO67
clean-split eval-of-record model; its published PER 19.29% is on the
3,210-row clean split):

| lexicon | skeletons | forms | forms/skeleton | single-form share | trie nodes (skeletons / forms) |
|---|---|---|---|---|---|
| tha-phonemic-v5-train | 92,669 | 92,669 | 1.0 / 1 | 1.000 | 324,828 / 709,564 |

| eval slice | metric | value |
|---|---|---|
| clean v1 test split (3,210 word entries) | word coverage (entry in training lexicon) | **24.39%** |
| clean v1 test split | gold-admissible among covered | 100% |
| Kaikki sentence test (1,219 rows) | whole-row exact match in lexicon | 69.48% |
| Kaikki sentence test | greedy maximal-munch char coverage over the word vocabulary | 97.10% |
| Kaikki sentence test | rows fully segmentable by the vocabulary | 85.56% |
| Kaikki sentence test | whitespace-piece hit rate | 69.41% |

Reading: the eval of record for the shipped Thai model is a held-out
**word list** — the training lexicon (built from the v5 training split)
covers only **24.4%** of its entries, the issue's explicit "coverage is
low → close without a decoder run" condition. At sentence level
(Kaikki, dictionary-derived — coverage is flattered by its Wiktionary
origin, cf. WO03 caveat) a greedy munch over the word vocabulary admits
97.1% of characters / 85.6% of rows, but that is a segmentation
statistic for a lexicon-first hybrid (WO03 WO67), not a plane-decode
constraint, and the shipped model has no K-pass mask-predict decoder.

## Disposition

**WO102 closed — arm rejected without a decoder run.**

1. **Thai**: no plane/mask-predict artifact exists (premise
   correction); its eval-of-record word coverage is 24.4% → the
   issue's low-coverage gate closes the Thai side directly.
2. **Hebrew**: coverage is moderate (87.9–90.9% of tokens, 81.8–85.6%
   of marks), the rare-word slice coverage is the lowest (59.2–68.9%
   hapax coverage), gold forms are outside the admissible set for 7–8%
   of covered tokens (a hard automaton constraint can only corrupt
   them; weak-labelled forms also drop top-1 to 64.0%), and the arm
   would need a new lexicon release asset (0.6–1.7M trie nodes), a
   PlaneModel runtime path in three runtimes, and parity/flip/DER gate
   changes — without a measured model-error signal that the constraint
   fixes. This is the same shape as WO101 and the WO34 constrained
   decode null.

**Reopen if** (any): a model-output audit of `heb-vocalized-plane-3.0`
shows a meaningful share of DER errors are *inadmissible* plane
combinations (the constraint's opportunity space; not measured here);
or an owner asks for a lexicon release asset (e.g. a plane-cluster
hybrid) and pre-registers a held-out soft-rerank pilot; or Thai later
gains a plane-model lineage.

## Record

- Issue: interscript/interscript-models#550 (closed with this record).
- Script: `scripts/sota_feas_lexicon_coverage.py` (NFC-canonical run on
  HF CPU job `rhtse/6b34b0b562d8b2d468cec949` for ara/heb; the
  urd/fas/tha NFC/raw runs on the authoring host).
- Corpus pins: `corpora/hebrew-v4.yaml` (train sha 3b71166c…, test sha
  77e9b5dc…), `Interscript/he-knesset-v6-weak` SHA256SUMS (8 shards,
  2,667,695 rows), `run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl`
  (92,669 rows), `run-080-thai-evalclean/tha-phonemic-test-clean.jsonl`
  (3,210 rows), `benchmarks/thai-kaikki-g2p/test.jsonl` (1,219 rows).
