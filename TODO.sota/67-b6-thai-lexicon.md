# WO67 — B6: Thai — lexicon-first, three layers (PER < 2)

Status: IN_PROGRESS — v1 arm NEGATIVE (2026-10-22): ByT5-small on the
31,869-pair v1 corpus converged to dev PER 22.56% (33,429 tokens,
string CER 19.70%, 3,225 held-out rows) — plateau by epoch 3, not a
viable novel-token fallback. Diagnosis: DATA, not architecture (the
32k ceiling was an extraction artifact — 6,291 ORST rows were dropped
by an old engine defect, and thai_words/volubilis were never tapped).
Fix in flight: tha-phonemic-v2 (122,311 pairs, corpora/tha-phonemic-v2.yaml,
models#343) training as run-080-thai-lex-v2; wiki-vocabulary
self-expansion (two-engine cross-check) building as run-080-thai-wiki-4.

**Controlled-eval matrix (2026-10-23, v1 test split = 3,225 ORST rows,
PER over phoneme tokens):** v1 22.56 | v2 (110k pairs, 3ep BS32)
**39.1** | v3 (131k incl. wiki tier, same schedule) **39.5**. More
data at a 5x-smaller update budget is WORSE like-for-like; both
big-data arms degrade identically -> the schedule is the confound,
not the corpora. run-080-thai-lex-v4 (v3 data, BS4 x 2ep ~= 65k
updates, matching v1's budget) is the control; wiki tier's own value
shows only after the schedule is fixed.

**Clean-split matrix FINAL (2026-10-23, defect-free eval = 3,210
rows):** v1 **21.77** | v2 38.64 | v3 39.05 | v6a phase-1 **19.29** —
the clean eval changes no conclusions and removes the 15-row noise
from every published number. v1-lineage + v6a numbers are now the
only quotable Thai PERs.

**v6b curriculum verdict (2026-10-24): NEGATIVE — and causally
decisive.** Two curriculum epochs on the full mix took the SAME model
from 19.29 to **PER 34.66%** (clean split): compound-heavy exposure
re-infects the length prior regardless of initialization. The
mechanism is exposure balance, not init.
**SHIP DECISION: v6a (run-080-thai-lex-v6a, oepoch-3, PER 19.29%) is
the Thai fallback-learner release candidate.** Curriculum redesign
(filtered-data fine-tune at low LR, or compound-token downweighting
rather than whole rows) is the recorded follow-up if long-word
coverage is ever re-attempted. Export/parity/fixtures next; artifact
id + version = owner call at publish.

**Diagnostic chain (2026-10-23, five verified findings):**
1. Engine drift = 0.0000 PER — royin 5.3.5 output is byte-identical to
   the stored v1 targets on clean rows; convention is NOT the issue.
2. v1-test carries 15 unfiltered old-engine defect rows (1.5% of gold
   tokens; e.g. 'd u ŋ' x8) — small, but the eval set needs a clean
   rebuild.
3. v1's split was clean (0 overlap) — its 22.56 is honest
   in-distribution generalization on orst-only.
4. v2/v3/v4 TRAIN on 790 of the v1-test words (24.5%) and still lose —
   unseen-word PER is worse still (~50% est.).
5. Mechanism: the expanded corpora shifted the output-LENGTH prior
   (volubilis avg 25.6 phoneme tokens vs test 10.4) — long-compound
   dominance wrecks short-word generation. v4-ep0 at 41.8 PER also
   rules out update-budget alone.
**v5 (run-080-thai-lex-v5)** = the corrective: 92,669 rows filtered to
<=20 phoneme tokens (deployment-length distribution), BS4 x 2ep.
**V5 VERDICT (2026-10-23): POSITIVE — recipe found.** v5 (92,669
length-filtered rows, BS4 x 2ep) scores **PER 20.25%** on the v1
split — BEATS the v1 reference (22.56) with 4.1x more training types
and honest generalization, while v4-final (37.4, unfiltered, same
schedule) proves the schedule alone never fixed it. The
length-prior mechanism is confirmed end to end. NEXT: (a) rebuild the
eval set without its 15 defect rows and re-score everything; (b)
convergence arm — v5 recipe, 4-6 epochs, optionally re-add filtered
compounds in a final curriculum phase for long-word coverage; (c) the
converged model becomes the fallback-learner release candidate
(fixtures + gates).
RTGS encodings landed maps#204; IPA layers = WO82.
Lexicon phase DONE: corpora/tha-phonemic.yaml -- 28,644 train / 3,225
test (word -> phonemic-with-tones pairs, ORST vocabulary x pythainlp
royin engine); 6,291 engine-corrupt rows filtered and documented;
bucket run-080-thai-lexicon, size-verified. NOTE the layer honesty:
royin emits PHONEMIC+tones, NOT RTGS -- the RTGS layer requires
encoding bgnpcgn-tha (a BGN/PCGN gap-system row: ROMANIZATION OF
THAI.pdf, whole-document transcription) then the rule composite.
NEXT: bgnpcgn-tha encoding; hit-rate metric over the eval set; the
three-layer (RTGS/IPA/IPA+tone) eval harness.
Goal: published PER < 2; lexicon hit-rate reported; tone accuracy for
the TTS layer (RTGS / IPA / IPA+tone tracked separately).
Method: Royal Institute dictionary (or equivalent licensed lexicon) as
first-class lexicon layer with hit-rate metric; ByT5 fallback for novel
tokens (names); RTGS rule composite over the inferred layer (banked:
CTC cannot); tiny contract for the edge tier.
Acceptance: three-layer eval published; hit-rate + PER external-
protocol certified.

**WO20u update (2026-12-31, Thai lexicon-lane ByT5 arms):** both
pre-registered arms on the v5 corpus FAILED the gate (PER < 0.1929).
Arm B — schedule probe (byt5-small, 8 epochs, 185,344 updates):
clean-split PER **20.47** (string CER 18.08; dev CER best 0.5325 at
epoch 2). Arm A — capacity probe (byt5-base, exact v6a protocol,
4 epochs, BS4 = 92,672 updates): clean-split PER **19.34** (string CER
16.82; dev CER best 0.5321 at epoch 2; completed in one 4h window, so
the BS8/8ep fallback was not triggered). Capacity beat schedule by
1.13pp at half the update budget; schedule doubling is negative;
v6a (`tha-phonemic-1.0`, 19.29%) remains the lexicon-lane reference
recipe and shipped model. Ledger: `docs/RESULTS.md` (WO20u section);
issue #443.

**WO20u syllable-boundary conditioning probe update (2026-12-31, #581):
PASS (narrow).** Pre-registered input-only syllable-boundary markers
(`pythainlp 5.3.5` `syllable_tokenize` engine=dict, marker `|`, same
transform on train/dev/clean eval, target unchanged; unchanged trainer
and `eval_thai_lex.py`) under the exact v6a small-4ep protocol
(4 epochs, BS4, 92,672 updates, one a100-large window): clean-split
PER **19.03%** (6,266 / 32,923 token errors; string CER 16.52) vs the
shipped v6a 19.29% (gate `< 0.1929` **PASS**, −0.26pp; also beats
WO20u Arm A 19.34 / Arm B 20.47). Secondary WO82 tone accuracy
0.9757 all aligned / 0.9365 gold-toned vs 0.9769 / 0.9379 (−0.12pp /
−0.14pp; non-gating). Marked-input v6a recipe staged as a lexicon-lane
candidate for owner inspection; release/version owner decision;
`tha-phonemic-1.0` remains the shipped reference. Ledger:
`docs/RESULTS.md` (WO20u syllable-boundary section); plan of record
`interscript-train` `scripts/wo20u-thai-syllable/README.md` (pre-reg
commit `c886c94`); run dir
`isx-training:/run-wo20u-thai-syllable-4ep/`; jobs
`6b36685c96fdc27e8a63e50d` (train), `6b3688df8ed4b5948fa11645` (eval).

**WO82/#610 disjoint-split re-evaluation update (2027-01-01):** clean
v1 split with the v5-lexicon overlap removed (783/3,210 lexicon-hit rows
excluded → 2,427 novel rows; raw sha `dbc44f3d…`, syllable-marked sha
`6fa90cbb…`; retained marked rows byte-identical to the pre-registered
marked split `fd08ada8…`). Single-row greedy re-score
(`eval_thai_disjoint.py`, `score_pairs` unchanged from
`eval_thai_tone.py`; job `6b36eea28ed4b5948fa253a3`): shipped
`tha-phonemic-1.0` novel-word PER **22.22%** (5,827 / 26,227; string CER
0.1985; tone 0.9747 all / 0.9306 gold-toned); syllable-boundary arm
**21.86%** (5,732; CER 0.1951; tone 0.9736 / 0.9304). The WO20u
syllable PASS holds on novel words (−0.36pp vs baseline, 95 fewer
token errors) and the full-split improvement is entirely novel-word (on
the 783 seen-word rows: 523 vs 534 token errors). Lexicon-first
composite with the marked fallback (derived): **0.1741** PER (5,732 /
32,923) vs 0.1770 with the baseline fallback. Deduplicated-corpus
retrain recorded NOT warranted as an improvement lever: the disjoint
split is already out-of-training for both arms and removing the 783
overlap rows cannot change disjoint predictions (recipe noted in
`docs/RESULTS.md` if an uncontaminated full-split release candidate is
wanted). Ledger: `docs/RESULTS.md` WO82 disjoint-split section; issue
#610; run dir `isx-training:/run-080-thai-evaldisjoint/`; jobs
`6b36ee6f96fdc27e8a6539c4` (data prep), `6b36eea28ed4b5948fa253a3`
(eval).

**Evaluation-integrity audit (2027-01-01, issue #612):** the portfolio
train/eval overlap audit reproduces the WO82 lexicon-first finding on
the clean v1 test split (3,210 rows, sha `dfd748b7…`): 783 / 3,210 exact
hits (24.39%) against the v5 training lexicon
`run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl` (92,669 rows;
overlap-free subset 2,427 rows = 75.61%); against the v1 lexicon train
(28,644 rows) the clean split is 0 / 3,210 (the v1 split was clean).
External thai-g2p-v4 against the shipped v5 corpus: 2,519 / 8,076 test
(31.19%; overlap-free 5,557) and 3,115 / 10,055 validation (30.98%;
overlap-free 6,940); the WO70 B9 15.92% / 15.41% figures were measured
against the v1 lexicon train only — #624 resolved by PR #626
(training-disjoint rescore test 5,557 rows exact-match 33.80% / char CER
28.85 / token PER 29.94; validation 6,940 rows 31.41% / 28.26% /
29.04%).
`docs/RESULTS.md` "Evaluation-integrity portfolio audit (2027-01-01)";
#610 closed by PR #619 (disjoint 2,427-row split re-evaluated: baseline
novel-word PER 0.2222 reproduced vs syllable-boundary arm 0.2186,
composite 0.1741; deduplicated-corpus retrain recorded NOT warranted).
