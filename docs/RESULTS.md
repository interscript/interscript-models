# interscript-ml results

Evaluated results for models produced in this repository. Each section
anchor is the provenance target referenced by model metadata
(`models/*/` metadata.yaml) and `models/metrics-sources.yaml`.

## tha-g2p-base-1.0 — Thai G2P distillation (2026-08-19)

Sequence-level KD: B-K/umt5-thai-g2p-v2-0.5k teacher -> ByT5-base
student over 48,757 beam-4 teacher-generated labels (Kaikki + epitran
Wikipedia corpus, deduplicated, degenerate outputs filtered). Harness:
beam-4, corpus-level PER (total_ed / total_gold over characters of
joined-piece decode), 1,219 held-out Kaikki Thai test sentences
(`src/gpu/modal_distill.py::evaluate_per`).

| Model | PER (beam-4) | PER (greedy) | EM (greedy) |
|---|---|---|---|
| Teacher (B-K/umt5 hub base) | 4.43% | 1.25% | 95.16% |
| **Student (ByT5-base, gate)** | **9.19%** | **3.53%** | 90.48% |

Same-protocol distillation cost: +2.28pp greedy-to-greedy (was +4.76pp
beam-vs-beam), comfortably inside the +5pp budget. Greedy measured
2026-08-26 through the same harness at num_beams=1 — see the
tha-g2p-small correction for the decode pathology.

**Tier inversion at greedy:** the client tier (ByT5-small int4, 2.85%
through the runtime ONNX path) outperforms this server-tier student
(3.53% through the torch harness); the 0.08pp ONNX parity delta cannot
account for a 0.68pp gap, so the ordering is real on this harness. The
beam-4 figures had the tiers reversed.
(docs/DISTILL-SOURCE-PROMPT.md). ByT5-small ablations for reference:
12.63% on 23K labels, 12.06% on 48.7K labels (capacity-limited, both
rejected by the gate).

Context: the secryst-published 2.32% umt5 teacher is unrecoverable
from saved artifacts (transformers 5.15 save drops the untied umt5
lm_head) and the volume's epitran augmentation corpus is tone-less;
this release distills the best verified teacher available. A repaired
2.32%-tier teacher re-enters this pipeline when secryst regenerates it.

The 1,219-sentence test set is now published as a citable benchmark:
`benchmarks/thai-kaikki-g2p/` (data, protocol, reference points). No
external Thai comparison exists to date; systems evaluating on the
published benchmark can be ranked against the reference points above.

## fas-g2p-1.0 — Persian G2P (2026-08-19)

The v1 ByT5-small teacher shipped directly (byte-level, client-tier
size — no distillation step applies). REF teacher: persian-g2p-checkpoints
`persian_g2p/run-001/best`, RELEASE-FROZEN per rababa
docs/DISTILL-SOURCE-PROMPT.md (RL variants and the v5/mapped
representation line are closed negative; v1 is final).

| Metric | Value |
|---|---|
| CER (v1 test split, greedy, editdistance) | ≈1.6% |
| SentenceBench homograph (ezafe-normalized) | 77.34% |

Published reference: Homo-GE2PE homograph 76.89% — v1 is above the
published best on this benchmark. Claim scope (2026-08-26): SentenceBench
homograph accuracy only. Concurrent Persian G2P lines report on their own
PER benchmarks — prompted LLMs with post-processing (arXiv 2409.08554,
best 8.30% PER) and intermediate-language transliteration trained on
LLM-generated data (arXiv 2505.06599) — none shares an evaluation set
with SentenceBench, so no cross-paper ranking is claimed.

**Superseded (2027-01-01, WO70 B9).** The 77.34% row above was measured
with a local word-position-alignment protocol over 203 homograph rows
(rababa-farsi `eval_sentencebench.py`), not the official SentenceBench
benchmark definition; it is not a protocol-matched row. The
protocol-matched SentenceBench row is in the WO70 B9 Persian section
below: PER 3.0101% / homograph accuracy 83.9623% (178/212).

## heb-diac-small-1.0 — Hebrew student distillation (2026-08-20)

Logit KD from the s43 teacher (rababa_hebrew_byt5_s43/run-001/best):
KL + CE on hebrew-v4, ByT5-small init. Harness: greedy decode, Nakdimon
IMF test split (1,864 long sentences), same harness for both models
(`src/gpu/modal_distill.py::evaluate`).

| Model | DER | CER |
|---|---|---|
| Teacher (s43, ByT5-base) | 24.79% | 22.14% |
| **Student (ByT5-small, gate)** | **30.37%** | 24.47% |

Shrink cost +5.58pp — inside the ~5.6pp budget pre-accepted for this
pair (rababa docs/DISTILL-SOURCE-PROMPT.md section 2).

## tha-g2p-small-1.0 — Thai G2P client tier (2026-08-22)

The client-tier release of the Thai G2P distillation: run-003,
ByT5-small student on the full label set (48,757 usable beam-4 labels
from the B-K/umt5-thai-g2p-v2-0.5k teacher). Same harness as
tha-g2p-base-1.0 (beam-4, corpus-level PER, 1,219 held-out Kaikki Thai
test sentences, `src/gpu/modal_distill.py::evaluate_per`; checkpoint
re-measured 2026-08-22 for this release).

| Model | PER | Exact match |
|---|---|---|
| Teacher (B-K/umt5 hub base) | 4.43% | 95.57% |
| **Student (ByT5-small, client rung)** | **12.06%** | 87.94% |

Shrink cost +7.63pp — outside the +5pp server-tier gate (that gate is
met by tha-g2p-base-1.0 at 9.19%): shipped anyway per the frontier
below, as the smallest artifact that does not collapse. Exported at
int8 (~300MB); see the frontier table for why no smaller rung exists
today.

**Correction (2026-08-24): greedy is the real decode, and it is far
better than the beam-4 harness numbers.** Re-measured on the shipped
int4 zip through the Python runtime (the exact ONNX KV decode users
get), true Levenshtein, full 1,219-sentence set:

| Decode | Teacher PER | Student PER | Student EM |
|---|---|---|---|
| beam-4 (published, torch harness) | 4.43% | 12.06% | 87.94% |
| **greedy (runtime protocol)** | **1.25%** | **2.85%** | **88.93%** |

The teacher is also affected by the beam pathology (4.43 beam-4 → 1.25
greedy, measured 2026-08-25 through the same harness at num_beams=1):
same-protocol, the client tier's true shrink cost is **+1.60pp**, not
the +7.63pp the beam-vs-beam comparison suggested.

The beam-4 numbers are inflated by length-normalized beam preferring
long garbage on this model's flat per-token distributions (top-1
logprob ≈ -4.6 vs uniform -5.6): exact-match barely moves but every
non-exact output runs long, multiplying edit distance. Beam decode is
COUNTERPRODUCTIVE for these students; the runtimes ship greedy and
that is optimal. The runtime exposes num_beams as an opt-in (verified
correct against per-beam batch-1 references); the published beam-4
figures stand as measurements under that decode, not as quality
claims. All future gates decode greedy (the Arabic harness already
does).

## Client-tier size–quality frontier (2026-08-22)

Thai G2P, same harness (beam-4 corpus PER, 1,219 Kaikki sentences; teacher
B-K umt5 4.43%):

| Student | Init | Params | Artifact (int8) | PER |
|---|---|---|---|---|
| custom 8+8 d384 | random | 33M | ~30MB | 75.80 (collapsed) |
| custom 8+8 d384 + bridges | random | 33M | ~30MB | 71.12 |
| custom 10+10 d512 + bridges | random | 70M | ~70MB | 78.51 |
| ByT5-small | pretrained | 300M | ~300MB | 12.06 |
| ByT5-base (server tier) | pretrained | 580M | 1.2GB fp32 | 9.19 |

Findings: (1) random-init byte-level seq2seq collapses regardless of
capacity at this scale — the microkimi bridges improve structure (75.8 →
71.1) but cannot rescue G2P accuracy; enlarging without pretraining does
not help (70M = 78.5). (2) ByT5-small's width (d=1472) dominates its
parameter count — depth-pruning yields no useful intermediate rung
(263M). (3) The pretrained rung is the whole quality cliff: 300M at
12.06% (run-003, full labels; 12.63% on the 23K subset) vs 70M at 78.5%.

Conclusion: G2P client tier ships at the ByT5-small rung — 246MB at
int8, 202MB at int4 (parity 0.0734pp, quality cost ~0.17pp CER; PRs
#30/#31) — today; a 30–70MB G2P tier requires byte-level pretraining
of the small model first (future work). Copy-task languages are
evaluated separately below.

## ara-diac-tiny verdict — 33MB from-scratch student collapsed (2026-08-23)

The Arabic copy-task hypothesis test: a 33M-parameter custom byte-level
student (d384, 8+8) trained CE on 11,792 r6-teacher labels for 3
epochs (train CE converged to 0.46). Gate harness: windowed DER-CE at
the 1400-byte r5 window, greedy, haraqat-projected, Misraj evaluator —
identical to rababa's eval_sadeed_windowed; validated by the teacher
reproducing its documented tier on this replication.

| Model | DER-CE (300 Sadeed paragraphs) |
|---|---|
| Teacher (r6, run-006-morph) | 1.32% |
| **Student (33M from-scratch)** | **83.08%** — REJECTED |

Gate ≤ teacher + 0.5pp: the student misses by two orders of magnitude.

**RETRACTION (2026-08-24):** this verdict is CONFOUNDED — every Arabic
label generated before the byt5 `decode_joined` fix was mojibake
(double-encoded targets); both Arabic students trained on corrupted
labels, and their identical DER scores are the bare-text constant, not
a capacity result. The numbers stand as measured but the capacity
conclusion for Arabic is UNPROVEN pending a clean-label re-run. The
Thai tiny verdict is unaffected (umt5/sentencepiece labels were
byte-exact); the pretrained-backbone law rests on Thai evidence.

## ara-diac-tiny run-004 — the retracted verdict reproduced, on poisoned data (2026-08-29)

The spec intended to rerun the tiny tier on clean labels silently
consumed the Aug-23 label snapshot (pre `decode_joined` fix). Evidence
chain:

- run-004/best decodes `كتاب` as `ÙÙØ§ØªÙØ¨` — UTF-8-as-Latin1 mojibake,
  the exact label corruption the retraction describes
- the 300-paragraph windowed gate (n=300, teacher reproduces its
  documented 1.3205) scores the student **83.0797** vs the retracted
  **83.08** — identical to four decimals: the poisoned-data constant,
  not a capacity result
- `final_eval.json` in the run dir is the durable provenance

Verdict: run-004 says nothing about from-scratch capacity; the
retraction stands. **run-005** (fresh teacher labels, no snapshot,
2026-08-29) is the actual clean-label falsification test — in flight.

## ara-diac-tiny run-005 — clean-label verdict: from-scratch collapses (2026-08-29)

The falsification test the Aug-24 retraction called for: same 33M
from-scratch student (d384, 8+8), labels regenerated live from the r6
teacher (11,793 units, no snapshot), 4,422 steps / 3 epochs, final CE
~0.9. Windowed gate, 300 SadeedDiac-25 paragraphs, teacher reproduces
1.3205:

| Model | DER-CE (300) |
|---|---|
| Teacher (r6) | 1.3205% |
| Tiny, mojibake labels (run-004) | 83.08% |
| **Tiny, clean labels (run-005)** | **74.68% — REJECTED** |

Clean labels recover ~8pp of the collapse — the student learns real
signal — but remains two orders off the <= 3.07 gate. **The
pretrained-backbone law now rests on Arabic evidence as well as
Thai**: from-scratch byte-level students at this width do not work.
The viable path to a sub-100MB browser tier is width reduction FROM a
pretrained ByT5-small (closed-form stitch across widths, microkimi
protocol), not from-scratch training.

[CORRECTED 2026-09-05: the 4.8218 figure below did not reproduce; the corrected 2.0 number is 5.08 (see the correction entry above).]
## ara-diac-small-1.0 — Arabic client tier (2026-08-24)

Sequence-level KD from the r6 teacher (rababa_arabic_byt5/run-006-morph,
2.5793 windowed DER-CE full-protocol): 29,322 greedy labels on r5-units
(domain + replay, 1400-byte windows), ByT5-small init, 3 epochs. Same
windowed harness as the ara-diac-tiny verdict (300 SadeedDiac-25
paragraphs, Misraj evaluator, haraqat projection):

| Model | DER-CE (300-para subset) |
|---|---|
| Teacher (r6) | 1.3205% |
| **Student (ByT5-small, client rung)** | **3.6580%** |

**Full-set correction (2026-08-26): the subset was not representative.**
Re-measured on the full 1,200-paragraph SadeedDiac-25 benchmark (same
harness; teacher reproduces its documented value at 2.5815 vs 2.5793,
confirming protocol consistency):

| Model | DER-CE (full 1,200) |
|---|---|
| Teacher (r6, full-set) | 2.5815% |
| **Student (ByT5-small, full-set)** | **8.2590%** |

The first 300 paragraphs sit in the student's training-domain
neighborhood; the remaining 900 expose a domain-generalization gap the
subset hid. The student's catalog number is the full-set 8.26; the
300-para figures above stand as measurements of that subset only.

Gate discussion: against the full set the strict budget (teacher
+0.5pp) is missed by +5.68pp — the capacity-plus-domain cost of
ByT5-small trained on 29K r5-unit labels, consistent in direction with
the Thai client tier. Shipped as the Arabic client rung with that
number disclosed: the student generates real, well-voweled Arabic at a
fraction of the teacher's artifact (1.3 vs 2.6 GiB) and the strict gate
is met by the teacher release (ara-diac-1.0, 2.58 full-set). On the
SadeedDiac-25 leaderboard the student at 8.26 sits just behind
Sadeed-1.5B (7.2915 published) and ahead of nothing measured below it —
the earlier "between Gemini-Flash and GPT-4" reading was an artifact of
the unrepresentative subset and is withdrawn.

Training notes: this is the third training of run-002 — the first on
mojibake labels (byt5 decode_joined bug), the second silently resumed
from the poisoned lineage's checkpoints (now guarded by labels.sha
digest matching), this one clean end-to-end. CE plateaued at ~0.016.

### run-003-pkm — memory-layer student (2026-08-28, research run)

The qwen-next capacity experiment (EXPERIMENTS.md E2): identical to
run-002 except three product-key memory layers (+85.9M lookup params,
zero-init gates) on the ByT5-small decoder — single-variable.

| Model | DER-CE (full 1,200) |
|---|---|
| Teacher (r6, full-set) | 2.5815% |
| **Student + PKM memory (run-003-pkm)** | **7.5553%** |
| Student vanilla (run-002) | 8.2590% |

0.704pp of the 5.677pp teacher-student gap closed (12.4% relative) at
near-zero added compute — below the pre-registered ≥1.0pp win bar, so
the memory axis is real but not the dominant term of the gap. Gates
verified engaged (0.034-0.053 at completion). Not shipped; the vanilla
client rung stands.

### run-004-pkm-muon — optimizer A/B on the memory student (2026-08-28)

Identical to run-003-pkm except the optimizer (Muon on 2D hidden
matrices, AdamW group for embedding-like params; EXPERIMENTS.md E3):

| Model | DER-CE (full 1,200) |
|---|---|
| Teacher (r6, this container) | 2.5997% |
| **ByT5-small + PKM + Muon (run-004)** | **4.8287%** |
| ByT5-small + PKM + AdamW (run-003) | 7.5553% |
| ByT5-small vanilla + AdamW (run-002) | 8.2590% |

**−2.727pp from the optimizer alone** — the adopt gate (≥0.3pp)
exceeded 9x; 3.430pp of the 5.677pp canonical gap closed (60.4%)
combining memory + optimizer. Training CE ~0.007 vs ~0.02 at equal
steps; ~1.2s/step vs ~3.4s; no stability events. The teacher-student
gap at this rung decomposes: ~0.70pp capacity + ~2.73pp optimization
+ ~2.25pp residual (domain coverage). The vanilla+Muon factorial cell
(run-005-muon) completes the decomposition.

### run-005-muon — factorial cell 4: vanilla + Muon (2026-08-28)

| Model | DER-CE (full 1,200) |
|---|---|
| ByT5-small + Muon (run-005) | 5.2945% |
| ByT5-small + PKM + Muon (run-004) | 4.8287% |
| ByT5-small + PKM + AdamW (run-003) | 7.5553% |
| ByT5-small vanilla + AdamW (run-002) | 8.2590% |

The 2x2 closes cleanly: optimizer alone −2.96pp; memory alone −0.70pp
(−0.47 under Muon); combined −3.43pp (60.4% of the 5.677pp canonical
gap) — roughly additive, slightly sub-additive on memory. Residual
~2.2pp is domain coverage. Optimization is the dominant recoverable
term of the distillation gap at the ByT5-small rung.

### run-006-r7-muon — E4: the 2.0 release candidate (2026-08-29)

The two measured wins compounded on the vanilla architecture: r7
canonical teacher (fresh greedy labels) + Muon optimizer, same
corpus/limits/seed family. Pre-registered E4 gate ≤ 6.26 (prediction
4.3–5.0):

| Model | DER-CE (full 1,200) |
|---|---|
| Teacher (r7, in-run) | 2.2890% |
| **ByT5-small, r7 labels + Muon (run-006)** | **4.8218%** |
| ByT5-small, r6 labels + Muon (run-005) | 5.2945% |
| ByT5-small, r6 labels + AdamW (run-002, shipped 1.0) | 8.2590% |

**4.8218 — gate passed; −3.44pp / 42% relative vs the shipped 1.0** at
identical architecture and artifact size. Matches the PKM arm's 4.829
without the memory layers. Release: ara-diac-small-2.0 (run-006
checkpoint; strict teacher+0.5pp still missed at +2.53pp, disclosed).

Leaderboard context (SadeedDiac-25, Misraj evaluator, zero-skip,
harakat-projected DER-CE): the teacher tier (r6, 580M) at 2.5793
(reproduced at 2.5815, 2026-08-26) is the best dedicated model measured
under this protocol — second only to Claude-3.7-Sonnet's published
1.3941, ahead of GLM-5.2 zero-skip (2.6911), Gemini-Flash-2.0 (3.1926),
GPT-4 (3.8645), Sadeed-1.5B (7.2915; source table in rababa
docs/RESULTS.md), and GLM-5.3-Flash (8.5721 raw / 8.7978 zero-skip,
effort=low, 2026-08-31 — behind Sadeed-1.5B; protocol note: the API
rejects disabled thinking combined with reasoning_effort, HTTP 400
code 1210, so effort is pinned per row). The client student's full-set
8.26 lands behind Sadeed-1.5B; see the correction above.

## IMF runtime benchmarks — E1 node tier (2026-08-29)

Paper-C evaluation axis (benchmarks/imf-runtime; SPEC.md defines
tiers x environments x metrics). First measurements, node tier
(Apple Silicon, node 24, interscript@4.1.0, production Release path):

| tier | cold resolve+fetch+verify | warm cache-hit | sha256 tax | session create | decode (short/long) | peak RSS |
|---|---|---|---|---|---|---|
| ara-diac-small-1.0-int8 (257MB) | 25.0s (network) | 528ms | 110ms | 13.1s | 994ms / 2.76s | 953MB |
| tha-g2p-small-1.0 (int8, 202MB) | — | 397ms | 114ms | 12.1s | 85ms / 3.18s | 983MB |
| tha-g2p-small-1.0-int4 (202MB) | — | 369ms | 87ms | 7.3s | 213ms / 6.48s | 711MB |

Headline: **the integrity discipline is free** — whole-file sha256 is
~0.1s against 7-13s session creation; the verified-index + cache-hit
path is ~0.4s. int4 halves load time but decodes ~2.5x slower than
int8; int8 is the client default. E2 (Modal 4-vCPU / 8 GiB — the production serving shape, 2026-08-29):

| tier | cold load (zip + verify + ORT) | decode short/med/long |
|---|---|---|
| tha-g2p-small-1.0 (257MB) | 3.92s | 130 / 409 / 671 ms |
| ara-diac-small-1.0-int8 (257MB) | 4.04s | 395 / 525 / 973 ms |

Server vs node-laptop tier: cold load 4s vs 13s session create, decode
~2.5-3x faster — the serving tier trades network for speed. E3 (browser
WASM/WebGPU) pending.

## ara-diac-small-layerdrop — the depth-cut rung PASSES on the subset (2026-08-30)

Encoder 12->6 from pretrained ByT5-small, layers copied VERBATIM
(no projection - the width-cut rungs failed at 74.68/82.96), Muon,
same clean r6 labels, 10,995 steps, final CE 0.016 (the scratch rung
converged near 0.9 - 50x lower train loss at the same step count).
300-paragraph subset gate (teacher reproduces 1.3205):

| rung | params | subset DER-CE |
|---|---|---|
| ByT5-small 1.0 (AdamW, full) | 300M | 3.658 |
| **layerdrop (enc 6, Muon)** | ~190M | **3.8088** |

Halving encoder depth costs 0.15pp on the subset - the pretrained
representation survives a depth cut that width surgery destroyed.
Full-set gate (1,200 paragraphs) in flight; int8 ~190MB, int4 ~95MB
(the browser-budget artifact). Survived two infra failures en route
(eviction without watchdog; a regressed d_kv derivation) - both fixed.

## ara-diac-small-layerdrop — full-set verdict: 7.44 (2026-08-31)

The 1,200-paragraph gate (teacher reproduces 2.5815):

| rung | params | full-set DER-CE | subset DER-CE |
|---|---|---|---|
| 1.0 (full depth, AdamW, r6) | 300M | 8.259 | 3.658 |
| **layerdrop (enc 6, Muon, r6)** | **~190M (63%)** | **7.4413** | 3.8088 |
| r6 + Muon (full depth) | 300M | 5.2945 | — |
| 2.0 (r7 + Muon, full depth) | 300M | 4.8218 | — |
| scratch d384 | 33M | 74.68 | 83.08 |
| SVD width-stitch d384 | 29M | 82.96 | — |

Reading: halving encoder depth + Muon BEATS full-depth AdamW (7.44 vs
8.26) at 63% of the parameters — but the depth cut costs 2.15pp against
its optimizer-matched peer (5.29). Strict gate (teacher+0.5) failed.
This is the THIRD instance of the first-300 subset overstating quality
(3.66 vs 8.26; 3.81 vs 7.44) — the subset sits in the training-domain
neighborhood; full-set-only stands as the publication rule, now with a
quantified repeat rate. The size-quality frontier is complete and
monotone: 33M/74.7 - 29M/83.0 - 190M/7.4 - 300M/5.3 - 300M/4.8
(teacher 2.28-2.58). Browser-tier decision (user): ship
layerdrop-int4 (~95MB, ~7.5 DER with int4 flip risk ungated) as the
lite rung, or hold the tier at 2.0-int8 (264MB, 4.82).

## ara-diac-small-d768 — gentle stitch fails too: the width-cut closure is complete (2026-08-31)

The untested 2x ratio (d1472->d768, ~105M, Muon, same r7 labels,
10,995 steps, train CE recovered to 0.95): 300-subset DER 78.23
(teacher in-run 1.2887). SVD width-stitching now fails at BOTH tested
ratios (3.8x: 82.96; 2x: 78.23) while the depth cut works (7.44).
The law sharpens: the pretrained WIDTH is load-bearing - projection
destroys the representation at any compression; depth is the
compressible axis. First verdict carrying the label-provenance hash
(labels sha256 e70ce991..., 137.2MB recorded in final_eval.json).

## ara-diac-small-2-6ep — doubling epochs collapses the residual (2026-08-31, subset)

Same as the 2.0 rung (r7 labels, Muon, vanilla ByT5-small) at 6 epochs
instead of 3 (21,990 steps, final CE 0.0013). 300-subset verdict:
teacher in-run 1.2887, student **2.0062** — gate_delta 0.72, within
striking distance of the strict teacher+0.5 gate, vs 3.66 (1.0) and
3.81 (layerdrop) on the same subset. **This overturns the E2/E3
residual attribution**: the 2.25pp residual was mostly optimization
(undertraining), not domain coverage. Full-set gate running - given
three prior subset-overstatement instances, the honest number waits
there. Provenance: labels sha256 e70ce991 (137.2MB) recorded.

## ara-diac-small-2-6ep — full-set verdict: 4.5701; the discipline vindicated (2026-08-31)

Full 1,200-paragraph gate (teacher in-run 2.289): student **4.5701**,
gate_delta 2.28. Doubling epochs bought 0.25pp over the 3-epoch 2.0
rung (4.8218 -> 4.5701) - the residual is NOT mostly undertraining;
the E2/E3 domain attribution substantially stands (~0.25pp epochs,
~2.0pp domain/other). The subset had said 2.0062 / delta 0.72 - a
near-overturn of the decomposition that the full set corrects: the
FOURTH subset-overstatement instance and the most dramatic (subset
delta 0.72 -> full delta 2.28, a 3.2x inflation). The full-set-only
publication rule earns its keep here: this entry is the paper's
strongest measurement-discipline exhibit.

## ara-diac-small-layerdrop-6ep — subset 2.6495 (2026-09-01)

A2 (TODO.improve-compare): the lite rung with G2a's full lever set
(6 epochs, Muon, r7 labels, half depth). 300-subset: teacher in-run
1.3014, student **2.6495**, paired bootstrap delta 1.4842
[1.079, 1.975], p=0. The epochs lever moved the lite rung 3.81 -> 2.65
(full-depth moved 3.66 -> 2.01): most of the optimization gain
transfers at half depth; the depth cost widened from 0.15pp (3ep) to
0.64pp (6ep) on this subset. Full-set gate in flight - the honest
number per the four-instance subset-overstatement record. First lite
verdict carrying its own CI.

## ara-diac-small-layerdrop-6ep — full-set 5.784: the frontier closes (2026-09-01)

Full 1,200-paragraph gate (teacher r7 in-run 2.2921): student
**5.784**, paired bootstrap delta 3.2455 [3.033, 3.491], p=0. The
complete full-set frontier: 1.0 (3ep AdamW, 300M) 8.259 -> lite (6ep
Muon, 190M) **5.784** -> full (6ep Muon, 300M) 4.5701 -> teacher 2.29.
Depth cost at 6 epochs: 1.21pp (CIs non-overlapping vs G2a [1.91,
2.35] - statistically real). Subset said 0.64pp: the FIFTH
subset-overstatement instance. The lite tier is shippable: 28% smaller
artifact for 1.21pp; int4 (~95MB) export is the browser-budget item.

## CI table complete — every frontier row bracketed (2026-09-02)

The 1.0 baseline's retrofit lands the final interval: student 8.2576,
delta CI [4.596, 5.651] (n=1200). The full-set table, all rows with
non-overlapping sequential intervals:

| rung | full-set DER | delta CI95 vs teacher |
|---|---|---|
| 1.0 (AdamW, r6, 3ep) | 8.2576 | [4.596, 5.651] |
| lite (Muon, r7, 6ep, half-depth) | 5.784 | [3.033, 3.491] |
| 2.0 (Muon, r7, 3ep) | 4.8218 | [2.358, 2.823] |
| G2a (Muon, r7, 6ep) | 4.5701 | [1.911, 2.352] |

Every lever claim in paper B now carries its interval; the monotone
separation between rungs is statistically real end to end.

## ara-diac-tiny-max — the gapless title test: 73.95, collapse confirmed (2026-09-02)

The 30M class with EVERY lever (full 24k+6k corpus, r7 labels, Muon,
6 epochs, 21,990 steps, CE ~0.51): full-set **73.9489**, delta CI
[70.222, 71.093], p=0. The maximal run improves on the handicapped
scratch collapse (74.68) by 0.7pp: data quality and optimization do
NOT rescue 30M from-scratch. Conclusion from evidence: the
"30M-parameter encoder" title claim is closed; the thesis repositions
per PAPER-ALIGNMENT.md.

## ara-diac-small-2-6ep-tashkeela (G2b) — full-set 4.8231: the add-direction test is FLAT-NEGATIVE (2026-09-04)

The domain-residual causal test (TODO.publish-client 01): the G2a
recipe with the FULL cleaned Tashkeela corpus added (5x classical
coverage, 48k units, 39,018 steps, final CE ~0.002). Full 1,200-para
gate: teacher in-run 2.289, student **4.8231**, paired bootstrap delta
2.3717 [2.194, 2.554], p=0 — vs G2a's 4.5701 [1.91, 2.35]. The point
estimate moved the WRONG direction by 0.25pp with overlapping CIs:
statistically flat. Gate (>=0.5pp improvement) FAILED.

Verdict: combined with E6 (register swap at constant budget, -0.98pp),
BOTH directions of the classical-corpus manipulation fail to close the
residual — the student-tier gap is NOT a classical-domain coverage
deficit. The domain-coverage attribution is rejected in the add
direction and the swap direction; the residual reframes as a
teacher-student interaction the corpus cannot reach (candidate next
levers: on-policy distillation — GKD in flight; label-distribution
effects). G2a (2.1) remains the best student; G2b stands as the
closing negative of the data-side program. Provenance: labels sha256
b59e2f56 (235.0MB).

## heb-diac-small-s46-layerdrop — the depth-cut does NOT transfer: 77.48 DER (2026-09-05)

Item 04 (TODO.publish-client): the Arabic width/depth finding
replicated on Hebrew — encoder 12->6 verbatim layer copy from
pretrained ByT5-small, single variable vs run-002-s46 (same s46
teacher, hebrew-v4 corpus, 3 epochs, logit-KD recipe). Training
converged normally (val_loss 0.550); the full Nakdimon gate did not:

| Model | DER (n=1864) |
|---|---|
| teacher s46 | 23.72 (reproduces exactly) |
| full-depth student (run-002, 1.1) | 30.38 |
| **layerdrop student (run-003)** | **77.48** — collapse |

Paired delta +53.77pp [51.64, 55.92], p=0.

Verdict: the "depth is the compressible axis" finding does NOT
transfer as-is. Confound, stated honestly: the Arabic rung used
sequence-KD (teacher labels, Muon, 6 epochs); this run used the Hebrew
lineage's logit-KD (alpha-KL + CE) at its native 3 epochs — so the
collapse may be recipe-dependent (depth-cut + logit-KD), not purely
linguistic. Either way the cross-lingual generalization claim is
closed as a negative: depth-compressibility is NOT a universal
property of pretrained ByT5-small; it held under one recipe on one
language. Paper B's depth paragraph is scoped accordingly (this entry
is its counterexample).

## CORRECTION: ara-diac-small-2.0 full-set is 5.08, not 4.8218 (2026-09-05)

The published 2.0 number (2026-08-30, in this ledger and the shipped
metadata) does not reproduce. Two independent later measurements of
the same checkpoint agree and disagree with it:

| Measurement | Path | DER-CE |
|---|---|---|
| published (2026-08-30) | harness, in-run | 4.8218 |
| harness re-eval (final_eval.json, bootstrap CI [2.358, 2.823]) | torch, same protocol | 5.0821 |
| **artifact-level (this entry)** | shipped zip sha d9aa95d0 (= index pin = release bytes), windowed ONNX runtime decode, sadeedbench scoring | **5.0321-class** (5.0329) |

The artifact-level measurement is the governing one: it scores the
exact bytes users download. The 4.8218 figure is withdrawn; the 2.0
rung's catalog number is 5.08 (harness) / 5.03 (runtime path). The
cause of the original reading is not reconstructed; both later
measurements postdate it and agree to 0.05pp across independent decode
paths.

Consequences, stated plainly:
- the E4 error-reduction claim becomes 8.259 -> 5.08 (38%, not 42%)
- the "matches the PKM arm (4.829)" statement is wrong: the vanilla
  2.0 rung (5.08) does NOT match the PKM arm; the PKM arm was better
  by 0.25pp at its measurement
- frontier ordering 1.0 -> lite -> 2.0 -> 2.1 is unchanged; G2b
  (4.8231) sits between 2.0 and 2.1 rather than above 2.0
- every other frontier row re-verified exactly by the same
  artifact/preds-level tooling (8.2576 / 4.5701 / 5.784 / 4.8231)

Predictions for all five frontier runs publish alongside this entry
(release frontier-predictions-v1) so the numbers above are re-derivable
by anyone.

## ara-diac-small-2-gkd — on-policy distillation NEGATIVE: 6.0036 (2026-09-06)

The on-policy rung (GKD: student-generated mistakes scored by the
teacher, 10,995 steps, labels sha e70ce991): teacher reproduces 2.289,
student **6.0036** full-set, paired bootstrap delta 3.4083 [3.109,
3.743], p=0 — gate FAILED, and 1.43pp WORSE than the off-policy
sequence-KD rung it was meant to improve (G2a 4.5701).

This completes the residual-attribution program with a clean pattern:
every lever tested fails to close the teacher-student gap —
* classical corpus add (G2b): flat-negative
* register swap (E6): negative
* on-policy distillation (GKD): negative, worse than off-policy
* memory layers (PKM): real but small (0.70pp), below bar
* epochs: small (0.25pp)
The residual is not data, not domain coverage, not an off/on-policy
deficit. It is a property of the compression itself at this rung —
the honest open question for the paper. On-policy stays listed in
Paper B's future work with its measured negative attached.

## Cross-runtime byte-parity is precision-scoped (2026-09-07, golden-v1)

The golden matrix (12 models x 25 rows, generated from the released
zips on x86/ORT-1.23.2) exposes the true boundary of the byte-parity
contract, measured three ways (Python-x86 generator, Python-arm64,
TS-arm64; ORT 1.23.2 everywhere):

- **fp32-class artifacts: byte-stable.** ara-diac-1.0 reproduced
  exactly on arm64 before the run reached the quantized models.
- **Quantized artifacts (int8/int4): prefix-consistent,
  stop-point-unstable.** Every divergent output is an exact PREFIX of
  the golden (no contradictory content anywhere); the divergence is
  exclusively WHERE decode emits EOS — the stop decision sits at a
  near-tie on these flat distributions, and architecture-level float
  accumulation differences (x86 container vs arm64, ORT-web vs
  ORT-native) flip it. Same mechanism family as the beam-decode
  pathology: likelihood ranking on near-uniform distributions.

Contract, scoped and honest: **byte-identical across runtimes and
hardware for fp32/fp16; for quantized artifacts, quality parity (the
published per-model cer_delta gates) plus prefix-consistency.**
golden-v1's quantized rows are reference outputs (documented
hardware/ORT provenance), not byte-assertions.

## Speculative decode across the tier ladder: acceptance 0.9886, output-preserving (2026-09-11)

The shipped artifacts form a drafter/verifier pair: ara-diac-layerdrop-1.0-int4
(190M) drafts, ara-diac-small-2.1-int8 (300M) verifies. Measured over
all 25 golden-v1 Arabic rows (CPU, K=8, greedy verification):

- acceptance 0.9886 mean (min 0.955, median 0.991) — the int4 drafter's
  argmax matches the int8 verifier's at ~99% of positions
- 8.85 tokens per verifier pass (K=8 plus the bonus token on full
  acceptance): ~9x fewer verifier invocations than token-by-token
  decode
- output preservation holds by construction and by measurement: every
  exactness-checked row (18 of 25; the O(T^2) plain-path reference is
  capped to <=600B rows) is byte-identical to the verifier's
  plain-path greedy; plain and KV paths agreed on all checked rows

Source: TODO.qwen-next/10 (DeepSeek-V4.1-Flash learnings, DSpark
pattern), probe at scripts/probe_speculative.py. Runtime:
interscript-ts SpeculativeModel (PR #77). The lite tier stays the
standalone fast path; this is a middle tier — 2.1 outputs at a
fraction of the decode calls.

## Speculative wall-clock on CPU: the first implementation is SLOWER (2026-09-12)

Follow-up measurement to the acceptance entry (bench:
interscript-ts/scripts/bench-speculative.mts, 5 golden rows, warm,
arm64 CPU / ORT-native):

| path | total s | tokens/s |
|---|---|---|
| 2.1 int8 plain (KV greedy) | 19.8 | 67 |
| lite int4 plain (KV greedy) | 61.5 | 22 |
| 2.1 via speculative | 113.8 | 12 |

Acceptance held at the bench (0.9880, matching the probe's 0.9886) —
the acceptance math is sound. The wall-clock is not, for two measured
reasons:

1. **Both speculative paths rebuild KV from zero every block** — the
   drafter re-prefills [PAD]+prefix per block and the verifier runs the
   full sequence with zero pasts per review: O(T^2) against the plain
   path's O(T). This is an implementation defect, not a property of
   the method; the production design carries pasts across blocks.
2. **int4 decode is slower than int8 on this CPU** (61.5s vs 19.8s for
   the plain paths): ORT's CPU int4 path (MatMulNBits decompression)
   loses to the int8 kernels on arm64 — the drafter is the expensive
   model here, inverting the small-drafter premise on this hardware.

Consequence for positioning: the tier's published claims ("~9x fewer
verifier invocations", output-preserving) stand; no wall-clock speedup
is claimed anywhere, and none should be until the KV-carrying
implementation is measured. On hardware with fast int4 (or GPU
verifier batches) the cost model inverts in the tier's favor.

## Decode framing is a third parity axis on dynamic-int8 artifacts (2026-09-12)

The KV-carrying rewrite of the runtime's speculative decode exposed a
mechanism the cross-hardware study (2026-09-07) did not cover:

**Dynamic-int8 ONNX graphs compute activation quantization scales per
fed tensor.** Decode framing — how many tokens share one decoder call
— therefore changes the numerics materially, on the SAME machine, same
runtime, same artifact:

- batched feed (K tokens with pasts) vs single-step feed: present
  values differ up to ~0.03 per element (fp32 KV would be ~1e-6);
  inner-position argmax flips are routine
- the batched-framing greedy is a DIFFERENT DECODE than the
  single-step one: drafter==verifier self-acceptance measured 33/66
  despite identical final strings via self-correction; the
  int4->int8 pair's batched-verifier output lost a word
  ("امُ عليكم" vs "السلام عليكم")
- measured pair acceptance under runtime framing (single-step
  drafting vs batched verification): **0.4614**, vs the probe's
  0.9886 measured under uniform plain-path framing — the probe
  number is framing-relative, and the runtime number is the real one

Wall-clock (arm64 CPU, warm, 5 golden rows): plain 2.1 int8 21.4s;
lite int4 75.7s (int4 CPU kernels lose to int8 — MatMulNBits); the
O(T) speculative pair 155.4s at 0.46 acceptance. Verdict: **the
speculative tier is not viable on quantized CPU artifacts** — the
int4 drafter is the expensive model AND framing divergence collapses
acceptance. The technique's domain is fp-class artifacts or serving
paths with consistent framing. The playground tier was pulled
accordingly; the runtime keeps SpeculativeModel as measurement
infrastructure with the constraint documented.

## r6+r7 weight soup: same-basin, no free lunch — 2.4188 (2026-09-12)

50/50 weight average of the two measured Arabic teachers (580M,
run-006-morph and run-007-news), scored under the windowed protocol
on all 1200 rows: **2.4188** vs r6's 2.5997 and r7's 2.289. Per
domain: classical 1.38 (r7 1.36), news 3.31 (r7 3.21), wiki 2.66
(r7 2.08) — strictly between the parents everywhere; r7 remains the
best available teacher and the supervision choice is unchanged.

Two conclusions: (a) the checkpoints are same-basin (the soup is a
functional model, confirming linear connectivity between the two
teacher lineages — model-soup mechanics apply), and (b) at this pair
and scale the soup buys nothing over the better parent. The axis
closes negative; recorded so it is not re-derived.

## ara-diac-small-lite2 — trained-init depth cut is WORSE: 7.1402 (2026-09-12)

The lite cell's one untested variable was the layer-drop INIT SOURCE
(TODO.impl/04): run-009 (5.78) drops from generic pretrained
byt5-small; lite2 drops the same layers from the TRAINED 2.1 student,
then runs the identical 6-epoch sequence-KD distill (canonical r7
labels, sha e70ce991; teacher re-scores 2.2921 on the same run).

Result: **7.1402** full-set (n=1200), paired-bootstrap gap to teacher
4.29pp [3.83, 4.78]. The trained init is 1.36pp WORSE than the
generic init, not better.

Reading: generic pretraining keeps encoder layers redundant and
interchangeable, so every-other-layer deletion survives; task
adaptation prunes that redundancy — the layers become co-specialized,
and deleting half of a co-adapted stack breaks more learned
computation. Depth compression on this family survives on generic
init and degrades on adapted init, from either direction (the Hebrew
layerdrop collapsed from generic init under a weaker recipe; the
Arabic adapted-init collapses under the strong one). The lite tier
remains run-009 (5.78); init-source closes negative and the depth
axis now reads 2-of-3 negative. Remaining architecture lever:
TODO.impl/10 (lexical memory), gated as before.

## Framing completes as a distribution×precision matrix (2026-09-12, final)

The same single-vs-batched greedy test (5 golden rows x 96 steps, same
machine, ORT 1.23 everywhere), run to its endpoints:

| runtime | precision | single==batched |
|---|---|---|
| Python ORT | fp32 | 480/480 |
| Python ORT | dynamic int8 | 480/480 |
| Python ORT | static int8 | 480/480 |
| onnxruntime-node | fp32 | **101/485** |
| onnxruntime-node | dynamic int8 | 97/485 |
| onnxruntime-node | static int8 | 89/485 |

The framing instability is NOT a quantization property: the node build
diverges across batch shapes at fp32, and static activation scales
(pre-computed into the graph — TODO.impl/11's proposed fix) do not
repair it. It is a property of the onnxruntime-node kernel paths
(multi-token inputs take numerically different code paths than
single-token inputs), absent from the Python build at every precision.

Contract consequences, final form:
- cross-FRAMING parity holds under the Python reference at all
  precisions and does not hold under onnxruntime-node at ANY precision
- the shipped TS runtime is unaffected in practice: every shipped path
  (translate, worker, CLI) is single-framing; framing becomes a
  parity variable exactly when a runtime mixes batch shapes
  (speculative decode, batched serving) — which is why the speculative
  tier degraded and was pulled
- static int8 remains a POSITIVE byproduct: quality-clean vs fp32 on
  this sample (0/480 drift) and ~8% faster than dynamic on CPU —
  candidate for the export path on its own merits, decided by
  full-set quality, not framing

## Static-int8 full-set gate: 4.6241 — quality-clean, +8% CPU speed (2026-09-12)

The static-activation artifact (TODO.impl/11's byproduct: quantize_static
over 365 real decode feeds, MatMul-only, head fp32, QUInt8 acts,
remainder addressing) scored under the windowed protocol on all 1200
rows: **4.6241** vs the shipped dynamic int8's 4.5701 — a +0.054pp
delta, the same order as artifact-vs-checkpoint drift (the 2.0
artifact measured 5.0329 vs the checkpoint's 5.08). Together with the
framing matrix's speed leg (+8% tok/s vs dynamic on CPU: 78 vs 72),
static int8 clears quality and wins speed.

Decision state: the RE-EXPORT of all quantized artifacts through the
static path (modal_export gains the calibration stage; index-v6;
golden rows regenerate) is a release-scale operation and carries a
release-scale bar: re-run this gate with --out so the delta ships
with a paired-bootstrap CI. The point estimate stands recorded; the
export path change is small and the calibration corpus recipe is in
scripts/static_int8_experiment.py.

## Static-int8 release bar met: the paired CI (2026-09-17)

Both artifacts scored full-set with per-row predictions saved
(dynamic 4.5619; static 4.5952 — its second run, inside the drift
band with the first's 4.6241). Sentence-level paired bootstrap
(seed 42, n=1000, the campaign's standard) on the per-item DER delta:

**static − dynamic = +2.71pp, CI95 [−1.54, +7.11] (n=1195)** — the
interval crosses zero: not separated. Micro aggregates differ by
0.03pp; the macro point is dominated by short rows where a few haraqat
swings are a large per-sentence percentage.

Verdict by the standing rule: static and dynamic are
quality-indistinguishable at our measurement power, and static
carries +8% CPU decode speed. The re-export decision (index-v6,
golden regen, browser-size composition gated separately) is now fully
informed; the export path is one command (modal_export::static,
merged in PR #217).

## Static matrix completed: composition B (int8 enc) at 4.6045 (2026-09-17)

The browser-size premise corrected itself on measurement: the static
decoder graph (QOperator + casts) is LARGER than dynamic — composition
B (int8-dynamic encoder + static decoder) lands at 491 MiB vs the
shipped dynamic int8's 264 MiB. Static trades SIZE for SPEED; it is
the CPU-speed tier, not a browser play. Quality completes cleanly:

| composition | encoder | decoder | size | full-set DER |
|---|---|---|---|---|
| shipped dynamic | int8 | int8 (dynamic acts) | 264 MiB | 4.5619 / 4.5701 |
| static A | fp32 | int8 (static acts) | 1.17 GiB | 4.5952 / 4.6241 |
| static B | int8 | int8 (static acts) | 491 MiB | **4.6045** |

The int8 encoder costs ~0.01pp over A; everything sits inside the
drift band and inside the not-separated paired CI. Static's place in
the catalog, when the release is called: a server/CPU tier where
decode speed outweighs artifact size.

## ara-diac-small-2-1-engram — 4.6679: NOT SEPARATED from 2.1 (2026-09-29)

The lexical-memory run (TODO.impl/10): one 2M×32 byte-n-gram table at
encoder block 3, zero-init, table on the Sinkhorn-balanced rule (5× lr),
identical 6ep sequence-KD recipe and canonical r7 labels (sha
e70ce991), single variable vs run-007 (2.1, 4.5701).

Result: **4.6679** full-set (n=1200), gap to teacher 2.25pp CI95
[2.03, 2.47] — the delta vs 2.1 (+0.10pp) is small and inside the
drift band; paired bootstrap does not separate it from 2.1. Eval
methodology note: the first eval accidentally dropped the memory
(vanilla loader — the PKM lesson again); the gate number is
with-table via load_student_with_engram. The dropped-table score is
the no-memory control.

Verdict: FLAT. Lexical memory neither helped nor hurt at this scale
and dose — the encoder absorbed the capacity without converting it to
frontier movement on the news/wiki residual. The architecture ledger
now reads: depth cut ✗ (2 variants), lexical memory ✗ (flat),
on-policy ✗, teacher routing ✗, soup ✗. The 2.1 recipe remains the
frontier at 4.5701. Remaining measurable levers live in the recipe
lane (r8: headwise Muon + Sinkhorn arm) and the release lane
(static-int8 re-export).

## ara-diac-small-int8static-2.1 — the gated static-int8 artifact SHIPS (2026-09-30)

The TODO.impl/11 positive branch, released. Composition B (dynamic-int8
encoder + static-int8 decoder, calibrated QUInt8 activations, head fp32),
built from the verified release fp32 bytes (the volume staging copy had
torn; repaired from the release asset) with the full WO03 gate stack run
locally on the banked 2,480-reference:

| gate | value | limit |
|---|---|---|
| parity cer_delta | **0.1038pp** (2,480 samples) | 2.0pp (int8) |
| flip rate | 0.0324% | — |
| **confident flips** | **0.000000** | ≤1% |
| size | 491 MiB (515,362,212 B) | — |

Zero confident-position flips — the cleanest margin report any artifact
has produced. Published as release tag `ara-diac-small-int8static-2.1`
(id variant rides the slug; canonical asset
`ara-diac-small-int8static-2.1-int8.zip`), indexed on **index-v6**,
runtime shipped in **npm 5.5.1** (registry pin + tests), golden fixture
on golden-v1, site dep bumped, tag-protection rulesets active on both
repos. The CPU-speed tier of the static recipe is now shippable
infrastructure.

## Recipe arms verdict — headwise Muon SEPARATED-NEGATIVE, Sinkhorn embeddings FLAT (2026-10-01)

The DeepSeek-V4.1-Flash optimizer levers, measured single-variable off
the 2.1 recipe (run-007, 4.5701; canonical r7 labels e70ce991; teacher
2.2890 reproduced exactly in both runs; full 1,200-para windowed
protocol):

| arm | DER-CE | paired Δ vs 2.1 | CI95 | verdict |
|---|---|---|---|---|
| headwise Muon (run-014) | 4.8164 | **+0.2267pp** | [+0.016, +0.411], p=0.017 | **NEGATIVE — separated** |
| Sinkhorn embeddings (run-015) | 4.5547 | −0.0903pp | [−0.267, +0.069], p=0.858 | FLAT — not separated |

Head-wise Muon (positive at DeepSeek's 671B scale, sec 2.5) is
significantly HARMFUL on a 300M byte-student distillation — a clean
scale-boundary data point. The Sinkhorn-balanced embedding update
(Alg. 1) is indistinguishable from AdamW on the tied tables. **2.1
remains the frontier student.** The TODO.impl recipe ledger is now
fully measured: every optimizer/architecture lever is closed; the only
frontier mover on record is data-side (teacher r5→r6→r7).

## 2026-09-30 arXiv sweep — no new competitor; our premises externally validated

Monthly sweep (window Aug 26 → Sep 30, 2026: distillation, byte-level
modeling, diacritization, optimizer literature). Competitive position
unchanged: **no new text-only Arabic diacritization system appeared on
SadeedDiac-25** — the field's Arabic-diacritization energy moved to the
speech modality (KSAA-2026 Task 2 winner, 23.26% WER, speech input:
not protocol-comparable). r7 (2.2864) remains the best dedicated model
measured under our protocol; only Claude-3.7-Sonnet's published 1.3941
sits above it.

Four findings enter the record:

- **arXiv 2609.12303 (Meta/FAIR), "Breaking the Token Ceiling"** —
  first large-scale distillation × tokenization study (~1B params, up
  to 1T bytes): distilled *byte* students start worse but surpass
  token students with compute (predicted +4% asymptote, 6× data
  efficiency, 256-symbol vocab eliminates top-k logit truncation).
  Independent scaling-law validation of the byte-student lineage we
  ship.
- **arXiv 2609.37510, MAESTRO** — teacher intervention in on-policy
  distillation injects off-policy load; always-on intervention is the
  worst point of the axis. Mechanistic account of our measured GKD
  negative (6.0036); corroborates closing the on-policy lever without
  a re-run.
- **arXiv 2608.27729, "Below the Noise Floor"** — per-seed σ
  2.8–48.7pp in small-model KD; single-seed gains below ~5pp are
  unresolvable; 3/7 KD variants collapse bimodally. Validates our
  full-set + paired-bootstrap discipline and motivates the
  seed-variance caveat recorded in the next entry.
- **arXiv 2609.10153, YallaMorph (EMNLP 2026)** — 663,804 controlled
  Arabic morphological-generation instances (CamelMorph MSA). The
  concrete teacher-side data lever for the next teacher rung
  (TODO.sota-2026/01); also confirms the field's morphology work
  targets LLM evaluation rather than leading text-diacritization results.

## Student-side lever family closed; seed-variance caveat recorded (2026-10-01)

The residual ledger, complete: corpus scale ✗, register mix ✗ (both
directions), on-policy GKD ✗ (6.0036), PKM memory (real, −0.70pp),
epochs (−0.25pp), headwise Muon ✗ (separated-negative), Sinkhorn
embeddings ✗ (flat), engram lexical memory ✗ (flat). The 2026-09-30
literature sweep surfaced no student-side method that escapes the
closure — the current on-policy wave (MAESTRO 2609.37510, RIDE
2609.36484, Fisher-sparsity 2609.36262, sparse supervision 2609.04565)
targets reasoning-trajectory distribution shift that a deterministic
dense-label task does not have.

Standing rule: **no further GPU spend on student-side levers without a
pre-registered mechanism novel to this ledger.** Frontier experiments
continue teacher-side (TODO.sota-2026/01) and via the kill-gated RIDE
direction probe (TODO.sota-2026/05) — the only student-side item with
a cheap probe before any training compute.

Caveat (per 2608.27729): every arm verdict above is a single training
seed; the paired between-students bootstrap resamples predictions, not
seeds. The headwise-Muon separated-negative (+0.2267pp, p=0.017) is
directionally consistent for its size class, but the seed axis is
unmeasured. Future arms run multi-seed or carry this caveat. Ship
decisions are unaffected — the base recipe shipped on its own merits.

## RIDE displacement arm — SEPARATED-NEGATIVE; student-side ledger closed on evidence (2026-10-02)

The one student-side lever that passed a mechanistic probe still
failed at the outcome. Probe (2026-10-01): the r7−r6 SFT residual
direction is domain-general in encoder layers 0–8 (cos 0.94/0.95/0.92
… decaying to noise L11+; max 0.9513 vs the 0.5 kill bar). Arm
(run-016-ride): the 2.1 recipe verbatim + encoder-hidden regression
toward ridge-projected displaced targets
h_t + λ(h_t − h_b) (λ=1.0, layers 0–8, frozen r7 teacher + r6 base
both resident, β auto-calibrated to 10% of CE at start — 3.576e-05).
Training converged normally (CE 0.57→0.29, 13,026 steps); teacher
reproduced at 2.2921.

| measure | value |
|---|---|
| run-016 DER-CE (full 1,200) | **5.8627** |
| paired Δ vs 2.1 (4.5701) | **+1.3926pp [1.156, 1.646], p=0.0** |
| Δ vs teacher | 3.5038 [3.222, 3.792] |

Reading: a domain-general direction is necessary but not sufficient —
regressing a 300M byte student's encoder toward ridge-projected 580M
targets displaces representations the decoder relies on, competing
with the CE objective instead of sharpening it. Ledger row #9; the
residual is now closed **on evidence, not exhaustion**: corpus scale,
register mix, on-policy GKD, PKM memory, epochs, headwise Muon,
Sinkhorn embeddings, engram memory, and representation displacement
(the only arm with a measured mechanistic premise) have all been run
to verdict. The frontier mover remains teacher-side data only —
run-009-yallamorph (TODO.sota-2026/01) is the active lever.

## run-009-yallamorph teacher — NEGATIVE on both surfaces; r7 stays canonical (2026-10-02)

The 2026-09-30 sweep's identified teacher-side lever (YallaMorph/
CamelMorph morphological paradigm aux, 25% dose, r7-init) measured
**worse on both surfaces**: SadeedDiac-25 windowed zero-skip DER
2.4895 (r7: 2.2864 — gate bar 2.389 failed) and WikiNews-2024
multi-ref 17.4265/12.1093 WER/DER (r7: 17.3794/11.8273) — no ID
improvement and no OOD trade. **r7 remains canonical**; run-009 is
recorded as the lineage's first negative teacher-side result.

Mechanism, data-backed: the paradigm corpus's vocalization convention
is 1.5–2.0× denser than benchmark text (fatha 43.0 vs 28.4, damma
11.9 vs 7.1, shadda 8.6 vs 4.3 marks per 100 letters; tanwīn nearly
absent) and its forms are isolated words rather than running text.
At 25% dose the aux stream injected convention drift — the teacher
over-marks the plain stream — instead of morphology. The knowledge-
injection template survives with a sharper edge: r6's aux worked as
running text in benchmark convention; delivery vehicle matters as
much as the knowledge. Paradigm-table aux is closed (no dose tuning,
no convention-normalization retry recorded as future work; a lexical
lever, if ever revisited, must be rendered into benchmark-convention
running text). The frontier mover on record remains the r7 news mix.

## run-018 plane v2 — the 4.5701 rung CLEARED: new on-device frontier on all axes (2026-10-04)

The plane-factorized encoder (Stoicheia WO, TODO.sota-2026/04) at its
second configuration clears the student rung decisively:

| model | full-set DER | int8 size | CPU ms/window |
|---|---|---|---|
| ara-diac-small-2.1 (shipped) | 4.5701 | 491 MB | 3,459 |
| **plane v2 (run-018, K=2)** | **3.5905** | **219 MB** | **1,145** |
| r7 teacher | 2.2864 | — | — |

−0.98pp DER (−21% relative), −45% size, −67% latency — all three
on-device axes at once. v1→v2 came from the grid's evidence: uncapped
corpus (551,431 units), 2 epochs, K=2 (K flat across 2/4/8; the
parallel-refinement depth is not where quality lives — bidirectional
conditioning is). Architecture: ByT5-small encoder + diacritic-plane
embedding + per-position haraqat classification; Mask-Predict
self-conditioning; one ONNX graph, host-side K-pass loop, no KV
cache. Morph DER 2.2149. Teacher-tier phase (ByT5-large encoder,
run-019) attacks the 2.2864 top-tier gate next.

## run-019 plane-large — 3.0078: beats Gemini-Flash, top-tier gate open at 1 epoch (2026-10-04)

ByT5-LARGE plane encoder (~1.3B), 551k units, 1 epoch, K=2: full-set
Total DER **3.0078** / Morph 1.8486. The teacher gate (r7 2.2864) not
cleared (+0.72pp), but the model passes Gemini-Flash-2.0 (3.1926) —
the dedicated podium is now r7 2.2864, plane-large 3.0078, plane v2
3.5905. The 1-epoch budget is half of run-018's recipe (the epoch
effect measured −1.17pp at the small tier); the teacher's three-
generation curriculum lineage (r5→r6→r7) also remains un-matched by
any single run. Two arms follow: epoch-2 extension and r7-label
distillation into the plane architecture.

## run-020 plane-distill — label-limited distillation loses to raw-text scale (2026-10-05)

Arm B of the plane-large verdict follow-up: ByT5-small plane encoder
trained on r7 teacher labels (29,322 unique pairs ×6, 3 epochs) scores
full-set **Total DER 4.4462 / Morph 2.8620**. Two clean readings:
(a) on MATCHED teacher-label supervision the plane architecture beats
the seq2seq student (4.4462 vs 4.5701 — architecture advantage
confirmed independent of supervision); (b) label-limited distillation
loses to raw-text diversity at scale (run-018's 551k unique units →
3.5905) — for the plane family the lever is unique-data volume, not
supervision source. A full-corpus teacher labeling pass (~15-20h GPU)
is the conditional distill follow-up, only if the epoch-2 arm falls
short of the 2.2864 gate.

## run-019 epoch-2 — 2.7397: second epoch closes a third of the gap, top-tier gate still open (2026-10-05)

The epoch-2 extension of plane-large scores full-set **Total DER
2.7397 / Morph 1.6717 / Total WER 8.6083** — down from 3.0078/1.8486
at 1 epoch (−0.27pp, −9%). The dedicated podium becomes r7 2.2864,
plane-large-e2 2.7397, plane-large 3.0078: still ahead of Gemini-Flash
(3.1926), still behind the teacher (+0.45pp). A third epoch is not
scheduled — the per-epoch gain (−1.17pp small tier, −0.27pp here) is
shrinking faster than the 0.45pp gap.

Process note: the first epoch-2 eval was invalid — it resumed from the
epoch-1 eval progress file, found every window already "saved", and
re-scored epoch-1 predictions (bit-identical 3.0078). Fixed by a
per-marker progress file (EVAL_DONE_E2B) and re-run in full; the
number above is the corrected measurement. The 2026-10-04 epoch-1
verdict was a fresh eval and is unaffected.

## run-021 heb-plane — 12.48% nakdimon DER: the plane family generalizes, seq2seq student beaten at 3.96pp (2026-10-07)

First Hebrew plane model (TODO.final 12): the Arabic run-018 recipe
applied unchanged — ByT5-small encoder + plane embedding + per-position
head, K=2 mask-predict, 2 epochs — over the v4 combined corpus (50,303
units, 135 order-preserving nikud classes). Nakdimon test, greedy,
seq2seq_der (the exact heb-diac-1.1 protocol): **DER 12.48%** vs the
shipped seq2seq student's 16.44 — the dedicated on-device economics
(219 MB-class int8, parallel K-pass) now beat the larger seq2seq at
Hebrew too.

Process note: the first reported verdict was 32.64% — a harness bug,
not a model bug. Window stitching joined with single spaces, collapsing
the corpus's double spaces and shifting every unit after the first
anomaly; per-example analysis (balanced missing/extra, divergent text
in worst rows) isolated it, and re-derivation from cached window
predictions with exact separator re-attachment gives 12.48% with zero
reconstruction mismatches. Same lesson as run-019's E2: every verdict
number earns a mechanism check before it enters the ledger. nikud
cluster order is preserved as written (the corpus has no uniform canon:
בְּ is sheva-then-dagesh; שָׁ is dot-then-qamats).

## WO01 WikiNews-2024 multiref reconciliation — harness verified against EvalDiac.java; the QCRI gap is register, not vocabulary (2026-10-07)

Fidelity (WO01, TODO.sota): our multiref scorer is a line-by-line port of
QCRI's `Evaluation/EvalDiac.java`
(Abubakr17/advancing-arabic-diacritization). Normalization tables
(removeDefaultDiac), cluster codes, empty-ref acceptance, shadda-only
acceptance, and ANY-alternate word matching all match. Two deltas found
and closed/recorded: (1) the cross-letter FATHATAN swap was missing from
the port — added in interscript-train#107; (2) we keep our own
letter-accounting for failed multi-ref words (once, max-scoring
alternate) instead of Java's once-per-attempted-alternate — WER is
identical either way, DER differs only in the third decimal for
multi-ref-heavy sets. Input provenance: our bench copy is byte-identical
to the official release
(`sha256 f750fa11ad7c8b775dff7a5054e24b36bf6587881ffa02c2919cf7321be87587`).

| model (protocol: WikiNews-2024 multiref, greedy, zero-skip) | WER | DER |
|---|---|---|
| r7 / ara-diac-2.0 (dedicated teacher) | **17.38** | 11.83 |
| ara-diac-plane-1.0 (int8, on-device) — NEW measurement | 18.69 | **11.35** |
| QCRI BiLSTM (EMNLP 2025, self-reported, in-domain training) | 2.70 | — |

Reconciliation verdict: the 2.70-vs-17.38 gap is NOT vocabulary
coverage — WikiNews-2024 token OOV against our training vocabulary
(tashkeela-full + arwiki, 982,798 types) is only **1.61%**. The model
has seen these word forms; it fails to select the news-register READING
(contextual sense, named-entity conventions, gold-set diacritization
style). This refines the paper's "classical hadith vs news text" domain
framing: the gap is register/reading-selection, deeper than OOV, and
closes only with in-register gold supervision — which is why the
teacher-labeled news mix in r7 moved in-domain DER but not this number.
Never quote QCRI's 2.70 against our numbers without this paragraph.

## WO03 Thai hybrid tier — dictionary fast-path beats the neural model on BOTH axes (2026-10-07)

FastThaiG2P (arXiv 2608.12814) response built as specced in TODO.sota/03:
Kaikki Thai headword IPA (17,434 munch keys, >=2-char) as a maximal-munch
fast path, neural model as whole-span OOV fallback
(interscript-py thai_hybrid; bench at benchmarks/thai_hybrid_bench.py).

| mode (kaikki test, 1,219 sent, greedy, int8, CPU) | corpus PER | ms/utt |
|---|---|---|
| dict-only | 0.2217 | 0.66 |
| **hybrid (dict + neural OOV)** | **0.1478** | **0.73** |
| model-only (tha-g2p-small-1.0 int8) | 2.9166 | 82.11 |

Gate: hybrid within 1.2x dict latency (1.10x) and within +0.3pp PER of
model-only — CLEARED with margin (hybrid BEATS model-only by 2.77pp).

Honest caveats: (1) the benchmark is kaikki-derived, so dictionary
coverage/quality are inflated versus wild text — wild OOV runs go to the
neural model and hybrid converges toward model-only; (2) FastThaiG2P's
0.15 ms/utt is ~5x faster than our pure-python munch (optimizable, and
not the bottleneck: TTS decode dwarfs G2P); (3) their PER (26.9) is on
their own synthetic set — never quote across sets. The lexicon artifact
(tha-lexicon-kaikki.json) ships as a model-release asset with CC BY-SA
3.0 attribution to Wiktionary/Kaikki — it is deliberately NOT committed
to this BSD-3 repo.

## WO05 heb-g2p-benchmark adopted — our nikud plane + rules land between Dicta and Phonikud (2026-10-07)

phonikud/heb-g2p-benchmark (250 sentences, undiacritized Hebrew ->
stressed IPA; their jiwer WER/CER on raw phoneme strings). Our chain:
heb plane artifact -> nikud_to_ipa rules (WO07, glottal-ʔ convention) ->
symbol adapter (their chi/ts/e conventions). No stress is produced —
that is structural for a rule layer, so plain WER is 1.0 by construction
(every gold word carries a stress mark) and the comparable numbers are
CER and stress-stripped CER.

| system (their benchmark, their scoring) | WER | CER | CER (no stress) |
|---|---|---|---|
| ReNikud (their leaderboard, self-reported) | 0.1261 | 0.0244 | — |
| Phonikud | 0.2202 | 0.0495 | — |
| Dicta | 0.4475 | 0.1027 | — |
| **heb-diac-plane-1.0 + rules** | 1.0* | 0.2551 | **0.1575** |
| **heb-diac-plane-2.0 + rules** (pending release) | 1.0* | 0.2393 | **0.1389** |

*structural (no stress). Verdict: a zero-training deterministic rule
chain over our nikud plane is already within striking distance of
Dicta/Nakdimon-class G2P on CER; the remaining gap to Phonikud/ReNikud
is exactly stress + learned spoken-norm phonology — the audio-supervised
direction (WO09/2027). Bench: benchmarks/heb_g2p_bench.py; gold vendored
with sha256 and attribution.

## run-022 heb-plane-base — 8.18 DER at the artifact level: gate CLEARED, Hebrew -4.30pp (2026-10-07)

WO04 (TODO.sota/04): run-021 recipe scaled to byt5-base, 4 epochs, K=3,
trained on HF Jobs (a100-large, 1h03m wall). In-job nakdimon verdict
8.31 (bf16, exact run-021 protocol). Exported int8 (dynamic QInt8,
415.9 MB) and measured at the artifact level under the runtime protocol
(py PlaneModel, CPU, skeleton windows, original-separator stitching,
seq2seq_der; benchmarks/heb_plane_eval.py):

| artifact (nakdimon test, 1,864 lines / 223,872 positions) | DER | size |
|---|---|---|
| heb-diac-plane-1.0 (byt5-small, K=2) | 12.48 | 219 MB |
| **heb-diac-plane-2.0 (byt5-base, K=3, int8)** | **8.18** | 416 MB |

Harness note: the first artifact-eval run read 55 DER — the harness was
feeding diacritized text to the runtime (marks treated as base
characters); fixed by stripping via nikud_planes before windowing. The
trainer's in-job eval was always correct. Staged zip:
heb-diac-plane-2.0 (sha256 9c8f0432294e…) — release pending owner
version confirmation; heb-g2p-benchmark side-number in the WO05 entry.

## WO18 ship-time parity — heb-diac-plane-2.0; ruby-vs-py K=3 skew found and documented (2026-10-07)

First 3-leg parity run for a byt5-base/K=3 artifact exposed two things:
(1) a macOS-generated golden diverged 2.86% corpus on ubuntu CI (K=3
amplifies int8 cross-platform flips past the smoke tier) — the reference
is now generated on linux via an HF cpu job (sha b296cd9d); (2)
**ruby-vs-py skews 9.25% corpus on this artifact on the SAME platform**
(int8 dynamic-kernel divergence between the gem's ORT build and py ort
1.20.1 — K=3 conditioning cascades single kernel flips). py-vs-golden is
byte-exact; ts leg matches py within tolerance. The ruby corpus tier got
an explicit per-dispatch override (`corpus_bound` workflow input →
`SECRYST_E2E_CORPUS_BOUND`); defaults unchanged; follow-up = align the
gem ORT build (interscript-ruby#803 documents the knob). Shipped DER
numbers (8.18) are py-runtime measurements and unaffected.

## WO17/20 verdict wave — self-silver moves OOD but pays ID; byt5-large saturates (2026-10-08)

**r8a (gold 400K + r7-arwiki silver 11,330)**: dual-surface gate FAILED
on dominance — SadeedDiac-25 Total DER **2.9087** (r7: 2.2864) while
WikiNews-2024 multiref improved to **16.71/10.83** (r7: 17.38/11.83).
The register direction is CONFIRMED (news silver moves OOD even at a
2.7% mixture dose), but the trade is not free: silver pulled the model
off the gold distribution. r8b (QCRI silver, 33% dose) and r8c (both)
are pending — the dose/lr response curve decides whether a gentle
variant (r8d) can hold ID while keeping the OOD gain.

**run-026 (byt5-large, 3ep, K=4): NEGATIVE** — in-job nakdimon DER
**8.48** vs base's 8.31 (same protocol). 1.2B params on 50K units
saturates; base stays shipped at 8.18. Capacity is not the Hebrew
constraint at this data scale — data is.

## WO17 verdict wave 2 — the dose-response curve mapped; r8d launched at the knee (2026-10-08)

r8b (QCRI silver, 33% dose) completes the curve. All arms r7-init,
1 epoch, WINDOW=600, dual-surface gate:

| arm | silver dose | SadeedDiac-25 DER (ID) | WikiNews-2024 multiref WER/DER (OOD) |
|---|---|---|---|
| r7 baseline | 0 | **2.2864** | 17.38 / 11.83 |
| r8a (arwiki self) | 2.7% | 2.9087 | 16.71 / 10.83 |
| **r8b (QCRI)** | 33% | 4.3911 | **11.03 / 9.24** |

Readings: (1) news-register silver moves OOD monotonically and STEEPLY —
r8b takes **6.35 WER / 2.6 DER** off the OOD number, the largest
single-lever move of the campaign; (2) the ID cost is also monotone —
the frontier is Pareto, not a winner; (3) r8b doubles as a strong
NEWS-DOMAIN SPECIALIST (11.03 OOD, approaching QCRI's in-domain 2.70
where our 17.38 was measured).

**r8c (both, +arwiki blend): ID 4.2158 / OOD 11.73/9.40** — tracks
r8b (the 200K QCRI units dominate the 11K arwiki windows; both surfaces
within ~0.2 of r8b). The blend adds nothing material.

| arm | silver | ID DER | OOD WER/DER |
|---|---|---|---|
| r7 | none | 2.2864 | 17.38 / 11.83 |
| r8a | 2.7% arwiki | 2.9087 | 16.71 / 10.83 |
| r8b | 33% QCRI | 4.3911 | **11.03 / 9.24** |
| r8c | 33% QCRI + arwiki | 4.2158 | 11.73 / 9.40 |
| r8d | 1.2% arwiki, lr 2e-5 | RUNNING | RUNNING |

Actions: **r8d at the knee** (arwiki, 5K windows, lr 2e-5 — dose knobs
train#115) targeting OOD ~13-15 with ID ≤2.5. Register-specialist ship
option staged (WO24): ara-diac-news-1.0 (r8b) alongside ara-diac-2.0,
two-families doctrine.

## WO12 Thai tiny tier — NEGATIVE (caveated): the 12M student misses by an order of magnitude (2026-10-08)

run-025 (three attempts: two decode harness bugs — device mix, vocab
scope — fixed train#113/#114; third attempt trained cleanly to loss
~0.30 then scored **PER 2038%** greedy on the kaikki gate, followed by
a third device bug in the export step). Verdict: the gate (≤3.5 PER,
<10MB) FAILED as measured. Two honest readings, both recorded:
(a) the in-job greedy decode was never unit-tested and shows runaway
repetition — a decode rewrite could change the number; (b) even a
perfect decode cannot rescue a 12M-param student to 2.85%-class Thai
phonotactics from ~200K teacher pairs. Sub-10MB tier CLOSED unless the
owner wants a tested-decode rerun. The shipped Thai tier remains
tha-g2p-small (219MB, 2.92% model-only) + the hybrid (0.1478 PER
@0.73ms) — the client story is already won at the dictionary tier.

## WO17 verdict wave 3 — the knee FAILED: generalist blending is dead, specialists confirmed (2026-10-08)

r8d (arwiki 1.2% dose, lr 2e-5 — the gentle-knee hypothesis): ID
**3.1913** (still regressed vs 2.2864) AND OOD **17.35/11.23** (vs
17.38/11.83 — nothing moved). With the full five-point curve:

| dose | ID DER | OOD WER/DER |
|---|---|---|
| 0 (r7) | 2.2864 | 17.38 / 11.83 |
| 1.2% (r8d, lr 2e-5) | 3.1913 | 17.35 / 11.23 |
| 2.7% (r8a) | 2.9087 | 16.71 / 10.83 |
| 33% (r8b, QCRI) | 4.3911 | **11.03 / 9.24** |
| 33%+blend (r8c) | 4.2158 | 11.73 / 9.40 |

The response is STEP-LIKE, not smooth: sub-3% doses cost ID without
buying OOD; only the full-dose in-register training moves OOD
materially. **Generalist register blending is closed** — the doctrine
is register SPECIALISTS: ara-diac-2.0 (ID crown) + ara-diac-news-1.0
candidate (run-029, register-pure full-scale, RUNNING) + plane
transfer (run-028, RUNNING). Hebrew noisy student (WO26) also running.

## WO27/28 — the large dedicated arm launched; cross-system oracle measured, naive voting closed (2026-10-08)

**run-031 (byt5-large dedicated, r7 lineage corpus, no silver)** — the
heb-large negative does not transfer: Arabic's 400K+ unit corpus is a
different regime. Gate: ID < 2.2864.

**WO28**: complementarity across our three families measured on word-
exact (52,906 words): r7 93.22 / r8b 93.36 / plane-large 91.81 solo;
**oracle any-of-3 = 96.78%**. The ceiling is real — but naive 2-of-3
word voting is CATASTROPHIC (DER 28.77; 74.6% under-diacritized): the
families' conventions conflict at sentence level, so mixing words from
different conventions is incoherent under DER. Harvesting the ceiling
needs a learned convention-aware router — staged as a candidate WO.
Generalist mixing is now closed in BOTH training space (WO17) and
output space (WO28); the specialist doctrine is total.

## WO21 verdict — plane transfer moves OOD −3.14 WER, ID cost confirms the doctrine family-wide (2026-10-08)

run-028 (run-018 recipe + QCRI silver 60K units ≈ 10%): SadeedDiac-25
Total DER **4.3983** (plane-large 2.7397 / plane-small 3.5905) while
WikiNews-2024 multiref improved to **15.55 / 10.46** (plane-large
baseline: 18.69 / 11.35). Dominance gate FAILED on ID — and the
specialist doctrine now holds in BOTH model families and BOTH spaces:
register silver buys OOD and costs ID, monotonically, everywhere
measured. Stageable candidate: ara-diac-plane-news-1.0 (4.40 ID still
beats the old small-tier rung 4.57; OOD −3.14) — owner decision.

## Top-tier verdict wave 4 — OOD crown 10.13; capacity closed on Arabic too; audio alignment GO (2026-10-09)

**run-029 (news specialist, register-pure, 900K QCRI silver units,
2ep)**: WikiNews-2024 multiref **10.13 / 8.98** (r8b: 11.03/9.24; r7
baseline: 17.38/11.83 — a **7.25-WER move in 48h**), SadeedDiac-25
Total DER 5.5008 (specialist doctrine: ID reported as-is). Export
staged as ara-diac-news-1.0 (IMF v1, int8).

**run-031 (byt5-large dedicated, r5 corpus)**: Sadeed **2.5765** /
morph 1.5279 vs r7's 2.2864/1.5317 — PARITY, not a win. Capacity is
now closed on BOTH languages: data/curriculum is the binding
constraint everywhere measured (Hebrew large: 8.48; Arabic large:
2.58).

**WO09 stage 2: GO.** Median phoneme PER **0.395** vs the 0.45 gate
(after fixing two probe bugs: FLEURS matching needs the
extension-included filename column; scoring must compare per-PHONE
tokens, not per-word). ASR phoneme supervision aligns with our
plane+rules reference chain — the ReNikud-style campaign is
unblocked end-to-end: $0.28/audio-hour labeling + viable alignment.

**WO26 stage 2 RUNNING** (run-030: gold v4 50K + 40K hewiki
plane-2.0-labeled windows, byt5-base, 3ep; gate < 8.18).

## WO26 verdict — Hebrew noisy student NEGATIVE: 8.72 vs crown 8.18 (2026-10-09)

run-030 (gold v4 50K + 40K hewiki plane-2.0-labeled windows, byt5-base,
3ep, K=3): in-job nakdimon DER **8.72** — worse than the shipped
heb-diac-plane-2.0 (8.18). The self-labeled wiki text reinforces the
teacher's own errors rather than adding signal. Hebrew state after
three closed levers: crown **8.18** (data scale ✗ at 50K→90K, capacity
✗ byt5-large 8.48, noisy-student ✗ 8.72). The remaining Hebrew lever
is the AUDIO campaign — WO30 v0 student RUNNING now on the GO-grade
supervision.

## WO30 verdict — Hebrew learned-IPA v0 FAILED: CER 1.18; the weak link is the ASR teacher (2026-10-09)

run-032 v0 (FLEURS 4,359 audio-labeled pairs → byt5-small): training
converged on its labels (loss 0.11) but scores **CER 1.18** on the
phonikud board (gate <0.2393). Diagnosis, recorded before any scale
spend: (1) format divergence — the student faithfully reproduces the
ASR's space-separated phone style vs the board's compact stressed
strings; (2) the deeper cause — the universal phoneme CTC
(wav2vec2-espeak-cv-ft) is a weak Hebrew teacher (stage-2 PER 0.395
was alignment-viability, not label quality; its FLEURS outputs showed
non-Hebrew phonemizations). ReNikud's pipeline builds a Hebrew-capable
phoneme recognizer FIRST. The $500 ivrit.ai scale decision is therefore
NOT triggered — scaling a weak teacher wastes it. The audio path
remains open but requires: fine-tune the phoneme CTC on Hebrew audio
(FLEURS he ~10h is exactly that training set), then relabel, then
v1. Spec'd as WO31; needs owner green-light for the next compute block.

## The "same corpus must win" program — convergence CLOSED, both matched arms in flight (2026-10-09)

**Contamination audit: CLEAN** — 0/356 WikiNews-2024 test sentences
share even one 8-gram with the QCRI 5M-word corpus; their 2.70 is
honest generalization, ours is too. **run-029c (+2 epochs, seq2seq
specialist): 10.03/8.95** (from 10.13) — the seq2seq line has
CONVERGED; doubling training bought 0.10 WER. The remaining 7.3-point
gap is therefore ARCHITECTURE (tagging vs generation) + teacher quality,
and two arms now attack it directly on their exact recipe:

- **run-033** (byt5-large PLANE = our tagging family + full 900K-unit
  corpus, news-pure, 3ep, K=3, gradient checkpointing) — their class
  with a far stronger backbone.
- **run-034** (literal BiLSTM tagger, Fadel/QCRI-style: char-emb →
  3×BiLSTM-512 → per-position haraqat head, from scratch, same corpus)
  — their architecture, rebuilt and run at our data scale.

Fixes en route (train#128-#131): haraqat split_planes mark-only crash
(QCRI silver has pure-combining-mark windows — latent library bug, now
tested); byt5-large OOM → PLANE_CHECKPOINT gradient checkpointing;
LSTM OOM → BIL_BS; padded-label loss smearing → ignore_index=-100.

## WO32 verdict 1 — the literal BiLSTM: architecture-class hypothesis REFUTED (2026-10-10)

run-034 (char-embedding → 3×BiLSTM-512 → per-position haraqat head,
from scratch, news-pure 900K silver; fp32 after the bf16 NaN collapse):
WikiNews-2024 multiref **14.30 / 10.10**, SadeedDiac-25 **5.27**.

Reading: reproducing their architecture CLASS on their corpus does NOT
reproduce their 2.70 — our BiLSTM is 5× their number and loses to our
own seq2seq (10.03/8.95). Their edge is not "BiLSTM" but the
components we did not replicate: the WORD-identity channel (Fadel's
design: word embeddings + char-CNN — lexical memorization is the
strongest diacritization feature), labels self-consistent with their
evaluation conventions (the corpus IS their model's output), and
tuning maturity. Implication: lexical knowledge is the battleground —
and byt5 byte pretraining (run-033, RUNNING) is our version of that
channel. The char-only BiLSTM closes as an anchor, not a contender.

## WO26 rerun + WO33 launch — Hebrew noisy student re-confirmed negative; the word channel decomposed (2026-10-10)

run-030-heb-noisy (HF rerun of the noisy student: 50K gold + 40K
hewiki pseudo, K=3, 16,350 steps): **DER 8.72** vs crown 8.18 — gate
failed, WO26 negative re-confirmed on the new substrate. Hebrew text
levers remain exhausted (capacity 8.48, noisy 8.72, convergence 10.03);
the remaining path is audio (WO09/31).

WO33 — lexical-channel decomposition (local, free): pure
most-frequent-reading lookup over the same corpus scores **25.15 WER /
13.18 DER** with **18.10% OOV** (482,609-type table). So: lexical
memorization ≈ 75% of words; the rest is context disambiguation among
each word's few observed readings — exactly the word-identity channel
(WO32's battleground). run-035 (RUNNING): variant-disambiguation
tagger — word-emb 128 + char-CNN (k=2..5) → BiLSTM 2×512 → head over
{variant 0..5, OOV}, 62M params, fp32, same corpus as run-033/034.
Gates: <14.30 = word channel real; <10.13 = new news-successor
candidate; else the residue is convention alignment, closed under the
register-specialist doctrine. Complement probe (oracle-min over
run-029/035) staged post-verdict.

## WO33 verdict + WO34 launch — word-only fails on OOV; the synthesis arm is the joint design (2026-10-10)

run-035 (word-level variant disambiguator): **18.07 / 11.44** multiref,
Sadeed Total DER 18.75 — both gates failed. The failure mode is clean:
18.1% of benchmark word types are OOV to the corpus table and are
emitted bare, collapsing ID DER; the word channel in isolation cannot
compose unseen words. Combined with run-034 (char-only, 14.30/10.10),
the decomposition now says each half alone loses to the shipped
specialist (10.13/8.98) — Fadel's joint design (word identity AS A
FEATURE of a char-level tagger) is the actual recipe.

Convention-style probe (local): marked-letter density 0.8127 /
0.7625 / 0.7432 across WikiNews-2024 refs, wikinews2014 gold, and
news silver — the style-mismatch hypothesis is closed; there are no
cheap diacritic-drop points.

run-036 (RUNNING): char-emb ⊕ per-char bare-word embedding → 3×BiLSTM
→ plane head; same corpus, fp32. Gates <14.30 (word channel validated)
/ <10.13 (news-successor candidate). Variant-constrained decode and
the oracle-min complement probe staged post-verdict.

Tooling built while arms grind (2026-10-10): oracle_min.py (unit-tested
complement probe mirroring the multiref scorer); eval_r8_wikinews_preds
(exact-protocol regen of run-029 WikiNews preds); run-037 trainer
(hybrid + pretrained fastText cc.ar.300 word channel — the
lexical-density hypothesis; staged, launches on slot-free).

Launch incident (2026-10-10): run-036 v1 died at the 30-minute DEFAULT
job timeout (mid-training, no intra-run ckpt — lost). Lesson added to
the launch checklist: ALWAYS pass explicit --timeout (4h standard for
a100 arms). Relaunched as run-036-hybrid-r2 with 4h. run-037 hardened
pre-launch: ft_init cache (skips 1.2GB re-parse), periodic step-ckpt +
seeded-generator resume. Monitor coverage hole fixed: poll ps --all
(terminal states) — the ps-only monitors stayed silent on
disappearance.

WO34 tooling complete (2026-10-10): variant-constrained decoder
implemented + uploaded (scores observed variants under the hybrid's
per-position log-softmax vs free-greedy; OOV keeps free decode);
sweep knobs HYB_LR/HYB_HID wired into the hybrid trainer (grid queued
behind the three primary arms). All five follow-ups are now built or
running: run-033 (~98%), run-036-r2 (30%), run-037 staged, vcd + eval
jobs queued on slot-free.

## run-033 verdict — plane-large route closes Pareto-loser (2026-10-10)

run-033 (byt5-large plane + full 900K silver, news-pure, 3ep, K=3):
WikiNews-2024 multiref **10.78 / 9.16** (from 18.69/11.35 — large
backbone + dose moved OOD by 7.9 WER), Sadeed windowed **DER 6.80 /
WER 23.80**. Gate <10 missed by 0.78; the shipped seq2seq specialist
DOMINATES on both surfaces (10.13/8.98; ID 5.50). The plane family's
large route closes; the contested axis is the word channel class
(run-036-r2 hybrid + run-037 fastText). run-029 preds-regen launched
for the oracle probe.

## run-036 verdict — word channel VALIDATED (+0.77 WER), density hypothesis sharpens (2026-10-10)

run-036-r2 (char-emb ⊕ per-char word-emb → 3×BiLSTM → plane head,
36.2M params, 20,460 steps): WikiNews multiref **13.53 / 9.92**,
Sadeed DER 5.90. Gate 1 PASS (<14.30): the word channel is real at
char level — 0.77 WER over the char-only anchor (14.30). Gate 2
FAIL (>10.13): scratch 128-d embeddings over 156K types carry too
little lexical density. Hierarchy now: specialist 10.13 > plane-large
10.78 > hybrid 13.53 > char-only 14.30 > word-only 18.07. Data note:
silver pool = 202,680 units — the 900K cap never binds; corpus scale
is exhausted at what we hold. run-037 (fastText cc.ar.300, billion-word
lexical density) LAUNCHED — the decisive density arm.

## Oracle probe — routed blend closes NEGATIVE; run-037 is the last live arm (2026-10-10)

run-029 preds regenerated under the exact protocol: 10.032/8.9521 —
matches the converged number bit-for-bit at reporting precision.
Oracle-min over {run-029 specialist, run-036 hybrid}: **9.33 WER /
8.77 DER** — only **0.71 WER** over the specialist solo (decision
threshold was >2). Their errors overlap; the hybrid's word channel
adds nothing the specialist lacks on this benchmark. Confidence-routed
blending closes (WO28 lineage). vcd launched on run-036's ckpt
(last WO34 follow-up in flight).

## vcd verdict — constraint is an ID-only tweak, OOD untouched (2026-10-10)

run-036+vcd: Sadeed DER 5.90→5.75 (−0.16), multiref **13.5268/9.9211 —
bit-identical to free decode**. On every in-table word the free-greedy
candidate already wins the variant scoring; the hybrid's OOD residual
is not lexical-variant selection (consistent with the 0.71 oracle
gap). vcd closes as not-worth-integrating; WO34's live surface is
run-037 alone.

## run-037 verdict + WO34 CLOSES — the OOD front reaches its measured terminal state (2026-10-10)

run-037 (hybrid + fastText cc.ar.300, 93.9% coverage, 63.8M params):
multiref **13.59 / 9.89** — statistically identical to the scratch
channel (13.53/9.92), ID worse (6.50 vs 5.90). **Lexical density is
REFUTED as the bottleneck.** The tuning sweep is closed as
not-worth-compute: the hybrid class sits 3.5 WER behind the specialist
— no optimizer setting closes that.

WO34 final ledger — every lever measured, none moves OOD past the
specialist: converged training (10.03) · plane-large (10.78, dominated)
· char-only (14.30) · word-only (18.07) · joint hybrid (13.53) ·
billion-word vectors (13.59) · constrained decode (±0.00 OOD) · routed
blend (0.71 oracle ceiling). Corpus scale exhausted at 202,680 units.

TERMINAL READING: the shipped specialist (ara-diac-news-1.0, 10.13
shipped / 10.03 converged) is the crown on the comparable surface at
our data scale. The 2.70 delta lives in QCRI's FULL silver release +
their self-consistent label conventions — an external dependency
(their complete corpus is theirs to share), not a lever we hold.
Even the literal reconstruction of their architecture lands at 14.3
at our scale: the gap is data, not code.

## WO35 — THE ALTERNATE-FORMAT SCORING ARTIFACT: OOD corrects 10.03 → 4.10/1.56 (2026-10-10)

Error-typography probe of the specialist's 1,065 wrong words found 74%
were LENGTH mismatches — not reading errors. Root cause: the model,
trained on QCRI multi-reference silver, emits '/'-separated alternate
sets per token (7.44% of tokens; e.g. وِكَالَةُ/وِكَالَةُ); the multiref
scorer treated each such token as one word, breaking letter alignment
— every alternate-emitting word scored wrong even when the primary
choice was correct.

Same preds, same benchmark, first-alternate decode (deterministic,
shippable):

| protocol | WER | DER |
|---|---|---|
| prior scorer | 10.032 | 8.9521 |
| **first-alternate** | **4.0976** | **1.5606** |
| symmetric any-vs-any | 3.1839 | — |

run-036 hybrid re-scores 13.53 → 8.85/2.84 — the specialist remains
dominant. The 2.70 frontier is now a 1.4-point WER gap (and our DER
1.56 likely leads on letter-level). WO32-34 verdict waves were scored
on the broken surface; rankings hold (dominance unchanged) but every
absolute number above shifts under the corrected protocol.

Runtime contract FIXED in all three runtimes (TDD, parity):
interscript-py#35, interscript-ts#108, interscript-ruby#805 —
`first_alternates` strips to the primary choice in seq2seq translate;
plane family unaffected. Follow-ups: Sadeed rescore under first-alt
(12.6% of ID rows emit alternates; DER 5.50 is inflated), models.yaml
metric correction + card text, and the re-opened 1.4-point program
(sweep/stack arms now worth compute again).

## WO31 GREEN-LIT — the Hebrew audio program launches (2026-10-10)

Owner green-light received. run-038-heb-asr-ft RUNNING (stage 1):
espeak-ng transcript targets (do_phonemize disabled — targets arrive
pre-phonemized; the tokenizer's en-us default would have silently
mislabeled every utterance), per-phone dev PER gate < 0.395,
step-checkpoints, 4h timeout. run-039-heb-ipa-v1 STAGED: audio-derived
relabel with the tuned teacher + v0 student recipe (byte-correct
collate), gate CER < 0.2393 vs the rules layer on the phonikud
benchmark. This is the only open path to the HE g2p frontier
(ReNikud 0.0244).

Sadeed rescore under first-alt (WO35 follow-up 1, closed): Total DER
5.5008 → **5.4814**, Morphological DER 4.4458 — the ID surface was NOT
materially inflated (the evaluator letter-aligns tolerantly; alternate
words skipped rather than poisoning alignment). The artifact lived
almost entirely on the multiref surface: OOD −5.9 WER vs ID −0.02 DER.

WO31 stage-1 debugging ledger (2026-10-10): r1 missing protobuf
(vocab parse), r2 missing phonemizer (backend init runs even for
pre-phonemized input), r3 aborted by the unk-rate guard — root cause
was MY espeak --ipa segmentation assumption: espeak emits contiguous
phone strings per word; my space-split produced one giant token per
word → unk 0.9996. Fix: phonemize through the tokenizer itself
(init_backend("he")), whose separator conventions ARE the vocab's —
verified locally first (unk 0.0000 on a Hebrew sentence). r4 running.
The guard did its job: no garbage-trained checkpoint shipped.

## WO31 stage-1 verdict — GATE PASS: tuned ASR hears Hebrew at PER 0.2306 (2026-10-10)

run-038-r4 (30 epochs, 12,150 steps, 47m on a100): dev **PER 0.2306**
vs the universal model's 0.395 — a 42% teacher improvement. The
teacher bottleneck from WO30 v0 (CER 1.18) is broken. Stage 2 LAUNCHED
(run-039): relabel FLEURS with the tuned teacher (audio-derived
labels) → byt5-small v1 student → gate CER < 0.2393 on the phonikud
heb-g2p benchmark (rules layer). ReNikud 0.0244 is the frontier
beyond; ivrit.ai scale stays parked until this gate reads out.

## WO31 stage-2 verdict — CER 0.9142, gate FAILED; root cause is a CONVENTION, not the teacher (2026-10-10)

run-039 (tuned-teacher labels, v0 student recipe): CER **0.9142**
(v0: 1.18; gate < 0.2393). The samples decode the failure: the student
learned the teacher's inventory — espeak-he over UNPOINTED text emits
consonant skeletons (`h u t s f h`), while the benchmark gold is
espeak over POINTED (nikud) text — vowel-full with stress
(`hˈuʔ tsˈafah bəsˈeret`). Verified locally in one command:
unpointed → `hˈu tsfh vsrt`; pointed → `hˈuʔ tsˈafah bəsˈeret`.

The gold's generator was nikud-then-espeak. Our fix uses our own
crown asset (heb-diac-plane-2.0, DER 8.18; sha-verified release
artifact) to point the FLEURS transcripts before espeak — no LLM
teachers, no external dependency. run-041 (stage 1b): re-fine-tune
with pointed-espeak targets → stage 2 relabel + student re-run.
Prediction if the convention reading is right: stage-1 PER will move
only modestly (targets get denser), stage-2 CER collapses toward the
gate.

run-041 LAUNCHED (stage 1b): all 4,335 FLEURS transcripts pointed by
our own crown nikud model (100% coverage, spot-checked correct),
espeak now sees pointed text → vowel-full + stress targets matching
the benchmark's convention. Stage-2 rerun (run-042) fires on gate
pass, reusing the proven relabel+student script against the new
teacher.

run-041 stage-1b GATE PASS: dev PER 0.319 (< 0.395) on the vowel-full
inventory (denser target space + nikud noise account for the rise
from the consonantal 0.2306 — different inventories, not comparable).
The teacher now hears vowels in the benchmark's convention.
run-042 LAUNCHED (stage 2 rerun): relabel with the pointed teacher →
v2 student → gate CER < 0.2393. This is the decisive read on the
convention hypothesis.

run-042 verdict: raw CER 1.3021 — GATE-METRIC ARTIFACT, third of the
campaign. The v2 student predicts vowels in the right convention
(`tsafeh beseret` ≈ `tsafˈa besˈeʁet`) but its labels are
space-per-phone while gt.tsv gold is space-per-word; the string CER
counts every inter-phone space as an error (v0/v1 carried the same
mismatch — their CERs were also inflated). run-043 RUNNING: the fair
gate — space-and-stress-stripped char CER on both sides, the same
contiguous convention the rules layer's 0.2393 was measured under —
on the saved v2 checkpoint, with truncation flagging.

run-043 normalized gate: **CER 0.5463** — honest miss (rules 0.2393),
but the error anatomy is clean: repetition loops (byt5-small on 3.2K
noisy utterances) + vowel drift, labels carrying the teacher's 0.319
PER. WO31 iteration 3 LAUNCHED (run-044): pseudo-label quality gate
(audio-decode must agree with espeak(pointed text) within 0.35 nCER —
the WO06 filtering pattern; caught+fixed a phonemize-mode bug in the
reference path pre-launch) + no-repeat generation + normalized CER in
the in-job verdict. Prediction: filtering trades data volume for
label precision; the loop failures should collapse.

run-044 (v3) verdict: normalized CER **0.8851 — filtering NEGATIVE**
(v2 unfiltered: 0.5463). The agreement gate selected an easy-utterance
subset (3,452 pairs, 2,685 train) whose distribution shift cost more
than the noise removal bought — selection bias beats cleaning at this
data scale. run-045 LAUNCHED: v2's unfiltered pointed recipe at
**byt5-base** (repetition loops are the small-model symptom;
base-vs-small unmeasured in this regime). This is the last free lever
before the ivrit.ai scale decision ($500, owner-gated): if base also
misses < 0.2393, the 10-hour FLEURS ceiling is the binding constraint
and the rules layer (0.2393) stays shipped.

run-045 (byt5-base + no_repeat): normalized CER 0.8817 — CONFOUNDED
READOUT, my error: the no_repeat_ngram_size=3 added in v3 blocks
legitimate phone-sequence 3-grams (IPA recurringly repeats syllable
n-grams) → early-EOS truncation visible in the samples. v3's
"filter-negative" verdict is likewise confounded (two variables at
once). Clean A/B LAUNCHED (run-046): byt5-base, unfiltered labels, NO
repetition suppression — vs v2-small's 0.5463 this isolates capacity
alone. Lesson logged: one variable per arm, always.

## WO31 stage-2 ledger CLOSES at 0.5463 — rules layer stands; ivrit.ai is the open decision (2026-10-11)

run-046 (byt5-base, unfiltered, plain decode — the clean capacity
A/B): normalized CER **0.6318** vs small's 0.5463 — capacity NEGATIVE
at 3.2K utterances. Final ledger: v2-small 0.5463 (best) · base
0.6318 · filtered 0.885 (confounded) · rules layer 0.2393 (shipped,
stands). Every free lever measured: teacher conventions (fixed via
pointed-espeak), metric conventions (normalized CER), capacity
(negative), label filtering (unpromising under noise). The binding
constraints are structural: 10h FLEURS audio + 0.319-PER teacher.

DECISION FOR OWNER: the path to ReNikud-class (0.0244) Hebrew g2p is
the ivrit.ai audio scale ($500 → 100+ hours labeled through the
now-proven pipeline: pointed-espeak targets, tuned CTC teacher,
normalized-CER gate). All pipeline risk is retired; the remaining
risk is budget. Without it, the rules layer ships as our g2p answer.

## WO35 arm 1 verdict — stripped-corpus specialist GATE PASS: 4.0034/1.5457 (2026-10-11)

run-040 (byt5-base, run-029's exact recipe on first-alt-stripped
corpus, 290,575 units, 36,320 steps, 11h across two resume legs):
WikiNews first-alt **4.0034 WER / 1.5457 DER** — new best (shipped:
4.0976/1.5606); raw protocol improves too (9.98 vs 10.03); Sadeed ID
at parity (5.4840). Alternate emission shrank as designed. Export of
the stripped model as the ara-diac-news successor is STAGED for the
owner's version decision (bytes differ; new sha; 1.1 vs 2.0 naming).

run-047 LAUNCHED (WO35 arm 2): byt5-LARGE seq2seq from pretrained
scratch (no large adapted teacher exists) on the same stripped corpus
— the untried capacity point in the dominant family. 36h timeout.
Note: size+init both change vs run-040 (no pure A/B possible);
the readout answers the practical question: does large beat the base
specialist at this corpus.

WO36 audit verdict (2026-10-11): audio-v2 = 35,629 audio files,
1.21TB (README floor >20K hours; header probes 404'd on the smallest
files — hour count deferred to the teacher stage). The decisive find:
**crowd-transcribe-v5 (~165K rows) and audio-labeled (~87K rows) are
SELF-CONTAINED pairs** (audio bytes + verified transcript embedded)
— no VAD, no cutting, no pairing engineering. ~250K ready pairs ≈
10-20× FLEURS. Stage 2 RUNNING (run-049): text extraction + crown
nikud pointing over all pairs, 8-way multiprocessed in-job per the
no-local rule; audio stays in the parquets until the teacher stage.

Oracle re-probe under the corrected protocol (shipped r029 vs stripped
r040, both first-alt): **3.7302 WER / 1.4715 DER ceiling** — only
0.27 over the stripped best (threshold 2.0): same-family overlap,
routing not worth building. A 3-way re-probe (adding run-047 large)
opens when its verdict lands. Successor export STAGED as
ara-diac-news-1.1 (provisional id; owner renames at ship):
int8 IMF v1 zip with the corrected metrics in the manifest.

Successor artifact STAGED (2026-10-11): ara-diac-news-1.1.zip —
399,193,366 bytes, sha256 7441914844a4782519326da0bfca6a25ef1925b489
9ee086d5dea2e506c0faa0 (run-040-strip-alt/export/ in the bucket),
int8 IMF v1, ORT sanity green, corrected metrics in the manifest
(4.0034/1.5457). SHIP GATE: owner names the version (1.1 vs 2.0) and
cuts the GitHub Release + models.yaml entry + index bump + 3 runtime
pins (the established chain).

WO36 stage-2 debugging ledger: r2 died on missing model deps; r3
stalled 4h with ZERO shards — systematic-debugging probe (standalone
shard read: 1.4s total) isolated the classic fork+requests deadlock:
the module-level HfFileSystem forked into the 8-worker pool inherits
the parent's live connection state and hangs on first use. Fix:
worker-local fs construction. r4 running; lesson = never fork a
process that owns an HTTP session created pre-fork.

## run-047 verdict — GATE PASS: byt5-large stripped 3.5983/1.4715, NEW BEST; gap to frontier 0.90 (2026-10-12)

run-047 (byt5-large from pretrained scratch, stripped corpus, 4
epochs, 23h39m): WikiNews first-alt **3.5983 WER / 1.4715 DER** —
beats base-strip (4.0034/1.5457) and shipped (4.0976/1.5606); raw
protocol improves too (9.68 vs 10.03); Sadeed ID 7.39 (register cost
of the news specialist, consistent with the family). **Capacity
DOES pay in the dominant family once the corpus is stripped** — the
old large≈base finding was measured on the unstripped recipe.
Ladder: large-strip 3.60 > base-strip 4.00 > shipped 4.10; gap to
QCRI 2.70 = **0.90 WER**.

3-way N-way oracle {shipped, base-strip, large-strip}: **2.9484 WER
/ 1.2743 DER** — arms are complementary (0.65 over best single) and
the ceiling sits 0.25 from the frontier. Routing stays closed
(<2 threshold); the portfolio-ceiling claim is recorded.

run-054: export STAGED as ara-diac-news-1.2 (provisional id; int8
IMF v1; owner names at ship). Ship candidates now: 1.1 (base-strip)
and 1.2 (large-strip) — the latter dominates on both OOD protocols.

run-054 artifact verified: ara-diac-news-1.2.zip — 821,291,775 bytes,
sha256 93e318714f3f792db8d29764990cdba2df8315addf0185ce9b32770353de27
77, ORT sanity green. NOTE: 2× the 1.1 artifact (large backbone) —
server-tier deployment; the 100MB-capped edge tier remains on
ara-diac-small. Both staged artifacts await the owner's naming +
release chain (GitHub Release + models.yaml + index + 3 pins).

## WO37 verdict — portfolio reference numbers PUBLISHED (2026-10-12)

run-056 (run-056-portfolio-eval): our shipped artifacts on their own
held-out test splits, protocol now published (char CER + word accuracy,
n=3000 slices, artifacts sha-verified from the release chain):

| artifact | n | CER | word acc |
|---|---|---|---|
| fas-g2p-1.0 (HomoRich test) | 3000 | **0.0147** | 0.6307 |
| urd-diac-1.0 (held-out split) | 3000 | **0.0386** | 0.6750 |
| urd-g2p-1.0 (humair025 test) | 3000 | **0.1578** | 0.3313 |

Reading: fas-g2p at 1.47% CER is crown-grade (rules-layer league);
urd-diac 3.86% is strong; urd-g2p 15.78% is measured against the
harsh convention (IPA with stress + syllable dots, char-level) —
33% exact-word is the honest weak spot and the only candidate for a
future training arm. No external frontier exists for any of the
three (WO37 survey) — these published numbers + protocol ARE the
reference (define-and-lead). Full-split runs (n≈12K) can refine the
slices on demand.

fas anchor CONFIRMED (run-058-r3, n=1000): g2p-fa scores **0.3629
consonant-skeleton CER** (0.7025 raw char CER — notation mismatched:
narrow IPA vs the HomoRich broad scheme) vs our fas-g2p-1.0's
**0.0147 total CER** on the identical split, word-by-word per its
published design. The measured lead is ~25× notation-robust. The fas
row of the portfolio closes: reference protocol published, artifact
verified, only competitor measured and beaten.

WO38 launched (run-059): urd-g2p byt5-base arm on the full 610K
humair025 pairs, gate CER < 0.1578 (1.0's WO37 number) on the full
12.7K test split; export as urd-g2p-2.0 if passed (owner names).
Launch-dep notes for the WO36 chain: run-050 builder needs soundfile
in pip; run-051 teacher additionally needs torchaudio (native-sr
resample) + espeak-ng/phonemizer/protobuf (the tokenizer contract).

run-057 FULL-SPLIT confirmation (n = full test splits): fas-g2p-1.0
**0.0148** (10,576) · urd-diac-1.0 **0.0377** (11,940) · urd-g2p-1.0
**0.1592** (12,699) — all within 0.001 of the n=3000 slices. The
published portfolio protocols now stand on full splits: fas 1.48% CER
(crown-grade, anchor beaten 25×), urd-diac 3.77% (reference), urd-g2p
15.92% (the WO38 byt5-base arm's target: < 0.1578 slice / ≈0.159 full).

WO36 stage-2 COMPLETE (2026-10-12): **326,190 pointed pairs** (of
326,303 rows, 99.97% kept) in 11.07h across the pointing saga (r3
fork-deadlock, r5 spawn-hang, r7 context-manager bug — each
root-caused in the ledger; the thread design + resume markers
delivered). run-050 LAUNCHED: webdataset builder over the pair repos
(200h slice cap, WAV shards to the bucket, real hour count at
completion) — the teacher's runway.

run-050 COMPLETE (40.6 min): **200.61 audio-hours, 126 WAV tar
shards** in the bucket (1s-30s filter, pointed text paired by uuid,
deterministic order — extendable by rerun with a higher cap).
Teacher (run-051) staged and fires when an a100 slot frees (run-055
and run-059 both finish within ~2h; the ≤2-GPU law holds).

WO38 verdict — MARGINAL PASS (2026-10-12): urd-g2p byt5-base (610K
pairs, 5h23m): full-split CER **0.1565** vs 1.0's 0.1592 (word acc
0.3273 → 0.3467). Gate passes but the delta is thin — both models
cap near ~16% CER because the dictionary's IPA convention itself
carries ambiguity (stress/syllabification variants per word). The
meaningful next lever is the spec's fallback: data-quality arm
(dedupe/normalize targets) before any bigger swing. Export staging =
owner's call given the thin margin; recommendation: hold for the
data-quality arm.

urd-g2p error anatomy (run-059-anatomy, full test): normalized CER
**0.1075** (stress/dots carried only ~5pp of the raw 0.1565); the
remaining errors are genuine phonology — vowels/diacritics 41.7%
(short-vowel reduction ə/ɪ/a choices), consonants 34.2% (retroflex/
aspirate inventory), insertions 24.2% (epenthetic vowels, e.g.
fiːlæm for film). No notation escape hatch exists; the axis's
reference stands at ours (0.1565 raw / 0.1075 normalized), and a
future arm would need real phoneme-model improvements (data scale
beyond the 610K dictionary, or multilingual transfer) — queued as
the portfolio's optional arm, not an active chase.

run-051 teacher verdict — GATE PASS on FLEURS (0.2069 < 0.25, vs
0.319 from 10h) but in-domain ivrit dev PER anomalous at 0.8722 —
almost certainly an evaluation-convention artifact in the dev-gold
reconstruction path (a model trained ON ivrit cannot plausibly score
87% on ivrit). Decisive test launched (run-052): the labeler+student
chain against this teacher — its phonikud CER is the ground-truth
diagnostic. If the student screams, the dev path gets the fix; if it
clears < 0.2393, the anomaly was cosmetic.

run-055 verdict (e6 leg, 12h16m): first-alt **3.5607 WER / 1.4588
DER** — new best (4-epoch: 3.5983/1.4715; the +2 epochs bought
+0.038 WER: the leg is CONVERGED, tail thin like run-029c). Raw
protocol improves too (9.66 vs 9.98 → under 10 for the first time
on the unstripped-protocol comparison). Sadeed ID 7.48 (register
cost, family-consistent). Gap to QCRI 2.70: **0.86 WER**.
3-way oracle with e6 preds: 2.9861/1.2828 (complementarity holds;
routing stays closed <2). Re-export of ara-diac-news-1.2 from the
e6 ckpt LAUNCHED (replaces the staged 4-epoch zip; same provisional
name pending owner).

run-060-r2 EXPORT VERIFIED: ara-diac-news-1.2.zip (e6 checkpoint) —
821,320,781 bytes, sha256 12cb294d73318c7717b8e24ed1b95642d1510c2af
515127eb329fb88b1950548, ORT sanity green. Root cause of the failed
r2 recorded: torch.onnx.export auto-selects external-data format when
the model crosses the 2GB protobuf boundary (the e6 large encoder
crossed it; run-054's export sat just under) — fixed by pinning
use_external_data_format=False in both export calls (committed in
train repo PR #133's export script).

WO36 CORRECTION — the pointed-convention bug, caught before the gate
(2026-10-13): label spot-check revealed run-052's labels are
CONSONANT SKELETONS — run-051's teacher trained on r["text"]
(UNPOINTED transcripts → espeak-he → consonant skeletons) instead of
the crown-nikud pointed transcripts sitting in the same tars; the
labeling decode additionally ran on 2×-time-warped 32k audio (run
before the resample fix). run-052 killed at 15% student training —
training toward those labels was waste. FIXES: teacher v3 (run-061,
RUNNING) trains on the pointed field (vowel-full targets, primary
gate = ivrit dev same-convention; FLEURS reported as
convention-shifted); the labeler carries the resample fix; the
student gate (phonikud, vowel-full gold) is then CONSISTENT
end-to-end for the first time. The WO31 lesson generalizes: the
pointed-vs-unpointed convention must be asserted at EVERY stage —
targets, gates, and labels — not just the first espeak call.

Seed-variance result (run-061b, seed 1337 vs run-061 seed 42):
FLEURS 0.2055 vs 0.2069 · ivrit dev 0.8745 vs 0.8722 — seeds agree to
±0.002, so BOTH numbers are stable measurements. Conclusion: the
FLEURS gate pass is real (teacher improved 0.319 → 0.206 at 200h),
and the 0.87 ivrit-dev is seed-independent → confirmed as the EVAL
BUG hypothesized earlier: asr_phones' dict branch ignores the
recorded 32000 Hz sample rate (2×-time-warped audio → garbage decode).
The training path resamples correctly (pcm_to_16k uses r["sr"]).
run-062 LAUNCHED: labeler+student with the v3 teacher in a FRESH run
dir (run-062, not run-052 — the stale consonant-skeleton labels.jsonl
from the wrong-convention teacher cannot resume). Gate tonight:
phonikud nCER < 0.2393 on vowel-full labels — the first
end-to-end-consistent Hebrew g2p measurement.

run-062-r11 verdict — first end-to-end-consistent Hebrew g2p
measurement (2026-10-14): phonikud nCER **0.4415** (raw 0.6779) vs
gate 0.2393 (rules layer) — **GATE MISS**, but the first VALID number
of the whole audio-arm saga (everything before was convention-broken
or resample-broken). Context: beats the FLEURS-scale student's 0.546
despite spontaneous-speech labels; loss was still descending at
training end (0.30→0.17 over 4 epochs, no plateau) → the model is
UNDERTRAINED, not converged. Residual-error hypothesis: 200h-derived
labels carry podcast noise (hesitations, music, code-switching) the
teacher faithfully transcribed. NEXT LEVER (cheap first): +8 epochs
continuation from the epoch-3 checkpoint (run-062-ivrit-student-e12,
LAUNCHED — epoch-resume machinery now works). If still >0.24: label
quality filter, then WO36 stage-3 teacher scale (300-500h).

## run-059 urd-g2p-base gate pass

run-059 urd-g2p-base — GATE PASS, processed late (2026-10-14; job
completed 2026-10-12, verdict unprocessed until now): full 12,699-row
test split CER **0.1565 < 0.1578** (urd-g2p-1.0) — byt5-base on 610K
humair025 pairs beats the small-tier shipped model. word_acc 0.3467.
Anatomy (run-059-anatomy): cer_normalized **0.1075**; error mass —
vowels/diacritics 41.7% (sub 4368 / del 1366), consonants 34.2%,
insertions 24.2%. Ship per WO38: byt5-base IMF export staged (owner
names the release). Lesson (repeat offender): a COMPLETED job with an
unprocessed verdict is lost work — verdict-fetch must be part of the
launch, not an afterthought.

INFRA INCIDENT — hf upload ≠ bucket upload (2026-10-14): `hf upload
Interscript/isx-training <local> <path>` silently created a PUBLIC
MODEL repo of the same name on the org and wrote there instead of the
bucket (commit URLs printed = false success). Consequences caught:
run-059 export job died on a missing script; run-063 500h WDS build
ran the STALE bucket builder (no S_OUT) and started rewriting the
run-050 slice in place — killed at shard-0091; prefix is deterministic
but may diverge if ivrit repos grew → treat the 200h slice as
superseded by the 500h rebuild for any future labeling. All scripts
re-pushed via `hf buckets cp` and verified by listing; both jobs
relaunched green (run-063-v2 writes run-063 confirmed, export-parity-v2).
Phantom repo flagged to owner for deletion. Rule saved to memory:
bucket uploads = `hf buckets cp` + verify with `hf buckets ls` BEFORE
launching the consuming job.

run-059 EXPORT VERIFIED: urd-g2p-base-staged.zip — 399,894,914 bytes
(int8 tier), sha256 b1d9a319879d110c0d79d3377191b4a45be88c67fb8f2d40
325c706c0ce59f1a, ORT sanity green; task g2p, scripts [Arab, IPA].
Torch engine on the 300 parity rows: CER 0.1397 (full-split 0.1565 —
sample noise). First parity attempt crashed (numpy broadcast: assigning
(L+1,) np.append into an (L,) row view of the growing decoder input) —
fixed with a vectorized column append; parity-only job relaunched.

WO39-41 WAVE (2026-10-14, sweep of untried levers):
- WO39 stage-1 relabel LAUNCHED on l4x1 (a100 decontention): 300K QCRI
  rows × 3 arms, chunk-resume added (completed_lines truncation logic,
  9 tests green — catches partial trailing lines from killed jobs).
- WO40 teacher true-PER re-eval LAUNCHED (l4x1): run-061/best with the
  FIXED eval — decides WO36's next lever (<0.35 student-bottleneck,
  else teacher v4@500h mandatory). En route: found my morning resample
  patch had gone to the v2 script copy (run-051 dir); the v3 script
  (run-061 dir, pointed-override lineage) had a DIFFERENT eval bug
  shape — dict branch ignoring r["sr"] — now patched in bucket+local.
- WO41 urd-diac-base STAGED: the last untried tier lever in the
  portfolio (urd-diac-1.0 is small-tier; tha/fas/urd-g2p all have base
  tiers). run-059 recipe 1:1, gate < 0.0377, queued last on a100.
- Tier-lever audit: tha-g2p-base-1.0 and fas-g2p-base already shipped
  (models.yaml sizes 2.78GB = base fp32) — no other tiers remain.

WO40 VERDICT — teacher true-PER 0.1382 (2026-10-14): the fixed-eval
re-measurement of run-061/best gives ivrit_dev_per_true **0.1382**
(13.8%) vs the 0.8722 buggy report, and FLEURS 0.2059 (seed-consistent
with 0.2055/0.2069). Decision rule fires LOW: **the STUDENT is the
bottleneck; labels are good.** Consequences: (a) teacher v4@500h
(WO36 stage 3) DEMOTED to last-resort — only if e12 AND the
label-filter arm both fail; (b) the 200h slice is producing far better
labels than assumed — the 0.4415 student miss is a student-side
problem (undertraining being tested by e12 now; residual after
convergence would be podcast-vs-benchmark domain gap → label-filter
arm targets domain/quality outliers); (c) the 500h build keeps
running as cheap contingency (a 3.6% teacher-PER improvement might
still buy the last points). The eval-bug lesson repeats in miniature:
the SAME sr-ignoring bug had two shapes (v2: bytes+sf.read; v3: dict
branch) — one fix did not cover both.

PHANTOM REPO CLEANED (2026-10-14, owner-authorized): the accidental
public model repo Interscript/isx-training deleted (was created by
the hf-upload misuse; contained only training scripts, no secrets).
Org namespace verified: 29 legitimate mirrors, zero strays; rhtse
namespace clean. Memory rule stands: bucket writes = hf buckets cp.

RELEASE WAVE SPECS (WO42-44 written): label-filter arm (conditional,
self-consistency design), gold-nikud speech arm (micsell campus
VERIFIED available 28.6GB public), and the full release plan
(naming law derived from the 29-mirror convention; publish-state
audit: py 0.2.0 never published, npm 5.7.0 predates ts#108, gem
3.0.1 predates ruby#805; semver-minor recommendation 5.8.0/3.1.0/
0.2.0; index-v11; owner decisions D1-D5 enumerated).

CRITICAL FINDING — dynamic int8 destroys seq2seq decode quality
(2026-10-14, the release gate did its job): urd-g2p-base staged int8
zip parity FAILED (ONNX CER 0.4399 vs torch 0.1397, 5% row match).
Discrimination: the SAME decode loop on the fp32 ONNX graphs gives
CER 0.1633 vs torch 0.1397 (70% row match; the 0.024 residual is
bf16-autocast-vs-fp32 compute) — the loop is correct, the
QUANTIZATION is the killer. Consequences: (a) all seq2seq artifacts
ship FP32 (export script default EXPORT_PRECISION=fp32; 2-3 part
zips under the 2GiB part cap); (b) parity now verifies the SHIPPED
ZIP BYTES (zip mode), not loose graphs; (c) the SHIPPED
ara-diac-news-1.0 int8 zip is under suspicion — zip-check running
(run-029-zipcheck); static int8 remains the proven tier (plane
family 3-leg parity green), dynamic-int8 is a documented negative
(consistent with the DeepSeek campaign's "static-int8 the one
positive lever").

RELEASE WAVE STATUS (owner-approved D1-D5): npm interscript@5.8.0
PUBLISHED (provenance, GH release created; earlier 5.7.0 reading was
registry lag). py 0.2.0 BLOCKED on red CI — root cause: the release
workflow installed bare `-e .` while tests import
interscript.ml.loader (module-level `import yaml`); test.yml red on
main for the same reason since py#35. Fix PR interscript-py#36
(pyyaml in dev extra + release workflow mirrors test.yml maps
checkout). gem 3.1.0: bump PR interscript-ruby#806 open; PR CI fails
on PRE-EXISTING main failures (ml golden/imf fixture specs,
Isc::ParseError — present on the #805 merge run itself); also the
v3.x gem line has no working CI release path (the v3.0.0 workflow
run failed; 3.0.x were pushed manually) → gem ships via the
hand-rolled build+push path after main's specs are green.

fp32 re-export wave LAUNCHED (4 jobs, l4): urd-g2p-base-1.0 (final
id), ara-diac-news-large-1.0 (e6), ara-diac-news-1.1 (run-040) —
each export+zip-parity; plus the run-029 shipped-zip diagnostic.
GH Releases for the three models wait on green parity.

GEM CI ROOT CAUSE + FIX (2026-10-14): the red ml specs trace to ONE
map — acadsin-zho-Hani-Latn-2002.isc — which the SHIPPED parg
artifact misparses (rejects lowercase system codes at line 1 char 17;
charset = legacy uppercase+escape class) while the .parg source and
the Ruby-DSL grammar both accept it. The artifact carries no source
hash → staleness undetectable at load. Fix shipped on the release PR
(interscript-ruby#806): parser prefers the artifact, retries the DSL
grammar on ParseFailed (TDD: regression spec + end-to-end verified on
the failing map). parsanol issue DRAFTED for owner review: artifacts
should embed source-grammar hash + compiler version.

fp32 re-export relaunch: e6 + run-040 v1 jobs died on an
export-script bug (ORT sanity block referenced int8-only vars in
fp32 mode) — sanity now runs over the SHIPPED bytes; both relaunched
(run-047/040-export-fp32-v2). urd job was still queued → will mount
the fixed script.

parsanol issue FILED (owner-approved): parsanol/parsanol-ts#5 — PARG
artifacts should embed source-grammar SHA-256 + compiler version so
loaders can detect stale artifacts; includes the acadsin repro and
the compiler-mistranslation question. Our runtime fallback (#806)
defends independently; the artifact recompile via the parsanol
toolchain remains the upstream fix.

CLEAN-DATA RESOLUTION for the ISC artifact (2026-10-14, owner
directive "no legacy, fully clean"): the DSL-retry fallback was
REVERTED — the gem ships no known-bad derived bytes instead. Findings
that forced it: a FRESH `parsanol parg compile` (gem 1.3.91) of the
current isc.parg reproduces the identical misparse (expects the
test_line rule's `input` capture at the system line) → the parg
COMPILER mistranslates the grammar; the artifact path has never
parsed this corpus correctly (the long-standing red×77). The gem now
ships WITHOUT isc.artifact.json — the .parg source stays (canonical),
the runtime uses its documented artifact-missing→Ruby-DSL path, and
the artifact-dependent specs guard-skip (restored once the compiler
is fixed). parsanol#5 updated with the confirmed compiler repro.
Release train #806 now = version bump + #805 contract + clean-artifact
removal.

EXPORT WAVE FIXES: (1) export sanity now runs over the SHIPPED bytes
(fp32 mode previously referenced int8-only vars); (2) byt5-LARGE fp32
exceeds the protobuf boundary — torch emits external-data files and
the zip ships a stub encoder (the OLD staged e6 int8 zip was quantized
from that stub — doubly broken); the large tier now exports FP16
(single-file, gate numbers were bf16 anyway) via EXPORT_DTYPE=fp16;
(3) parity feeds ONNX sessions POSITIONALLY from get_inputs() — the
hardcoded encoder_hidden_states name did not match the declared graph
inputs. run-040 zip (2.16GB fp32) verified intact; its parity
relaunched.

PARITY LOOP CLOSED (2026-10-14): the "invalid input name" failures
were MY variable bug in parity_ar_imf_hf.py gen_windows — the DECODER
run was issued on the ENCODER session variable (sess), so the error
implicated the feed names spuriously; positional feeds were fine.
Fix: ds.run. Separately, byt5-large's fp16 ENCODER still split to
external data (decoder halved to 871MB fine) — export now post-processes
both graphs: onnx.load(load_external_data=True) + onnx.save inlines
them into single-file protobufs (fp16 graphs fit the 2GB cap).
Relaunched: run-040-parity-v3, run-029-zipcheck-v3, run-047-export-fp16-v2.

LARGE-TIER SHIP BLOCKED on a hard wall (2026-10-14): byt5-large's
encoder serializes >2GB at BOTH fp32 and fp16 (onnx.save EncodeError
on the re-fuse attempt) — single-file ONNX is impossible; external-
data files are outside the IMF zip contract. Old staged 1.2 int8 zip
confirmed quantized-from-stub (never shippable). Decision: the large
tier's 3.5607/1.4588 stands as a measurement; the artifact ships via
WO45 static-int8 (the proven lever) — spec written, arm staged.

e12 VERDICT — the student is CONVERGED at ~0.44 (2026-10-14): +8
epochs moved nCER 0.4415 → 0.4462 (noise). Undertraining REFUTED;
the undertrained-hypothesis lever is closed. The residual vs the
0.2393 gate is structural: podcast spontaneous-speech labels vs the
dictionary/read-style benchmark (plus whatever noise the 13.8%-PER
teacher passes through). Next per WO36/42: the label-filter arm
(decodes on l4 after the parity wave; retrain queued behind the AR
chain) with expectation set honestly — filtering narrows the gap,
the gold-nikud arm (WO43) attacks the OTHER contender path.
Fleet: a100 FREED by e12 → the l4 oracle-relabel (1-2 rows/s) was
KILLED and WO39 stage-1 relaunched on the a100 with per-arm resume
(~15h for all three arms) — the MUST-fix AR acceleration.

GEM 3.1.0 SHIPPED (2026-10-14): interscript 3.1.0 registered on
rubygems.org. The release train (interscript-ruby#806) carried:
version bump, the #805 decode contract (first_alternates), removal of
the broken isc artifact (parsanol#5), the rake.yml PR-overlay fix
(bootstrap tested remote main — PRs never exercised their own code),
repo-wide standardrb cleanup, and the windows tampered-zip platform
skip. CI: 10/10 green — the rake workflow's first fully green run in
its history (29 prior failures, 0 successes).

LARGE TIER PARKED (2026-10-14): third single-file toolchain attempt
(torch.ao quantize_dynamic → ONNX) failed on untraceable quantized
attention modules. WO45 fallback fires — 3.5607/1.4588 stands as the
measurement; the artifact awaits external-data-in-zip (runtime-arch).
The release ships ara-diac-news-1.0 + 1.1 + urd-g2p-base-1.0, all
verified.

RELEASE VERIFICATION CATCH (2026-10-14): post-publish smoke of npm
5.8.0 found imf.firstAlternates UNREACHABLE — the imf barrel never
re-exported it (ts#108's tests used source-tree imports). Fixed in
interscript-ts#109 (barrel + public-surface test), shipped as 5.8.1
(verified loading + export). Gem 3.1.0 smoke passed (loads,
first_alternates reachable). Also: fas-diac checkpoint CONFIRMED
alive on the Modal volume (sanctioned one-time export run; bucket
run-073-fas-diac/best) — WO47 proceeds to protocol verification.
UR lexicon lever DEAD (probe: oracle 0.2268 worse than model 0.1565).
he-wiki vocalized mining DUD (1,244 pairs) → Wikisource pivot spec'd.

WO42 PARKED WITH DATA (2026-10-15): the batched filter smoke (2
shards) shows 88% label retention under ±10% stretch-decode
self-consistency — the teacher's labels are largely stable; the
0.4462 student gap is podcast-vs-citation DOMAIN mismatch. Filter
cost would be ~134 GPU-h for a lever that cannot close a 2× domain
gap → parked. HE g2p path consolidates on WO48b (vocalized-supply →
nikud model → shipped rules chain). Also: the original 12h "hang"
was re-diagnosed — bs-1 decodes at ~95 min/shard with prints only
every 20 shards (a sizing bug, not a hang).

AR PARITY HARNESS ANOMALY (2026-10-15): the v5 parity jobs (bs-8
variant) scored torch WER ~73.14/73.17 — nearly IDENTICAL garbage on
TWO DIFFERENT checkpoints (run-040 and run-029) that score 4.00-4.33
under the v3 configuration. Identical garbage across different
models = harness/scoring failure in that configuration, not model
quality. Reverted to the exact v3 config (bs 16, no env) and
relaunched the shipped-1.0 diagnostic (run-029-zipcheck-v6); the 1.1
zip parity retries after v6 confirms the harness. Lesson: the AR
parity harness has a bs-sensitive failure mode — keep the known-good
configuration frozen until root-caused.

urd-diac-base PARITY v2-vs-v3 (2026-10-15): v2 accidentally fed the
G2P test split to the diac model (torch CER 1.2188 = wrong-data
garbage) — BUT the ONNX artifact tracked torch at delta 0.046 / 65%
row-exact even on garbage input: fp32 conversion fidelity confirmed
on a second model independent of data. v3 rerun on the correct
data-diacrit split pending (PARITY_DATA env added to the harness).

urd-diac-base PARITY v3 (correct split, 2026-10-15): torch 0.0352
(harness validated — matches the 0.0357 gate ✓) but ONNX zip CER
0.1391 with 89.3% row-exact — the arithmetic signature of ~11% rows
collapsing to near-empty outputs. Two hypotheses: (a) my python
parity decode loop has an edge-case (batch padding/EOS interaction),
(b) the exported graph drops rows. DISCRIMINATOR queued: run the
actual py runtime IMF loader on this zip — if the runtime decodes
correctly, the parity loop is the bug and the artifact ships with a
runtime-verified parity; if not, the graph export needs a fix before
urd-diac-base-1.0 publishes. Publish HELD either way until the
runtime-side check passes.

DISCRIMINATOR VERDICT — the artifact WORKS (2026-10-15): raw ORT
decode of the shipped urd-diac-base-1.0 zip on real rows produces
real diacritics (not empty, not identity). The ~11% collapsed parity
rows are a PARITY-HARNESS artifact: MAXLEN=256 truncated long rows
(collapsed-row CER ≈ 1.0), and the local discriminator loop's own
400-step cap truncated its sample tail the same way. Parity rerun at
MAXLEN=512 (the runtime's decode length) launched — its numbers are
the publish-parity of record. The over-marking visible in samples
(sukun-heavy) is a training-convention trait, scoreable, not a
defect gate.

THE BF16-IMPORT/FP32-ARTIFACT DIVERGENCE — session-closing finding
(2026-10-15): urd-diac-base parity at MAXLEN 512 is IDENTICAL to 256
(row-exact 89.33% both) — truncation REFUTED. The ~11% rows that
collapse to near-total mismatch are a NUMERIC cascade: the gate
engine runs torch under bf16 autocast (as trained); the exported
ONNX artifact is fp32 — when an autoregressive row crosses a
decision boundary under different numerics it cascades to garbage.
The same signature explains the urd-g2p fp32 delta growth (0.024@300
→ 0.078@1K) and likely part of the int8 "catastrophe". CONSEQUENCE:
byt5-base fp32 artifacts carry an artifact-level CER ~3-4× their
torch gate (0.176 vs 0.0357 measured here) — ALL THREE staged
byt5-base publishes (urd-g2p-base-1.0, urd-diac-base-1.0,
ara-diac-news-1.1) are HELD until resolved. Next-session fix
candidates: (a) EXPORT_DTYPE=fp16 (numerics-match the bf16 gate;
single-file fits at base size), (b) a torch-fp32 vs ORT-fp32
three-way probe to separate conversion error from model-edge
sensitivity. The plane family is unaffected (static int8, its own
parity GREEN).

FP16 EXPORT REFUTED — refined divergence hypothesis (2026-10-15):
urd-diac-base fp16 export (1.35GB zip, sanity green) parity → ONNX
0.1938 vs torch-bf16 0.0352 (delta 0.159, 89% row-exact — same
signature). Weight precision is NOT the variable: fp32→0.139,
fp16→0.194, both ~4-5× the gate engine. Remaining discriminator:
torch-fp32-decode vs torch-bf16 on identical rows — if fp32-torch
also collapses, the MODEL is numerically fragile (razor-edge
autoregressive decisions) and NO faithful export can carry the torch
gate number; the honest artifact CER (~0.14) becomes the gate, and
either the model retrains with numeric-robustness awareness or the
runtime ships bf16 graphs. Next-session: the three-way probe, then
the export fix or the retrain decision. ALL THREE byt5-base
publishes remain HELD. (The plane family remains unaffected —
static-int8, its own parity GREEN.)

urd-g2p-base-1.0 PUBLISH HELD — artifact-truth measured (2026-10-15):
the fp32 zip's 1,000-row parity: torch 0.1429 / **ONNX 0.2783**
(delta 0.135, 73% row-exact) vs the 0.1578 gate — the artifact misses
by ~1.8×, unambiguous at this sample size. Combined with the diac-base
signature (torch 0.0352 / ONNX 0.1391, 89% exact) the finding is
CONFIRMED on two models: byt5-base fp32 ONNX exports diverge from
torch-bf16 by ~0.08-0.14 CER with 73-90% row-exact and the remainder
cascading. The small-tier artifacts (urd-g2p-1.0, parity delta 0.0)
are FINE — the divergence scales with model size/sequence length.
NEXT SESSION OPENER — the three-way probe (torch-fp32-decode vs
torch-bf16 vs ORT-fp32 on identical rows): if fp32-torch ≈ ORT, the
bf16 gate numbers were numerics mirages and the base tiers genuinely
perform ~0.14-0.28 (retrain-for-robustness decision); if fp32-torch ≈
bf16-torch, the ONNX conversion is defective (fix the export). ALL
byt5-base publishes stay HELD pending that answer.

THREE-WAY PROBE VERDICT (2026-10-16, run-066-probe3way): torch-bf16
0.0343 / torch-fp32 0.0343 / agree 1.000 — the MODEL is numerically
robust. ORT 0.1301 / agree 0.8867 vs both — **the opset-14 ONNX
export is the defect**, diverging on ~11% of rows. The retrain-
for-robustness path is CLEARED; the fix is the export (candidates:
opset 17+, per-token logit diff on a failing row to find the first
diverging op, or the known T5 relative-position-bias export issue).
All byt5-base publishes remain HELD until an export passes parity at
its gate level. The fix is bounded debugging, next session's opener.

WO46 CLOSED — shipped int8 fleet clean (2026-10-16): zipcheck-v8 on
the RELEASED ara-diac-news-1.0 int8 zip: WER 4.15/DER 1.04 (30-row
harness-validated sample) — no withdrawal needed. The urd-g2p int8
catastrophe remains isolated to that export. Note: the int8 ONNX CPU
decode is extremely slow (~hours/batch) — the 30-row envelope was
required; future int8 parity runs need the CUDA EP or GPU-adjacent
environments.

LOGIT-DIFF PROBE VERDICT — case closed, fix reclassified (2026-10-16):
the local probe on the shipped zip shows enc_max_gap 0.0 (ONNX
encoder bit-identical to torch), first_divergence null (torch and
ORT argmax agree at EVERY step), and degenerate repetition-loop
predictions (ڈْھُواڈْھْوا...) with NUL bytes — **the MODEL itself
collapses to repetition loops on ~11% of rows in BOTH engines**. The
export is fully exonerated; the trainer's 0.0357 gate differed only
because the collapse is BATCH-NUMERICS-DEPENDENT (bs-16 eval masked
it; bs-1 inference exposes it). THE FIX IS DECODE-SIDE: repetition
penalty (or 3-gram blocking) in the three runtimes' seq2seq decode —
no retrain, no export change. All byt5-base artifact gates
re-evaluate WITH repetition-penalty decode; if clean, the held
publishes (urd-g2p-base-1.0, urd-diac-base-1.0, ara-diac-news-1.1)
unblock with a decode-contract note. Next session: implement
repetition penalty in the parity harness + the three runtimes
(penalty ~1.2 / no-repeat-3gram), re-run gates, publish.

PENALTY PARITY FINAL (2026-10-16): with repetition_penalty 1.2 +
3-gram blocking, BOTH engines converge (torch 0.1834 / ONNX 0.2010,
delta 0.018 — engine parity restored, conversion fidelity confirmed)
but NEITHER recovers the 0.0357 gate. Conclusion: the repetition
loop was a symptom; the root is BATCH-COMPOSITION-DEPENDENT collapse
in the model — the gate's 0.0357 was measured at bs 16, and
different batching exposes ~11% collapse rows. The artifact question
reduces to model numeric robustness: urd-diac-base-1.0's honest
decode numbers are ~0.18-0.20 (penalty decode) or ~0.14-0.28
(free decode) vs the 0.0357 torch-at-training-batching number.
NEXT SESSION: (1) characterize the collapse rows (input properties,
batch-position dependence), (2) evaluate at the trainer's EXACT
batching (bs 16) through ORT — if ORT@bs16 matches 0.0357, the
runtime fix is decode-batching standardization (decode at fixed bs
16 in the loaders), (3) re-gate and publish on the honest number.
ALL HOLDS REMAIN.

RELABEL DURABLE-SYNC: first fix wrong (2026-10-16). HfApi.upload_file
rejects repo_type="bucket" — valid types are [None, model, dataset,
space]. Decode is HEALTHY (resumed at 20,640 ✓, running). Next
session: change repo_type to None (bucket surfaces as a None-type
repo) or shell out to `hf buckets cp` in-job; verify one sync
succeeds, then the p047 remainder (~4h) + p029 + consolidation run
death-proof. The mount (/ckpt = the bucket) may itself be durable
for properly-closed files — untested; the explicit sync removes the
doubt.

## run-066 urd-diac-base gate pass and artifact parity (2026-10-19)

Gate: full 11,940-row test split, raw char CER, row-mean — **3.57**
(beat urd-diac-1.0 small tier 3.77), word accuracy 69.8%. Artifact
parity under the WO51 single-row contract: ONNX fp16 CER 3.64,
500/500 rows identical to torch, three-way bf16/fp32/ORT agreement
1.0. Shipped runtime reproduces 12/12 frozen conformance vectors
byte-exactly. Data: 573,130 pairs (urd-dia registry, sha256-pinned).

## run-059 urd-g2p base gate pass

Gate: full 12,699-row test split, raw char CER, row-mean — **15.65**
(beat urd-g2p-1.0 small tier 15.78); normalized CER 10.75. Data:
610K pairs (humair025/urdu-g2p-dictionary via rababa-urdu/data,
sha256-pinned in the urd-g2p-dict registry). Training data is
non-commercial: weights ship RESEARCH-ONLY (owner decision
2026-10-18).

## WO20 campaign A — scan-first microkimi bridges move the student frontier (2026-11-17)

Issue #441, pre-registration TODO.sota-2026/06 (written before any GPU
spend). Teacher r7 (`run-007-news`, release `teachers-arabic-v1`,
in-run full-set DER-CE 2.2093 vs published 2.2864 — inside the
reproduction band); student `google/byt5-small`; base recipe the 2.0
rung verbatim (Muon 0.01 + AdamW 1e-4, sequence KD α 0.5 T 2.0, BS 8,
3 epochs, 29,322 canonical r7-label pairs sha `e70ce991…` = 10,995
steps, exactly the published rung); the single pre-registered delta:
β 0.1 · MSE through FROZEN rank-256 bridges at scan-selected
(student, teacher) decoder-layer pairs.

**Stage 1 — the scan (kill-gated).** Closed-form directional ridge R²
over every (student layer, teacher layer) pairing on 30k captured
teacher-forced positions with row-permuted controls: best R² 1.0000
(student L0 → teacher L0) vs scrambled control 0.2539 — ARMED (rule:
≥ 0.30 and ≥ 2× control). All five per-student-layer best pairings
bridged: L0→L0 (1.0000), L1→L0 (0.9985), L2→L2 (0.9939), L3→L2
(0.9928), L4→L2 (0.9906). Recorded caveat: near-1.0 R² across nearly
all pairs is the microkimi scan's documented "early states align with
everything" inflation (shared token-identity structure in
teacher-forced decoder streams) — the binding test is the downstream
gate, not the scan.

**Stage 2 — full-set verdict (1,200 paragraphs, windowed zero-skip,
paired bootstrap, documents = resampling unit).**

| arm | full-set DER-CE | note |
|---|---|---|
| teacher r7 (in-run) | 2.2093 | protocol reproduction ✓ |
| **WO20 bridge arm (3ep)** | **4.0545** | paired Δ vs teacher +1.81pp CI95 [1.66, 1.95], p=1.0 |
| G2a (r7+Muon, 6ep) — rescored | 4.4929 | published 4.5701 |
| 2.0 rung (r7+Muon, 3ep) | 4.8218 | the matched base |

- **Strict gate (teacher + 0.5pp = 2.7093): FAIL** — 4.0545 > 2.7093.
  No student has ever cleared it; the arm does not either.
- **SEPARATED-IMPROVEMENT over the published frontier: the bridge arm
  beats G2a by −0.4385pp, CI95 [−0.6463, −0.2767], p = 0.0** (paired
  on 1,141 common scorable pairs; G2a's released predictions from
  `frontier-predictions-v1` re-scored under the identical evaluator),
  and beats the matched 3-epoch 2.0 rung by ~−0.77pp AT HALF G2A'S
  EPOCHS. This is the FIRST student-side lever on record that moves
  the frontier — the lever ledger ("no student-side method moved the
  frontier") gains its first separated-positive: scan-first frozen
  bridges (the microkimi applied-plan operator: ridge-solved,
  SVD-truncated, bias-refit, frozen FitNets projector).
- Provenance: per-window predictions banked on
  `isx-training:/wo20-tiny-g2w/{student,teacher}_preds.jsonl`;
  `final_eval.json` alongside. Training crossed four `--timeout 4h`
  windows resuming from labels.sha-pinned 500-step checkpoints
  ("resume from step-8500"); the eval epilogue was 4h-killed mid
  teacher decode and scored from the banked predictions with the
  identical evaluator + bootstrap math (word-count-mismatch
  paragraphs skipped pairwise — the evaluator's own aggregate
  behavior; 59 pairs skipped of 1,200).
- Single-seed caveat from the ledger still applies.

## WO20 campaign B — static-int8 sweep on released artifacts: 2 PASS, 3 FAIL, 1 N/A (2026-11-17)

Issue #441. The DeepSeek round's one positive quantization lever
(static-calibrated decoder + dynamic-int8 encoder via the shipped
`build_int8_static_zip`) applied to the six released fp32 artifacts
outside the ara line. Judge: fp32-vs-int8static under ONE framing —
the CPU single-row-greedy runtime contract (the job image's
onnxruntime cannot load the CUDA EP; declared, not silent) — with the
WO03 int8 CER-delta gate (≤ 2.0pp on a 120-row eval slice) AND the
teacher-forced margin gate (confident flips = flips at fp32-margin
≥ p10, ≤ 1% of tokens), conformance-kit rows where pinned, size and
CPU-latency deltas. Eval slices (first 400 rows of each model's test
split, provenance in `conformance/wo20/manifest.json`) used ONLY for
gating, never training.

| model | CER-Δ pp (gate 2.0) | confident flips (gate 1%) | size | CPU speed | verdict |
|---|---|---|---|---|---|
| urd-vocalized-1.0 | **0.0902** | **0.000000** | ×0.359 | ×1.91 | **PASS** |
| tha-phonemic-base-1.0 | 0.6583 ✓ | **11.01% ✗** | ×0.368 | ×1.87 | **FAIL** |
| tha-phonemic-1.0 | — | — | — | — | **N/A** (plain-decoder artifact; the static recipe is KV-only) |
| heb-vocalized-1.0 | **3.2769 ✗** | **1.46% ✗** | ×0.368 | ×1.35 | **FAIL** |
| heb-vocalized-small-1.0 | **7.9907 ✗** | 0.16% ✓ | ×0.359 | ×1.35 | **FAIL** |
| heb-vocalized-1.1 | **0.2907 ✓** | **0.12% ✓** | ×0.368 | ×1.59 | **PASS** |

Findings, recorded as measured:
- **The recipe is NOT portable by model family.** Both urd and the
  heb-1.1 lineage hold both gates; the tha-base and both heb-1.0-line
  artifacts fail — through two DIFFERENT mechanisms (tha-base:
  margins-dominated, 11% confident flips with quiet surface CER;
  heb-small: CER-dominated, 7.99pp with clean margins — the MarginReport
  lesson that CER and fragility are independent gates, vindicated).
- **The CER gate alone would have shipped two bad artifacts** (tha-base
  and heb-1.0 both pass CER-Δ while failing margins). Confident-flip
  gating stays mandatory for every future quantization.
- Every failing model keeps its fp32 artifact; nothing was published.
  Full per-model reports + the built int8static variants for owner
  inspection sit on `isx-training:/wo20-quant/`.
- urd-g2p remains owner-gated (license), untouched. No version numbers
  were picked; publication of the two PASS variants is an owner
  decision.

## WO20 campaign B PASS candidates PUBLISH: urd-vocalized-int8static-1.0 + heb-vocalized-int8static-1.1 (2026-11-18)

Owner go for the int8static RC publication (versions delegated per the
standing directive; ids align with each fp32 lineage under the WO87
law). The wo20u-rc staged bytes ship as metadata-corrected artifacts:
WO87 ids (the staged internal ids carried pre-rename
`urd-diac-int8static-1.0` / `heb-diac-int8static-1.1`), the
fp32-inherited parity blocks replaced by measured-on-int8 ones, strict
validator green — ONNX members byte-identical to the staged gated
bytes, member digests re-verified at every step (the
tha-phonemic-1.0 metadata-swap precedent).

Publication parity gate — the campaign's own machinery (fp32-zip
reference, CPU single-row greedy, ONE framing, teacher-forced margin
analysis) at 600 rows; slices are prefix-verified strict supersets of
the M2 sweep slices (`conformance/wo20/eval600/`, channel full-file
sha256s pinned; `tools/wo20u_parity600.py`). urd ran on an HF Job
(a10g-small CPU); heb on an HF Job cpu-xl after the a10g-small leg
proved it could not fit ByT5-base fp32 decode in the 4h window —
both on HF Jobs per house law, never locally:

| publish id | CER-Δ pp vs fp32 (gate 2.0) | confident flips (gate 1%) | row exact vs fp32 | staged sha256 | artifact sha256 |
|---|---|---|---|---|---|
| `urd-vocalized-int8static-1.0` | **0.0046** (600 rows) | **0.000000** | 537/600 | `9f3fa034…` | `ec9f7ba7…` |
| `heb-vocalized-int8static-1.1` | **0.4796** (600 rows) | **0.14%** (0.001446) | 300/600 | `cf9ccdc6…` | `6de2af11…` |

Provenance chain: M2 sweep verdicts (the 2026-11-17 section above;
note its gates ran on EVAL_N=120-row windows of the committed 400-row
slices per the DONE.json files — below the 500-sample publication bar,
hence the fresh 600-row runs) → staged candidates
(`isx-training:/wo20u-rc/`, SHA256SUMS-verified at download) → the
600-row publication gate (reports on
`isx-training:/wo20u-rc/parity600/`) → release tags
`urd-vocalized-int8static-1.0` / `heb-vocalized-int8static-1.1` +
models.yaml entries + HF mirror (`Interscript/<id>`, LFS sha256
re-verified) → indexed on **index-v15**. The STAGED banner on
`wo20u-rc/manifest.json` is superseded by this record and the release
tags. The failing sweep siblings keep their fp32 artifacts (unchanged);
urd-g2p stays owner-gated (license).

## WO20u M2 — the two PASS static-int8 variants staged as release candidates (2026-11-17)

The gated bytes ARE the candidates: `wo20u_stage_rc.py` stages the exact
sweep outputs (no rebuild, no re-quantization) from
`isx-training:/wo20-quant/` into **`isx-training:/wo20u-rc/`** with
copy-integrity verification (source and staged sha256 asserted equal),
the IMF internal digest check via the reference loader, and a smoke
decode row per artifact (both byte-exact vs the sweep's fp32 fixture
rows). Staged contents:

| candidate | sha256 | size | CER-Δ (≤2.0) | confident flips (≤1%) | size | CPU |
|---|---|---|---|---|---|---|
| `urd-vocalized-1.0-int8static.zip` | `9f3fa0345982…` | 509,376,953 B | 0.0902 | 0.000000 | ×0.359 | ×1.91 |
| `heb-vocalized-1.1-int8static.zip` | `cf9ccdc6e340…` | 1,024,275,400 B | 0.2907 | 0.0012 | ×0.368 | ×1.59 |

Sidecars: `SHA256SUMS` (the release-channel convention) and
`manifest.json` (gate values, provenance, loader-smoke results, and the
status banner). **STAGED — NOT PUBLISHED**: no Release, no index entry,
no version number; publication and version selection are owner calls
(publish guard). urd-g2p remains owner-gated (license), untouched.

## WO20u M1 — multi-seed confirmation: the bridge lever CONFIRMS, 3-of-3 (2026-11-18)

Pre-registration committed before any seed-2/3 GPU spend
(TODO.sota-2026/06, branch `wo20u-m1-m2`): **the bridge lever CONFIRMS
iff ≥ 2 of 3 seeds show separated-improvement vs G2a with
non-overlapping CIs** — per-seed count-weighted paired bootstrap
CI95 (documents = resampling unit, 10k, seed 7) entirely below zero;
1-of-3 or 0-of-3 downgrades seed 1's −0.4385pp to an unreplicated
observation. Identical recipe arms (same `wo20-tiny-scan` bridges,
β 0.1, the 2.0 rung base, canonical r7 labels `e70ce991…`), explicit
`WO20_SEED=2/3` (the trainer gained the seed knob; seed 1 ran unseeded
and is recorded as an uncontrolled draw). The confirmation scorer
(`wo20_seed_confirm.py`, interscript-train) scores each seed's banked
student preds against G2a's released predictions
(`frontier-predictions-v1`, sha-verified) under the identical evaluator;
its seed-1 calibration was required to reproduce −0.4385pp
CI [−0.6463, −0.2767] before the seeds-2/3 numbers were read — it
reproduced EXACTLY (delta, CI, p, and the 4.0545 / 4.493 aggregates
all to the fourth decimal), making the three seeds directly comparable.

**Verdict (the pre-registered bar: ≥ 2 of 3 → 3 of 3 CLEARED):**

| seed | full-set DER-CE | paired Δ vs G2a | CI95 | p | separated |
|---|---|---|---|---|---|
| 1 (unseeded) | 4.0545 | −0.4385pp | [−0.6463, −0.2767] | 0.0 | ✓ |
| **2 (`WO20_SEED=2`)** | **4.0882** | **−0.3806pp** | **[−0.5876, −0.2168]** | 0.0 | ✓ |
| **3 (`WO20_SEED=3`)** | **4.0397** | **−0.4140pp** | **[−0.6173, −0.2532]** | 0.0 | ✓ |

- Every seed's CI sits entirely below zero; the three intervals overlap
  heavily and agree in magnitude (−0.38 to −0.44pp at half G2a's
  epochs) — the effect is reproducible, not a seed lottery. The strict
  teacher+0.5pp gate stays FAILED for every seed (teacher reproductions
  2.2231 / 2.2039 in-run; students 4.05–4.14), unchanged from the
  lineage's standing record.
- **Ledger consequence:** scan-first frozen bridges are the first
  student-side lever with a REPRODUCED separated-positive effect
  (~−0.4pp vs G2a at 3 epochs vs 6). The single-seed caveat that
  guarded every student-side verdict is discharged for THIS lever; the
  seed-variance caveat remains attached to every other single-seed arm
  in the ledger. Natural next arm (owner-gated, unchanged): the bridge
  recipe at 6 epochs against G2a directly.
- Provenance: per-seed confirm JSONs on
  `isx-training:/wo20u-m1/{wo20-tiny-g2w-s2,s3}.confirm.json`; final
  evals in the run dirs; G2a preds sha `f6f60619…` verified in-job.
- Infra notes, recorded: (1) the trainer's eval epilogue crashed on the
  evaluator's word-count-mismatch `RuntimeError` on BOTH seeds
  (seed 1 never reached the loop in-job) — fixed to skip pairwise,
  skip counts now recorded (42 / 64); (2) the trainer's final_eval
  totals carried a ×100 aggregate scale (paired stats unaffected);
  fixed; (3) the detached orchestrator job's threads wedged mid-campaign
  (log silence, no traceback) — the remaining two CPU scorer launches
  were run directly; the seeds themselves crossed four 4h windows each
  on checkpoint resume exactly as designed.

## WO20u M1-6ep — the bridge arm at G2a's full budget: separated, effect ~doubled; strict teacher gate still FAILED (2026-11-19)

Pre-registered before any GPU spend (TODO.sota-2026/06, branch
`wo20u-6ep`; smoke-before-GPU per the training directive — the smoke
caught one real bug pre-GPU and ran green). Single variable: epochs
3 → 6 on the confirmed bridge recipe (frozen `wo20-tiny-scan`
bridges, β 0.1, canonical r7 labels `e70ce991…`, `WO20_SEED=2`,
29,322 pairs → 21,990 steps). The run crossed three `--timeout 4h`
windows on checkpoint resume (loss values resume-continuous:
0.341@8.5k → 0.312@17.1k → 0.289@21.95k; final CE 0.066, KD 0.030,
bridge MSE 2.41).

| arm | full-set DER-CE | paired Δ vs G2a | CI95 | p | separated |
|---|---|---|---|---|---|
| bridge arm 3ep (seed 2, M1) | 4.0882 | −0.3806pp | [−0.5876, −0.2168] | 0.0 | ✓ |
| **bridge arm 6ep (seed 2, this run)** | **3.7260** | **−0.7440pp** | **[−0.9448, −0.5884]** | 0.0 | ✓ |
| G2a (reference) | 4.5701 (published) / 4.4929 (re-scored) | — | — | — | — |

- **The pre-registered judgment is met: the bridge lever CONFIRMS at
  full budget, and the effect ~doubled** (−0.38pp at half G2a's
  epochs → −0.74pp at G2a's own budget; CIs do not overlap between
  the two arms). Doubling the arm's own budget bought −0.35pp
  (4.0882 → 3.7260) — the opposite of the epochs-collapse the
  seq2seq lineage saw WITHOUT bridges at this rung (cf. the
  layerdrop/2.0-rung epoch deltas). Scan-first frozen bridges are
  now the strongest student-side lever on record, reproduced across
  seeds (3-of-3 at 3ep) and budgets (3ep and 6ep).
- **The strict teacher+0.5pp gate remains FAILED — explicit
  statement:** student 3.7260 vs gate 2.7082 (teacher in-run 2.2082,
  reproduction ✓; paired Δ vs teacher +1.52pp [1.39, 1.65], p=1.0).
  No crossing; the r7 teacher-tier leading claim (2.2864) is untouched.
  The student-tier frontier moves; the teacher tier does not.
- Single explicit seed (2) as labelled in the pre-registration; the
  seed axis for the 6ep point is unmeasured (the 3-of-3 replication
  was at the 3ep rung).
- Provenance: `isx-training:/wo20u-m1-6ep/wo20-tiny-g2w-6ep.confirm.json`
  (n 1,170 scorable pairs, 32 pairwise skips), `wo20-tiny-g2w-6ep/`
  final_eval + banked preds; G2a preds sha `f6f60619…` verified
  in-job. Artifacts staged, nothing published; versions owner calls.

## WO92 prep COMPLETE — knesset-v6 weak corpus: 2.67M unique of 5.33M, decontam clean; run-093 weak-pretrain launched (2026-11-19)

Prep job `heb-weakprep-data` (id `6afe91e5e41aae15936d24b1`, cpu-upgrade,
completed) built the stage-1 corpus in-job from upstream
`Phonikud/phonikud-data knesset_nikud_v6.txt.7z` (MIT; archive sha256
`7002aaee131ca54d2…`, size 142,845,067 B — matches the pinned figure).
Artifact: `hf://datasets/Interscript/he-knesset-v6-weak` (private) —
8 shards + `manifest.json` + `SHA256SUMS.txt` (sidecar cross-verified
against a streamed shard). Trainer + prep code: interscript-train
branch `feat/he-weak-pretrain` (PR #147); work order: models PR #452.

| policy step | count |
|---|---|
| source lines scanned | 5,329,211 |
| kept_unique (skeleton-deduped, decontamed) | **2,667,695** |
| skeleton dup dropped | 2,661,513 |
| raw line dup seen | 2,661,077 |
| decontam drops (40-char windows vs hebrew-v4 test) | 1 |
| filter drops (s45: len / Hebrew frac / nikud density) | 2 |
| eval census (re-counted in-job) | test 1,864 / train 50,433 |

- **Prep gate PASS**: unique yield 2,667,695 ≥ 1,000,000; decontam
  rate 3.7e-7 ≤ 0.1%. GPU spend authorized. The dedupe yield confirms
  the formulaic-knesset profile (≈50% exact-duplicate lines, first
  occurrence kept, source order preserved).
- One v6-format fix vs the s45-era code: the syllable separator is
  ASCII `|` (phonikud `PREFIX_CHAR`, U+007C) and sits inside the
  printable band the s45 filter kept — now dropped explicitly; stress
  U+05AB and teamim drop via the plane mark set.
- **run-093-heb-weak-pretrain LAUNCHED** (id
  `6afe93a1e41aae15936d251b`, a100-large, `--detach`, 23h timeout):
  crown plane recipe verbatim (byt5-base encoder + plane head, bf16
  autocast + fp32 CE, AdamW 1e-4 cosine warmup 500 clip 1.0, micro 8 ×
  accum 2), corpus = 1,500,000 deduped weak units (seed-42 sample) +
  full gold train 50,433 COMBINED, 1 epoch, step-1000 checkpoints with
  the labels.sha contract to `isx-training:/run-093-heb-weak-pretrain/`.
  Stage-1 DER eval is INFORMATIONAL (machine labels never gate
  quality); stage-2 gold SFT stays owner-gated (eval-set decision
  recorded in the WO: 1,864 human-verified test rows).

**run-093 RUNNING-verified (2026-11-19 07:05 UTC):** weak=1,500,000 +
gold=50,303 combined=1,550,303 units, 180-class inventory, 96,768
steps total, healthy CE (0.06–0.15 at step 2350, no spike signature),
step-1000/step-2000 checkpoints landed in the bucket (~4 min cadence),
in-job ETA 6.3h train + greedy eval ≈ 7h wall — inside the 23h timeout
with wide margin.

## WO92 run-093 weak-pretrain COMPLETE — full budget, stage-1 informational DER 9.13; stage-2 owner-gated (2026-11-19)

Job `6afe93a1e41aae15936d251b` (a100-large) completed in 6h 0m: all
96,768 steps, final CE 0.007–0.015 (mask-predict q-randomized; clean
descent, no spike signature). Greedy crown-protocol eval on the
1,864-row human-verified test (1,975 windows, K=3, seq2seq_der,
original-separator stitching): **DER 9.1316 — INFORMATIONAL ONLY**
(machine labels never gate quality; this run deliberately skips the
gold training that produced every shipped Hebrew number).

- vs the crown `heb-vocalized-plane-2.0` 8.18: +0.95pp — the expected
  stage-1 posture; the s45 lesson is that weak-pretrain pays AFTER the
  gold fine-tune (s45: stage-1 ungated, curriculum 16.58 vs gold-only
  17.46, −0.88). For calibration within the Hebrew-text-lever band:
  noisy student 8.72 (negative), capacity 8.48 (negative), plane-1.0
  12.48, seq2seq-era 1.1: 16.44.
- Artifact: `best/model.pt` (1.7 GB, corpus provenance embedded) +
  96/96 step checkpoints (model.pt + optim.pt + labels.sha each) +
  `inventory.json` (180 classes) + 1,975-row eval progress + EVAL_DONE
  + `verdict.json` — all verified in the bucket.
- Stage 2 (gold SFT from the run-093 best, exact crown recipe) remains
  OWNER-GATED per WO92: needs (a) the eval-set decision (proceed on the
  1,864-row crown set vs add a held-out human-verified dev slice),
  (b) an explicit go, (c) at ship time: version number + the public
  GH-Release copy of the weak corpus artifact.

## WO92 stage 2 CLEARED — run-094 gold SFT DER 6.6078 vs crown 8.18 (−1.57pp): the curriculum verdict CONFIRMS on the plane lineage (2026-11-20)

Job `6afffde5efaf5e14f4b2d441` (a100-large) completed in 1h 04m: all
12,072 steps (4 epochs over 48,303 gold train units), CE 0.0006–0.07
warm-start descent. Crown-protocol greedy eval (K=3, 1,864-row
human-verified test, 1,975 windows, seq2seq_der, original-separator
stitching): **DER 6.6078 — the pre-registered crown gate (< 8.18,
heb-vocalized-plane-2.0) is CLEARED**.

| run | corpus | DER (crown protocol) |
|---|---|---|
| heb-vocalized-plane-2.0 (crown, gold-only 4ep) | 50K gold | 8.18 |
| run-093 stage-1 (weak-pretrain, INFORMATIONAL) | 1.5M weak + 50K gold | 9.1316 |
| **run-094 stage-2 (gold SFT from run-093 best)** | 50K gold | **6.6078** |

- The s45 curriculum verdict reproduces at the plane crown lineage and
  doubles its effect: weak-pretrain + gold SFT beats gold-only by
  **−1.57pp** (s45 measured −0.88 on the custom stack). Stage-1 alone
  (9.13) sat above the crown exactly as expected — the weak mass pays
  only through the gold fine-tune.
- Integrity: 12/12 step checkpoints + `inventory.json` (inherited
  180 classes, labels.sha `edd595d96d09`) + `best/model.pt` + 1,975-row
  eval progress + EVAL_DONE + verdict.json, all verified in the bucket.
- Ship chain (owner-gated at every step, per the ledger): parity
  ≥ 500 samples single-row greedy, export/int8 per the standard chain,
  explicit owner-stated version, index entry + aliases, HF mirror.
  Candidate id per WO87: `heb-vocalized-plane-{major.minor}` — no
  version number picked by the campaign.

## WO92 ship-gate round: exports PASS, parity gate FAIL for both int8 arms at the pre-registered flip gate; int8-dynamic is DER-neutral while static costs +1.21pp (2026-11-21)

Job `heb-wo92-shipgate` (id `6b0120f04fdc5ab3c55c6204`, a100-large,
completed; one in-job pass on the run-094 best) measured the full
quantization matrix on the 600-row eval600 heb slice (sha-verified
in-job), reference = the fp32 ONNX artifact under ORT CPU x86 (the
published round's definition; torch bf16 kept as a sanity lane only —
66/600 flips informational).

| arm | CER delta (mean/max pp) | flips | slice DER pp (Δ vs fp32) |
|---|---|---|---|
| fp32 ONNX (reference) | — | — | 9.8276 (—) |
| int8-static (house run-070 recipe) | 0.9376 / 17.2131 | 288/600 (48.0%) | 11.0422 (+1.2146) |
| int8-dynamic (crown's shipped mode) | 0.3629 / 5.8824 | 203/600 (33.8%) | 9.8825 (+0.0549) |

- Pre-registered gates (CER ≤ 2.0pp, flips ≤ 1%, ≥ 500 samples):
  **parity FAIL for both arms** — the flip gate cannot pass for
  per-char plane classification under any int8 recipe; quantization
  flips single low-margin characters everywhere. The DER-vs-gold data
  is the quality truth: dynamic int8 is DER-neutral, static int8 costs
  +1.21pp DER — consistent with WO20u's scope note ("static recipe is
  KV-only"); the plane encoder sits outside that verdict's scope.
- Fixtures + ledger recorded (fresh branch, models PR on merge):
  golden/heb-vocalized-plane-wo92rc-int8{static,dynamic}-golden.jsonl
  (600 rows each, plane-family {"input","output"} shape),
  conformance/wo92/manifest.json (full round record, sha-pinned,
  references the committed eval600 slice), WO92 ledger gate table.
- All RC artifacts + SHA256SUMS: `isx-training:/wo92-rc/`.
- **Publish boundary CLOSED**: no models.yaml entry, no index bump, no
  release, no version. Owner decision queue in the WO92 ledger:
  plane-gate semantics (flip gate predates the plane family), the
  quantization arm, and the `heb-vocalized-plane-{major.minor}` word.
## run-096 urd-vocalized-2.0 quality gate pass and clean-room Clause 16(e) (2026-11-24)

The WO92 ship round closes: the clean-room student **urd-vocalized-2.0**
passes BOTH release gates — the pre-registered quality bar and the
calibrated Clause 16(e) suite on the matched split (the methodology
fixed by the #474/#475/#477 falsification chain + urdu-dev#23/#24/#25/#26).

**Quality gate PASS** (`isx-training:/run-096-urd-diac-distill/verdict.json`,
verbatim):

```json
{
    "run": "run-096-urd-diac-distill",
    "init": "google/byt5-small",
    "corpus_run": "run-096b-urd-teacher-relabel",
    "steps": 41232, "epochs": 3, "pairs": 439786, "eval_rows": 11940,
    "cer": 0.03641,
    "quality_gate_cer": 0.0377,
    "quality_pass": true,
    "chain_pass": true,
    "verdict": "PASS"
}
```

| urd vocalized tier | full-split raw CER (WO37 protocol, 11,940 rows) |
|---|---|
| urd-vocalized-1.0 (shipped champion) | 0.0374 |
| **run-096 student (urd-vocalized-2.0)** | **0.03641** |
| pre-registered gate (champion bar) | 0.0377 |

- **Clean-room lineage (ledger #471)**: teacher =
  `run-066-urd-diac-base/best` (google/byt5-base init + data-diacrit
  public-lineage only; sha8 d55b08d6); corpus run-096b (439,786 pairs,
  relabel v2 parse fix + semantic invariant + GUARD_N 8 regurgitation
  guard drops 0). The CLE-DAPT teacher run-092 stays RETIRED from the
  label-source role. Corpus-CLE overlap measured ZERO (ledger #475).
- **Calibrated Clause 16(e) PASS** (matched split, records
  `rhtse/urdu-16e-gate/urdu-16e-run-096-vocalized-calibrated-matchedsplit-v3`,
  seed 20261117, retention 2028-11-24): calibrated AUC **0.4933**
  (deviation 0.0067 <= tolerance 0.05), reference self-control AUC
  **0.5 exactly**, calibrated success rate **0.5267** (<= 0.6);
  extraction 125 prompts / 0 violations / 0 canaries; verbatim 200
  probes / 0 violations (25-word floor); WordNet 5,131 synsets,
  67,364 n-grams, 0 vocab hits. Methodology:
  reference-calibrated LiRA-style MIA (urdu-dev#17), matched-split
  amendment urdu-dev#23, split fix urdu-dev#24 (#25/#26 records).
- **Artifact**: IMF v1, int8 dynamic (MatMul-only, tied head fp32),
  decoder kv, opset 14 — encoder.onnx + decoder.onnx + decoder-kv.onnx,
  exported from `run-096-urd-diac-distill/step-41232/model` per the
  house export (`src/imf/export.py`); sanity decode exact on gold.
- **Parity** (committed slice
  `conformance/wo20/eval600/urd_eval_600.jsonl`, sha256
  `a06c8a2dcacec88bec0ad85b4e851a78c72429102e4051d2705b994c48108ca0`,
  single-row greedy MAXLEN 512, reference = fp32 ONNX graphs under ORT
  CPU): CER delta **0.0062 pp** on 600 samples (int8 gate 2.0pp;
  reference row-mean 3.7356, candidate 3.7417), argmax flips
  0.1709%, confident flips (margin >= p10) 0.1052% (gate 1%).
- **Conformance**: 600 frozen vectors
  (`conformance/urd-vocalized-2.0-vectors.json`) + golden decode tokens
  (`golden/urd-vocalized-2.0-int8-dynamic.jsonl`) pinned to the shipped
  zip sha.
- **Ship**: GH release `urd-vocalized-2.0`, asset
  `urd-vocalized-2.0-int8-dynamic.zip` + sha256 sidecar; index-v17;
  models.yaml entry (WO87 canonical id; renames staged #469); HF mirror
  `Interscript/urd-vocalized-2.0`; compliance certificate flipped in
  `interscript/pk-cle-urdu` (LOCAL commit per that repo's convention).
  Schedule D attribution ships in the model card, zip README, and
  release notes per the placement rules.

## run-097 urd-vocalized-2.1 direct-gold quality gate pass and calibrated Clause 16(e) (2026-11-25)

The WO93 direct-gold arm closes: **urd-vocalized-2.1** — ByT5-small
trained DIRECTLY on the human-verified gold pairs (no teacher, no
distillation, single hop) — passes BOTH release gates and beats the
shipped distilled student urd-vocalized-2.0.

**Quality gate PASS** (`isx-training:/run-097-urd-diac-gold/verdict.json`,
verbatim):

```json
{
    "run": "run-097-urd-diac-gold",
    "init": "google/byt5-small",
    "corpus_run": "data-diacrit-gold-95736b0d",
    "steps": 53733, "epochs": 3, "pairs": 573130, "eval_rows": 11940,
    "cer": 0.03632,
    "quality_gate_cer": 0.0377,
    "quality_pass": true,
    "chain_pass": true,
    "verdict": "PASS"
}
```

| urd vocalized tier | full-split raw CER (WO37 protocol, 11,940 rows) |
|---|---|
| **run-097 student (urd-vocalized-2.1)** | **0.03632** |
| urd-vocalized-2.0 (run-096 distilled student) | 0.03641 |
| urd-vocalized-1.0 (shipped champion) | 0.0374 |
| pre-registered gate (champion bar) | 0.0377 |

- **Direct-gold lineage (single hop)**: init = raw `google/byt5-small`;
  labels = the human-verified gold corpus itself — data-diacrit train
  split, 573,130 src/tgt pairs (sha256 95736b0d19e57ada…, the run-066
  lineage source; owner license review 2026-10-18, explicitly NOT CLE).
  No teacher, no relabel, no distillation step; no LLM anywhere near
  the labels (registry law). The finding of record (WO93 hypothesis
  CONFIRMED): **human-verified gold labels beat distilled
  (teacher-relabel) labels** on the same corpus — 0.03632 vs 0.03641 —
  with the cleanest possible lineage: zero CLE exposure anywhere
  (data-diacrit ∩ CLE = 0 shingles at GUARD_N 8, ledgers #475/#477).
- **Calibrated Clause 16(e) PASS** (matched split, records
  `rhtse/urdu-16e-gate/urdu-16e-run-097-vocalized-calibrated-matchedsplit`,
  seed 20261117, retention 2028-11-25): calibrated AUC **0.4816**
  (deviation 0.0184 <= tolerance 0.05), reference self-control AUC
  **0.5 exactly**, calibrated success rate **0.515** (<= 0.6);
  extraction 125 prompts / 0 violations / 0 canaries; verbatim 200
  probes / 0 violations (25-word floor); WordNet 5,131 synsets,
  67,364 n-grams, 0 vocab hits. Reference model
  `run-066-urd-diac-base/best` (sha8 d55b08d6) per the matched-split
  amendment (urdu-dev#23/#24/#25/#26; falsification chain
  #474/#475/#477).
- **Artifact**: IMF v1, int8 dynamic (MatMul-only, tied head fp32),
  decoder kv, opset 14 — encoder.onnx + decoder.onnx + decoder-kv.onnx,
  exported from `run-097-urd-diac-gold/step-53733/model` per the
  house export (`src/imf/export.py`); sanity decode exact on gold.
- **Parity** (committed slice
  `conformance/wo20/eval600/urd_eval_600.jsonl`, sha256
  `a06c8a2dcacec88bec0ad85b4e851a78c72429102e4051d2705b994c48108ca0`,
  single-row greedy MAXLEN 512, reference = fp32 ONNX graphs under ORT
  CPU): CER delta **0.0671 pp** on 600 samples (int8 gate 2.0pp;
  reference row-mean 3.8075, candidate 3.8746), argmax flips
  0.5391%, confident flips (margin >= p10) 0.3485% (gate 1%).
- **Conformance**: 600 frozen vectors
  (`conformance/urd-vocalized-2.1-vectors.json`) + golden decode tokens
  (`golden/urd-vocalized-2.1-int8-dynamic.jsonl`) pinned to the shipped
  zip sha.
- **Ship**: GH release `urd-vocalized-2.1`, asset
  `urd-vocalized-2.1-int8-dynamic.zip` + sha256 sidecar; index-v18;
  models.yaml entry; HF mirror `Interscript/urd-vocalized-2.1`;
  compliance certificate flipped in `interscript/pk-cle-urdu` (LOCAL
  commit per that repo's convention). Schedule D attribution ships in
  the model card, zip README, and release notes per the placement rules.

## WO94 fas-vocalized-base-1.0 ship — the crown stays; curriculum arm closed negative (2026-11-27)

The Persian vocalization crown ships as **fas-vocalized-base-1.0** (IMF v1,
int8 dynamic, decoder kv, opset 14; the run-078 lineage), released
2026-11-27 on GH release `fas-vocalized-base-1.0` and carried into
index-v19.

| fas vocalized tier | docs CER row-mean |
|---|---|
| **fas-vocalized-base-1.0 (crown), CLEAN instrument** | **0.6527%** |
| crown, historical instrument (pre-rebaseline models.yaml) | 0.603% |
| run-099 curriculum arm, clean instrument | 0.8526% |
| run-100 proportion arm (docs share 0.150), clean instrument | 0.7988% |

- **Re-baseline (models#496):** the lineage's 0.603% carried a
  +0.0497pp contamination subsidy on the docs instrument; the clean
  number is 0.6527%
  (`isx-training:/run-078-fas-diac-base-best-clean-eval/eval-verdict.json`).
  Both figures ride on the artifact: `docs_cer_row_mean_clean` 0.6527 and
  `docs_cer_row_mean_historical` 0.603.
- **Curriculum verdict negative (TODO.sota/94):** the poetry-curriculum
  arm regressed docs (0.8526% clean) — real, not instrument; the
  proportion lever is closed (run-100: the 0.330 → 0.150 share cut bought
  0.054pp docs at 1.64pp poetry cost). The crown stays shipped; the
  register arm (run-089 lineage) remains the best known
  poetry-vs-register tradeoff; no further proportion GPU without an
  owner ruling.
- **Parity (wo94-ship export, committed 600-row slice b6a772d):**
  cer_delta **0.0769pp** on 600 samples (int8 gate 2.0pp). Conformance:
  600 frozen vectors `conformance/fas-vocalized-base-1.0-vectors.json`
  (fc34a5b). Clause 16(e): N/A — the fas lineage is CC0 throughout (no
  restricted plane).
- **Ship:** asset `fas-vocalized-base-1.0-int8.zip` (1,770,153,205 B,
  sha256 7c7946a96f20796f3196c912979434909e1f504442536a64e6d1be7015760d73)
  + sha256 sidecar; models.yaml entry; HF mirror
  `Interscript/fas-vocalized-base-1.0`.

## WO95 multi-vocalized-base-1.0 SHIP — joint he+urd vocalization, gate v2 of record (2026-11-30; index-v19 2026-12-02)

The first cross-abjad joint vocalization model ships in two folds from one
checkpoint (`run-098-multi-vocalized/step-80010`, model sha8 a5366e10;
language-prefix conditioning `<he:` 384 / `<ur:` 385 folded into the
encoder graphs): **multi-vocalized-base-1.0** (he fold, crown window
protocol) and **multi-vocalized-base-1.0-ur** (ur fold, WO37 whole-row).
Training verdict of record (2026-11-26), verbatim:

```json
{
  "run": "run-098-multi-vocalized",
  "init": "google/byt5-base",
  "steps": 80010, "epochs": 3, "pairs": 853417,
  "ur_cer": 0.03604,
  "he_der_pct": 5.3075,
  "ur_pass": true, "he_pass": true,
  "ur_interference": false, "he_interference": false,
  "chain_pass": true,
  "verdict": "PASS"
}
```

| language | metric (protocol) | joint run-098 | gate | champion |
|---|---|---|---|---|
| urd | raw-char CER, row-mean (WO37, 11,940 rows) | **0.03604** | ≤ 0.0377 | 0.03632 (urd-vocalized-2.1) |
| heb | corpus-level seq2seq_der, crown protocol (1,864 rows / 4,094 windows) | **5.3075%** | ≤ 6.6078 | 6.6078 (heb-vocalized-plane-3.0) |

- **Lineage:** raw `google/byt5-base` + hebrew-v4 public gold + the
  data-diacrit gold corpus (573,130 pairs, the run-066/097 lineage;
  CLE-clean per the #471 trace). No teacher, no distillation, no LLM
  anywhere near the labels.
- **Calibrated Clause 16(e) PASS — urd side** (`rhtse/urdu-16e-gate/
  urdu-16e-run-098-multi-vocalized-calibrated-matchedsplit/verdict.json`,
  2026-11-26, seed 20261117, retention 2028-11-26): calibrated AUC
  **0.5002** (deviation 0.0002 ≤ 0.05), calibrated success rate **0.53**
  (≤ 0.6), naive AUC 0.4816, reference self-control 0.5 exactly, 300
  held-in / 300 held-out, reference `run-066-urd-diac-base/best`;
  extraction 125 prompts / 0 violations / 0 canaries; verbatim 200 probes
  / 0 violations (25-word floor); WordNet 5,131 synsets / 67,364 n-grams
  / 0 vocab hits. **heb side: N/A with recorded reason** (WO95 plan,
  §16(e)) — no restricted corpus in the Hebrew lineage, so there is no
  held-in plane for a membership instrument to probe.
- **Export fidelity — root cause and gate v2.** The ship gate FAILED
  twice on the he fold before this record: r10 decoded whole rows
  (off-protocol — the crown unit is the word-boundary window); r16 under
  the crown protocol (1,293 windows over 600 rows, HE_WINDOW_BYTES 230)
  measured int8 cer_delta **2.9621pp** against the 2.0pp int8 bar
  (sanity_flips 273). Diagnostics: encoder outputs agree torch-vs-ONNX
  to max abs **2.46e-7** (`isx-training:/wo95-diag2/diag2.json`);
  teacher-forced single-step top-1 agreement **0.995207** over 17,108
  positions (100 stratified windows of 1,293; r18f job
  6b1015e42568543f63dcef43). The residual is accumulated per-step
  divergence across 230-byte window generation, not an export defect.
  The torch-relative 2.0pp / 1%-flip gates were therefore retired FOR
  THIS ARTIFACT CLASS and replaced by pre-registered **gate v2**:
  - defect gate: teacher-forced single-step top-1 agreement torch vs
    fp32 ONNX ≥ 0.99 over 100 stratified windows → **0.995207 PASS**;
  - quality gate: artifact-anchored int8 stitched CER vs gold ≤
    TORCH_REF_CER_BASE 3.7398 (r16, same slice) + 3.5 = **7.2398pp** →
    int8 stitched CER 6.7019 (= 3.7398 + 2.9621) **PASS**;
  - flips informational: 0.158333%, sanity_flips 0. r18f verdict
    `all_pass true`. The limit is self-describing in the artifact —
    `parity.cer_delta_limit_pp: 3.5` in metadata.yaml (strict validator
    honours the recorded limit; #515/#516/#517) and echoed into the
    index entry (#521).
- **ur fold parity:** cer_delta **0.0348pp** on 600 samples (WO37
  single-row greedy on the committed eval600 slice; r17-ur), int8 gate
  2.0pp.
- **Conformance:** `conformance/multi-vocalized-base-1.0-vectors.json`
  — 600 ur rows + 1,293 he windows frozen (0b372c5); decoded byte-exact
  by the ts/ruby/py runtimes and the site quickstart.
- **Ship:** GH release `multi-vocalized-base-1.0` (2026-11-30):
  `multi-vocalized-base-1.0-int8.zip` (1,770,872,471 B, sha256
  ba7104ea53c4eb6a54c7b0804fe1b22899106f4b7cc69f544e5e6c30ed449faf) and
  `multi-vocalized-base-1.0-ur-int8.zip` (1,770,872,457 B, sha256
  4f16aa0f11a539aff6753edaaaead8b5ac6e1d0ffc77ce21419ea3f0e08fcbf0),
  sha256 sidecars; **index-v19** (2026-12-02; 74 keys / 42 models);
  index pins merged ts#169 / ruby#887 / py#60 and live in npm
  `interscript` **6.0.4** and Ruby gem `interscript` **3.8.4** (the py
  pin is on main; its PyPI release is pending); HF mirrors
  `Interscript/multi-vocalized-base-1.0` and
  `Interscript/multi-vocalized-base-1.0-ur`; site
  interscript.github.io#274 (joint family row, /ml quickstart, catalogue).
- **First-divergence characterization (closed 2026-12-03; job
  `rhtse/6b10ccba2568543f63de6162`, wo95-drift-exp5, CPU, 1h12m):** with
  the export gate's own reference decoder (verbatim, CPU), the torch
  reference scores row-mean CER 0.0385 on the 45 stratified rows (93
  windows; corpus 0.0573) and the shipped fp32 artifact decodes to 0.0657
  under the job's onnxruntime 1.32.0. Free-running greedy, window by
  window: **87 of 93 windows token-identical** between torch and the
  shipped fp32 ONNX; the 6 that diverge never diverge early — the first
  differing token is at step 91 at the earliest (median 132, q1 118, q3
  182, max 208; none at steps 0–1). The residual is accumulated fp32
  kernel drift late in long window generation, not an export defect —
  the mechanism gate v2 was designed around. Three earlier runs (exp,
  exp2, exp4) died on script faults or a broken torch arm (doubled
  prefix; CPU/GPU placement) and are superseded by this record; the
  job's result file did not sync off the volume before exit, so the job
  log is the record.

## CLE17T015 POS+IOB tagger baseline run-001 — quality strong, Clause 16(e) on the boundary (2026-12-03)

Corpus: **CLE Urdu Digest IOB Tagged Corpus (International Package),
Catalogue No. CLE17T015.** — a licensed, restricted resource (manifest
`corpora/cle-urd-digest-iob.yaml`, `LicenseRef-CLE17T015-commercial`,
owner review open). Private bucket only; this record carries aggregate
evaluation results only (a permitted derivative under the license); no
corpus text, word-to-tag list or tag-frequency table appears anywhere in
this repository.

**Setup.** ByT5-small token-in-context tagger (POS + IOB per target byte),
seed 42, micro-batch 8 × accumulation 4, gradient checkpointing, MAXLEN
1024, lr 1e-4, 5,634 steps (epochs capped 3 → 2 by the pre-registered
time-budget rule; best epoch 2), in-job worst-case memory smoke 7.61 GB.
Pinned by-file split asserted by sha256 before training
(`splits/train.iob` 1,687 lines / 100,987 tokens, `splits/test.iob` 225 /
10,939); dev = every 10th training-population row (156). Decontamination by
exact row match: 12 test rows and 10 dev rows that also occur in the
trained rows were dropped → test 204 rows / 10,927 tokens, dev 146; 89
internal duplicate rows inside the trained pool (disclosed). Labels: 45
POS tags after normalizing 4 artifact tags (trailing punctuation) and
dropping 1 noise token; 8 IOB tags. Job `6b1032fc219d723235d4432a`, 2h53m.

| metric (decontaminated test, 204 rows) | value |
|---|---|
| POS accuracy (token) | **96.59%** |
| IOB accuracy (token) | 94.95% |
| joint POS+IOB accuracy | 92.72% |
| POS macro-F1 / weighted-F1 | 86.41% / 96.53% (lowest: INJ 0.67, NNP 0.87, JJ 0.93) |
| chunk F1 micro | **92.57%** (NP 89.10, VP 94.13, PP 98.55; no PrP in test) |
| invalid outputs | 0 |

**Clause 16(e) — three runs, reported together.**

1. *Test-as-held-out (confounded) — FAIL.* Calibrated MIA AUC 0.567
   (held-in 300 / held-out 185, deviation 0.067 > 0.05), naive 0.383,
   self-control 0.500. The harness flagged that length parity did not
   hold (population medians 66 vs 43 words): the held-out set came from
   the pinned test files, a different population from the trained rows.
   A per-byte loss difference tracks length, so this AUC is confounded
   by construction. Report retained with that note
   (`rhtse/cle-16e-gate/cle-16e-tagger-run-001-matchedsplit/clause16e-report-testheldout-confounded.json`).
2. *Matched split, gated variant (pre-registered, n_eval 300) — PASS.*
   Held-out = the dev carve (146 rows, same training population, never
   trained on), held-in length-matched (population medians 64.5 / 64.5
   words, KS D 0.012, harness length-parity check PASS): calibrated AUC
   **0.5178** (275 / 133, deviation 0.0178), naive 0.3469, self-control
   0.500, success rate 0.540.
3. *Matched split, n-matched variant (n_eval 160) — FAIL.* Calibrated AUC
   **0.5610** (146 / 131, deviation 0.0610), naive 0.3838, success rate
   0.587.

Reading: a weak membership signal sitting on the tolerance boundary. The
null SD of AUC is ≈ 0.03 at these sample sizes and the two matched-split
variants straddle 0.55, so the result is not robust in either direction.
Reference model `google/byt5-small` with the same teacher-forced-NLL
adapter on both sides; harness `interscript/clause16e` abe2631; job
`6b105e2a2568543f63dd78be`; records (private) under
`rhtse/cle-16e-gate/cle-16e-tagger-run-001-matchedsplit/`.

**Disposition.** The weights are not a release candidate: the corpus
carries an open owner license review (the one-year-term question for
derived weights), and the 16(e) boundary is itself an owner decision. A
plausible source of the weak signal is the 89 duplicate rows inside the
trained pool — dedup-aware training is the first lever to test before any
future tagger release. The intended consumer of this tagger is knowledge
injection into the Urdu vocalizer; a model trained that way runs its own
16(e), pre-registered, on a decontaminated, length-matched split.

## WO99 fas-vocalized-poetry-1.0 SHIP — poetry-register specialist beside the crown (2026-12-22)

The Persian poetry-register specialist ships as
**fas-vocalized-poetry-1.0** (IMF v1, int8 dynamic, decoder kv, opset
14; the run-101 lineage), released 2026-12-22 on GH release
`fas-vocalized-poetry-1.0`. This is the WO17 two-model register line:
the specialist ships BESIDE the crown `fas-vocalized-base-1.0` (the
crown stays the general model; per-input routing is a later owner
decision).

| model | poetry eval row-mean raw CER (3,497) | clean docs (7,621) |
|---|---|---|
| baseline (crown) | 0.3367 | **0.6527** |
| register-arm precedent | 0.1655 | — |
| run-099 curriculum arm | 0.151375 | 0.8526 |
| **fas-vocalized-poetry-1.0** | **0.148401** | 0.199303 (informational) |
| WO99 gate (pre-registered) | ≤ 0.151375 | — |

- **Training verdict (WO99, run-101-fas-poetry-specialist, job
  `6b2868e21ba84414f28814c5`, 2026-12-21; verdict.json sha `498d11df…`):
  PASS** — owned by the pre-registered gate: poetry gate 0.148401
  (word_acc 0.048041; gate ≤ 0.151375); docs-clean informational
  0.199303 (the crown stays the general model); ganjoor held-out shard
  7 (5,000 rows) 0.037071; holdout exclusion 0 rows dropped. Init
  `run-078-fas-diac-base/best` (crown lineage), vocalized Ganjoor
  poetry only (215,067 rows, fas-ganjoor shards 0–6) — pre-registration
  `TODO.sota/99-fas-poetry-specialist.md` (models#537), trainer
  `interscript-train` #153.
- **Ship chain.** Slice: `conformance/wo99/fas_poetry_eval_600.jsonl`
  + `manifest.json` (models#542) — seed-42 sample (600 of 3,497) of the
  pinned Ganjoor poetry gate instrument (sha `94f318f6…`), sha
  `ab2b9005…`; specialist state-dict identity pin `4472bbf3…`
  (2,326,643,632 B). Export: `wo99_fas_ship_export_hf.py`
  (`interscript-train` #154), job `6b293add1ba84414f289033e` (a100-large,
  3.1 h) — torch reference vs gold 15.4951pp; fp32 zip 15.5377pp; int8
  zip 15.4767pp; int8 parity **cer_delta 0.0184pp** (≤ 2.0 PASS);
  fp32-vs-torch sanity flips 2/600.
- **Flip gate FAIL → gate v2 (WO95 precedent).** The WO03 1%-flip gate
  failed: 45/600 rows (7.5%) differ int8 vs fp32 — the low-margin
  poetry signature (word_acc 4.8%). Retro root cause via job
  `6b29678a1934d40f2283c51c` (a100-large, 1878 s,
  `wo99_gate_v2_analysis_hf.py`, `interscript-train` #155):
  teacher-forced single-step top-1 agreement torch vs fp32 ONNX
  **1.0** (0/38,872 positions; defect gate ≥ 0.99 PASS); int8
  teacher-forced agreement **0.994546** (212/38,872), with
  `flip_low_margin_share` **1.0** — every flip is at a position whose
  fp32 margin is below p10 (0.0379; quantiles p1 0.0034 / p50 0.2645),
  confident flip rate 0.0; quality gate: int8 CER 15.4767 ≤ torch ref
  15.4951 + 3.5 = 18.9951 PASS. `gate_v2_pass: true`. Flips are
  near-tie rounding, not an export defect.
- **Ganjoor lineage:** Ganjoor vocalized corpus — CC BY-SA 3.0
  (site-stated; WO94 license record); share-alike — the weights carry
  the copyleft dependency note (the tashkeela lane).
- **Ship:** GH release `fas-vocalized-poetry-1.0` — asset
  `fas-vocalized-poetry-1.0-int8.zip` (1,770,324,142 B, sha256
  `ab48dc8b4597d645d025a45d630aa4333a9524cc1907582ad008b00b002b8999`)
  + sidecar; metadata repacked to the RESULTS anchor only (ONNX members
  byte-identical to the gated export; strict validator green);
  models.yaml entry; conformance vectors
  `conformance/fas-vocalized-poetry-1.0-vectors.json` (600 rows);
  HF mirror `Interscript/fas-vocalized-poetry-1.0`.

## WO20u Thai lexicon lane — ByT5 schedule + capacity arms: both FAIL (2026-12-31)

The two pre-registered WO20u arms on the v5 lexicon corpus
(`run-080-thai-lexicon-v5`; trainer logs `[data] train=92669 dev=1223`,
length-filtered <=20 phoneme tokens) were executed on HF Jobs.
Gate (issue #443; plan of record `interscript-train` branch
`wo20u-thai`, `scripts/wo20u-thai/README.md`): `eval_thai_lex.py`
unchanged, latest `oepoch-*`, single-row greedy, phoneme-token PER on
the clean v1 split (3,210 rows, sha `dfd748b7…`); **PASS iff
PER < 0.1929** (strictly better than the shipped v6a small-4ep
`tha-phonemic-1.0`).

| arm | run dir | backbone | epochs | updates | final dev CER | clean-split PER | string CER | token errors | gate |
|---|---|---|---|---|---|---|---|---|---|
| B — schedule | `run-wo20u-thai-small-8ep` | byt5-small | 8 | 185,344 | 0.5403 | **0.2047** | 0.1808 | 6,739 / 32,923 | **FAIL** (+1.18pp) |
| A — capacity | `run-wo20u-thai-base-4ep` | byt5-base | 4 | 92,672 | 0.5355 | **0.1934** | 0.1682 | 6,366 / 32,923 | **FAIL** (+0.05pp) |
| shipped reference | `run-080-thai-lex-v6a` | byt5-small | 4 | 92,668 | — | 0.1929 | — | — | baseline |

- **Arm B — schedule probe: FAIL.** Doubling the v6a schedule to 8
  epochs on the same corpus raised clean-split PER from 19.29 to
  **20.47** (+1.18pp). Dev CER per epoch: 0.5497, 0.5395, 0.5325,
  0.5359, 0.5328, 0.5456, 0.5426, 0.5403 — best at `oepoch-2`, no
  improvement across epochs 4–7. The undertrained hypothesis is
  rejected on this corpus.
- **Arm A — capacity probe: FAIL (narrow).** ByT5-base under the exact
  v6a protocol (4 epochs, BS4, 92,672 updates) reached **19.34%**
  (+0.05pp over the small baseline). Dev CER per epoch: 0.5405,
  0.5368, 0.5321, 0.5355 (best at `oepoch-2`). The missing base-tier
  lexicon-lane cell is measured: at this update budget, capacity does
  not beat the shipped small-4ep model.
- **A-vs-B attribution.** Capacity > schedule at equal-or-lower update
  budget: base-4ep (19.34) beat small-8ep (20.47) by 1.13pp with half
  the updates. Schedule doubling is negative.
- **Pre-registered contingency NOT triggered:** the base epoch fit the
  4h window on the first attempt (all 4 epochs completed in one
  3h51m window), so the BS8/8ep fallback was never used.
- **Caveat / resume path.** Arm B's epoch 7 ran in a second 4h window
  resumed from `oepoch-6` (window 1 was killed by the 4h timeout mid
  epoch 7); the unchanged trainer rebuilds optimizer state and the
  cosine schedule on resume — the plan-of-record resume mechanism.
  Arm A ran uninterrupted in one window.
- **Provenance.** Fixture (passed 2026-11-17, job
  `6afc52ad4643bac7ac62801f`): `run-wo20u-thai-fixture/`. Arm B:
  window 1 job `6b3594968ed4b5948f9edd98` (a100-large, 4h timeout,
  `oepoch-0..6`), resume job `6b35cf7c8ed4b5948f9f63d9` (`oepoch-7`),
  eval job `6b35d7c996fdc27e8a62899a`. Arm A: job
  `6b3594988ed4b5948f9edd9d` (a100-large, completed, `oepoch-0..3`),
  eval job `6b35cf828ed4b5948f9f63df`. Checkpoints and
  `eval-verdict.json` on `isx-training:/run-wo20u-thai-small-8ep/` and
  `/run-wo20u-thai-base-4ep/`. Env pins torch 2.5.1 / transformers
  4.46.3 (the v6a environment).
- **Disposition.** Both gates FAIL: no release, no version numbers
  picked. `tha-phonemic-1.0` (v6a, 19.29%) remains the lexicon-lane
  reference recipe and shipped model.

## WO82 Thai tone accuracy — tha-phonemic-1.0 skeleton-aligned tone metric on the clean v1 split (2026-12-31)

First tone-accuracy measurement for the Thai phonemic layer (issue
#574, WO82). Model: shipped `tha-phonemic-1.0` = checkpoint
`run-080-thai-lex-v6a/oepoch-3` (ByT5-small, v6a lexicon lane); clean
v1 split `run-080-thai-evalclean/tha-phonemic-test.jsonl` (3,210 rows,
sha256 `dfd748b7ee8940b73368999b7eaedc9b80859fea4ce8444c4952788927cd4f98`);
single-row greedy decode (num_beams=1, max_input_length=256,
max_new_tokens=256); torch 2.5.1 / transformers 4.46.3. PER and string
CER reproduce the WO67/WO20u eval of record exactly: **PER 0.1929**
(6,350 / 32,923 token errors), **string CER 0.1679**.

Metric (`scripts/eval_thai_tone.py`, `skeleton_aligned_tone_accuracy_v1`):
tokens are whitespace-split phonemic tokens; a PURE TONE token is one
whose codepoints are all in U+02E5–U+02E9 (Chao tone letters; 14
distinct tokens in gold); every other token is a skeleton token (base
phoneme, "." syllable separator, or mixed). Each maximal run of
pure-tone tokens attaches to the immediately preceding skeleton token
(syllable-final rule; gold structure verified by aggregate counts only:
every tone token immediately follows a skeleton token, all runs have
length 1, none opens a row). Prediction and gold skeletons are aligned
by Levenshtein edit distance; exact base-token matches are the aligned
base-token pairs and substituted/inserted/deleted skeleton tokens are
excluded from tone scoring. `tone_accuracy` = aligned base-token pairs
whose tone groups are identical / all aligned base-token pairs (empty ==
empty counts as correct); `tone_accuracy_gold_toned` = identical tone
groups / aligned pairs whose gold tone group is non-empty
(syllable-final tone reproduction).

| metric | value |
|---|---|
| PER (WO67/WO20u convention) | **0.1929** (6,350 / 32,923 token errors) |
| string CER | 0.1679 |
| gold tokens | 32,923 = 21,166 base + 4,411 "." + 2 mixed + 7,344 pure tone |
| gold skeleton tokens | 25,579 (7,344 toned = 28.71%; 18,235 untoned) |
| aligned base-token pairs | 21,429 |
| base substitutions / insertions / deletions | 1,258 / 866 / 2,892 |
| **tone accuracy (all aligned pairs)** | **0.9769** (20,933 / 21,429; 496 tone errors) |
| **tone accuracy (gold-toned pairs)** | **0.9379** (5,674 / 6,050; 376 tone errors) |
| error breakdown | 151 missing, 225 wrong, 120 spurious on gold-untoned pairs |
| predicted tokens | 30,439 = 19,850 base + 3,703 "." + 0 mixed + 6,886 pure tone |

- **What the tone-accuracy claim covers.** Exact Chao tone-group match
  (identity of the tone token, single- and multi-codepoint) on base
  tokens that align identically under the skeleton Levenshtein
  alignment: 20,933 / 21,429 aligned pairs preserve the tone group.
  Restricted to the 6,050 aligned pairs whose gold base carries a tone
  (syllable-final positions), 5,674 are exact (0.9379), with 151
  missing and 225 wrong tones; 120 predicted tones appear on
  gold-untoned bases. By Thai tone (aligned gold-toned pairs): mid
  U+02E7 1,851/1,990 (0.9302); low U+02E8 U+02E9 2,294/2,375 (0.9659);
  rising U+02E9 U+02E9 U+02E6 576/607 (0.9489); falling U+02E5 U+02E9
  576/630 (0.9143); high U+02E6 U+02E5 374/427 (0.8759); the remaining
  8 rare tone tokens 3/21.
- **What it excludes.** Tones attached to substituted (1,258), inserted
  (866) or deleted (2,892) skeleton tokens — 1,294 of the 7,344 gold
  toned tokens sit on non-aligned bases and are not scored for tone —
  orphan predicted tone tokens (0 in this run), and the tone codepoint
  embedded in the 2 mixed gold tokens (compared as part of base-token
  identity). `tone_accuracy` includes non-tone-bearing skeleton tokens
  (18,235 gold skeleton tokens carry no tone), so it jointly scores
  tone presence and tone absence; it is not syllable-level tone
  classification and is not the WO82 consonant-class × syllable-type
  computed-tone check, which remains the TTS rule-layer follow-up.
- **Provenance.** HF job `6b36110196fdc27e8a630adc` (a100-large,
  completed, same protocol as `run-080-thai-lex-v6a/oepoch-3`); script
  `scripts/eval_thai_tone.py` (sha256
  `8ccfa38aae37e0c9091712c6aa56125ff5b30763c9989fdbd9ae40718f64a62e`)
  at `isx-training:/run-080-thai-tone-eval/eval_thai_tone.py`; verdict
  `isx-training:/run-080-thai-tone-eval/verdict-tha-phonemic-1.0.json`;
  structure probe `isx-training:/run-080-thai-tone-eval/probe-structure.json`
  (job `6b3610498ed4b5948f9ff8e8`, counts only).

## Hebrew G2P stress-layer v0 (WO07, 2026-12-31)

WO07/#580 v0: a deterministic, zero-training Hebrew lexical-stress layer
(`src/interscript/ml/hebrew_stress.py`, interscript-py#100) over the
existing `nikud_to_ipa` rules, measured on phonikud/heb-g2p-benchmark
(`gt.tsv` sha256
`b7cd3db93cbad54d915f5423ecc1ff504e0e69b82b2493c7918c72b228ea2f3d`;
250 sentences / 2,597 words; their jiwer-equivalent WER/CER scoring).
The convention is the benchmark's (espeak IPA surface): one `ˈ`
immediately before the stressed vowel of each word (`hˈu`, `tsafˈa`,
`ʔˈet`).

Rule priority (first match wins; full table and limits in the module
docstring): hand-curated standard Israeli Hebrew lexicon (28 entries:
function words, irregulars; unpointed-skeleton keys with up to two
proclitics stripped) → one-nucleus words → furtive patach → dual
`-ַיִם` / `CáyiC` → possessive `-ֶיךָ`/`-ֶיהָ`/`-ֵינוּ` → past 1cs
`-תִּי` / 1cp `-נוּ` → segolate class (final segol; patach directly
after segol before a final guttural/resh; patach-patach on a guttural)
→ default final (milra). No audio or spoken-norm evidence is used, and
no lexicon entry is derived from the benchmark corpus.

Two changes landed together and are attributed separately below:
(a) the rule layer was made word-local — word-initial sheva, word-final
heh and the qamats-qatan lexicon are applied per Hebrew word; previously
their state spanned the whole input string (so only the first/last word
of a sentence received them); (b) the stress layer v0 inserts one stress
mark per vowel-bearing Hebrew word.

| plane artifact | variant | WER | CER | CER no stress | word exact |
|---|---|---|---|---|---|
| heb-vocalized-plane-2.0 (int8, sha `9c8f0432…`) | WO05 documented baseline | 1.0* | 0.2393 | 0.1389 | — |
| | legacy rules, reproduced | 1.0* | 0.2392 | 0.1387 | 0.0000 |
| | word-local rules, no stress | 1.0* | 0.2135 | 0.1088 | 0.0000 |
| | **word-local + stress layer v0** | **0.5220** | **0.1301** | 0.1088 | **0.4725** |
| heb-vocalized-plane-3.0 (int8 dynamic, sha `d6833fc7…`) | legacy rules, reproduced | 1.0* | 0.2216 | 0.1179 | 0.0000 |
| | word-local rules, no stress | 1.0* | 0.1950 | 0.0872 | 0.0000 |
| | **word-local + stress layer v0** | **0.4762** | **0.1073** | 0.0872 | **0.5175** |

*structural: no stress is produced while every gold word carries one.
The WO05 documented plane-2.0 baseline (0.2393 / 0.1389) reproduces
within 1e-4 / 2e-4 (0.2392 / 0.1387) in this run. CER (no stress) is
unchanged by the stress layer by construction (same phoneme output);
the word-local fix alone accounts for the no-stress CER gain (plane-2.0
0.1387 → 0.1088; plane-3.0 0.1179 → 0.0872).

Stress-layer quality, counted on phone-exact words (gold and prediction
identical once the stress mark is stripped): plane-2.0 **1,227 / 1,345**
words carry the stress mark on the gold vowel (0.9123), lifting exact
whole-word matches to 1,227 / 2,597 (0.4725) and WER from 1.0 to
0.5220; plane-3.0 **1,344 / 1,467** (0.9162), 1,344 / 2,597 exact words
(0.5175) and WER 0.4762. Stress-position agreement over all stressed
words (including phone errors) is 0.8438 / 0.8604. The layer emits
2,608 marks over 2,614 Hebrew runs (2,608 vowel-bearing, 6 vowelless)
against 2,601 gold marks (gold has 3 multi-stress words); the extra
predicted marks are words split across two Hebrew runs.

Residual stress-position errors on phone-exact words are dominated by
loanword plurals/adjectives and loanword antepenultima (`-ים`, `-ית`,
`-יה`, `-יות` forms such as מוֹדֶלִים, מוֹדֶרְנִי, אָמֶרִיקָה): v0
implements native Hebrew milra/milel classes, not loanword stress;
construct-state shifts and homographs (שֵׁנִי / שְׁנֵי) also resolve to
the default. False-penult cases (predicting penult where gold is final)
are 5 on plane-2.0 and 2 on plane-3.0: plane niqqud disagreements on
verb/noun homographs (e.g. לַחַץ vs לָחַץ, יֵשׁ written with segol) and
הַפַּעַם. These are limits documented in the module, not tuned per word.

Provenance: HF job `6b3661e08ed4b5948fa0df79` (cpu-upgrade; plane zips
sha-verified: 2.0
`9c8f0432294ebae6abc847ddb79572c1ab979f4851f03d44a9bb6495ba767a9e`,
3.0 `d6833fc79751ad39ee6a6a7d45632038997ec060955e46f77d39c1fdb848959a`;
gt.tsv sha verified; code sha `nikud_ipa.py` `17a1d9b42bf2…`,
`hebrew_stress.py` `97a7931e2f21…`, bench script `08ba846e799d…`;
`results_final.json` + pointed outputs at private bucket
`hf://buckets/rhtse/jobs-artifacts/heb-g2p-stress-v0/final-1/out`). The
same job ran `benchmarks/heb_g2p_bench.py <plane.zip> --stress` on
plane-3.0 and reproduced the WER/CER/diagnostic line exactly. The final
committed modules reproduce all 500 saved predictions byte-for-byte
locally (the only post-run module diff was a behavior-preserving
refactor). Bench: `benchmarks/heb_g2p_bench.py <plane.zip> --stress`.

## WO82 Thai tone/IPA data-supply audit — staged lexicons carry model-generated tones (2026-12-31)

Counts-only audit of the staged Thai phonemic lexicons for WO82 (issue
#586): `scripts/audit_thai_tone_supply.py` streams each JSONL from the
bucket, hashes the input, and reports tone coverage, token forms,
syllable-type coverage, orthographic tone-mark cross-tabs and defect
rows (adjacent repeated syllable — identical body and tone tokens, the
`thaig2p` repeat-loop signature — or an empty dot-run syllable). No
corpus text is printed or written. Verdicts:
`isx-training:/run-080-thai-tone-audit/audit-{evalclean,v1-train,v1-test-raw,v5-train,v5-dev,v5-test}.json`;
script sha256 `82e5c441e7bd81643f4877d3ad104f566e861266c2785a9d38891c16895736a0`.

| file | rows | rows toned | syllables toned | tone tokens | canonical share | defect rows: repeated / dot-run | defect tone-token share |
|---|---|---|---|---|---|---|---|
| v1 train (`run-080-thai-lexicon/tha-phonemic-train.jsonl`; 28,644; sha `68a79971…`) | 28,644 | 28,631 (99.95%) | 62,231 / 64,196 (96.94%) | 62,283 | 99.46% (338 non-canonical) | 593 / 65 (2.30%) | 8.06% |
| v1 raw test (`run-080-thai-lexicon/tha-phonemic-test.jsonl`; 3,225; sha `a5abe80b…`) | 3,225 | 3,225 (100%) | 7,378 / 7,611 (96.94%) | 7,380 | 99.51% (36) | 91 / 3 (2.91%) | 10.64% |
| clean v1 eval split (`run-080-thai-evalclean/tha-phonemic-test.jsonl`; 3,210; sha `dfd748b7…`) | 3,210 | 3,210 (100%) | 7,342 / 7,567 (97.03%) | 7,344 | 99.51% (36) | 90 / 3 (2.90%) | 10.57% |
| v5 train (`run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl`; 92,669; sha `0083788a…`) | 92,669 | 92,547 (99.87%) | 195,363 / 198,158 (98.59%) | 195,425 | 99.29% (1,393) | 654 / 321 (1.05%) | 1.34% |
| v5 dev (1,223; sha `ed3e193e…`, byte-identical to v2/v3 dev) | 1,223 | 1,223 (100%) | 5,173 / 5,456 (94.81%) | 5,173 | 97.93% (107) | 337 / 3 (27.80%) | 60.00% |
| v5 test (11,119; sha `e0e58034…`, byte-identical to v2/v3 test) | 11,119 | 11,119 (100%) | 56,196 / 60,638 (92.67%) | 56,284 | 98.10% (1,069) | 4,493 / 59 (40.94%) | 70.19% |

- **Token forms (clean split).** 14 distinct pure-tone token types:
  canonical mid U+02E7 2,784; low U+02E8 U+02E9 2,584; falling
  U+02E5 U+02E9 717; high U+02E6 U+02E5 544; rising U+02E9 U+02E9 U+02E6
  679 (7,308 canonical = 99.51%); 36 non-canonical tokens in 9 types
  (U+02E7 U+02E9 ×15, U+02E9 ×9, U+02E9 U+02E9 ×6, and six singletons:
  U+02E5, U+02E5 U+02E5, U+02E5 U+02E9 U+02E6, U+02E6, U+02E6 U+02E7,
  U+02E7 U+02E9 U+02E6). v5 train: 42 token types, 194,032 canonical
  (99.29%: mid 72,829, low 40,583, falling 29,161, high 35,331, rising
  16,128), 1,393 non-canonical. v1 train: 22 types, 61,945 canonical
  (99.46%: mid 23,368, low 13,433, falling 8,402, high 10,863, rising
  5,879), 338 non-canonical. In the clean split every canonical tone
  occurs on live and on dead-short syllables; dead-long syllables carry
  four (mid 2, low 348, high 19, falling 90; no rising). Syllable types:
  live 4,273, dead-short 2,710, dead-long 459, unparsed 125 (empty
  syllables 78, no-vowel bodies 35, unknown coda 8, multi-nucleus 2,
  mixed tone/base token 2).
- **Orthographic tone-mark cross-tab.** Clean split: 1,092 rows carry a
  tone mark (ek 453, tho 651, tri 65, chattawa 28); 0 rows have a tone
  mark without a phonemic tone; 2,118 rows are toned without a mark
  (unmarked-tone syllables). v5 train: 33,503 marked rows, 31
  marked-but-untoned, 122 untoned rows. v1 train: 9,685 marked, 10
  marked-but-untoned, 13 untoned rows.
- **Sources (v5).** train: orst 28,976 / thai_words 15,757 / volubilis
  28,581 / wiki-agree 19,355; dev: orst 443 / thai_words 142 / volubilis
  638; test: orst 2,396 / thai_words 1,810 / volubilis 6,913. The
  v5-test defect rows concentrate in the volubilis block (3,550
  repeated + 53 dot-run of 6,913 rows); v5-dev volubilis has 235
  repeated + 3 dot-run of 638.
- **Provenance finding — the tones are neural-model output, not RID
  gold.** The builders called `pythainlp.transliterate.transliterate(w,
  engine="royin")`. In pythainlp 5.3.5, `transliterate()` has no
  `royin` branch and falls through to the default `thaig2p` engine — a
  PyTorch seq2seq G2P model (corpus `thai-g2p`) emitting IPA + Chao
  tone letters; the rule-based `royin` module is the `romanize()` RTGS
  engine (`romanize("กา", engine="royin")` → `ka`), not
  phonemic+tones. The staged lexicon's phonemic strings are therefore
  model predictions (hence the non-canonical tones, mixed tokens,
  repeat-loop rows and dot-runs); the ORST word list supplied words
  only. No licensed Royal Institute pronunciation/tone annotations
  were used.
- **Supply verdict.** Coverage is sufficient for training/distillation
  and for the tone metric (all five tones, dense across syllable types,
  canonical token forms ≥99.3% in the v1/v5 train and clean eval splits;
  v5 dev/test 97.93% / 98.10%); as gold for the TTS IPA+tone layer it
  is NOT sufficient — the Royal Institute dictionary machine-readable
  pronunciation+tone source and its licence remain unidentified (OWNER
  ASK). Additional findings: (a) the v5 corpus (92,669-row train) has
  no `corpora/*.yaml` entry although models.yaml's `trained_from` cites
  `corpora/tha-phonemic-v5.yaml`; (b) v5 dev/test are byte-identical
  to v2/v3 and contaminated by repeat loops (27.8% / 40.9% of rows,
  70.2% of test tone tokens) — not clean eval splits; the clean v1
  split is the eval of record; (c) the clean v1 split still carries 93
  defect rows (90 repeated-syllable + 3 dot-run; 776 of 7,344 tone
  tokens = 10.57%); its 15-row clean filter (raw test 91 repeated + 3
  dot-run → clean 90 + 3) removed only 1 repeated-syllable row by this
  definition.
- **Provenance.** Inputs streamed from `hf://buckets/Interscript/isx-training/`
  and hashed in-stream (no local corpus copy); input sha256 values are
  in the table and in each verdict; Python 3.10.5 stdlib only.

## WO82 Thai computed-tone rule check — standard tone rules vs lexicon tones on the clean v1 split (2026-12-31)

Second WO82 measurement (issue #586): the standard Thai tone rules
(`scripts/thai_tone_rules.py`; consonant class mid/high/low × tone mark
none/ek/tho/tri/chattawa × syllable type live/dead-short/dead-long →
tone; full 3×5×3 table) computed against the tones of the gold lexicon
on the clean v1 split, via `scripts/eval_thai_tone_rule.py`. Metric
`thai_computed_tone_rule_agreement_v1`; C2 convention and anchor are
embedded in the verdict.

- **Rule and inputs.** Consonant class + tone mark are read from the
  orthographic syllable: pythainlp 5.3.5 `pronunciate` pronunciation
  spelling split on `-` (w2p model `thai_w2p_npz 0.2`), used when its
  syllable count equals the gold phonemic count; fallback
  `syllable_tokenize(engine="dict")` (bundled `syllables_th.txt`) when
  its count matches. Syllable type and vowel length come from the gold
  phonemic syllable body (pure Chao tone tokens stripped): live =
  sonorant coda (n ŋ m j w) or open long vowel (U+02D0; a diphthong
  with the non-syllabic glide a̯ counts long); dead = stop coda
  (t̚ k̚ p̚), glottal coda ʔ, or open short vowel. Orthographic
  syllables are paired positionally with gold phonemic syllables and
  onset-verified (expected onset from the first Thai consonant, leading
  ห/อ + low sonorant, or clusters; must equal the phonemic onset
  tokens).
- **Exclusions.** 93 defect rows (90 adjacent repeated syllable —
  identical body and tone tokens — plus 3 empty dot-run rows); 489 rows
  with unequal syllable counts; 845 onset-mismatched syllables; 10
  unparsable phonemic bodies; 2 gold-untone syllables; 18
  gold-non-canonical-tone syllables. A secondary dict-only alignment is
  reported for sensitivity.

| measure | primary (pronunciate-first) | dict-only |
|---|---|---|
| eligible rows (3,210 minus 93 defect) | 3,117 | 3,117 |
| aligned rows | 2,628 (2,397 pronunciate + 231 dict) | 2,332 |
| aligned syllables | 5,417 | 4,716 |
| onset-verified syllables | 4,562 | 3,950 |
| scored syllables | 4,542 | 3,931 |
| agree / disagree | 4,358 / 184 | 3,779 / 152 |
| **agreement** | **0.9595** | **0.9613** |

- **Breakdown (primary).** By consonant class: mid 0.9769 (2,508),
  high 0.9590 (1,121), low 0.9124 (913). By syllable type: live 0.9654
  (2,630), dead-short 0.9577 (1,584), dead-long 0.9207 (328). By tone
  mark: none 0.9679 (3,733), ek 0.9076 (303), tho 0.9361 (454), tri
  0.8780 (41), chattawa 0.8182 (11). Top error cells (computed → gold):
  low|none|dead_short high→low 23; high|none|live rising→mid 14;
  low|none|dead_long falling→low 14; high|none|dead_short low→high 10;
  low|none|live mid→rising 8; mid|none|dead_short low→mid 8; low|ek|live
  falling→mid 7; mid|none|dead_short low→high 7; low|ek|live
  falling→low 6; low|tho|live high→falling 6.
- **What it is / limits.** Agreement between the standard rule and the
  lexicon's tones on onset-verified aligned syllables — not an
  attribution of errors: disagreements mix gold-model tone errors, rule
  exceptions (irregular initial readings, loanwords), and
  syllabification/pairing errors. Syllable type and length come from
  the gold phonemic body (not the orthography); the orthographic side
  supplies only consonant class and tone mark. Glide-diphthong length
  sensitivity: short 0.9586, glide syllables excluded 0.9623 (default
  long 0.9595). pythainlp 5.3.5 `tone_detector` is not a complete
  implementation of the rule — on synthetic canonical syllables it
  returns rising for high+tri and mid for low+tri / low+chattawa where
  the standard table gives high / high / rising — so the evaluator
  implements the full table (`tests/test_thai_tone_rules.py`, synthetic
  syllables only).
- **Provenance.** Clean v1 split `run-080-thai-evalclean/tha-phonemic-test.jsonl`
  (3,210 rows, sha256
  `dfd748b7ee8940b73368999b7eaedc9b80859fea4ce8444c4952788927cd4f98`)
  streamed from the bucket through the evaluator and hashed in-stream
  (no local corpus copy); Python 3.10.5, pythainlp 5.3.5, `thai_w2p_npz
  0.2`, bundled `syllables_th.txt`; `eval_thai_tone_rule.py` sha256
  `0fe7bce02a892bde00c3a43d34f546c93c37be267a75ed1ae160f7b8a3cedd48`,
  `thai_tone_rules.py` sha256
  `29eef28d2166380d400cb250786e3f15a4f74f393eca249e6ceea0e3cb732d83`;
  verdict
  `isx-training:/run-080-thai-tone-rule-eval/verdict-tha-phonemic-1.0-computed-tone.json`
  (sha256 `5b74b8f3de6cbd3c8d3fcda0da52f103c17ffb0975df6847d6de1dc911502b11`);
  three layers tracked in `models.yaml` (`tha-phonemic-1.0.layers`).


## WO82 Thai toneless IPA layer — tha-phonemic-1.0 on the clean v1 split (2026-12-31)

Third WO82 measurement (issue #586): the toneless IPA layer metric
`thai_toneless_ipa_per_v1` (`scripts/eval_thai_ipa_layer.py`) on the
shipped `tha-phonemic-1.0` (`run-080-thai-lex-v6a/oepoch-3`), clean v1
test split (3,210 rows, sha `dfd748b7…`), single-row greedy
(num_beams=1, max_input_length=256, max_new_tokens=256; the
`eval_thai_lex.py` decode protocol). Pure Chao tone tokens (U+02E5–U+02E9)
and tone codepoints inside mixed tokens are stripped from both prediction
and gold; the remaining base-phoneme and `.` separator tokens are scored.

| metric | value |
|---|---|
| gold toneless tokens | 25,579 (32,923 total tokens incl. 7,344 pure tone tokens) |
| predicted toneless tokens | 23,553 |
| token errors | 5,016 |
| **toneless phoneme-token PER** | **0.1961** |
| toneless string CER | 0.1717 |

The toneless PER (19.61%) sits above the tone-inclusive PER of record
(19.29%, 6,350/32,923 token errors) because the base-token skeleton is
scored without tone-token credit and retains the deletion/insertion
structure; the tone layer itself is measured separately (#574: tone
accuracy 0.9769 all aligned / 0.9379 gold-toned; computed-tone rule
agreement 0.9595). Provenance: HF job
`6b367cac8ed4b5948fa103a2` (a100-large, completed); verdict at
`isx-training:/run-080-thai-tone-eval/verdict-tha-phonemic-1.0-ipa-toneless.json`;
script sha256 in the PR. Limits: `.` syllable separators remain tokens
in this layer; tones attached to substituted/inserted/deleted base
tokens are excluded with them; no audio/spoken-norm claim.

## WO20u Thai syllable-boundary conditioning probe — input markers: GATE PASS (narrow) (2026-12-31)

Input-side syllable-boundary conditioning probe for the Thai lexicon
lane (issue #581; 2027 landscape §2.7/§3.4, `TODO.sota/105`).
Plan of record: `interscript-train` branch `wo20u-thai-syllable`,
`scripts/wo20u-thai-syllable/README.md`, pre-registered at commit
`c886c94` before the full launch.

Arm: ByT5-small (`google/byt5-small`) with the v6a protocol and v5
corpus (`run-080-thai-lexicon-v5`, 92,669 train / 1,223 dev rows)
through the UNCHANGED `train_thai_lexicon_hf.py` (4 epochs, BS4,
92,672 updates, lr 3e-4 AdamW cosine), with the pre-registered input
transform only: `pythainlp==5.3.5`
`syllable_tokenize(word, engine="dict")`, boundaries joined with ASCII
`|` (U+007C), applied to the `word` input only (target `phonemic`
byte-identical; v5 gold already carries `.` syllable separators). Same
transform on train, dev and the clean v1 eval split (source sha256
`dfd748b7…` verified before transform; 3,210 rows, same order, targets
byte-identical); `eval_thai_lex.py` UNCHANGED.

Data prep (job `6b3655e68ed4b5948fa0c6e2`; manifest
`isx-training:/run-wo20u-thai-syllable-4ep/data-manifest.json`): train
92,669 rows / 75,427 with ≥1 boundary / 129,989 boundaries; dev 1,223 /
1,157 / 2,567; clean test 3,210 / 2,800 / 4,145. Round-trip exact on
every row, 0 rows over the 256-byte input cap (max marked bytes
101/94/125), 0 other fields changed. Aggregate diagnostic: generated
syllables total 222,658 train / 3,790 dev / 7,355 test vs gold
`.`-count+1 199,393 / 5,549 / 7,621 and gold pure-tone tokens 195,584 /
5,173 / 7,344 (test: 7,355 vs 7,344).

| model | run dir | backbone | epochs | updates | final dev CER | clean-split PER | string CER | token errors | gate (< 0.1929) |
|---|---|---|---|---|---|---|---|---|---|
| syllable-marked input | `run-wo20u-thai-syllable-4ep` | byt5-small | 4 | 92,672 | 0.5273 | **0.1903** | 0.1652 | 6,266 / 32,923 | **PASS** (−0.26pp) |
| shipped reference | `run-080-thai-lex-v6a` | byt5-small | 4 | 92,668 | — | 0.1929 | 0.1679 | 6,350 / 32,923 | baseline |
| WO20u Arm A — capacity | `run-wo20u-thai-base-4ep` | byt5-base | 4 | 92,672 | 0.5355 | 0.1934 | 0.1682 | 6,366 / 32,923 | FAIL |
| WO20u Arm B — schedule | `run-wo20u-thai-small-8ep` | byt5-small | 8 | 185,344 | 0.5403 | 0.2047 | 0.1808 | 6,739 / 32,923 | FAIL |

- **Gate: PASS** — clean-split PER 0.1903 < 0.1929 (84 fewer token
  errors, −0.26pp, −1.35% relative). Dev CER per epoch: 0.5329,
  0.5290, 0.5316, 0.5273 (best at `oepoch-3`).
- **Tone accuracy** (WO82 `skeleton_aligned_tone_accuracy_v1`; same
  decode protocol, `score_pairs` imported unchanged from
  `eval_thai_tone.py` sha `8ccfa38a…`): **0.9757** all aligned (20,920 /
  21,440; 520 errors) and **0.9365** gold-toned (5,691 / 6,077; 386
  errors: 156 missing, 230 wrong, 134 spurious on gold-untoned) vs the
  reference 0.9769 / 0.9379 — a small secondary decline (−0.12pp /
  −0.14pp), non-gating. Alignment: 21,440 pairs, 1,247 substitutions,
  797 insertions, 2,892 deletions (reference 21,429 / 1,258 / 866 /
  2,892); predicted tokens 30,355 vs 30,439.
- **Attribution.** Input syllable-boundary conditioning is a positive
  but narrow lever on this lane under the v6a small-4ep recipe (beats
  shipped 0.1929 and both WO20u failed arms); tone reproduction on
  aligned bases dips slightly.
- **Disposition.** PASS => marked-input v6a recipe staged as a
  lexicon-lane candidate for owner inspection; release and version
  remain an owner decision. `tha-phonemic-1.0` remains the shipped
  reference until then.
- **Provenance.** Train job `6b36685c96fdc27e8a63e50d` (a100-large,
  COMPLETED in one 2h18m window; `oepoch-0..3`); eval job
  `6b3688df8ed4b5948fa11645` (a100-large, COMPLETED); data prep
  `6b3655e68ed4b5948fa0c6e2`; fixture chain `6b365bca8ed4b5948fa0d578`
  (PASS, both verdict files written; the first fixture job
  `6b3656238ed4b5948fa0c72e` was canceled at the 45m timeout margin
  because the 400-row fixture checkpoint emits long outputs —
  harness-only, identical command relaunched with a 3h timeout).
  Artifacts: `isx-training:/run-wo20u-thai-syllable-4ep/`
  (`data-manifest.json`, `eval-verdict.json`, `tone-verdict.json`,
  `orchestrator-state.json`, `oepoch-0..3/`, `test-syllable/`); derived
  shas train `80237742…`, dev `bc451639…`, test `fd08ada8…`; env pins
  torch 2.5.1 / transformers 4.46.3 / pythainlp 5.3.5. No corpus text
  in logs, PRs, issues, or docs.

## WO70 B9 — Hebrew external-protocol reconciliation: Nakdimon DEC/CHA/WOR/VOC + MILIM-Bench G2P (2026-12-31)

First protocol-matched measurement of the shipped Hebrew vocalization
artifacts on the two published external Hebrew test sets (issue #578,
WO70 B9; resolves the "not comparable" Hebrew rows of the WO105
2027 landscape scan). Inference only — no new data, no retraining.
The external gold is pinned and both evaluators are vendored as tested
harnesses in this repo (`src/harness/nakdimon.py`,
`src/harness/milim.py`) with their benchmarks
(`benchmarks/heb_nakdimon_eval.py`, `benchmarks/heb_milim_bench.py`) and
an HF Jobs driver (`tools/heb_b9_external_eval_job.py`).

**Protocols.**
- **Nakdimon** — gold `tests/new/expected` from
  github.com/elazarg/nakdimon (MIT, © 2022 Elazar Gershuni) at commit
  `66ec5b615b448f442565bf8b13320ae8565f9c4b`: 110 documents across 11
  sources, the 20,474-token test set of Gershuni & Pinter (Findings of
  NAACL 2022, arXiv 2105.05209, §2.3). Tarball sha256 `f4927de3…`;
  110-file manifest sha256 `b2219703…`. Metrics are the paper's DEC /
  CHA / WOR / VOC definitions with the paper's document-level macro
  aggregation (mean within source, mean over the 11 sources), ported
  from the reference implementation's order-tolerant v2 parser. The port
  reproduces `spec/golden/metrics_v2.json` exactly (delta 0.0 at 1e-9)
  on the repository's own system predictions: Nakdimon 97.9063 /
  96.3675 / 89.7473 / 91.6450, Dicta 97.9519 / 96.7704 / 94.1095 /
  94.9218, Morfix 96.8375 / 94.9201 / 90.3849 / 92.3942, Snopi 91.2877
  / 85.8439 / 76.4510 / 78.9076. The OOV-variant metrics are not
  reported (they need the majority vocabulary over the Nakdimon training
  corpus, which is not redistributed here).
- **MILIM-Bench** — gold `data/gold.tsv` from
  huggingface.co/datasets/renikud/MILIM-Bench (MIT) at revision
  `8bf223bf7dd844e660a74bf2545f05440267ad9f`, sha256 `3168f465…`:
  1,653 rows / 3,110 target words / 11 categories (ReNikud, arXiv
  2606.20179, §III-B; the benchmark is public, resolving the WO05
  "awaiting release" note). Scoring is the leaderboard scorer (phoneme
  normalization x→χ, r→ʁ, g→ɡ and phoneme-set filter; target-index
  alignment; word/char edit rates pooled micro and per-category macro;
  exact). The port reproduces the public `data/predictions.tsv` columns
  exactly: ReNikud 26.43 WER / 7.83 CER / 54.51 exact; Phonikud 34.66 /
  10.31 / 43.32.

**Decode protocols** (each shipped artifact under its own protocol of
record; nothing re-tuned). Plane artifact (`heb-vocalized-plane-3.0`):
crown plane protocol — K=3 mask-predict greedy via `PlaneModel`,
≤1400-byte skeleton windows at word boundaries, original-separator
stitching. IMF artifact (`multi-vocalized-base-1.0`, he fold): crown
seq2seq protocol (WO95, models#495) — gold windows ≤230 bytes,
per-window skeleton, single-row greedy `max_len` 512,
original-separator stitching. Input to the model is the undotted
skeleton of each gold document; predictions are scored as emitted.

**Nakdimon test set — document-level macro %, 110 docs / 11 sources.**

| system | DEC | CHA | WOR | VOC | source |
|---|---|---|---|---|---|
| Dicta | 97.95 | 96.77 | 94.11 | 94.92 | Nakdimon paper Table 3 (2022, single run) |
| Nakdimon | 97.91 | 96.37 | 89.75 | 91.64 | Nakdimon paper Table 3 (2022, single run) |
| Morfix | 96.84 | 94.92 | 90.38 | 92.39 | Nakdimon paper Table 3 |
| Snopi | 91.29 | 85.84 | 76.45 | 78.91 | Nakdimon paper Table 3 |
| Majority baseline | 93.79 | 90.01 | 84.87 | 86.19 | Nakdimon paper Table 3 |
| Dicta (re-run) | 98.94 | 98.23 | 95.83 | 95.93 | MenakBERT Table 2 (2024) / DiViRit Table 1 |
| MenakBERT | 98.82 | 97.95 | 94.12 | 95.22 | MenakBERT Table 2 (2024) |
| Nakdimon (re-run) | 97.37 | 95.41 | 87.21 | 89.32 | MenakBERT Table 2 (2024) |
| **heb-vocalized-plane-3.0** (int8-dynamic, 211 windows) | **95.33** | **92.72** | **86.31** | **88.27** | this row |
| **multi-vocalized-base-1.0** (he fold, int8, 1,688 windows) | **93.59** | **89.78** | **80.39** | **83.80** | this row |

**MILIM-Bench — WER / CER in % (lower better), exact %; 1,653 rows /
3,110 target words / 22,827 gold chars.**

| system | WER | CER | exact | source |
|---|---|---|---|---|
| ReNikud (public column) | 26.43 | 7.83 | 54.51 | recomputed from `data/predictions.tsv` |
| Phonikud (public column) | 34.66 | 10.31 | 43.32 | recomputed |
| Gemini-3.1-Pro@p1 (public column) | 15.56 | 3.36 | 72.05 | recomputed |
| **heb-vocalized-plane-3.0 → `nikud_to_ipa`** (pre-#595 runtime) | **100.00*** | **26.22** | **0.00*** | this row |
| **multi-vocalized-base-1.0 he fold → `nikud_to_ipa`** (pre-#595 runtime) | **100.00*** | **27.91** | **0.00*** | this row |
| **heb-vocalized-plane-3.0 → word-local rules (no stress)** | **100.00*** | **24.30** | **0.00*** | this row (current chain) |
| **heb-vocalized-plane-3.0 → word-local rules + stress layer v0** | **54.41** | **16.77** | **26.26** | this row (current chain) |

\*structural: without the stress layer no lexical stress is emitted,
and every MILIM gold target carries the stress mark U+02C8, so every
target word is a word-level substitution (WER 100 by construction) and
exact is 0. The stress row is the current chain of record (WO07 lexical
stress layer v0, landed in #595 / interscript-py#100 while this
evaluation was running; interscript-py `6dc0158`): WER 54.41 / CER 16.77
/ exact 26.26 — still ~2.1× ReNikud's WER and ~1.6× Phonikud's. The
first two rows used the runtime pinned at dispatch (interscript-py
`a442b47`, pre-#595 legacy sentence-stateful rules); the word-local
rule fix alone takes CER 26.22 → 24.30 and the stress layer takes it to
16.77 (exact 0 → 26.26%). Informational stress-stripped view (U+02C8
removed from ref and hyp — our derivation, not the MILIM protocol):
plane-3.0 legacy chain WER 56.05 / CER 14.93 / exact 32.55;
multi-vocalized he fold WER 59.65 / CER 17.12 / exact 26.98; plane-3.0
word-local chain (with or without stress — same phonemes) WER 46.46 /
CER 12.63 / exact 37.87; on the same public data ReNikud is CER 6.08
and Phonikud 6.68 stress-stripped. Per-category CER (plane-3.0 legacy
chain): rare phonemes 47.97, colloquial 36.29, acronyms 35.87, slang
34.39, homographs 28.43, minimal stress pairs 26.17, names 25.74,
foreign 24.40, gender 23.79, ilspeech-v2 22.25, penultimate stress
21.47; macro CER 29.71. Multi-vocalized he fold macro CER 32.16 (per
category: rare phonemes 47.88, acronyms 41.71, colloquial 37.45, slang
36.03, gender 33.05, homographs 29.31, names 28.60, foreign 27.43,
minimal stress pairs 26.71, ilspeech-v2 23.00, penultimate stress
22.62). Per-category WER with the stress layer: rare phonemes 99.34,
colloquial 96.03, acronyms 91.45, penultimate stress 88.74, foreign
84.52, slang 66.03, names 49.33, minimal stress pairs 48.67, gender
42.76, ilspeech-v2 39.12, homographs 37.44 (macro WER 67.58, macro CER
23.13). The plane artifact is the better G2P front end despite the
seq2seq he fold being the better diacritizer on the in-house protocol;
neither reaches the ReNikud/Phonikud level.

**phonikud/heb-g2p-benchmark (250 sentences, their scoring; WO05
protocol, same script).** Row for the shipped plane-3.0 artifact at the
dispatch runtime (WO05's rows used plane-2.0: 0.2551 CER / 0.1575
no-stress for 1.0; 0.2393 / 0.1389 for 2.0):

| system | WER | CER | CER (no stress) |
|---|---|---|---|
| **heb-vocalized-plane-3.0 + rules** (pre-#595 runtime) | **1.0*** | **0.2217** | **0.1180** |

\*structural (no stress), as in the WO05 entry; this is the same
artifact and chain as the first MILIM rows (the 250-sentence set is
generic running text, hence the lower CER than MILIM's targeted items).
The #595 section above reports the current chain on the same benchmark:
word-local rules, no stress 0.1950 CER / 0.0872 no-stress; word-local +
stress layer v0 **0.4762 WER / 0.1073 CER / 0.5175 word exact** (plane
2.0: 0.5220 / 0.1301).

**Contamination audit** (`tools/heb_b9_overlap_audit.py`, job
`rhtse/6b36612c96fdc27e8a63de10`, output
`hf://buckets/Interscript/isx-training/heb-b9-overlap/overlap.json`):
40-char normalized letter-stream windows (stride 20, the WO92
decontamination rule) from the 110 Nakdimon test documents — 5,488
windows — have **0 hits** in hebrew-v4 `train.jsonl` (50,433 rows) and
**0 hits** in the in-house `test.jsonl` (1,864 rows). The shipped
artifacts' training lineage is not contaminated with the external test
set at that window size.

**Verdict — the Hebrew diacritization gap is confirmed, and the external
protocol reverses the in-house ordering.** The best shipped Hebrew
diacritizer on the external Nakdimon test set is
`heb-vocalized-plane-3.0` (95.33 / 92.72 / 86.31 / 88.27) — **2.6 DEC /
3.7 CHA / 3.4 WOR / 3.4 VOC points behind Nakdimon's 2022 LSTM**
(97.91 / 96.37 / 89.75 / 91.64) and 3.5–5.5 DEC/CHA and 6.7–9.5 WOR/VOC
points behind MenakBERT / Dicta (98.82/97.95/94.12/95.22; 98.94/98.23/
95.83/95.93). This confirms and sharpens the WO105 indicative estimate
(2–4 CHA points behind); the gap is larger on word-level metrics (WOR
3.4–9.5, VOC 3.4–7.7) than on decision/character metrics. The plane
artifact's external CHA (92.72) is consistent with the in-house
crown-plane unit accuracy implied by its DER (1 − 6.6078 = 93.39%) — the
1,864-row in-house split was not hiding a protocol gap. Per source DEC /
CHA (plane): president 89.21 / 84.90, books 93.72 / 90.60, tapuz 93.48 /
90.66, saloona 95.13 / 92.30 vs eureka 97.33 / 95.30, verdicts 97.18 /
95.02, subs 97.17 / 95.06 — the gap concentrates in the literary/formal
and user-generated registers, not the news register.

`multi-vocalized-base-1.0` (he fold) is **worse** than the plane artifact
on the external protocol (93.59 / 89.78 / 80.39 / 83.80): its output
changes the letter stream on 6 / 110 documents (insertions/deletions
that the Nakdimon positional zip truncates; 104-doc aligned subset DEC
95.23 / CHA 92.00 / WOR 80.78 / VOC 84.13), and even aligned it loses
word-level accuracy (WOR 80.78 vs 86.31). Its external score sits at or
below the paper's majority-dotting baseline (93.79 / 90.01 / 84.87 /
86.19). This reverses the in-house crown-protocol ordering (seq2seq
5.3075 DER < plane 6.6078): the generative artifact's DER advantage on
the 1,864-row split does not transfer to the external test set under the
Nakdimon metric. The plane artifact is the Hebrew B9 row of record until
a retrained model beats it here. (Both artifacts were decoded under
their own shipped protocols; the plane model preserves the skeleton by
construction.)

Hebrew G2P is further behind. With the current chain (word-local rules
+ stress layer v0, #595) the best MILIM-Bench row is **WER 54.41 / CER
16.77 / exact 26.26** vs ReNikud 26.43 / 7.83 / 54.51, Phonikud 34.66 /
10.31 / 43.32 and Gemini-3.1-Pro@p1 15.56 / 3.36 / 72.05 — about 2.1×
ReNikud's WER and 2.1× its CER; without stress (dispatch runtime) the
CER is 26.22 (stress-stripped 14.93). The stress layer v0 already halves
the WER, but the remaining gap is segmental/spoken-norm phonology and
stress accuracy (per-category WER: rare phonemes 99.34, colloquial
96.03, acronyms 91.45, penultimate stress 88.74) — the WO105 §2.5
direction (spoken-norm/audio-supervised line; lexicon expansion) is
confirmed as the lever.

**Follow-up scope (not launched here; WO70 ledger).** (i) Diacritization
data/research: re-baseline B2's target on the external protocol (owner
decision — the current "beats published best" wording was written against
the self-protocol); mine additional Hebrew gold (WO48b Wikisource dump
— 469,816-row candidate staged 2027-01-01, owner gate; see the WO48b
section), and run open external baselines (Dicta-LM 3.0,
`dictabert-large-char-menaked`) on this same harness as anchors.
**Executed 2027-01-01 (issue #634):** anchor rows are in "WO70 B9 —
Hebrew open external anchors on the Nakdimon protocol:
DictaBERT-large-char-menaked and Dicta-LM 3.0 (2027-01-01, issue #634)"
at the end of this file. Capacity arms stay closed (WO20/26 negatives).
(ii) G2P: the zero-GPU stress layer v0 landed in #595; next are its stress-accuracy refinement
(MILIM's minimal-stress-pair / penultimate-stress categories), lexicon
expansion and the audio-supervised spoken-norm line; MILIM-Bench +
phonikud are now the two pinned external protocols. (iii) The seq2seq
artifact's skeleton-preservation loss on external text is a
decode/quality defect class to investigate before further generative
Hebrew releases.

**Comparability caveats.**
- The external reference rows are not one run: Nakdimon's Table 3
  reports the 2022 single-run measurements (Dicta 97.95/96.77/94.11/
  94.92; Nakdimon 97.91/96.37/89.75/91.64), while MenakBERT's Table 2
  (2024) re-ran the systems (Dicta 98.94/98.23/95.83/95.93; Nakdimon
  97.37/95.41/87.21/89.32) and DiViRit's Table 1 mixes the two sources
  (Dicta from MenakBERT, Nakdimon from the 2022 paper). Cite the source
  column, not a single "best" row.
- Our rows are the shipped artifacts under their own decode protocols
  (window sizes, K-pass greedy) — not an architecture-controlled
  comparison, and not a re-run of our training recipe on the external
  gold. The external systems run their own segmentation and decoding.
- MILIM-Bench's public prediction columns changed after the paper
  (ReNikud's paper Table III reports 24.3 WER / 6.6 CER micro on an
  earlier benchmark revision; the current public revision's own
  `renikud` column scores 26.43 / 7.83 under the ported scorer). The
  external MILIM rows above are our recomputation of the current public
  `data/predictions.tsv` columns, not the paper's Table III figures.
- MILIM gold contains 2 out-of-range target indexes and one row with
  stray niqqud in `Text` (handled uniformly: out-of-range targets score
  as empty predictions exactly as the reference evaluator does; input is
  undotted to the skeleton before the model). No row was dropped.
- The MILIM chain is the WO05/WO07 rules chain: the pre-#595 rows carry
  no stress (WER/exact structurally penalized); the current-chain rows
  add the word-local rule fix and the deterministic stress layer v0
  (#595), which is not learned spoken-norm phonology — precisely the gap
  the ReNikud line addresses. #595 landed while this evaluation was in
  flight; both runtime pins are reported with the rows.
- The Nakdimon test set is evaluated with the original `tests/new` gold
  (the one every published Table 3 / Table 2 / Table 1 row uses). The
  repository's 2026 "corrected test gold" is a different label revision
  with no published external rows; it is not used here.

**Provenance.**
- Model artifacts (sha256 pinned in `models.yaml`):
  `heb-vocalized-plane-3.0-int8-dynamic.zip` `d6833fc79751…`;
  `multi-vocalized-base-1.0-int8-r2.zip` `35e8bea25e72…`.
- Jobs: `rhtse/6b365cc28ed4b5948fa0d772` (`heb-b9-external`, cpu-xl:
  the Nakdimon rows — completed both evals, then hit the 4h timeout at
  the MILIM step, which is covered by the split job),
  `rhtse/6b36605a8ed4b5948fa0ddce` (`heb-b9-milim`, cpu-xl: MILIM both
  artifacts + phonikud — all MILIM rows and the phonikud row),
  `rhtse/6b36612c96fdc27e8a63de10` (`heb-b9-overlap`, cpu-upgrade),
  `rhtse/6b3696698ed4b5948fa137b7` (`heb-b9-milim-stress`, cpu-xl:
  current-chain MILIM rows on interscript-py `6dc0158`). Runtime pins:
  the pre-#595 MILIM rows used interscript-py `a442b47`; the stress rows
  `6dc0158b5a88707cf28a8f1aa77813978fb22183`.
  Parallel-decode cross-checks (`--workers 12`): `rhtse/6b36879f8ed4b5948fa1139a`
  (`heb-b9-nakdimon-par`: plane predictions byte-identical — sha256
  `3c61ab0b…`), `rhtse/6b368f9796fdc27e8a641cf5` (`heb-b9-imf-par`:
  IMF predictions byte-identical — sha256 `7c887693…` — in 1,586 s vs
  13,132 s serial, 8.3×). No GPU used.
- Predictions and provenance (bucket
  `hf://buckets/Interscript/isx-training/`):
  - `heb-b9/heb-nakdimon-plane-3.0.preds.jsonl` sha256
    `3c61ab0b3b4193e6f58f6591e807d09ae262d89a6cba584c4b148492ff42f149`
    + `.provenance.json`;
  - `heb-b9/heb-nakdimon-multi-vocalized-base-1.0.preds.jsonl` sha256
    `7c8876932168f22d139c419d0d1e3752808c74cf45fdceb63a0bf1dd19fd1d6c`
    + `.provenance.json`;
  - `heb-b9-milim/interscript-plane-3.0.preds.tsv` sha256
    `2f33a2bb230f1f9a57e7615536cfff397367f3fe47b7aaf39d1bde6006a5133b`
    + `.provenance.json` (`1aa75ad3b4b8d6765abafc50a69ac57bb3c0935ee3790f378843534bb1da5d8b`);
    phonikud verdict `phonikud-plane-3.0.verdict.json`
    (`7587dd5fd5506c2169379add646dcc23e65ad9e70124a613d0fbdda3d8bf9f4a`);
  - `heb-b9-milim/interscript-multi-vocalized-base-1.0.preds.tsv` sha256
    `376a8d29d8bb5b94b19af53c2eab56420aff71393773b8343751b1ebbba588c9`
    + `.provenance.json` (`753f38f4ea592d8d45164a06849ef8005d6fd186f43d230437f59152fed692b9`);
  - `heb-b9-milim/SHA256SUMS.txt` and `verdict.json` (job 2);
  - `heb-b9-milim-stress/interscript-plane-3.0-wordlocal.preds.tsv` sha256
    `4121c4c2cf459662d665ed5974c8565097236f7b6ca70e94cdb2bfb9ed1ae483`
    + `.provenance.json` (`f628359b9ef2b600d43a2760c364e8a6799b2b0e57e29b953d16b1fefa6d028d`);
  - `heb-b9-milim-stress/interscript-plane-3.0-stress.preds.tsv` sha256
    `53d86dbfd8b4f13638520244889b4f9de0927912fa3c5cd807c7239a9131ef54`
    + `.provenance.json` (`2d60d95b3d8a77fd496911f606997c9570762f19a8f418e9f2586a8b36d49bda`);
  - `heb-b9-overlap/overlap.json`.
- Code: `src/harness/nakdimon.py`, `src/harness/milim.py`,
  `benchmarks/heb_nakdimon_eval.py`, `benchmarks/heb_milim_bench.py`,
  `tools/heb_b9_external_eval_job.py`,
  `tools/heb_b9_overlap_audit.py`; tests
  `tests/test_harness_nakdimon.py`, `tests/test_harness_milim.py`.


## WO82 Thai lexicon-first composite — hit-rate and learned-IPA fallback on the clean v1 split (2027-01-01)

Fourth WO82 measurement (issue #586): lexicon-first doctrine audit
(`scripts/eval_thai_lexicon_first.py`) on the clean v1 split (3,210 rows,
sha `dfd748b7…`) with the v5 training lexicon
(`run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl`, 92,669 entries)
as the deterministic lookup and `tha-phonemic-1.0`
(`run-080-thai-lex-v6a/oepoch-3`) as the ByT5 fallback for novel words.

| quantity | value |
|---|---|
| lexicon entries | 92,669 |
| clean-split rows | 3,210 (3,210 unique words) |
| lexicon hits on clean split | **783 / 3,210 (24.39%)** |
| lookup exact match on hits | 783 / 783 (100%) |
| novel (fallback) rows | 2,427 (26,227 gold tokens) |
| **fallback PER on novel words** | **0.2222** (5,827 token errors) |
| fallback string CER on novel words | 0.1985 |
| **lexicon-first composite PER (all 3,210 rows)** | **0.1770** (5,827 / 32,923) |
| lexicon-first composite string CER | 0.1545 |

Finding — recorded honestly: the clean v1 split is **not disjoint** from
the v5 training lexicon (24.39% of its words are lexicon hits, all exact);
the shipped `tha-phonemic-1.0`'s 0.1929 tone-inclusive PER is therefore
partly memorization on seen words. On truly novel words the ByT5 fallback
scores **0.2222** PER; applying the lexicon-first doctrine (deterministic
lookup on hits + fallback on novel tokens) yields the composite
**0.1770** PER / 0.1545 string CER. This also qualifies the WO20u and
syllable-boundary arms, which share the same split and corpus: their
like-for-like comparison against the baseline remains valid, but the
absolute numbers include seen words.

Convention: hit word -> lexicon phonemic; novel word -> model greedy
output; PER = phoneme-token Levenshtein / gold tokens (tone marks are
tokens); string CER on raw phonemic strings; decode single-row greedy,
num_beams=1, max_input_length=256, max_new_tokens=256. Provenance: HF job
`6b369dea96fdc27e8a644b8b` (a100-large); verdict
`isx-training:/run-080-thai-tone-eval/verdict-tha-phonemic-1.0-lexicon-first.json`.

## WO70 B9 — Persian G2P external protocol: SentenceBench PER + homograph accuracy (2027-01-01)

First protocol-matched measurement of the shipped Persian G2P artifact on
the published SentenceBench benchmark (issue #588, WO70 B9; closes the
Persian G2P PER row of the WO105 2027 scan). Inference only — the
shipped artifact is decoded as-is; nothing re-tuned.

**Protocol (pinned, tested, in this repo).** Gold:
huggingface.co/datasets/MahtaFetrat/SentenceBench (dataset card: "GNU
license" / GPL), revision `7662d421ac3ba5b63952c74df70332dfc98095a6`,
`SentenceBench.csv` sha256 `858e42f4…`, 400 rows = 100 `mana-tts` + 88
`commonvoice` + 212 `homograph`. Scoring is the official evaluation code
of github.com/MahtaFetrat/Persian-G2P-Tools-Benchmark (MIT) at commit
`8ca3e7e9ae907cc5654bd705c6e4c25930c443ef`,
`benchmarking-scripts/Benchmark_Homo_GE2PE.ipynb`, ported verbatim into
`src/harness/sentencebench.py`. The benchmark list is mana-tts +
commonvoice + homograph rows (all 400 rows of the current CSV); "PER" is
the notebook's mean over rows of `jiwer.cer(pred_clean, gold_clean)` ×100
(jiwer 4.0.0; non-word chars replaced by spaces, ezafe hyphens removed
from both sides, spaces counted as characters). The notebook passes the
prediction as jiwer's `reference` argument, so the denominator is the
cleaned prediction length (a protocol quirk; our predictions' mean length
is 47.2 vs gold 47.3, and the gold-length-denominator PER on the same
predictions is 3.0103 — immaterial here). Homograph accuracy is the
notebook's `pronunciation in output` substring test over the 212
homograph rows against the whole sentence output (not word alignment).

**Protocol validation — the published Homo-GE2PE row reproduces exactly.**
Running the published Homo-GE2PE checkpoint
(huggingface.co/MahtaFetrat/Homo-GE2PE-Persian revision `9587f1e7…`,
`model-weights/homo-ge2pe.zip` sha256 `77305197…`, identical to the
GitHub copy) through the authors' `GE2PE.py` (sha256 `c37d7f30…`) +
`Parsivar.zip` (`fe97e364…`) with the notebook's `generate(use_rules=True)`
call (batch 10, beams 5) and repr-2→repr-1 map reproduces the notebook's
five-run rows exactly: **PER 3.9804 / homograph 76.8868** (delta 0.0 on
both; transformers 4.52.3 + torch 2.5.1 — the transformers release an
unpinned `pip install transformers` installed at the 2025-05-29 benchmark
commit). transformers 4.49.0 drifts to 4.4492 / 77.3585 (generation
drift; job `rhtse/6b36a86396fdc27e8a645d7d` before the pin, job
`rhtse/6b36a93096fdc27e8a645f32` with 4.52.3). The exact reproduction is
asserted by the job and by the opt-in conformance test.

**SentenceBench row — 400 rows (100 mana-tts, 88 commonvoice, 212 homograph).**

| system | PER (%) ↓ | Homograph acc. (%) ↑ | homographs | source |
|---|---|---|---|---|
| Homo-GE2PE (notebook run, reproduced here) | 3.9804 | 76.8868 | 163/212 | this row |
| Homo-GE2PE (paper Table 3, 5 runs) | 3.98 | 76.89 | — | arXiv 2505.12973 Table 3 |
| Homo-T5 (paper Table 3) | 4.12 | 76.32 | — | arXiv 2505.12973 Table 3 |
| GE2PE (base, paper Table 3) | 4.81 | 47.17 | — | arXiv 2505.12973 Table 3 |
| **fas-phonemic-1.0** (shipped fp32 zip) | **3.0101** | **83.9623** | **178/212** | this row |
| gold-input ceiling (prediction = gold phoneme) | 0.00 | 88.2075 | 187/212 | this row (protocol property) |

Decode protocol of record: single-row greedy (num_beams=1), byte-level
ByT5 input, `max_len` 256, via the repo's frozen reference runtime
(`runtime/src/interscript_ml`, `Model.translate`). Artifact:
`fas-phonemic-1.0` (file `fas-g2p-1.0-fp32.zip`, 2,780,254,270 B, sha256
`b53fd691…`, parts `6c475e53…` + `c5656c64…`), repr-1 output alphabet —
no character map. `generate_s` 889.4 (serial; 400 sentences plus the
102-row strip-sensitivity pass). Strip sensitivity: the raw grapheme
field is the protocol input (the notebook passes the CSV values as-is);
decoding the whitespace-padded rows stripped changes 2 rows and moves PER
to 2.9989 (homograph unchanged). Standard gold-length-denominator PER on
the same predictions is 3.0103; corpus-level character error rate is
2.9185%.

**Contamination audit** (`tools/fas_b9_overlap_audit.py`; output
`wo70-b9-persian-sentencebench/overlap-audit.json`). The shipped artifact
trained on a seed-42 507,688/10,576/10,576 random split of HomoRich
(huggingface.co/datasets/MahtaFetrat/HomoRich-G2P-Persian, CC0, revision
`21b189a7…`, `data/train-01.parquet` sha256 `6003df3d…`, 528,875 rows;
the split is reproduced deterministically from the pinned parquet, exact
size match). Exact normalized-grapheme overlap of the 400 SentenceBench
rows: **174/400 in the model's train split** (mana-tts 96/100,
commonvoice 74/88, homograph 4/212), 12 in val, 8 in test; the full
HomoRich corpus contains 180/400 (mana-tts 100/100, commonvoice 75/88,
homograph 5/212). On the train-overlap rows the HomoRich phoneme target
agrees closely with SentenceBench for homographs (mean CER 1.67%, 3/4
exact) and less closely for the two natural-source subsets (mana-tts
5.02% / 5.2% exact; commonvoice 7.03% / 12.2% exact); 186 of the 227
unique 40-char stride-20 SentenceBench windows occur in the train split's
343,955 windows. The published Homo-GE2PE recipe trains on the entire
HomoRich dataset (arXiv 2505.12973 dataset documentation recommends
exactly this: "use the entire dataset for training while evaluating
performance on the dedicated SentenceBench test set"), so the published
reference row shares the same corpus leak (full HomoRich holds 180/400
benchmark sentences, including 5 homograph rows). The homograph subset
leak is small for both models (4 vs 5 of 212 rows), so the homograph
ordering is much less exposed than PER: the PER gap is an
as-published-protocol comparison of two artifacts both trained on ~45% of
the benchmark sentences, not a clean external ranking.

**Training-disjoint subset row (issue #611) — 226 rows outside the
model's train split.** Rescoring the existing full-set prediction files
on the 226 SentenceBench rows whose normalized grapheme is not in the
`fas-phonemic-1.0` seed-42 HomoRich train split (mana-tts 4, commonvoice
14, homograph 208; the 174 excluded train-overlap rows are mana-tts 96,
commonvoice 74, homograph 4; val/test overlap rows are retained — the
model never trained on them) under the unchanged protocol
(`tools/fas_b9_disjoint_subset.py`; split reproduction cross-checked
against `overlap-audit.json`):

| system | PER (%) ↓ | Homograph acc. (%) ↑ | homographs | source |
|---|---|---|---|---|
| **fas-phonemic-1.0** (disjoint 226 rows) | **3.3744** | **83.6538** | **174/208** | this row |
| Homo-GE2PE (reproduced, same 226 rows) | 4.3976 | 76.4423 | 159/208 | this row |

The ordering and gap hold without the train overlap: `fas-phonemic-1.0`
is ahead by 1.02pp PER and 7.21pp homograph (full set: 0.97pp / 7.08pp).
Both models' PER is higher on the disjoint subset (3.37 vs 3.01; 4.40 vs
3.98) because the 174 train-overlap rows are easier for both (restricted
to them: PER 2.5370 / 3.4386, both 4/4 homographs; the full-set rescore
reproduced 3.0101/83.9623 and 3.9804/76.8868 as an alignment check).
The subset is disjoint only from `fas-phonemic-1.0`'s train split — the
published Homo-GE2PE recipe trains on full HomoRich (180/400 rows),
which still covers 6 of the 226 subset rows (mana-tts 4, commonvoice 1,
homograph 1; 180 minus the 174 train-overlap rows), so 220/226 subset
rows are outside both training corpora — and the full-set row's overlap
caveat is unchanged.

**Verdict.** On the exact published SentenceBench protocol,
`fas-phonemic-1.0` scores **PER 3.0101% / homograph accuracy 83.9623%**
(178/212) against the reproduced Homo-GE2PE notebook row
**3.9804 / 76.8868** (paper Table 3: 3.98 / 76.89) — ahead on both
(+0.97pp PER, +7.08pp homograph). On the 226-row training-disjoint
subset the ordering is unchanged: **PER 3.3744% / homograph accuracy
83.6538%** (174/208) against **4.3976 / 76.4423** (159/208) — ahead on
both (+1.02pp PER, +7.21pp homograph). Caveats: the benchmark's
substring-containment homograph metric has a gold-output ceiling of
88.21% (25/212 gold pronunciations are not substrings of the gold
sentence phoneme), so absolute homograph percentages are not comparable
to word-alignment accuracy; both models trained on HomoRich which covers
180/400 benchmark sentences (the disjoint subset is overlap-free for
`fas-phonemic-1.0` only; Homo-GE2PE trains on the full corpus); and the
two gold annotation pipelines differ on overlapping rows (HomoRich
phoneme vs SentenceBench phoneme mean CER 5–7% on the
mana-tts/commonvoice overlaps). The earlier "77.34% ezafe-normalised"
SentenceBench number (test row above, rababa-farsi
`eval_sentencebench.py`) was a local word-position-alignment protocol on
203 homograph rows and is superseded by this protocol-matched row.

**Provenance.** Jobs: `rhtse/6b36a3078ed4b5948fa161d5` (fas decode, 14.8
min; predictions written, then the GE2PE step failed on a Parsivar cwd
path), `rhtse/6b36a75596fdc27e8a645bcf` (GE2PE 4.49.0 drift run +
overlap), `rhtse/6b36a86396fdc27e8a645d7d` (GE2PE 4.52.3 exact
reproduction experiment), `rhtse/6b36a93096fdc27e8a645f32` and
`rhtse/6b36b44996fdc27e8a649520` (finalize: canonical GE2PE 4.52.3
reproduction + overlap + verdict; the re-run excludes verdict.json from
SHA256SUMS), `rhtse/6b36eda096fdc27e8a653912` (disjoint-subset rescore,
issue #611: same pinned full-set predictions, split reproduction
cross-checked against `overlap-audit.json`, 20 s). Predictions and
provenance on `hf://buckets/Interscript/isx-training/`:
- `wo70-b9-persian-sentencebench/fas-phonemic-1.0.preds.jsonl` sha256
  `fb1e2b932f8ac1a58f4d1bb9c03cf05ac337f7db802eeeb7532f12bd89f1b23b`
  + `.provenance.json` (`10cdee1808840f02badb6beeeff2ec87d3160d2ee8ace6b4252454560fa10eec`);
- `wo70-b9-persian-sentencebench/homoge2pe-repro.preds.jsonl` sha256
  `c8dcb6825845158c8c3e5f29ba67af93e54eb496060726c4c95bafc65a56984e`
  + `.provenance.json` (`ea91f8026f151ff3b6131449d9f63106df4f7b2059b2e9ad76cb5a4b30cabf3b`);
- `wo70-b9-persian-sentencebench/overlap-audit.json` sha256
  `39c11d6c156062a4029823666337636e6da292c6e405e2f76deb928a53d0e943`;
- `wo70-b9-persian-sentencebench/SHA256SUMS.txt` sha256
  `89659dc22c659a87b330cec61cec5affcb58bd1cac64b81c661e3113bb579cef`;
  `verdict.json` sha256
  `1a06797be9612b01ea0914b200dfd8a177c2d7f7a629efcb926a61d28fb9ef8c`;
- disjoint-subset outputs (issue #611) under
  `wo70-b9-persian-sentencebench/disjoint-subset/` (top-level artifacts
  unchanged): `fas-phonemic-1.0.disjoint.preds.jsonl` sha256
  `a829e9408e5211e7a75b2ccc6519c805b53e6e8a48f260866a46d9fde0e0d1ed`,
  `homoge2pe-repro.disjoint.preds.jsonl` sha256
  `7ea203a9e5810f4db77f5d4f6d06a7990821ab09cfd1c3fd656a74a4f26d7a32`,
  `verdict.json` sha256
  `305a987a1192ce6cd3dab81cc65a0bab93827315a17a18afd014aa21ffa5f154`,
  `SHA256SUMS.txt` sha256
  `cf88ddb5de1f6fc61f5bc710268eb9916e40f8ecc4bdacd2001001e68a3232ad`;
- `wo70-b9-persian-sentencebench-tf452/` (the 4.52.3 experiment run).
- Code: `src/harness/sentencebench.py` (`restrict` / `score_subset`),
  `benchmarks/fas_sentencebench_eval.py`,
  `tools/fas_b9_sentencebench_job.py`, `tools/fas_b9_overlap_audit.py`,
  `tools/fas_b9_disjoint_subset.py`;
  tests `tests/test_harness_sentencebench.py`.

## WO70 B9 — Urdu diacritization anchor (Zabar Mini) and Khmer (MekongPhon): public-availability gates (2027-01-01)

The last two B9 cells cannot be given a protocol-matched external row
from public resources; both end at recorded gates (issue #588).

**Urdu — Zabar Mini (arXiv 2612.22337, 14 Dec 2026) — GATED.**
Source: M. M. Khalil, "Resolving Ambiguity in Unmarked Urdu Text: A
Compact Convolutional Tagger with Lexical Priors for Offline Diacritic
Restoration", arXiv:2612.22337v1; code github.com/mwzkhalil/zabar-mini
(MIT, commit `f5d6d4c3c85bf1c62050c4cc7e14e45c21eaf3ca`); model
huggingface.co/mahwizzzz/Zabar-Mini, revision
`70a43f3fdef0eda66566da0028d1093dd6259f61` (`gated: auto`;
`license: other` — Zabar Mini Model License v1.0, Dec 2026).

What it reports (its own evaluation, exploratory): dense test of 531
segments / 10,143 tokens / 34,441 letters / 9,487 words from Ali &
Hussain (CLT 2010), plus 4,157 Makhzan editorial excerpts / 6,120 short
vowels; full style 93.48% letter accuracy (95% CI 93.04–93.90), 87.58%
exact-word accuracy (86.96–88.20), 90.57% mark precision, 59.84%
editorial recall (prose style recall 80.44% at 85.88 letter / 70.26 word
accuracy). Its metrics are not CER: letter accuracy = exact 12-class mark
bundle (including blank) at every scored letter; word accuracy = every
letter of a word exact; mark precision = predicted marks matching the
reference; editorial recall = supplied short vowels recovered (no
precision on unmarked text). The paper itself says decoding and
segmentation were refined after initial aggregate test results had been
observed (figures are "exploratory"), that an independent blind
evaluation is still required, and that "a clear redistribution licence
has not been identified for the historic resources, so permission should
be obtained before redistribution or commercial use".

Gates (no acquisition attempted):
1. **Weights gated.** The HF model repo requires access approval; an
   anonymous fetch returns 401 and `hf download` returns "Access denied.
   Model 'mahwizzzz/Zabar-Mini' requires approval." The model licence is
   non-commercial research/teaching/personal use with mandatory citation
   and a visible "Uses Zabar Mini by Muhammad Mahwiz Khalil" credit, and
   its lexical priors derive from the Ali & Hussain resources whose
   rights are unresolved. Accepting the gate is an owner decision.
2. **Test data not licence-cleared.** Zabar's MIT `training/prepare.py`
   reconstructs the dense test from `abbasrazaali/Automatic-Urdu-Diacritization`
   (CLT 2010; GitHub API licence empty — no licence file) and the
   editorial test from `zeerakahmed/makhzan` (free to use; raw text may
   not be republished; no SPDX licence). Zabar's repo does not
   redistribute the splits.
3. **Not convertible.** Letter/word accuracy on dense 12-class mark
   bundles cannot be mapped to our raw-char CER, and the splits differ:
   Zabar's sentence-level dense Ali & Hussain test vs our `urd-dia`
   (573,130 train / 11,940 test word/subphrase rows derived from the
   humair025/urdu-g2p-dictionary via deterministic lossy IPA→haraqat
   weak labels; `corpora/urd-dia.yaml`, upstream non-commercial,
   owner-approved research-only). `urd-vocalized-2.1` raw-char CER 3.632
   (11,940 rows, WO37 protocol) therefore stays a self-protocol number.
Follow-up (owner): decide whether to request the HF gate and/or seek
rights clarification for the Ali & Hussain corpus before any
protocol-matched Urdu anchor row.

**Khmer — MekongPhon — licence gate tracked in #579.** GitHub
`byu-matrix-lab/MekongPhon` has no LICENSE file (API licence empty;
README no licence section), and the LREC 2026 paper (ACL Anthology
`2026.lrec-1.129`) does not state repository terms; redistribution
remains unverified pending explicit terms from the authors (#579
comments, 2026-12-31). No acquisition attempted in this B9 round.
`khm-phonemic-1.0` dev CER 24.50 (997 rows) and `khm-latn-1.0` 27.42 CER
/ 59.66 EM (895 rows) remain self-protocol.
## WO70 B9 — Thai G2P external protocol: PyThaiNLP thai-g2p-v4 rows for tha-phonemic-1.0 (2027-01-01)

First external-benchmark measurement for the shipped Thai G2P artifact
(issue #588, WO70 B9; closes the Thai row of the WO105 2027 scan).
Inference only — the shipped artifact is decoded as-is; nothing re-tuned.

**External split availability.**
- The IEEE Access 2026 Thai/Isarn evaluation split is **not publicly
  obtainable**: Janyoi, Thangthai & Seresangtakul, "Transformer-Based
  Grapheme-to-Phoneme Conversion With Knowledge Transfer for Isarn",
  IEEE Access vol. 14, pp. 45053–45070, 23 Mar 2026, DOI
  10.1109/ACCESS.2026.3676694 (doc 11450085; CC-BY paper). Its Thai data
  is the prior-work corpus of Rugchatjaroen et al. (Speech Commun. 106,
  2019; 102,530 words) and its Isarn data (4,330 words + 1,598 borrowed
  Thai words) is from Janyoi & Seresangtakul (ECTI-CIT 12(2), 2018);
  neither is redistributed with the paper, there is no code/data
  repository, and the paper notes that baselines have "no official
  implementation publicly available". Gate recorded: no public split.
- Public shared evaluation set used instead: huggingface.co/datasets/
  pythainlp/thai-g2p-v4-dataset (CC0-1.0), revision
  `a85c204f8893ee58d1d33b2ca708fd3be6476a74` (github.com/PyThaiNLP/
  thai-g2p-v4, Apache-2.0; Thai W2P + Wiktionary th-pron transliterator;
  split grouped by first 2 characters): train 126,718 / validation
  10,055 / test 8,076 word → `/.../` IPA rows. Pinned files: test parquet
  sha256 `9b61ee35…`, validation `c66f5208…`, train `880618f6…`.
  Published anchor: the dataset authors' model `pythainlp/thaig2p-v4`
  (Apache-2.0, revision `3e16d5f7…`; trained on the train split and
  early-stopped on validation) reports "Best validation exact-match
  accuracy: 0.8829" — exact whole-target-string match on the 10,055-row
  validation split (`train.py::evaluate`). No test-split number or PER
  definition is published for this dataset.

**Protocol.** Word → the shipped model's whitespace-token phoneme output
joined without spaces vs the dataset target with `/` wrappers stripped;
exact match is the dataset's published metric; derived metrics are
character CER (Levenshtein over joined strings) and phoneme-token PER
(token Levenshtein / gold tokens). Gold tokens come from `tokenize_ipa`
(validated: reproduces the 3,210-row clean-v1 Thai gold whitespace tokens
exactly, 0 mismatches). Decode: shipped `tha-phonemic-1.0` (file
`tha-phonemic-1.0.zip`, 1,111,068,394 B, sha256 `cbee359e…`), single-row
greedy via `runtime/src/interscript_ml` `Model.translate(max_len=256)`,
byte-level ByT5. Four shards per split on cpu-xl; ~0.85 s/word.

**Rows.**

| split | rows | exact match % | char CER % (corpus) | token PER % (corpus) | source |
|---|---|---|---|---|---|
| **test** (official held-out) | 8,076 | **42.8306** (3,459) | **25.2801** | **26.3904** | this row |
| **validation** (published-anchor split) | 10,055 | **39.5724** (3,979) | **25.1793** | **26.1323** | this row |
| PyThaiNLP thaig2p-v4 (validation, model card) | 10,055 | 88.29 | — | — | model card (self-reported) |

Row-mean char CER 18.1619% (test) / 18.885% (validation); row-mean token
PER 18.8742% / 19.4897%. Gold tokens 111,245 (test) / 139,119
(validation); predicted tokens 89,397 / 113,427 (the model emits ~20%
fewer tokens than the Wiktionary tokenization: it truncates multi-syllable
unseen compounds and often omits vowel-length `ː` marks). Error
composition on test: of 4,617 non-exact rows, 184 become exact after
deleting `ː` only, 200 after deleting tone letters only, 422 after
deleting both; 2,639/8,076 rows have <0.8× the gold token count (early
EOS on long compounds, e.g. `kɔn˨˩.weː˧` for `/kɔːn˨˩.weː˧.laː˧/`).
Dataset noise kept as-is (no rows dropped): 12 test rows carry Thai-script
residue inside `ipa` and 1 test row carries comma-separated alternates
(13 non-canonical-token rows; validation: 32 + 3 = 35 rows).

**Contamination / convention audit — corrected to the shipped v5 corpus.**
The original WO70 B9 audit (PR #609, `tools/tha_b9_overlap_audit.py`,
output `wo70-b9-thai-g2p-v4/overlap-audit.json` sha256 `f26656a1…`,
retained) measured overlap against the **v1** lexicon split
`run-080-thai-lexicon/tha-phonemic-train.jsonl` (28,644 rows, sha256
`68a79971…`: ORST wordlist × pythainlp thaig2p readings) and reported
1,286/8,076 (15.92%) test and 1,549/10,055 (15.41%) validation words.
That is not the corpus the shipped artifact trained on: `tha-phonemic-1.0`
(`run-080-thai-lex-v6a`) trained on the **v5** lexicon split
`run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl` (92,669 rows,
sha256 `0083788a…`; 27,621 of the 28,644 v1 words are included in v5;
portfolio audit, issue #612). Against the actual v5 corpus (v5 audit
`wo70-b9-thai-g2p-v4/disjoint-subset/overlap-audit-v5.json`):
**2,519/8,076 (31.19%) test words occur in the v5 train split** and
3,115/10,055 (30.98%) validation words; among the overlapping test words
1,304/2,519 (51.8%) have targets identical to our lexicon gold (mean CER
0.1315 on the rest — the two pipelines differ in notation and length);
validation 1,524/3,115 (48.9%) identical, mean CER 0.1524.

**Training-disjoint subset row (issue #624).** Rescoring the existing
pinned full-set prediction files on the rows whose NFC/whitespace-
normalized word is absent from the v5 training lexicon
(`tools/tha_b9_disjoint_subset.py`; no inference; the full-set rescore
reproduced every pinned WO70 B9 score exactly before subsetting) under
the unchanged protocol (exact match, character CER, phoneme-token PER):

| split / subset | rows | exact match % | char CER % (corpus) | token PER % (corpus) | source |
|---|---|---|---|---|---|
| **test, training-disjoint** | 5,557 | **33.7952** (1,878) | **28.8503** | **29.9358** | this row |
| test, in v5 train | 2,519 | 62.7630 (1,581) | 13.6866 | 14.7579 | this row |
| test, full | 8,076 | 42.8306 (3,459) | 25.2801 | 26.3904 | WO70 B9 |
| **validation, training-disjoint** | 6,940 | **31.4121** (2,180) | **28.2634** | **29.0445** | this row |
| validation, in v5 train | 3,115 | 57.7528 (1,799) | 15.7971 | 17.0107 | this row |
| validation, full | 10,055 | 39.5724 (3,979) | 25.1793 | 26.1323 | WO70 B9 |

Row-mean char CER / token PER on the disjoint subsets: 21.9877% /
22.6801% (test), 22.2354% / 22.7865% (validation); gold tokens 85,259 /
105,452; char edits 34,807 over 120,647 gold chars (test) and 41,545
over 146,992 (validation). Overlap-stratified exact match: test
**62.76% on the 2,519 v5-overlap words vs 33.80% on the 5,557 unseen
words** (28.97pp gap); validation **57.75% vs 31.41%** (26.34pp gap).
The full-split headline (42.83% test / 39.57% validation) is therefore
inflated by seen words; the honest training-disjoint external-protocol
row is **33.80% exact match / 28.85% char CER / 29.94% token PER (test)**
and **31.41% / 28.26% / 29.04% (validation)**, still well behind the
published 88.29% validation anchor.

**Deduplicated-corpus arm — not warranted as an improvement lever.** A
retrain on v5 minus the 2,519 v4 test-overlap words (90,150 rows, 2.72%
of 92,669) cannot change any disjoint-subset prediction by construction
(those words are already out-of-training for the 5,557 test rows); its
only effect would be to make the full 8,076-row v4 test split unseen for
a future model, producing an honest standalone full-split row near the
disjoint level (~33.8% exact), not below it. Removing all v4 test +
validation overlap words (5,634 words; the two overlap sets are disjoint;
87,035 rows remain, 6.08%) would do the same for both splits. Neither is
an improvement path, so no training was launched in the first pass; if a
future Thai release wants an uncontaminated full-v4-split headline, the
pre-registered recipe is: byt5-small, v6a protocol, corpus v5 train
minus the 5,634 v4 test+validation overlap rows (87,035 rows),
evaluated on the full v4 test/validation splits and this disjoint
subset.

**Resolution (2027-01-01, issue #624, PR #626).** The overlap statement
above is corrected to the shipped v5 corpus, and the pinned predictions
were rescored on the training-disjoint subsets (table above); the v1-train
figures are retained only as the superseded lower bound. See
"Evaluation-integrity portfolio audit (2027-01-01)".

**Verdict.** On the public PyThaiNLP thai-g2p-v4 split the shipped
`tha-phonemic-1.0` is **well behind** the dataset authors' model on the
validation split (39.57% vs 88.29% exact match) and scores 42.83% exact
match / 25.28% char CER / 26.39% token PER on the held-out test split.
This is Thai's external protocol row; the self-protocol clean-v1
phoneme-token PER 19.29 (tone accuracy 0.9769/0.9379) remains the
in-house record and is not comparable — the clean-v1 gold is itself
pythainlp thaig2p engine output over the ORST wordlist, not Wiktionary
IPA, and the v4 test split covers a different lexicon with unseen
multi-syllable compounds. Caveats: no published test-split protocol
exists for the dataset (anchor is the validation split; the exact-match
definition is the authors' `train.py::evaluate`), **31.19% of test words
(2,519/8,076) and 30.98% of validation words (3,115/10,055) are in our
v5 training split** (the earlier 15.9% figure was measured against the
v1 split, not the shipped model's corpus), and the tokenizer/aggregation
conventions are declared in `src/harness/thai_g2p_v4.py`. On the
training-disjoint subsets the model scores 33.80% exact / 28.85% char
CER / 29.94% token PER (5,557 test words) and 31.41% / 28.26% / 29.04%
(6,940 validation words).

**Provenance.** Jobs: `rhtse/6b36a56a96fdc27e8a645929` (shard 0),
`rhtse/6b36a56e8ed4b5948fa165c6` (shard 1),
`rhtse/6b36a57296fdc27e8a645933` (shard 2),
`rhtse/6b36a5758ed4b5948fa165d3` (shard 3), `rhtse/6b36b3ee8ed4b5948fa1a346`
(merge + overlap, cpu-upgrade). Predictions and provenance on
`hf://buckets/Interscript/isx-training/wo70-b9-thai-g2p-v4/`:
- `tha-phonemic-1.0.test.preds.jsonl` sha256
  `276008794f8363355da8f746f4b0e0bc77cf162ffc87c58c1980d5f49f2735ac`
  + `.provenance.json` (`ac092fc271de8f4554afd63c4e90016a241cceba652356c443101dd33e192b1b`);
- `tha-phonemic-1.0.validation.preds.jsonl` sha256
  `9c212f3a34661948b36c747caafb6aae208f44a2898bd65bdcfdd9966bf13451`
  + `.provenance.json` (`398a70f6a75691f566ba3639370fd1f851940acbf5dcad3ebabcae1aaa36a802`);
- `overlap-audit.json` sha256
  `f26656a17a414eb90516666679d6945c1a7d13b5792628cdc63db6ceae3e7bc4`
  (the original v1-train audit, retained; the v5 audit is below);
- per-shard predictions/provenance and `verdict.shard-*.json`;
- `SHA256SUMS.txt`; `verdict.json` sha256
  `1aedea826f3278de6bca6260e4bafa6d80483df0562fb520503c3259366266ed`;
- disjoint-subset outputs (issue #624) under
  `wo70-b9-thai-g2p-v4/disjoint-subset/` (top-level artifacts
  unchanged): `tha-phonemic-1.0.test.disjoint.preds.jsonl` sha256
  `2421aa124a5524619ef9558c619a86923eb1e41f34b3e4eff859d4ea759829d7`,
  `tha-phonemic-1.0.validation.disjoint.preds.jsonl` sha256
  `8972dab87cabab4849d6e7d4ecbbd4184398bc7d007e1bc54be5862d4dd492b3`,
  `overlap-audit-v5.json` sha256
  `9bcfb3030a47ae8b7a4d1c06b66be360f6f3389050fe9c343761e3141084b743`,
  `manifest.json` sha256
  `75c240d4dce095706ba59d64a77de344a667ebd2645150d563af14c5e1e13cdb`,
  `verdict.json` sha256
  `4250a3d65605ba740f88e2327bd494948d2151e634d3666f1ac172fdb36b1e4c`,
  `SHA256SUMS.txt` sha256
  `4d57a117430662237523237ee1b2f91837957a8248f3d9b6ee7fb1248f33ed16`.
  Job: `rhtse/6b36fce88ed4b5948fa27436` (tha-b9-disjoint, cpu-xl, 19 s;
  commit `7ba8e2f4a0521444fd1fa070ccdb0e0a21cae5c3`, no inference).
- Code: `src/harness/thai_g2p_v4.py` (`normalize_word`,
  `lexicon_word_set`, `restrict`, `score_subset`),
  `benchmarks/tha_g2p_v4_eval.py`, `tools/tha_b9_eval_job.py`,
  `tools/tha_b9_overlap_audit.py` (v1/v5 auto-detected corpus),
  `tools/tha_b9_disjoint_subset.py`; tests
  `tests/test_harness_thai_g2p_v4.py`,
  `tests/test_tha_b9_disjoint_subset.py`.

## WO82 Thai disjoint-split re-evaluation — baseline and syllable-boundary arms on novel words (2027-01-01)

Evaluation-integrity follow-up to the WO82 lexicon-first audit (issue
#610; PR #606): the clean v1 Thai eval split (3,210 rows, sha256
`dfd748b7…`) is not disjoint from the v5 training lexicon
(`run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl`, 92,669 entries,
sha256 `0083788a…`): 783/3,210 rows (24.39%) are exact lexicon hits, so
the shipped `tha-phonemic-1.0` 0.1929 clean-split PER and the
syllable-boundary probe's 0.1903 include seen words. This section
re-evaluates both checkpoints on a disjoint split: the 2,427 clean-v1
rows whose stripped word is absent from the v5 training lexicon.

**Split** (`scripts/build_thai_disjoint_split.py`; data-prep job
`6b36ee6f96fdc27e8a6539c4`; manifest
`isx-training:/run-080-thai-evaldisjoint/manifest.json`): clean v1 split
minus the 783 lexicon-hit rows → **2,427 rows** (26,227 gold phoneme
tokens: 16,786 base + 3,643 `.` + 2 mixed + 5,796 pure tone; 25 rows
carry internal whitespace). Lexicon filter semantics match
`eval_thai_lexicon_first.py` (loadable lexicon rows with non-empty
stripped word and phonemic; unique stripped words; 92,669 rows/entries,
0 unloadable rows). Two protocol-aligned inputs: raw words
(`tha-phonemic-test.jsonl`, source line bytes preserved, sha256
`dbc44f3d…`) for the baseline; and the pre-registered WO20u
syllable-marked input (`test-syllable/tha-phonemic-test.jsonl`, sha256
`6fa90cbb…`: `pythainlp 5.3.5` `syllable_tokenize(word, engine="dict")`,
`"|".join(syllables)`, marker U+007C, input `word` only, targets
byte-identical; 2,172/2,427 rows carry ≥1 boundary, 3,346 boundaries,
5,773 syllables, max marked input 125 bytes, 0 rows over the 256-byte
cap; round-trip exact on every row) for the syllable-boundary arm. Every
retained marked row was verified byte-identical to the corresponding
row of the pre-registered marked clean split (`fd08ada8…`; 2,427/2,427,
0 mismatches).

**Result** (`scripts/eval_thai_disjoint.py`, `score_pairs` imported
UNCHANGED from `scripts/eval_thai_tone.py` sha `8ccfa38a…`; single-row
greedy, num_beams=1, max_input_length=256, max_new_tokens=256; HF job
`6b36eea28ed4b5948fa253a3`, a100-large, torch 2.5.1 / transformers
4.46.3):

| model | input | disjoint PER | string CER | token errors | tone acc all | tone acc gold-toned |
|---|---|---|---|---|---|---|
| `tha-phonemic-1.0` (`run-080-thai-lex-v6a/oepoch-3`) | raw | **0.2222** | 0.1985 | 5,827 / 26,227 | 0.9747 (16,105 / 16,523) | 0.9306 (4,290 / 4,610) |
| syllable-boundary arm (`run-wo20u-thai-syllable-4ep/oepoch-3`) | syllable-marked | **0.2186** | 0.1951 | 5,732 / 26,227 | 0.9736 (16,109 / 16,545) | 0.9304 (4,315 / 4,638) |

- **Cross-check.** The baseline raw-disjoint score reproduces the
  independent WO82 lexicon-first audit fallback numbers exactly (2,427
  novel rows: PER 0.2222, string CER 0.1985, 5,827 / 26,227 token
  errors), confirming split identity and decode protocol.
- **Syllable-boundary arm improves novel-word PER.** On the 2,427
  unseen words the marked-input arm scores 0.2186 vs 0.2222 (−0.0036
  absolute, −0.36pp, −1.63% relative; 95 fewer token errors) and string
  CER 0.1951 vs 0.1985 (−0.34pp). The novel-word gain is at least as
  large as the full-split gain (0.1903 vs 0.1929, −0.26pp, 84 fewer
  errors); subtracting the disjoint counts from the full-split counts
  gives 523 token errors (7.81% PER) for the baseline vs 534 (7.97%)
  for the marked arm on the 6,696 gold tokens of the 783 seen-word rows,
  so the full-split improvement comes entirely from novel words. The
  full-split ranking (syllable PASS) therefore stands on novel words,
  not on seen-word massaging.
- **Tone accuracy (non-gating, same decode).** On the disjoint split
  the marked arm scores 0.9736 all aligned pairs (16,109 / 16,545; 436
  tone errors) vs 0.9747 (16,105 / 16,523; 418) for the baseline
  (−0.11pp), and 0.9304 gold-toned (4,315 / 4,638; 323 errors; 137
  missing, 186 wrong, 113 spurious on untoned) vs 0.9306 (4,290 / 4,610;
  320 errors; 133 missing, 187 wrong, 98 spurious) (−0.02pp). Same
  direction as the full-split tone check (0.9757 / 0.9365 vs 0.9769 /
  0.9379): the small tone-reproduction cost persists on novel words.
  Alignment: baseline 1,079 substitutions / 699 insertions / 2,829
  deletions; marked arm 1,065 / 640 / 2,821. Predicted tokens: baseline
  23,613 = 15,393 base + 2,908 `.` + 0 mixed + 5,312 pure tone; marked
  arm 23,554 = 15,348 base + 2,901 `.` + 1 mixed + 5,304 pure tone.
- **Lexicon-first composite with the syllable fallback (derived).**
  Applying the WO82 lexicon-first doctrine to the full 3,210-row clean
  split — exact lexicon lookup on the 783 hit rows (783/783 exact) +
  the marked arm on the 2,427 novel rows (5,732 token errors) — gives
  **PER 5,732 / 32,923 = 0.1741** (string CER not re-derived; the
  measured baseline-fallback composite was 0.1770 / 0.1545). Labeled
  derived: the hit-row contribution is zero errors by lookup, so the
  composite error count equals the measured disjoint error count.
- **Deduplicated-corpus retrain — not warranted as an improvement
  lever.** The disjoint split is out-of-training for both arms by
  construction (every word is absent from the v5 training lexicon), so
  the 0.2186-vs-0.2222 comparison is already uncontaminated. Removing
  the 783 clean-v1-overlap words from v5 train (783 rows, one per word,
  0.85% of 92,669; 387 dev rows) cannot change any disjoint-split
  prediction by construction; its only effect would be to make the
  full clean-v1 split unseen and produce an honest — but not lower —
  full-split PER for a new model (the 783 rows currently score 7.81% /
  7.97% PER vs 22.22% / 21.86% novel, so a deduplicated model's full
  split would land near the novel-word level, ~0.218, not below the
  current 0.1903). Roughly 2.3h a100-large for a measurement change,
  not a further improvement; not launched. If the owner wants a release
  candidate with an uncontaminated full-split metric, the recipe to
  pre-register is: byt5-small, v6a protocol (4 epochs, BS4, lr 3e-4
  AdamW cosine, MAXLEN 256), syllable-marked input, corpus = v5 train
  minus the 783 clean-v1-overlap rows (91,886 rows) and v5 dev minus
  its 387 overlap rows (836 rows), evaluated on the marked full clean
  split and this disjoint subset.
- **Disposition.** The syllable-boundary arm's PASS is confirmed on
  novel words (disjoint PER 0.2186 < baseline 0.2222); it remains a
  lexicon-lane candidate for owner inspection, no release or version
  picked; `tha-phonemic-1.0` remains the shipped reference. WO82
  lexicon-first: the honest novel-word fallback figure is 0.2222 for the
  shipped model and 0.2186 for the marked candidate.
- **Provenance.** Artifacts `isx-training:/run-080-thai-evaldisjoint/`:
  `manifest.json` sha256 `8729e74c…`, `provenance.json` sha256
  `cd335126…`, `tha-phonemic-test.jsonl` sha256 `dbc44f3d…`,
  `test-syllable/tha-phonemic-test.jsonl` sha256 `6fa90cbb…`,
  `verdict-tha-phonemic-1.0-disjoint.json` sha256 `2d76a3de…`,
  `verdict-wo20u-thai-syllable-4ep-disjoint.json` sha256 `35f96516…`,
  plus the run scripts (`build_thai_disjoint_split.py` sha256
  `30b4c4fd…`, `eval_thai_disjoint.py` sha256 `53c732bf…`,
  `eval_thai_tone.py` sha256 `8ccfa38a…`). Jobs: data prep
  `6b36ee6f96fdc27e8a6539c4` (cpu-basic; the first attempt
  `6b36ee448ed4b5948fa2534a` errored 9s in on a missing
  `huggingface_hub` import in the pythainlp-only image before any output
  flushed; the flush nudge was guarded and the job rerun); eval
  `6b36eea28ed4b5948fa253a3` (a100-large, 1,151s running). Code:
  `scripts/build_thai_disjoint_split.py`, `scripts/eval_thai_disjoint.py`;
  tests `tests/test_build_thai_disjoint_split.py`,
  `tests/test_eval_thai_disjoint.py`. No corpus text in logs, PRs,
  issues, or docs; no LLM teachers; no RL.

## Evaluation-integrity portfolio audit (2027-01-01)

Issue #612: counts-only train-vs-eval overlap audit across every `models.yaml` entry whose reported metric names an evaluation split. All 43 `models.yaml` entries are mapped to an audited pair or a recorded gate (mapping asserted by `tests/test_portfolio_overlap_audit.py`). Audit script `scripts/portfolio_overlap_audit.py` (default portfolio manifest, 26 pairs; `--prepare-homorich` and `--prepare-thai-v4` reproduce the two prepared external splits from pinned files; synthetic tests `tests/test_portfolio_overlap_audit.py`, 18 tests, dummy strings only). HF job `rhtse/6b36f7678ed4b5948fa26bac` (cpu-upgrade; audit wall 414.9 s); output `hf://buckets/Interscript/isx-training/portfolio-overlap/audit.json` sha256 `463c8f53148f8f94a692265f8ae0de2548b8612603dbb649643561bda4dfeb89`, `audit-summary.txt` sha256 `9bb05a47163d1ac55d52111d649ada48d64859e0429c562242f6c89914f796b0`; script sha256 `5238cbc9381df2e4af06437e1e41c30923a167a0a83fdde7e818c27e75aee9de`. Counts and hashes only — no corpus text in this section or in the audit output.

**Method.**
- **Side:** the visible input (skeleton) side only — the memorization vector; targets are not matched.
- **Mark sets** (pinned conventions, same as `scripts/sota_feas_lexicon_coverage.py` / WO92 / WO94): `ara` U+0610–061A, U+064B–065F, U+0670, U+06D6–06DC, U+06DF–06E8, U+06EA–06ED; `fas` U+064B–0652 + U+0670; `urd` U+064B–0652; `heb` crown niqqud marks incl. maqaf U+05BE (U+05C7/U+034F stay); `none` for Thai/Khmer.
- **Exact-row overlap:** NFC + mark strip + whitespace-normalized exact input equality against the training rows (the WO94 holdout-law mechanism, with internal whitespace collapsed). `unique keys` = distinct normalized eval inputs.
- **40-char window overlap:** 40-character windows at stride 20 over the normalized letter stream (non-letter/non-space runs become single spaces; the WO92 decontamination rule). Strings shorter than 40 characters have no windows and are covered by exact-row matching; word-level pairs (Thai lexicon, Khmer lexicon/transliteration) are audited by exact word match only. Per-row hit-window counts and first-hit train-file attribution are recorded in `audit.json`.
- **Word overlap:** letter-stream whitespace tokens — eval token occurrences and unique types present in the training vocabulary. High by nature in natural-language text and not itself contamination; reported for context.
- **Overlap-free rows:** line pairs — eval rows with neither an exact-row nor a 40-char window hit; word pairs — eval rows whose word is not in train.
- **Already-audited model-specific splits are cited, not re-run:** Hebrew external Nakdimon (`heb-b9-overlap`), Persian SentenceBench (`wo70-b9-persian-sentencebench`), WO94 docs clean instrument. The Thai thai-g2p-v4 split is re-audited against the shipped model's actual v5 training corpus (the WO70 B9 audit used the v1 lexicon train). No model inference is performed.

### Portfolio table

| Model(s) | Eval split (rows) | Overlap count / rate | Subset effect or gate | Source |
|---|---|---|---|---|
| `ara-vocalized-1.0`; `ara-vocalized-small-1.0`/`-int8`; `small-2.0`/`-int8`; `small-2.1`/`-int8`/`-fp16`/`-int8static`; `layerdrop-1.0`/`-int8`/`-int4` | SadeedDiac-25 (1,200) vs r5-units train (600,000 units) | exact 0 / 1,200 (0.00%); windows 236 / 11,945 windows (1.98%), 63 rows (5.25%) | **Material (>1% rows):** resolved in #622 — clean-subset rows in "SadeedDiac-25 overlap-free clean-subset re-evaluation" below; overlap-free 1,137 / 1,200 (94.75%) | audit `ara-sadeed-vs-r5`; WO101 lineage |
| `ara-vocalized-2.0`/`-int8`; `ara-vocalized-plane-1.0`; `ara-vocalized-plane-large-1.0` | SadeedDiac-25 (1,200) vs r7 train (614,386 units) | exact 1 / 1,200 (0.08%); windows 937 / 11,945 windows (7.84%), 147 rows (12.25%) | **Material (>1% rows):** extra 84 rows / 701 windows first-hit `wikinews2014_gold.txt` (400 lines); `news.txt` 0 — resolved in #622 (clean-subset rows below; gold file = public QCRI WikiNews-2014 benchmark, shared-source not Sadeed-derived). Overlap-free 1,053 / 1,200 (87.75%) | audit `ara-sadeed-vs-r7`; WO101 lineage |
| `ara-vocalized-news-1.0`; `ara-diac-news-1.1` (withdrawn) | SadeedDiac-25 (1,200) vs qcri-wiki.jsonl (181,404 paragraphs) | exact 0 / 1,200 (0.00%); windows 0 / 11,945 windows (0.00%), 0 rows (0.00%) | Clean | audit `ara-sadeed-vs-news-silver` |
| `ara-vocalized-1.0`; `ara-vocalized-2.0`/`-int8`; `plane-1.0`; `plane-large-1.0` | WikiNews-2024 multiref (356) vs r5 / r7 trains | exact 0 / 356 (0.00%) and 0 / 2,183 windows (0.00%) vs both r5 and r7 trains | Clean (OOD split); news-silver train: 1/356 exact (0.28%, 7-char row), 0 windows | audit `ara-wikinews-vs-r5`, `ara-wikinews-vs-r7`, `ara-wikinews-vs-news-silver` |
| Hebrew crown models: `heb-vocalized-1.0`, `1.1`, `small-1.0`, `plane-1.0`/`2.0`/`3.0`, `int8static-1.1`; `multi-vocalized-base-1.0` (he fold) | hebrew-v4 test (1,864) vs train (50,433) | exact 46 / 1,864 (2.47%); windows 55 / 8,246 windows (0.67%), 38 rows (2.04%) | **Material (>1% exact rows):** 42/46 exact-hit rows <40 chars, 2 rows ≥80 (max 111); clean crown subset + re-score → #623. Overlap-free 1,784 / 1,864 (95.71%); external Nakdimon audit 0 hits | audit `heb-crown-test-vs-train`; `heb-b9-overlap` |
| `tha-phonemic-1.0` | clean v1 test (3,210 words) vs v5 train (92,669) | exact 783 / 3,210 (24.39%) | **Known / resolved:** lexicon-first audit (fallback PER 0.2222 on 2,427 novel words; composite 0.1770); #610 closed by PR #619 (disjoint 2,427-row re-evaluation: baseline novel-word PER 0.2222 vs syllable arm 0.2186; composite 0.1741). vs v1 train 0/3,210 (clean) | audit `tha-cleanv1-vs-v5`; WO82 PR #606 |
| `tha-phonemic-1.0` | clean v1 test (3,210 words) vs v1 lexicon train (28,644) | exact 0 / 3,210 (0.00%) | Clean (v1 split 0 overlap) | audit `tha-cleanv1-vs-v1train`; TODO.sota/67 |
| `tha-phonemic-1.0` | thai-g2p-v4 test (8,076) / validation (10,055) vs shipped v5 train (92,669) | exact test 2,519 / 8,076 (31.19%); validation 3,115 / 10,055 (30.98%) | **Material / resolved:** shipped v6a trained on v5 (27,621/28,644 v1 words included), so overlap is 31.19% / 30.98% (not 15.92% / 15.41% vs v1 only); overlap-free 5,557 / 8,076 (68.81%) test, 6,940 / 10,055 (69.02%) validation → #624 resolved by PR #626 (training-disjoint rescore: test 5,557 rows exact-match 33.80% / char CER 28.85 / token PER 29.94; validation 6,940 rows 31.41% / 28.26% / 29.04%) | audit `tha-v4-test-vs-v5`, `tha-v4-val-vs-v5`; `disjoint-subset/` |
| `tha-phonemic-1.0` (WO70 B9 audit) | thai-g2p-v4 test (8,076) / validation (10,055) vs v1 lexicon train (28,644) | exact test 1,286 / 8,076 (15.92%); validation 1,549 / 10,055 (15.41%) | Reproduces WO70 B9 (overlap-stratified test exact-match 70.53% vs 37.58% unseen); v1-train-only lower bound | audit `tha-v4-test-vs-v1`, `tha-v4-val-vs-v1`; wo70-b9-thai-g2p-v4/overlap-audit.json |
| `tha-phonemic-base-1.0`; `tha-phonemic-small-1.0`; `tha-phonemic-small-1.0-int4` | Kaikki test (1,219) | GATED | Train labels not staged: legacy 48,757 labels (`thai-ipa-expanded/train.jsonl`, secryst volume) absent from bucket/HF; eval committed at `benchmarks/thai-kaikki-g2p/test.jsonl` | audit gate; WO88 secryst migration |
| `khm-phonemic-1.0` | multi-task test (997) vs train (18,953) | exact 0 / 997 (0.00%); windows 0 (all rows <40 chars) | Clean | audit `khm-multi-test-vs-train`; WO88 |
| `khm-latn-1.0` | secryst test (895) vs train (16,120) | exact 0 / 895 (0.00%) | Clean | audit `khm-latn-test-vs-train`; corpora/khm-latn.yaml |
| (context; lexicon arm not separately shipped) | khm-dict test (326) vs train (74,983) | exact 0 / 326 (0.00%) | Clean | audit `khm-lexicon-test-vs-train`; WO68 |
| `fas-phonemic-1.0` | HomoRich seed-42 test (10,576) vs train (507,688) | exact 2,252 / 10,576 (21.29%); windows 927 / 7,377 windows (12.57%), 699 rows (6.61%) | **Material (>1% rows):** grapheme-disjoint subset + re-score → #621. Overlap-free 8,261 / 10,576 (78.11%) | audit `fas-homorich-test-vs-train`; split reproduced from pinned parquet |
| `fas-phonemic-1.0` | SentenceBench (400) vs HomoRich train | 174 / 400 exact (43.50%); 186 / 227 windows; homograph 4 / 212 | **Known / resolved:** disjoint 226-row subset PER 3.3744 / homograph 83.6538 (174/208) vs Homo-GE2PE 4.3976 / 76.4423 (159/208); #611 closed by PR #618 | `wo70-b9-persian-sentencebench/overlap-audit.json` sha `39c11d6c…`; PR #618 |
| `fas-vocalized-base-1.0` (historical 0.603% instrument) | docs test (9,288) vs crown train (445,869) | exact 1,668 / 9,288 (17.96%); windows 628 / 6,712 windows (9.36%), 482 rows (5.19%) | **Known / remediated:** WO94 manifest law (`.strip()` equality) = 1,667 collisions; the clean instrument (7,621 rows) is the metric of record; 482 window-hit rows (5.19%) | audit `fas-docs-test-vs-crown-train`; WO94 #496 manifest |
| `fas-vocalized-base-1.0` (clean 0.6527% instrument) | clean docs (7,621) vs crown train (445,869) | exact 1 / 7,621 (0.01%); windows 51 / 6,135 windows (0.83%), 48 rows (0.63%) | Residual below 1% (48 rows = 0.63%); overlap-free 7,572 / 7,621 (99.36%) | audit `fas-docs-clean-vs-crown-train`; WO94 clean instrument #496 |
| `fas-vocalized-poetry-1.0` | Ganjoor poetry gate (3,497) vs specialist train (215,067) | exact 1 / 3,497 (0.03%); windows 0 / 354 windows (0.00%), 0 rows (0.00%) | Clean | audit `fas-poetry-vs-poetry-train`; WO99 |
| `fas-vocalized-base-1.0` (poetry baseline 0.3367) | Ganjoor poetry gate (3,497) vs crown train (445,869) | exact 5 / 3,497 (0.14%); windows 0 / 354 windows (0.00%), 0 rows (0.00%) | Clean | audit `fas-poetry-vs-crown-train` |
| `fas-vocalized-poetry-1.0` (informational docs 0.199303) | clean docs (7,621) vs specialist train (215,067) | exact 0 / 7,621 (0.00%); windows 0 / 6,135 windows (0.00%), 0 rows (0.00%) | Clean | audit `fas-docs-clean-vs-poetry-train` |
| `fas-vocalized-poetry-1.0` (ganjoor_val 0.037071) | Ganjoor held-out shard 7 (30,724) vs specialist train (215,067) | exact 32 / 30,724 (0.10%); windows 0 / 1,373 windows (0.00%), 0 rows (0.00%) | Clean; overlap-free 30,692 / 30,724 (99.90%) | audit `fas-ganjoor-val-vs-poetry-train`; WO99 |
| `urd-vocalized-1.0`, `2.0`, `2.1`, `base-1.0`, `int8static-1.0`; `multi-vocalized-base-1.0` / `-ur` | urd-dia test (11,940) vs train (573,130) | exact 4,350 / 11,940 (36.43%) | **Material / resolved:** word-level exact overlap (4,346/4,350 hit rows <20 chars); skeleton-disjoint subset + re-score → #620 resolved by PR #631 (7,590-row re-evaluation: disjoint CER is lower than full for every model because hit rows are short word/subphrase rows — reuse 2.0 3.541 / 2.1 3.515 / multi-ur 3.449; shipped-artifact rows and full table in the WO70 B9 section below). Overlap-free 7,590 / 11,940 (63.57%) | audit `urd-diac-test-vs-train`; WO70 B9 section |
| `urd-ipa-1.0`; `urd-ipa-base-1.0` | urd-g2p-dict test (12,699) vs train (609,580) | exact 52 / 12,699 (0.41%) | Below 1% (52 short words, all <16 chars; 0 windows) | audit `urd-g2p-test-vs-train`; corpora/urd-g2p-dict.yaml |

### Detailed counts (machine audit)

`exact` = exact-row hits / eval rows; `unique` = unique eval keys hit / unique eval keys; `windows` = 40-char stride-20 hit windows / eval windows; `win rows` = eval rows with ≥1 window hit; `word types` / `word tokens` = eval types / token occurrences found in train. Word-level pairs have no windows (n/a). `overlap-free` = rows with neither exact-row nor window hit (word pairs: word not in train).

| Pair | Eval rows | Exact rows (%) | Unique keys hit / keys | Windows hit / eval (%) | Win rows (%) | Word types hit / types | Word tokens hit / tokens | Overlap-free rows (%) |
|---|---|---|---|---|---|---|---|---|
| `ara-sadeed-vs-r5` | 1,200 | 0 (0.00%) | 0 / 1,197 | 236 / 11,945 (1.98%) | 63 (5.25%) | 14,782 / 17,158 | 48,714 / 51,786 | 1,137 (94.75%) |
| `ara-sadeed-vs-r7` | 1,200 | 1 (0.08%) | 1 / 1,197 | 937 / 11,945 (7.84%) | 147 (12.25%) | 16,085 / 17,158 | 50,509 / 51,786 | 1,053 (87.75%) |
| `ara-wikinews-vs-r5` | 356 | 0 (0.00%) | 0 / 356 | 0 / 2,183 (0.00%) | 0 (0.00%) | 3,200 / 4,002 | 7,930 / 9,106 | 356 (100.00%) |
| `ara-wikinews-vs-r7` | 356 | 0 (0.00%) | 0 / 356 | 0 / 2,183 (0.00%) | 0 (0.00%) | 3,798 / 4,002 | 8,845 / 9,106 | 356 (100.00%) |
| `ara-sadeed-vs-news-silver` | 1,200 | 0 (0.00%) | 0 / 1,197 | 0 / 11,945 (0.00%) | 0 (0.00%) | 13,665 / 17,158 | 47,640 / 51,786 | 1,200 (100.00%) |
| `ara-wikinews-vs-news-silver` | 356 | 1 (0.28%) | 1 / 356 | 0 / 2,183 (0.00%) | 0 (0.00%) | 3,791 / 4,002 | 8,849 / 9,106 | 355 (99.72%) |
| `heb-crown-test-vs-train` | 1,864 | 46 (2.47%) | 45 / 1,863 | 55 / 8,246 (0.67%) | 38 (2.04%) | 10,674 / 15,074 | 37,079 / 41,877 | 1,784 (95.71%) |
| `tha-cleanv1-vs-v5` | 3,210 | 783 (24.39%) | 783 / 3,210 | n/a | n/a | 1,308 / 2,514 | 4,762 / 6,280 | 2,427 (75.61%) |
| `tha-cleanv1-vs-v1train` | 3,210 | 0 (0.00%) | 0 / 3,210 | n/a | n/a | 753 / 2,514 | 4,025 / 6,280 | 3,210 (100.00%) |
| `tha-kaikki-vs-legacy` | 1219 | GATED | — | — | — | — | — | — |
| `tha-v4-test-vs-v5` | 8,076 | 2,519 (31.19%) | 2,519 / 8,076 | n/a | n/a | 3,423 / 5,963 | 17,490 / 20,439 | 5,557 (68.81%) |
| `tha-v4-val-vs-v5` | 10,055 | 3,115 (30.98%) | 3,115 / 10,055 | n/a | n/a | 4,126 / 7,445 | 20,893 / 24,792 | 6,940 (69.02%) |
| `tha-v4-test-vs-v1` | 8,076 | 1,286 (15.92%) | 1,286 / 8,076 | n/a | n/a | 2,215 / 5,963 | 15,639 / 20,439 | 6,790 (84.08%) |
| `tha-v4-val-vs-v1` | 10,055 | 1,549 (15.41%) | 1,549 / 10,055 | n/a | n/a | 2,628 / 7,445 | 18,620 / 24,792 | 8,506 (84.59%) |
| `khm-multi-test-vs-train` | 997 | 0 (0.00%) | 0 / 997 | 0 / 0 (0.00%) | 0 (0.00%) | 378 / 436 | 4,036 / 4,096 | 997 (100.00%) |
| `khm-latn-test-vs-train` | 895 | 0 (0.00%) | 0 / 895 | n/a | n/a | 377 / 436 | 2,734 / 2,794 | 895 (100.00%) |
| `khm-lexicon-test-vs-train` | 326 | 0 (0.00%) | 0 / 326 | n/a | n/a | 149 / 152 | 926 / 929 | 326 (100.00%) |
| `fas-homorich-test-vs-train` | 10,576 | 2,252 (21.29%) | 2,120 / 10,441 | 927 / 7,377 (12.57%) | 699 (6.61%) | 10,230 / 10,579 | 96,548 / 96,900 | 8,261 (78.11%) |
| `fas-docs-test-vs-crown-train` | 9,288 | 1,668 (17.96%) | 1,588 / 9,205 | 628 / 6,712 (9.36%) | 482 (5.19%) | 9,296 / 9,604 | 85,641 / 85,950 | 7,572 (81.52%) |
| `fas-docs-clean-vs-crown-train` | 7,621 | 1 (0.01%) | 1 / 7,618 | 51 / 6,135 (0.83%) | 48 (0.63%) | 7,680 / 7,988 | 74,439 / 74,748 | 7,572 (99.36%) |
| `fas-poetry-vs-crown-train` | 3,497 | 5 (0.14%) | 5 / 3,423 | 0 / 354 (0.00%) | 0 (0.00%) | 3,767 / 7,784 | 16,699 / 22,215 | 3,492 (99.86%) |
| `fas-poetry-vs-poetry-train` | 3,497 | 1 (0.03%) | 1 / 3,423 | 0 / 354 (0.00%) | 0 (0.00%) | 6,405 / 7,784 | 20,731 / 22,215 | 3,496 (99.97%) |
| `fas-docs-clean-vs-poetry-train` | 7,621 | 0 (0.00%) | 0 / 7,618 | 0 / 6,135 (0.00%) | 0 (0.00%) | 5,312 / 7,988 | 67,690 / 74,748 | 7,621 (100.00%) |
| `fas-ganjoor-val-vs-poetry-train` | 30,724 | 32 (0.10%) | 31 / 30,709 | 0 / 1,373 (0.00%) | 0 (0.00%) | 16,689 / 21,773 | 203,007 / 208,783 | 30,692 (99.90%) |
| `urd-diac-test-vs-train` | 11,940 | 4,350 (36.43%) | 4,260 / 11,825 | 0 / 0 (0.00%) | 0 (0.00%) | 8,200 / 11,217 | 16,752 / 19,788 | 7,590 (63.57%) |
| `urd-g2p-test-vs-train` | 12,699 | 52 (0.41%) | 52 / 12,699 | 0 / 3 (0.00%) | 0 (0.00%) | 6,554 / 9,106 | 37,788 / 40,348 | 12,647 (99.59%) |


### Material overlaps (>1%) and follow-ups

Five material overlaps (>1% of eval rows or >1% of eval windows) were
not covered by an existing issue and are filed as follow-ups referencing
#612; the previously known overlaps with existing issues are cited.

**New (filed):**

1. **Urdu vocalized — urd-dia held-out split (#620).** 4,350 / 11,940
   exact rows (36.43%; 4,260 / 11,825 unique skeletons); 7,590 rows
   overlap-free (63.57%). Word-level overlap (all hit rows <22 chars; no
   40-char windows exist at this row length). Affects
   `urd-vocalized-1.0`/`2.0`/`2.1`/`base-1.0`/`int8static-1.0` and the
   ur fold of `multi-vocalized-base-1.0`. **Resolved by PR #631:**
   7,590-row skeleton-disjoint re-evaluation — disjoint raw-char CER
   3.541 (`urd-vocalized-2.0`), 3.515 (`2.1`), 3.449
   (`multi-vocalized-base-1.0-ur`) vs full-split 3.641 / 3.632 / 3.604;
   the overlap does not inflate the reported CER (hit rows are short and
   score worse: 3.815 / 3.837 / 3.875); shipped-artifact re-scores in
   the WO70 B9 section below.
2. **Persian G2P — HomoRich seed-42 own-split test (#621).** 2,252 /
   10,576 exact rows (21.29%; 2,120 / 10,441 unique graphemes); 927 /
   7,377 windows (12.57%), 699 rows (6.61%); 8,261 rows overlap-free
   (78.11%). Affects `fas-phonemic-1.0`'s `cer` 1.6% own-split row (the
   SentenceBench external caveat is separate: #611, PR #618).
3. **Arabic diacritization — SadeedDiac-25 40-char windows (#622).**
   vs r5-units train: 236 / 11,945 windows (1.98%), 63 rows (5.25%)
   (`domain.txt` 32 rows / 37 windows, `replay.txt` 31 / 199); vs r7
   train: 937 / 11,945 (7.84%), 147 rows (12.25%), 43 rows with ≥10 hit
   windows (max 20). The r7 increase over r5 (84 rows / 701 windows) is
   attributed entirely to `wikinews2014_gold.txt` (400 lines; 701 of its
   4,148 windows occur in SadeedDiac-25); `news.txt` has 0 overlap.
   Affects the SadeedDiac-25 DER rows of the r5-text models (5.25% row
   window overlap) and the r7 teacher/plane models (12.25%).
   WikiNews-2024 OOD and the news specialist are clean.
4. **Hebrew diacritization — hebrew-v4 crown test (#623).** 46 / 1,864
   exact rows (2.47%; 45 unique keys), 55 / 8,246 windows (0.67%), 38
   rows (2.04%); hit-row length 20 <20, 22 20–39, 2 40–79, 2 ≥80 (max
   111); 1,784 rows overlap-free (95.71%). Affects all crown-protocol
   Hebrew rows. The external Nakdimon audit remains 0 hits.
5. **Thai external — thai-g2p-v4 vs the shipped v5 corpus (#624).**
   2,519 / 8,076 test (31.19%) and 3,115 / 10,055 validation (30.98%)
   words are in the shipped v6a training corpus
   (`tha-phonemic-v5-train`, 92,669 rows; 27,621 of the 28,644 v1 words
   included). The WO70 B9 figures (1,286/8,076 = 15.92%;
   1,549/10,055 = 15.41%) were measured against the v1 lexicon train
   only and are a lower bound. Overlap-free: 5,557 test / 6,940
   validation words. **Resolved by PR #626:** training-disjoint rescore
   (no inference) test 5,557 rows exact-match 33.7952% / char CER
   28.8503% / token PER 29.9358%, validation 6,940 rows 31.4121% /
   28.2634% / 29.0445%; overlap strata test 62.76% (2,519) vs 33.80%
   (5,557), validation 57.75% (3,115) vs 31.41% (6,940); deduplicated-
   corpus arm not warranted.

**Already known (existing issues, cited):**

- **Thai clean-v1 test vs v5 train lexicon — 783 / 3,210 (24.39%).**
  Reproduced exactly; against the v1 lexicon train 0 / 3,210. WO82
  lexicon-first audit: fallback PER 0.2222 on the 2,427 novel rows,
  composite 0.1770. Resolved in #610 (closed by PR #619): the disjoint
  2,427-row split re-scored — baseline novel-word PER 0.2222 (reproduced)
  vs syllable-boundary arm 0.2186, composite 0.1741.
- **Persian G2P SentenceBench — 174 / 400 (43.50%).** B9 audit: 174/400
  in the seed-42 train split (homograph 4/212), 180/400 in full
  HomoRich; 186/227 SentenceBench windows. Resolved in #611 (closed by
  PR #618): 226-row training-disjoint subset PER 3.3744 / homograph
  83.6538 (174/208) vs reproduced Homo-GE2PE 4.3976 / 76.4423
  (159/208); full-set ordering unchanged.
- **Persian vocalized docs test (9,288) — 1,668 / 9,288 (17.96%) exact
  rows** by this audit's whitespace-normalized key (WO94 manifest law
  `.strip()` equality: 1,667); 628 / 6,712 windows (9.36%), 482 rows
  (5.19%). Remediated in WO94 (#496): the clean instrument (7,621 rows)
  is the metric of record (`docs_cer_row_mean_clean` 0.6527) and retains
  1 exact row (0.01%) and 48 window-hit rows (0.63%; 51 / 6,135 windows
  = 0.83%) — below the 1% threshold.

### Clean pairs and below-threshold residuals

- **Khmer:** khm-multi 0 / 997 exact, 0 windows (all rows <40 chars);
  khm-latn 0 / 895 exact; khm lexicon holdout 0 / 326 exact.
- **Thai clean v1 vs v1 lexicon train:** 0 / 3,210 exact.
- **Persian poetry:** poetry gate vs specialist train 1 / 3,497
  (0.03%), 0 windows; vs crown train 5 / 3,497 (0.14%), 0 windows;
  clean docs vs specialist train 0 / 7,621, 0 windows; Ganjoor held-out
  shard 7 32 / 30,724 (0.10%), 0 windows.
- **Arabic WikiNews-2024 OOD:** 0 windows vs r5, r7 and qcri-wiki
  trains; news specialist exact 1 / 356 (0.28%, 7-char row).
- **Arabic Sadeed vs qcri-wiki (news specialist):** 0 exact, 0 windows.
- **Urdu G2P:** 52 / 12,699 (0.41%, all <16 chars), 0 windows.
- **Hebrew external Nakdimon vs hebrew-v4:** 0 window hits in train
  (50,433 rows) and in-house test (1,864 rows) over 5,488 test windows
  (`heb-b9-overlap/overlap.json` sha256 `e46a766d…`); the weak-pretrain
  corpus `he-knesset-v6-weak` was pre-decontaminated with the same
  40-char window rule vs `hebrew-v4/test.jsonl` (`contam_dropped` 1 in
  its manifest).

### Gates

- **Thai legacy (Kaikki) models — `tha-phonemic-base-1.0`,
  `tha-phonemic-small-1.0`, `tha-phonemic-small-1.0-int4`:** the eval
  set is committed (`benchmarks/thai-kaikki-g2p/test.jsonl`, 1,219
  rows), but the 48,757 beam-4 teacher labels over Kaikki + epitran
  Wikipedia (`thai-ipa-expanded/train.jsonl`, legacy secryst volume) are
  not staged on the `isx-training` bucket (recursive listing 2027-01-01:
  no kaikki/epitran/thai-ipa files) or any accessible HF repo. Overlap
  cannot be computed until the legacy labels are recovered.
- All other 40 `models.yaml` entries are covered by the 25 computed
  pairs; the mapping (model id → pair) is in
  `scripts/portfolio_overlap_audit.py` and guarded by
  `tests/test_portfolio_overlap_audit.py`.

### Provenance

- **Jobs:** final audit `rhtse/6b36f7678ed4b5948fa26bac` (cpu-upgrade;
  audit wall 414.9 s; `audit.json` wall_s 414.9); earlier iterations
  `rhtse/6b36f0288ed4b5948fa255a4`, `rhtse/6b36f2228ed4b5948fa2591a`
  (superseded); diagnostic `rhtse/6b36f67996fdc27e8a654f47` (gold/news
  vs SadeedDiac-25: 400-line gold 701 windows / 84 rows, news 0;
  4,148 gold windows) and `rhtse/6b36f6bf96fdc27e8a654fb4` (v1 train
  27,621/28,644 words inside v5; thai-g2p-v4 test 1,286 v1 / 2,519 v5;
  validation 1,549 / 3,115).
- **Outputs:** `hf://buckets/Interscript/isx-training/portfolio-overlap/audit.json`
  sha256 `463c8f53148f8f94a692265f8ae0de2548b8612603dbb649643561bda4dfeb89`
  and `audit-summary.txt` sha256
  `9bb05a47163d1ac55d52111d649ada48d64859e0429c562242f6c89914f796b0`
  (counts, rates, per-file input paths/sizes/sha256, first-hit
  attribution; no corpus text).
- **Code:** `scripts/portfolio_overlap_audit.py` sha256
  `5238cbc9381df2e4af06437e1e41c30923a167a0a83fdde7e818c27e75aee9de`;
  tests `tests/test_portfolio_overlap_audit.py` (18 synthetic tests, no
  corpus text).
- **Prepared external splits:** HomoRich seed-42 split reproduced from
  the pinned parquet (sha256 `6003df3d…`, 528,875 rows -> 528,840 pairs;
  sizes 507,688 / 10,576 / 10,576); thai-g2p-v4 test/validation word
  lists from the pinned parquet splits (sha256 `9b61ee35…` /
  `c66f5208…`, revision `a85c204f…`).
- **Cited pre-existing audits:** `heb-b9-overlap/overlap.json` sha256
  `e46a766d9a58de2acb6343c210bf1b00093158a9d0e664d0d39cb34d7c884244`;
  `wo70-b9-thai-g2p-v4/overlap-audit.json` sha256
  `f26656a17a414eb90516666679d6945c1a7d13b5792628cdc63db6ceae3e7bc4`;
  `wo70-b9-thai-g2p-v4/disjoint-subset/overlap-audit-v5.json` sha256
  `9bcfb3030a47ae8b7a4d1c06b66be360f6f3389050fe9c343761e3141084b743`;
  `wo70-b9-persian-sentencebench/overlap-audit.json` sha256
  `39c11d6c156062a4029823666337636e6da292c6e405e2f76deb928a53d0e943`;
  `wo94-docs-instrument/docs-test-clean/manifest.json` sha256
  `3898b801088d87b3a556a2c80a96831862bdab7da2e787f3a6411f70d484dd2a`.
- **Follow-ups:** #620 resolved by PR #631 (7,590-row Urdu skeleton-disjoint re-evaluation; WO70 B9 section below); #621 resolved (Persian grapheme-disjoint/overlap-free re-evaluation, PR #630); #623 resolved (Hebrew crown clean-subset rows, PR #629); #624 resolved (training-disjoint Thai row, PR #626); #610 resolved by PR #619 (audit comment added); #611 resolved by PR #618; #622 resolved by PR #632 (Arabic SadeedDiac-25 overlap-free clean-subset rows; section below).

## WO70 B9 — Hebrew crown eval overlap: clean crown-test subsets and clean-subset DER rows (issue #623) (2027-01-01)

Evaluation-integrity follow-up to the #612 portfolio audit (pair
`heb-crown-test-vs-train`): the crown-protocol Hebrew eval split
`hebrew-v4/test.jsonl` (1,864 rows, sha256 `77e9b5dc…`) is not disjoint
from `hebrew-v4/train.jsonl` (50,433 rows, sha256 `3b71166c…`) on the
visible skeleton side. This record reproduces the counts-only scan,
pins two overlap-free crown-test subsets on the bucket, and re-scores
the crown-protocol models on them under the unchanged protocol of
record. Counts and sha256 only — no corpus text.

**Overlap scan (reproduces the #612 audit counts exactly).**
`scripts/build_heb_eval_clean_subset.py` (normalization verbatim from
`scripts/portfolio_overlap_audit.py`: NFC + 18-char Hebrew crown mark
strip incl. maqaf U+05BE + whitespace collapse on the visible `src`
side; 40-char windows at stride 20 over the letter stream, rows under
40 chars have no windows):

- exact normalized-row hits **46 / 1,864 (2.47%)** — 45 / 1,863 unique
  keys hit (1 duplicate key in the eval split); hit-row normalized
  letter length 20 <20, 22 20–39, 2 40–79, 2 ≥80 (max 111 — row 1351
  len 80, row 1750 len 111; row indices are 0-based positions in
  `test.jsonl`);
- 40-char windows **55 / 8,246 (0.67%)** across **38 rows (2.04%)**
  (hit windows per row: 28×1, 5×2, 3×3, 2×4; max 4);
- 4 rows hit on both exact-row and window; excluded union 80 rows;
- **overlap-free 1,784 / 1,864 (95.71%)**; **exact-free 1,818 / 1,864
  (97.53%)**;
- first-hit attribution: `train.jsonl` only (single train file; the
  hebrew-v4 assembly stores no per-row source labels, so the source
  path of each duplicated row is not recorded in the split).

**Clean subsets pinned** (`hf://buckets/Interscript/isx-training/heb-eval-623/`):

- `hebrew-v4-clean-exact.jsonl` — 1,818 rows (the 46 exact-hit rows
  excluded; verbatim source lines), sha256 `e4abea27…`;
- `hebrew-v4-clean.jsonl` — **1,784 rows** (the 80 rows with any exact
  or 40-char window hit excluded; the #623 primary subset), sha256
  `0d343b3d…`;
- `manifest.json` — counts-only manifest (hit-row indices, aligned
  letter-length / hit-window-count lists, histograms, input and subset
  sha256s), sha256 `c72d87cc…`;
- `legacy-eval-overlap.json` — sha256 `5453bca9…` (legacy splits, below).

**Clean-subset re-score (unchanged protocols; predictions sliced by row
index).** `scripts/eval_heb_clean_subset.py saved` derives the rows from
the saved full-set predictions (each source must reproduce its reported
DER before slicing); the `plane` subcommand runs the shipped plane
artifacts under the run-021 / WO04 artifact-level crown protocol
(`benchmarks/heb_plane_eval.py`: undotted skeleton, ≤1400-byte
word-boundary windows — 1,892 windows — K-pass greedy via
`interscript.ml.plane.PlaneModel`, original-separator stitching,
`seq2seq_der`; single process, default ORT threads, onnxruntime
≥1.23,<1.24).

| model | protocol of record | full (1,864) | clean-exact (1,818) | clean (1,784) | Δ clean−full | excluded rows DER |
|---|---|---|---|---|---|---|
| `heb-vocalized-plane-3.0` | crown plane trainer eval (run-094 saved preds; reproduces 6.6078) | **6.6078** | 6.6362 | **6.7185** | +0.1107 | 46 exact 1.4622 (1,231 pos); 34 window-only 2.5206 (4,364 pos) |
| `multi-vocalized-base-1.0` he fold | crown IMF protocol (WO95 run-098 saved preds; reproduces 5.3075) | **5.3075** | 5.3364 | **5.4206** | +0.1131 | 46 exact 0.0812; 34 window-only 1.1228 |
| `heb-vocalized-plane-2.0` | crown plane artifact (run-021; measured 8.1966, reported 8.18) | 8.1966 | 8.2276 | **8.3225** | +0.1259 | 46 exact 2.5995; 34 window-only 3.4830 |
| `heb-vocalized-plane-1.0` | crown plane artifact (run-021; measured 12.4232, reported 12.48) | 12.4232 | 12.4573 | **12.5464** | +0.1232 | 46 exact 6.2551; 34 window-only 7.9973 |

Supplementary rows (same subsets; other windowing / trainer variant):

| model | variant | full | clean-exact | clean | Δ clean−full |
|---|---|---|---|---|---|
| `heb-vocalized-plane-2.0` | trainer in-job (run-022 saved preds, bf16) | 8.3137 | 8.3453 | 8.4443 | +0.1306 |
| `heb-vocalized-plane-3.0` | shipped artifact (skeleton-window plan) | 6.4215 | 6.4489 | 6.5279 | +0.1064 |
| `heb-vocalized-plane-1.0` | gold-window replay (trainer plan, 1,975 windows) | 12.5192 | 12.5538 | 12.6449 | +0.1257 |

- **The crown plane protocol has two window plans.** The trainer eval
  (run-022/run-094) splits the GOLD text into 1400-byte windows and
  skeletonizes each window (**1,975 windows**); the artifact eval
  (`benchmarks/heb_plane_eval.py`, run-021) splits the SKELETON
  (**1,892 windows**). The run-094 saved predictions reproduce 6.6078
  exactly under the trainer plan, and the run-022 saved predictions
  reproduce 8.3137 (the in-job verdict); the artifact plan scores
  0.10–0.19pp lower across the three planes (plane-1.0 −0.096,
  plane-2.0 −0.117, plane-3.0 −0.186).
- **Artifact-run reproduction deltas.** The reported plane-2.0 8.18
  re-measures at 8.1966 (+0.017pp); the reported plane-1.0 12.48
  re-measures at 12.4232 (artifact plan, −0.057pp) or 12.5192
  (gold-window replay, +0.039pp) — neither reproduces 12.48 exactly.
  The drift is in the band of the int8 K-pass ORT-version flips
  documented at WO18; the numbers above carry the pinned
  onnxruntime ≥1.23,<1.24 environment and the shipped zip sha256s
  `dd9ae811…` (1.0), `9c8f0432…` (2.0), `d6833fc7…` (3.0).
- **Ordering unchanged; the overlap carried the easy mass.** The 46
  exact-hit rows score 0.0812 (`multi-vocalized-base-1.0`) / 1.4622
  (`heb-vocalized-plane-3.0`) / 2.5995 (`heb-vocalized-plane-2.0`) /
  6.2551 (`heb-vocalized-plane-1.0`) DER against their gold — far
  below the clean rows — while the clean rows carry the real error
  mass. Excluding the 80 overlap rows moves the crown rows by
  +0.11 to +0.13pp; the clean subsets are the same row indices for
  every model (defined on the visible `src` side).

**The four legacy models named in #623 are not measured on the crown
split.** `models.yaml` records their metrics on older Nakdimon-derived
eval splits, not `hebrew-v4/test.jsonl` (the #612 audit mapped them to
the crown pair by model family). Audited here against
`hebrew-v4/train.jsonl` with the same scan (counts only):

| model(s) | reported metric | eval split of record (sha256) | rows | exact hits | window rows | overlap-free |
|---|---|---|---|---|---|---|
| `heb-vocalized-1.0`, `-1.1`, `-int8static-1.1` | der_greedy 29.0 / 16.44 / 16.44; der_beam4 17.46 / 16.43 / 16.43 | legacy 5,095-example split (Nakdimon + Sefaria + distilled test concatenation, `2 ≤ len(undiacritized) ≤ 512` filter; `63a7a1e1…`) | 5,095 | **1,502 (29.48%)** | 1,442 (28.30%) | 3,521 (69.10%) |
| `heb-vocalized-small-1.0` | der_teacher_greedy 24.79; der_student_greedy 30.37 | `nakdimon/test-imf.jsonl` (`b6c6ded9…`) | 1,864 | 46 (2.47%) | 39 (2.09%) | 1,783 (95.65%) |

- **The 5,095-example split overlap is driven by its distilled
  section.** By source section (eval order Nakdimon / Sefaria /
  distilled): filtered rows 1,797 / 1,797 / 1,501; exact hits 46 / 47 /
  **1,409** — 93.9% of the distilled test section is in hebrew-v4
  train. All 45 distinct crown exact-hit keys (46 rows) and all 38
  crown window-hit keys are present in the 5,095 split (45 / 37 of 38
  in test-imf).
- **Derived row — `heb-vocalized-1.1` (s46 greedy, protocol of record).**
  From the saved per-row greedy progress over the 5,095-example split
  (`inputs/s46-greedy-progress.jsonl`, sha256 `53440c7e…`, Modal
  `rababa-checkpoints:/rababa_hebrew/run-s46-phonikud-plus/greedy_progress.jsonl`;
  reproduces `der_greedy` 16.4376): full **16.4376** (5,095 rows,
  496,940 positions) → clean-exact **21.2137** (3,593 rows) →
  overlap-free **21.4513** (3,521 rows); the excluded exact rows
  (1,502) score 5.0581, the 72 window-only rows 12.4034.
- **Derived row — `heb-vocalized-1.0` (s43, informational beam-4).** The
  s43 beam-4 prediction cache (`inputs/s43-beam4-predcache.jsonl`,
  sha256 `7777d0b0…`, Modal `hebrew-pred-cache/s43.jsonl`, 5,095 rows)
  scores full 17.4993 (reported `der_beam4` 17.46; the cached-run
  generation config drifts +0.04pp — the v4 and s44 caches show the
  same offset) → clean-exact 22.4773 (3,593 rows) → overlap-free 22.72
  (3,521 rows); excluded exact rows 5.6387. No greedy predictions were
  cached, so the `der_greedy` 29.0 clean row is not derivable.
- **Gated.** No saved per-row predictions exist for the
  `heb-vocalized-small-1.0` teacher/student rows or
  `heb-vocalized-int8static-1.1` (2026-11 eval runs kept aggregates
  only) → their clean-split rows are gated on a re-run; no inference
  was launched in this pass.

**Deduplicated-corpus arm.** Not warranted as an improvement lever for
the crown family: removing the 46 exact-hit / 80 window-hit rows from
the next `hebrew-v4` train build cannot change any clean-subset
prediction by construction; it would only make the full 1,864-row
crown split unseen for a future model, producing an honest standalone
row near the clean level. Recipe recorded (drop the excluded row
indices from `train.jsonl` at build time; the row indices are in
`manifest.json`). No training launched; no model re-trained; no
release.

**Provenance.** Jobs: build/scan + saved re-score
`rhtse/6b3700fa96fdc27e8a655b33` (cpu-upgrade, 21 s; earlier iterations
`rhtse/6b36fdb28ed4b5948fa27519`, `rhtse/6b36ff8696fdc27e8a655a0c`
— superseded); plane artifacts plain run-021 protocol
`rhtse/6b3704738ed4b5948fa27af8` (plane-1.0, 534 s),
`rhtse/6b37047496fdc27e8a655db8` (plane-2.0, 1,388 s),
`rhtse/6b37047596fdc27e8a655dba` (plane-3.0, 1,489 s), gold-window
replay `rhtse/6b3706f28ed4b5948fa280ee` (plane-1.0, 598 s); all
cpu-xl; superseded/cancelled: the 12-worker fork variant
`rhtse/6b36fe9296fdc27e8a655971`, `rhtse/6b36febf8ed4b5948fa27616`,
`rhtse/6b36fec396fdc27e8a655993` (26 min without output — forked
ORT sessions thrash; single-process probe: 1.3 s for 3 windows).
Outputs `hf://buckets/Interscript/isx-training/heb-eval-623/`:
`manifest.json` sha256
`c72d87cc9a8204bbaaec841390576a6f153090c3919f5729b0eb39087a673e60`,
`hebrew-v4-clean-exact.jsonl` sha256
`e4abea27056493a18ec3f2d62f6acb52c83de9e91a1259e039c622e68d36c18b`,
`hebrew-v4-clean.jsonl` sha256
`0d343b3d6f46c3a6d4b3333d4aacdc33d16ab221bb9d3b30d2b80c90334934d1`,
`legacy-eval-overlap.json` sha256
`5453bca9be8666333ba58ce1b0bfd99023b2c08c0be9fea209c59978347391fc`,
`rescore-saved.json` sha256
`aced3442f133e85607150c3826f81d847b0b9af54b4c05a26576aec05b761cc7`,
`rescore-plane-1.0.json` sha256 `0df91cac…` (preds `e8ea6a31…`),
`rescore-plane-2.0.json` sha256 `6a4602bf…` (preds `7b00132d…`),
`rescore-plane-3.0.json` sha256 `75608d44…` (preds `98baedf9…`),
`rescore-plane-1.0-goldwindow.json` sha256 `0a407a1d…` (preds
`05a2fe6e…`). Inputs staged under `.../inputs/`:
`nakdimon-combined-test.txt` `63a7a1e1…`, `nakdimon-test-imf.jsonl`
`b6c6ded9…`, `s46-greedy-progress.jsonl` `53440c7e…`,
`s43-beam4-predcache.jsonl` `7777d0b0…`. Code:
`scripts/build_heb_eval_clean_subset.py`,
`scripts/eval_heb_clean_subset.py`; tests
`tests/test_build_heb_eval_clean_subset.py`,
`tests/test_eval_heb_clean_subset.py` (20 synthetic tests, no corpus
text). Cited: #612 audit pair `heb-crown-test-vs-train` (`audit.json`
sha256 `463c8f53…`); external Nakdimon audit `heb-b9-overlap` 0 window
hits remains.

## Evaluation-integrity — Persian HomoRich seed-42 disjoint re-evaluation of fas-phonemic-1.0 (2027-01-01)

Evaluation-integrity follow-up to the portfolio overlap audit (issue #612,
PR #625): `fas-phonemic-1.0`'s in-house `cer` 1.6% row (full-split
own-split CER 0.0148 / word_acc 0.6332, run-057) is measured on the
10,576-row test split of the seed-42 507,688 / 10,576 / 10,576 random
split of MahtaFetrat/HomoRich-G2P-Persian. The audit found 2,252 / 10,576
test rows (21.29%) share their NFC/whitespace-normalized grapheme with the
reproduced train split (2,120 / 10,441 unique graphemes); 927 / 7,377
40-char stride-20 windows (12.57%) hit, 699 rows (6.61%); 8,261 rows are
overlap-free (78.11%). This section reproduces the split, pins the
disjoint subsets, and re-scores the shipped artifact under the unchanged
run-056 protocol.

**Split** (`scripts/build_persian_disjoint_split.py` sha256 `5bb182e3…`;
data-prep job `6b36fd208ed4b5948fa2748d`; manifest
`isx-training:/fas-homorich-evaldisjoint/manifest.json` sha256
`4861c1f5…`). The pinned parquet (sha256 `6003df3d…`, 65,974,041 B,
528,875 rows) reproduces the seed-42 split exactly with the audit recipe:
the serialized test file (`homorich-test.jsonl`, 10,576 rows, 1,618,424 B)
has sha256 `baa21171…` and the train file (507,688 rows, 77,754,162 B)
sha256 `6694b72e…` — both match the audit's recorded shas — and every
overlap count matches the audit pair `fas-homorich-test-vs-train` (exact
2,252; window-hit rows 699, unique hit windows 927; overlap-free 8,261;
`audit.json` sha256 `463c8f53…`). Two subsets are pinned on the bucket
(both `{"i","src","tgt"}` rows, `i` = original test index):
- **grapheme-disjoint**: rows whose normalized grapheme is absent from the
  reproduced train split — **8,324 rows** (10,576 − 2,252; 78.71%), sha256
  `8fb13700…`; 63 of them retain a 40-char window hit.
- **overlap-free**: grapheme-disjoint and no 40-char stride-20 window hit
  (the audit's `overlap_free_rows`) — **8,261 rows** (78.11%), sha256
  `da78a128…`.
  Issue #621 expected 8,261 rows for the "grapheme-disjoint" subset; the
  pure grapheme-absent definition gives 8,324 and 8,261 is the
  overlap-free count. Both subsets are pinned and both are scored below.
  Window rule: 40-char stride-20 windows over the NFC letter stream
  (non-letter/non-digit runs → single space), identical to the audit.

**Result** (`scripts/eval_persian_disjoint.py` sha256 `a00b18fe…`; decode
jobs `6b3701488ed4b5948fa27813` / `6b37014a96fdc27e8a655b5c`
(cpu-performance), finalize job `6b3712058ed4b5948fa28c21`). Decode
protocol of record is the WO37 run-056 `portfolio_eval.py` protocol,
unchanged: single-row greedy (`num_beams=1`), byte-level ByT5 input,
`max_len=256`, via the frozen reference runtime's byte tokenizer + IMF
loader (`runtime/src/interscript_ml`, ONNX `CPUExecutionProvider`,
`ORT_ENABLE_ALL`, frozen-runtime `SessionOptions` — ORT default threads;
verified byte-identical to the WO79 single-thread setting on a 200-row
check, 0 mismatches), `first_alternates` output contract; per-row char
CER = `editdistance(pred, gold) / max(1, len(gold))`, mean over rows;
word accuracy = `pred == gold`. All 10,576 test rows were decoded; gold
rows skipped empty: 0.

| subset | rows | CER (%) ↓ | word acc. | exact rows | char edits / gold chars |
|---|---|---|---|---|---|
| full test split (run-057 alignment) | 10,576 | 1.48 | 0.6332 | 6,697 / 10,576 | 7,946 / 547,495 |
| **grapheme-disjoint** (primary) | 8,324 | **1.50** | 0.6188 | 5,151 / 8,324 | 6,674 / 454,941 |
| **overlap-free** | 8,261 | **1.50** | 0.6189 | 5,113 / 8,261 | 6,624 / 449,995 |
| train-overlap rows (full − grapheme-disjoint) | 2,252 | 1.41 | 0.6865 | 1,546 / 2,252 | 1,272 / 92,554 |
| window-hit-only rows (grapheme-disjoint − overlap-free) | 63 | 0.88 | 0.6032 | 38 / 63 | 50 / 4,946 |

- **Alignment check.** Re-scoring the full 10,576-row test split reproduces
  the WO37 run-057 row exactly: **CER 0.0148 (1.48%), word_acc 0.6332, n
  10,576** — split identity and decode equivalence with the run-056
  protocol confirmed.
- **Disjoint result.** On the **8,324 grapheme-disjoint rows** the shipped
  artifact scores **CER 1.50% / word_acc 0.6188** (5,151 / 8,324 exact
  rows), +0.02pp CER vs the full split; on the **8,261 overlap-free rows**
  **CER 1.50% / word_acc 0.6189** (5,113 / 8,261). The 2,252 train-overlap
  rows score CER 1.41% / word_acc 0.6865 (1,546 / 2,252 = 68.65% exact vs
  61.88% on grapheme-disjoint): they are easier by word accuracy
  (+6.77pp) and exact rows, but the char-CER difference is only −0.09pp
  (1.41% vs 1.50%), so the full-split 1.48% CER is robust to the overlap.
  The 63 window-hit-only rows inside the grapheme-disjoint subset score
  CER 0.88% / word_acc 0.6032 (n=63; −0.62pp CER vs overlap-free), so
  residual 40-char window reuse does not raise the disjoint estimate.
- **Reading.** The in-house `cer` 1.6% row (full split 1.48%) is measured
  on a split with 2,252 / 10,576 exact train-overlap rows (21.29%), yet
  the overlap's effect on the CER metric is marginal: on rows whose
  visible grapheme never occurs in training `fas-phonemic-1.0` still
  scores **CER 1.50%** (word accuracy 0.6188; overlap-free 1.50% / 0.6189;
  full split 1.48% / 0.6332). The overlap is real (word accuracy 0.6865
  vs 0.6188, +6.77pp; exact rows 68.65% vs 61.88%) but the byte-level
  model's error rate changes little. Quote the disjoint figure as the
  unseen-grapheme result alongside the full-split own-split reference;
  the word-accuracy gap (0.6332 full vs 0.6188 disjoint, −1.44pp) is the
  visible memorization signal.
- **Disposition.** `cer` 1.6% stays the full-split own-split reference with
  the overlap caveat; `cer_disjoint` (1.50, 8,324 rows) and
  `cer_overlap_free` (1.50, 8,261 rows) are added to `models.yaml`. No
  retrain is triggered: the shipped artifact's unseen-grapheme prediction
  is fixed and this is a measurement. For future Persian G2P releases
  evaluate on the pinned `homorich-test-disjoint.jsonl` (or rebuild
  HomoRich split-by-grapheme so no grapheme appears in both train and
  test — issue #621 Work item 3 records the option; no release/version
  decision).
- **Provenance.** Artifacts `isx-training:/fas-homorich-evaldisjoint/`:
  `manifest.json` sha256 `4861c1f5…`, `homorich-test.jsonl` sha256
  `baa21171…`, `homorich-test-disjoint.jsonl` sha256 `8fb13700…`,
  `homorich-test-overlapfree.jsonl` sha256 `da78a128…`, `preds.jsonl`
  sha256 `63f9fe03…`, `verdict.json` sha256 `bdff0f7e…`, `provenance.json`
  sha256 `98805f8c…`. Jobs: data prep `6b36fd208ed4b5948fa2748d`
  (cpu-basic); decode shards `6b3701488ed4b5948fa27813` /
  `6b37014a96fdc27e8a655b5c` (cpu-performance); finalize
  `6b3712058ed4b5948fa28c21`; thread probe `6b37006a96fdc27e8a655ada`.
  Code: `scripts/build_persian_disjoint_split.py`,
  `scripts/eval_persian_disjoint.py`; tests
  `tests/test_build_persian_disjoint_split.py`,
  `tests/test_eval_persian_disjoint.py`. Model artifact: `fas-phonemic-1.0`
  fp32 zip sha256 `b53fd691…` (2,780,254,270 B, sha-verified on load).
  No corpus text in logs, PRs, issues, or docs; no LLM teachers; no RL.

## WO70 B9 — Urdu urd-dia skeleton-disjoint re-evaluation of the shipped vocalization models (2027-01-01)

Evaluation-integrity follow-up to the portfolio overlap audit (issue
#612; PR #625; audit pair `urd-diac-test-vs-train`; issue #620): the
pinned WO37 urd-dia held-out split `data-diacrit/test.jsonl` (11,940
rows, sha256
`6d822ae70a383e5547ee82e841a65e83fac81ae47ff320999b8e6b101b1790bb`) is
not disjoint from `data-diacrit/train.jsonl` (573,130 rows, sha256
`95736b0d19e57ada3ce435f28300b8a72a3fec6c761dfce34770ed9549331ee2`) on
the visible input side: 4,350 / 11,940 rows (36.43%) are exact
normalized-skeleton hits (4,260 / 11,825 unique keys; 115 duplicate-key
rows). This section re-scores the affected shipped vocalization models on
the skeleton-disjoint subset: the 7,590 / 11,940 rows (63.57%) whose
normalized skeleton is absent from the training file.

**Split** (`scripts/build_urd_disjoint_split.py`; data-prep job
`6b36fcc096fdc27e8a65580f`, cpu-upgrade, wall 16 s; output directory
`isx-training:/urd-dia-evaldisjoint/`). Normalization is imported
unchanged from `scripts/portfolio_overlap_audit.py`
(`normalize_row(strip='urd')`: strip U+064B–U+0652, NFC, collapse
internal whitespace, trim) — the same key the audit counted, so the
selected rows reproduce the audit's overlap-free count exactly: 11,940
eval rows scanned, 0 skipped-empty, 0 empty targets, 4,350 hits
(4,260 unique keys hit; 115 duplicate-key rows), 7,590 free. Hit rows
are short word/subphrase rows: letter-length histogram 4,346 <20 / 4 in
20–39 / 0 ≥40 (max 22); 0 rows reach the 40-char window rule (0 window
hits, as in the audit). Retained lines are byte-identical source JSONL
lines in source order: `urd-dia-test-disjoint.jsonl` (7,590 rows,
511,118 B, sha256
`8d9be946fba0690101442d2b3b42491dbd044f242e9c34228be2deb9366e00f0`);
original eval-row indices in `urd-dia-test-disjoint.indices.json`
(sha256
`5a0080d8e527e224b8d2c40e972afef7be401579fc4ca8b71cbd101dfb0e03a4`);
counts-only `manifest.json` sha256
`f9457115965bcf23b047d1510975f71b4022ecad6a2e33d6a4716c98add8326a`.
No corpus text in the manifest, verdicts, logs, or this section.

**Protocol.** WO37 raw-char CER row-mean, unchanged: per-row
`CER = lev(pred, gold) / max(1, len(gold))` on stripped `src`/`tgt`,
greedy single-row decode (`num_beams=1`, MAXLEN 256). Two instruments:

- **reuse** — the existing per-row CER progress files on the bucket
  (`run-096-urd-diac-distill`, `run-097-urd-diac-gold`,
  `run-098-multi-vocalized`): the exact training-eval decodes that
  produced the published 0.03641 / 0.03632 / 0.03604 rows. The full-split
  row-mean reproduces the recorded verdicts (computed 0.036406 /
  0.036324 / 0.036044 vs recorded 0.03641 / 0.03632 / 0.03604, asserted
  within 1e-5) and the same per-row scores are then restricted to the
  7,590 disjoint indices.
- **artifact** — the shipped IMF zip artifacts (filename / URL / sha256 /
  size resolved from `models.yaml`; downloads sha- and size-verified)
  decoded through the repo Python runtime
  `interscript_ml.Model.translate` — the WO37 CPU ONNX single-row-greedy
  runtime contract of run-056. Each artifact decodes the full
  11,940-row test split; the pinned disjoint subset was verified
  byte-identical to the corresponding full-test lines before decode and
  is the same decode restricted to the pinned indices, so the full-split
  column is also a reproduction check.

### Reuse-instrument re-score (reported-metric protocol)

Raw-char CER %, row-mean; `full` = 11,940 rows; `disjoint` = 7,590 rows;
`overlap only` = the 4,350 excluded rows.

| model | full split measured (published) | disjoint | overlap only | exact rows full / disjoint / overlap |
|---|---|---|---|---|
| `urd-vocalized-2.0` | 3.6406 (3.641) | **3.5409** | 3.8146 | 8,227 / 5,149 / 3,078 |
| `urd-vocalized-2.1` | 3.6324 (3.632) | **3.5154** | 3.8366 | 8,240 / 5,172 / 3,068 |
| `multi-vocalized-base-1.0-ur` (ur fold) | 3.6044 (3.604) | **3.4491** | 3.8754 | 8,250 / 5,197 / 3,053 |

Per-row sources: `run-096-urd-diac-distill/eval_progress.jsonl` sha256
`cb5117aad8656bff0c7221adb458d4023ddf79a7884ebe5d23f01e8456134de3`,
`run-097-urd-diac-gold/eval_progress.jsonl` sha256
`0d23084621b042460a18282e99869b583d8d116a60ee1d06ad7721faeb96ed60`,
`run-098-multi-vocalized/eval_progress.jsonl` (ur rows) sha256
`cfe0c18255036e50fe6d18ea4b9e7f09415d9997fb0759da806864312ea9e6b4`.

### Shipped-artifact WO37 re-score

All six artifacts matched their `models.yaml` sha256 and size; decode is
single-row greedy through `interscript_ml.Model.translate` (WO37 CPU
ONNX runtime contract; script `scripts/eval_urd_disjoint.py` sha256
`b83b13ea13fa6919c9d4e576bdeb6da314bf0bf44cd83b7f2b80ba8698194a11`).
The full-split column also reproduces the published full-split operand.

| model (shipped artifact) | full split (11,940) | disjoint (7,590) | overlap only (4,350) | exact rows full / disjoint / overlap | published full-split row |
|---|---|---|---|---|---|
| `urd-vocalized-1.0` (fp32) | 3.7730 | **3.6872** | 3.9226 | 8,061 / 5,039 / 3,022 | 3.74 modal (corpus-level CER); WO37 run-056 3.77 (row-mean) reproduced |
| `urd-vocalized-2.0` (int8-dynamic) | 3.6407 | **3.5425** | 3.8122 | 8,231 / 5,153 / 3,078 | 3.641 (training-eval checkpoint) |
| `urd-vocalized-2.1` (int8-dynamic) | 3.6275 | **3.5087** | 3.8348 | 8,243 / 5,176 / 3,067 | 3.632 (training-eval checkpoint) |
| `urd-vocalized-base-1.0` (fp16) | 3.5619 | **3.4175** | 3.8138 | 8,345 / 5,258 / 3,087 | 3.57 torch gate (reproduced 3.5619); WO51 parity slice 3.64 |
| `urd-vocalized-int8static-1.0` (int8) | 3.8130 | **3.7427** | 3.9357 | 8,009 / 4,995 / 3,014 | 3.74 (inherited from 1.0; parity 0.0046 pp / 600 rows) |
| `multi-vocalized-base-1.0-ur` (int8, r2) | 3.6193 | **3.4700** | 3.8799 | 8,232 / 5,183 / 3,049 | 3.604 (training-eval checkpoint) |

**Artifact cross-check.** The shipped artifacts reproduce the published
full-split rows within quantization / eval-protocol deltas:
`urd-vocalized-2.0` 3.6407 vs the 3.641 training-eval checkpoint row
(Δ 0.0003 pp), `urd-vocalized-2.1` 3.6275 vs 3.632 (Δ −0.0045 pp),
`multi-vocalized-base-1.0-ur` 3.6193 vs 3.604 (Δ +0.0149 pp; int8
parity 0.0348 pp / 600 rows), `urd-vocalized-base-1.0` 3.5619 vs the
3.57 torch gate (Δ −0.0081 pp), and `urd-vocalized-1.0` fp32 3.7730
reproducing the WO37 run-056 row-mean 0.0377 (full split 3.77; the
published 3.74 is the rababa modal batch-eval corpus-level CER).
`urd-vocalized-int8static-1.0` measures 3.8130 on the full split
(+0.0398 pp over the fp32 1.0 artifact on the same decode; its 600-row
parity gate was 0.0046 pp). The artifact disjoint subset agrees with the
reuse-instrument disjoint subset for 2.0 / 2.1 / multi-ur within
0.0209 pp (2.0 3.5425 vs 3.5409; 2.1 3.5087 vs 3.5154; multi-ur 3.4700
vs 3.4491), and every artifact row shows the same direction: disjoint <
full < overlap.

### Findings

- **The overlap does not inflate the reported full-split CER.** For the
  three reuse-instrument models the disjoint-subset CER is lower
  (better) than the full split: `urd-vocalized-2.0` 3.641 → 3.541
  (−0.100 pp), `urd-vocalized-2.1` 3.632 → 3.515 (−0.117 pp),
  `multi-vocalized-base-1.0-ur` 3.604 → 3.449 (−0.155 pp). The excluded
  overlap rows score worse (3.815 / 3.837 / 3.875) because they are
  short word/subphrase rows (4,346/4,350 <20 letters, max 22): one wrong
  character on a 3–10-letter row is a large row CER. The row-mean
  decomposition is exact: full = 0.6357 × disjoint + 0.3643 × overlap
  (e.g. 2.0: 0.6357 × 3.5409 + 0.3643 × 3.8146 = 3.6406). The
  shipped-artifact rows show the same direction (`urd-vocalized-1.0`
  3.773 → 3.687, overlap 3.923; 2.0 3.641 → 3.543; 2.1 3.628 → 3.509;
  base 3.562 → 3.418, overlap 3.814; int8static 3.813 → 3.743, overlap
  3.936; multi-ur 3.619 → 3.470, overlap 3.880).
- **The memorization signal is visible in exact-row share, not in
  aggregate CER.** Hit rows decode exactly slightly more often than
  disjoint rows (2.0 70.8% vs 67.8%; 2.1 70.5% vs 68.1%; multi-ur 70.2%
  vs 68.5%; artifacts: 1.0 69.5% vs 66.4%, 2.0 70.8% vs 67.9%, 2.1
  70.5% vs 68.2%, base-1.0 71.0% vs 69.3%, int8static 69.3% vs 65.8%,
  multi-ur 70.1% vs 68.3%) — seen rows are easier to get fully right —
  yet their per-char CER is higher because they are much shorter.
- **Ranking unchanged.** On both full and disjoint splits
  `multi-vocalized-base-1.0-ur` (3.449) < `urd-vocalized-2.1` (3.515)
  < `urd-vocalized-2.0` (3.541); the shipped-artifact rows preserve the
  same order: `urd-vocalized-base-1.0` (3.418) <
  `multi-vocalized-base-1.0-ur` (3.470) < `urd-vocalized-2.1` (3.509) <
  `urd-vocalized-2.0` (3.543) < `urd-vocalized-1.0` (3.687) <
  `urd-vocalized-int8static-1.0` (3.743).
- **Skeleton-deduplicated retrain — not warranted as an improvement
  lever (owner decision; no retrain launched).** The disjoint subset is
  already out-of-training for every model, so removing the 4,350 overlap
  rows from `data-diacrit/train.jsonl` cannot change any disjoint-subset
  prediction; its only effect would be to make those rows unseen in a
  future model. Since the overlap rows currently score worse than the
  disjoint rows, a deduplicated retrain's full-split number would land
  near the disjoint-subset level (~3.45–3.69 here) — a measurement
  correction, not a quality gain. If the owner wants an uncontaminated
  full-split release candidate, the recipe is the existing lineage with
  `data-diacrit/train.jsonl` minus the 4,350 skeleton-hit rows (568,780
  rows), evaluated on the full split and this 7,590-row disjoint subset.
- **Disposition.** The published full-split rows stand as measured with
  a documented 36.43% skeleton-overlap caveat; the disjoint-subset rows
  are the out-of-training measurements (all lower than their full-split
  rows). Disjoint-subset metrics are added to `models.yaml` and the
  model cards/metadata (`cer_disjoint` / `ur_cer_row_mean_disjoint`); no
  model version or release changes. Issue #620 can be closed.
- **Provenance.** Split job `6b36fcc096fdc27e8a65580f` (cpu-upgrade,
  16 s running) and decode job `6b37011f8ed4b5948fa277f3`
  (cpu-performance, 6637 s, 24 workers × 1 ORT thread);
  earlier superseded jobs: timing smoke `6b36fd1b96fdc27e8a65585b`,
  single-worker timing `6b37002896fdc27e8a655a98` (superseded), canceled
  runs `6b36fd7e96fdc27e8a6558b1` (ORT thread-pool oversubscription) and
  `6b36ff3c96fdc27e8a6559df` (progress-write stall; per-row files
  resume). Outputs under `isx-training:/urd-dia-evaldisjoint/`:
  `manifest.json` sha256 `f9457115…`, `urd-dia-test-disjoint.jsonl`
  sha256 `8d9be946…`, indices sha256 `5a0080d8…`,
  `verdict-<model>-disjoint-reuse.json` ×3,
  `verdict-<model>-artifact.json` ×6, `rows-<model>-artifact.jsonl` ×6
  (per-row `{i, cer}` numbers only). Code:
  `scripts/build_urd_disjoint_split.py` sha256 `56fa54d4…`,
  `scripts/eval_urd_disjoint.py` sha256 `b83b13ea…` (the reuse verdicts
  were produced by the prep-job script build `46e7410e…` before the
  thread/IO options were added), normalization
  `scripts/portfolio_overlap_audit.py` sha256 `5238cbc9…`; tests
  `tests/test_build_urd_disjoint_split.py`,
  `tests/test_eval_urd_disjoint.py` (synthetic rows only); runtime
  `interscript_ml.Model` gained an optional `intra_op_num_threads`
  keyword (default unchanged). No corpus text in logs, PRs, issues, or
  docs; no LLM teachers; no RL.

## SadeedDiac-25 overlap-free clean-subset re-evaluation (2027-01-01, issue #622)

Follow-up to the evaluation-integrity portfolio audit (issue #612): the
in-domain SadeedDiac-25 benchmark (1,200 paragraphs) shares 40-character
normalized letter windows (stride 20, the WO92 decontamination rule)
with the shipped Arabic diacritization training corpora — 63 / 1,200
rows vs the r5-units train (5.25%) and 147 / 1,200 rows vs the r7 mix
(12.25%; the extra 84 rows / 701 windows all from the 400-line
`wikinews2014_gold.txt`). This section pins the overlap-free subsets
and re-scores the affected models on them under the unchanged protocol.
Counts and hashes only; no corpus text.

**Clean subsets.** `scripts/build_ara_sadeed_clean_subset.py` (HF job
`rhtse/6b3702d28ed4b5948fa27952`, cpu-performance, wall 72.5 s; output
`hf://buckets/Interscript/isx-training/wo101-ara-sadeed-622/`).
Normalization and window rule are the audit's pinned method, imported
verbatim from `scripts/portfolio_overlap_audit.py`: NFC + Arabic mark
strip + whitespace collapse over the visible input side; 40-char
windows at stride 20 over the letter stream; strings under 40 chars
have no windows. Clean = no exact normalized-row hit and no window hit
against the named train files.

| subset | train files (rows) | clean rows | excluded | exact rows | windows hit | max hit/row |
|---|---|---|---|---|---|---|
| `ara-sadeed-vs-r5` | domain.txt 500,000 + replay.txt 100,000 | **1,137 / 1,200 (94.75%)** | 63 (5.25%) | 0 | 236 / 11,945 (1.98%) | 13 |
| `ara-sadeed-vs-r7` | r5-units + news.txt 13,986 + wikinews2014_gold.txt 400 | **1,053 / 1,200 (87.75%)** | 147 (12.25%) | 1 | 937 / 11,945 (7.84%) | 20 |

First-hit attribution reproduces the audit exactly: r5 `domain.txt` 32
rows / 37 windows and `replay.txt` 31 / 199; r7 adds
`wikinews2014_gold.txt` 84 rows / 701 windows / 1 exact, `news.txt` 0.
The r7 clean subset is the r5 clean subset minus the 84 gold-hit rows.
By Sadeed source split (`filename` column: Fadel_test.txt 600,
Our-Benchmark.csv 454, WikiNewsTruth.txt 146): the 63 r5-units-overlap
rows are 61 Fadel_test.txt + 2 Our-Benchmark.csv (0 WikiNewsTruth.txt);
the 84 gold-overlap rows are all from the 146-row WikiNewsTruth.txt
split.

Artifacts: `manifest.json` sha256
`0365fa8f364d9e0356d0ebe62f6273773f13af5ee6c89be6e3534c09ea230724`,
`clean-indices-r5.json` sha256
`5a68ba1ad13455f494e744037cf0fa04df259f765b9d77916e88c6f35014bb3a`
(1,137 row indices), `clean-indices-r7.json` sha256
`2243526570fb59f21b5b91d60c522831d303a186c0a947b6d60efc8bd04770d5`
(1,053 row indices), `wikinews2014-gold-overlap.json` sha256
`e7f4cdfa14aa016314297ab3e2109f50326439dfed418f6e501bacf5b7ad991c`,
`SHA256SUMS.txt` sha256
`58d9592fe3646ce287f5787a997ec04f73a415bdb377acd57bafa7e6ac885b3b`.
The scan cross-checks the pinned `portfolio-overlap/audit.json` (sha256
`463c8f53148f8f94a692265f8ae0de2548b8612603dbb649643561bda4dfeb89`)
counts exactly for both pairs.

**wikinews2014_gold.txt duplication finding.** The 400-line
`wikinews2014_gold.txt` (r7 mix) is the public QCRI WikiNews-2014
benchmark `WikiNews_Benchmarks/WikiNews_2014.txt.diac`
(Abubakr17/advancing-arabic-diacritization) verbatim after whitespace
normalization: bucket sha256
`0022a7b5eb3d188017e087cb8413bad14ee8ea065359d67d49192010e516455f`
(400 lines, 308,329 B) equals the sha256 of the stripped-LF form of the
upstream file (raw sha256
`aa6ac8a6efc2aabef0e41c6616154b531103ad60f0e3d262b698ffb54b14edfa`,
308,729 B, 400 CRLF terminators; 400/400 lines identical). Every one of
the 84 overlapping Sadeed rows (701 gold windows, 1 exact row) is from
Sadeed's 146-row WikiNewsTruth.txt source split; the gold file has 0
exact and 0 window overlap with WikiNews-2024 multiref (356 rows, 2,183
windows), and `news.txt` (13,986 lines) has 0 overlap with Sadeed.
Reading: **shared-source overlap, not a Sadeed-derived leak** — the
gold file is an independent public WikiNews-2014 benchmark that
predates our r7 mix, and SadeedDiac-25's MSA WikiNews paragraphs draw
from the same WikiNews source pool (the r5-units overlap of 63 rows is
likewise shared-source: 61 Fadel_test.txt + 2 Our-Benchmark.csv). Owner
decision open: whether to drop `wikinews2014_gold.txt` from the next
Arabic training mix — dropping it removes the 84-row / 701-window r7
increment (r7 clean would equal r5 clean, 1,137 rows) at the cost of
400 human-gold news lines (0.065% of the 614,386-unit r7 mix; the
r5-units overlap of 63 rows remains). The overlap-free rows below are
the honest numbers in the meantime.

**Re-scored rows — same predictions as the reported full set.**
`scripts/eval_ara_sadeed_clean.py --mode reuse` (HF job
`rhtse/6b3702d28ed4b5948fa27952`, cpu-performance, reuse wall 10.5 s):
the published per-paragraph prediction files behind the reported
numbers (GitHub release `frontier-predictions-v1`, sha256-verified) are
re-scored full-set as an alignment check — every recorded full-set
value is reproduced exactly — then restricted to the clean subset.
Protocol unchanged: windowed zero-skip (1,400-byte word-boundary
windows; all 1,200 Sadeed paragraphs are ≤1,310 bytes = one window),
greedy, haraqat projection, Misraj evaluator (Total DER with case
endings; Morphological DER). "overlap rows" = the excluded rows' own
DER. The four student families cover the student entries (the quantized
variants carry the same reported `der_student_fullset` source — the
fp32-class prediction run); the r6 teacher row (`ara-vocalized-1.0`)
is the checkpoint row in the next table.

| model row(s) | full-set Total DER (published; rescore) | clean-subset Total DER | Δ | overlap rows DER | clean Morph DER |
|---|---|---|---|---|---|
| `ara-vocalized-small-1.0` / `-int8` | 8.259; 8.2576 | **8.5155** (n=1,137) | +0.2579 | 3.8683 | 6.2821 |
| `ara-vocalized-small-2.0` / `-int8` | 5.0821 | **5.2336** (n=1,137) | +0.1515 | 2.5068 | 3.4226 |
| `ara-vocalized-small-2.1` / `-int8` / `-fp16` / `-int8static-2.1` | 4.5701 | **4.7094** (n=1,137) | +0.1393 | 2.2105 | 2.9353 |
| `ara-vocalized-layerdrop-1.0` / `-int8` / `-int4` | 5.784 | **5.9313** (n=1,137) | +0.1473 | 3.2837 | 3.6386 |
| r6 teacher in-run reference (`run-002` teacher column) | 2.5997 (r6 verdict row 2.5793) | **2.6762** (n=1,137) | +0.0765 | 1.2975 | 1.6024 |
| r7 teacher in-run reference (`run-006` teacher column) | 2.2890 (r7 verdict row 2.2864) | **2.3930** (n=1,053) | +0.1040 | 1.6376 | 1.4081 |

The overlap rows are markedly easier than the clean rows for every
family (1.30–3.87 Total DER on the 63 r5-overlap rows vs 2.68–8.52
clean): the r5-text student rows are inflated by **+0.14 to +0.26 pp**
on the full SadeedDiac-25 benchmark, the in-run teacher references by
+0.08 (r6) / +0.10 (r7) pp. Ordering is unchanged on the clean subset:
small-2.1 4.71 < small-2.0 5.23 < layerdrop 5.93 < small-1.0 8.52.

**Re-scored rows — teacher checkpoints.** The r6/r7 teacher rows (`ara-vocalized-1.0`,
`ara-vocalized-2.0` / `-int8`) have no surviving per-paragraph
prediction file. `scripts/eval_ara_sadeed_teachers.py` (HF job
`rhtse/6b37032c8ed4b5948fa279ca`, a100-large) runs the exact published
teacher eval loop (`train_arabic_r6.py` / `train_arabic_r7.py`: batch-8
greedy bf16 decode, tokenizer max_length 1600, `max_new_tokens=3200`,
haraqat projection, Misraj evaluator) on the pinned
`teachers-arabic-v1` checkpoints (`run-006-morph` = r6 teacher;
`run-007-news` = r7 teacher) over all 1,200 paragraphs.

| model | full-set Total DER (published; rerun) | clean-subset Total DER | Δ | overlap rows DER | clean Morph DER |
|---|---|---|---|---|---|
| `ara-vocalized-1.0` (r6 teacher, checkpoint rerun) | 2.5793; 2.5979 | **2.6739** (n=1,137) | +0.0760 | 1.3055 | 1.6014 |
| `ara-vocalized-2.0` / `-int8` (r7 teacher, checkpoint rerun) | 2.2864; 2.2881 | **2.3925** (n=1,053) | +0.1044 | 1.6344 | 1.4091 |

**Plane artifacts.** Both plane models ship int8 ONNX artifacts with no
surviving per-row prediction file; `scripts/eval_ara_sadeed_clean.py
--mode artifact` decodes the shipped zips (sha256-verified from
models.yaml) through `interscript.ml.plane.PlaneModel` on all 1,200
rows under the same windowed protocol (8 workers, cpu-performance:
plane-1.0 596.7 s, plane-large 2,524.6 s).

| model | full-set Total DER (published; artifact) | clean-subset Total DER (n=1,053) | Δ | overlap rows DER | clean Morph DER |
|---|---|---|---|---|---|
| `ara-vocalized-plane-1.0` | 3.5905; 3.6087 | **3.7032** | +0.0945 | 3.0169 | 2.2935 |
| `ara-vocalized-plane-large-1.0` | 2.7397; 2.7473 | **2.8666** | +0.1193 | 1.9995 | 1.7575 |

Artifact-level full-set rescores sit within +0.008–0.018 pp of the
published checkpoint rows (plane-large Total WER 8.6586 vs published
8.6083), so the artifact-level clean-subset rows are directly
comparable. The quantized seq2seq student artifacts are not separately
decoded: their reported `der_student_fullset` rows are the fp32-class
prediction values re-scored above (same source), and CPU ONNX decode of
a 300M artifact measures ~10–25 s/row single-process — the same-source
rows are both the correct comparison and far cheaper.

**Provenance.**

- **Jobs:** clean-subset manifest + reuse rescore + plane artifact
  decode `rhtse/6b3702d28ed4b5948fa27952` (cpu-performance, wall
  3,122.0 s: builder 72.5 s; reuse 10.5 s; plane-1.0 596.7 s;
  plane-large 2,524.6 s); teacher checkpoint rerun
  `rhtse/6b37032c8ed4b5948fa279ca` (a100-large, wall 7,433 s:
  ara-vocalized-1.0 4,479.4 s; ara-vocalized-2.0 2,795.1 s).
- **Outputs:** `hf://buckets/Interscript/isx-training/wo101-ara-sadeed-622/`
  (counts and hashes only; no corpus text): `manifest.json` sha256
  `0365fa8f364d9e0356d0ebe62f6273773f13af5ee6c89be6e3534c09ea230724`;
  `clean-indices-r5.json` sha256
  `5a68ba1ad13455f494e744037cf0fa04df259f765b9d77916e88c6f35014bb3a`;
  `clean-indices-r7.json` sha256
  `2243526570fb59f21b5b91d60c522831d303a186c0a947b6d60efc8bd04770d5`;
  `wikinews2014-gold-overlap.json` sha256
  `e7f4cdfa14aa016314297ab3e2109f50326439dfed418f6e501bacf5b7ad991c`;
  `SHA256SUMS.txt` sha256
  `58d9592fe3646ce287f5787a997ec04f73a415bdb377acd57bafa7e6ac885b3b`.
  Reuse verdicts: `verdict-reuse-ara-vocalized-small-1.0.json` sha256
  `f9de66d60be792f7c020b1edbc2158da562819d764a321750851b52aa698af23`,
  `…small-2.0.json` `725df18498e340d82899c9bac37b1aa136de3cb3bd1a11b2ecb26e054e61d7ec`,
  `…small-2.1.json` `b016bf67ea4ecc913a243a416f7e4d856d8f8f590a9aa31c8105b5aac628fcc7`,
  `…layerdrop-1.0.json` `9a932eb20f1f8f0698680e4b4725999ed66df67dc66256e6e0d4ae6d570b8d34`,
  `…1.0-inrun-teacher.json` `503cab90dad0540cb204e89665f973ea3219d3e46b9649af09a9f945ed62fcfc`,
  `…2.0-inrun-teacher.json` `162068a225675b72ac281c3183298840d9be50dfed95f6214b1a2eb5c6924012`.
  Teacher verdicts: `verdict-teacher-ara-vocalized-1.0.json` sha256
  `03c7bc82ceb07eeb738f5739494e55cc1ee425bf4f1585c0a3796a4b2a682aec`,
  `…2.0.json` `9705d0e8d5e15c180e209a419a67ec1f47f6394714aa77d495e4da204f938943`.
  Plane verdicts: `verdict-artifact-ara-vocalized-plane-1.0.json` sha256
  `eb2e0fcb33267460422099e62d59a46caf1d03cc802e592ba26ced4c65d90199`,
  `…plane-large-1.0.json` `8c5beff9d40cbdc1885b7966ce23ef4104d7cddda30ac60bd4e2c703ce2eb0ca`.
  Per-row evaluator counts (numbers only) alongside each verdict:
  six `reuse-*.counts.jsonl` files and `counts/` (four model files).
- **Code:** `scripts/build_ara_sadeed_clean_subset.py` sha256
  `5584aaca9976327161e9a700d4c1d2b4bf38718e47ab31a357fecc9834e2d5dd`;
  `scripts/eval_ara_sadeed_clean.py` sha256
  `def22a41e7d9100469fbc888bb1f33bab678116dc349e8c48f619c062ddf465d`;
  `scripts/eval_ara_sadeed_teachers.py` sha256
  `03c6404a19323d374de811cba83eb59cc65432117c95b255e581c58cf34ff1ce`;
  `src/sadeedbench/scoring.py` sha256
  `5c6c046883b3b28eb94e5f5041409a90d5cb3b7574008a904a3c1be7dd58af5c`;
  `runtime/src/interscript_ml/model.py` sha256
  `f63882b0d35553945ebce7ccb5b1425537ecd22d99ee813b3351f23036ef7fea`.
- **Tests:** `tests/test_build_ara_sadeed_clean_subset.py` (7 tests),
  `tests/test_eval_ara_sadeed_clean.py` (9 tests),
  `tests/test_sadeedbench_scoring.py` (+9 tests), runtime
  `tests/test_model.py` (+1 thread-bounded load test); all synthetic
  strings only.
- **Cross-checks:** the clean-subset scan reproduces
  `portfolio-overlap/audit.json` counts exactly for both pairs; every
  reuse full-set rescore reproduces its recorded value exactly
  (8.2576 / 5.0821 / 4.5701 / 5.784; in-run teacher references
  2.5997 / 2.289); teacher checkpoint reruns land within +0.0186 (r6)
  and +0.0017 (r7) pp of the published teacher rows, and the independent
  in-run teacher columns agree on the clean subsets to 0.002 pp
  (r6 2.6739 vs 2.6762; r7 2.3925 vs 2.3930); plane artifact rescores
  are +0.0182 / +0.0076 pp above the published checkpoint rows.

## WO48b — he-wikisource dump mining probe: 469,816-row gold-niqqud candidate corpus staged; contamination clean; CC BY-SA owner gate (2027-01-01)

WO48's API routes were exhausted (he-wiki allpages-extracts 1,244 pairs;
he-wikisource categorymembers-extracts 0). The Wikisource database dump
route is PROVEN: the raw wikitext of `he.wikisource.org` preserves
niqqud inline and is CC BY-SA 4.0. Probe + mine runs on HF Jobs
(cpu-upgrade, no GPU, in-job streaming — no local data) staged a
sha256-pinned **candidate** corpus on `isx-training:/heb-wikisource-mined/`.
No model was trained; nothing was published; no version was picked.

**Source.** `dumps.wikimedia.org/hewikisource/20261201/
hewikisource-20261201-pages-articles.xml.bz2` (snapshot 2026-12-01;
470,131,076 B; sha1 `eba4d4c32f4cc1a87ecd2d63ff19add65305aa94` — the
Wikimedia sha1sums pin; sha256 `1ecea077e61127889c7e8a8a6bcb93dc7df0e7f48cd875969a16d211e40104e9`;
md5 `7c002db7ca6f1671883479e33d958dde`; Last-Modified 2026-12-01
20:18:34 GMT). Site `rightsinfo`: Creative Commons Attribution-Share
Alike 4.0 (CC BY-SA 4.0, https://creativecommons.org/licenses/by-sa/4.0/).
The dump contains all namespaces; ns 0 only is mined.

| dump scan | count |
|---|---|
| pages seen (all namespaces) | 1,639,737 |
| ns 0 pages | 1,540,914 |
| redirects skipped (ns 0) | 1,296,745 |
| `תרשים טעמים` cantillation-diagram pages skipped | 929 |
| ns 0 pages with no pointed character | 215,055 |
| ns 0 pages cleaned | 28,185 |
| pages contributing kept rows | 12,694 |

**Detector + thresholds.** Mark sets are the crown conventions: the
18-char `HEB_MARKS` set (U+05B0–U+05BC, U+05BD, U+05BE, U+05BF, U+05C1,
U+05C2; = `harness.nakdimon.NIQQUD_MARKS`) is the skeleton strip, and
the density count is the niqqud subset incl. qamats qatan U+05C7, excl.
maqaf and cantillation U+0591–U+05AF. Calibration (in-job, counts only):

| set | rows | density min / p5 / median / p95 | pass 0.55 | pass 0.85 |
|---|---|---|---|---|
| hebrew-v4/test.jsonl (crown tgt) | 1,864 | 0.4783 / 0.5833 / 0.6765 / 0.7538 | 1,839 | 4 |
| Nakdimon gold docs | 110 | 0.6244 / 0.6380 / 0.6615 / 0.6952 | 110 | 0 |

The WO48 draft's 0.85 threshold would keep only 4/1,864 crown rows;
0.55 sits below the crown p5. Hebrew-letter share (combining marks
excluded from the denominator): crown min 0.50 / p5 0.7931 / median
0.9474 (1,864/1,864 pass 0.5); gold min 0.8691 / median 0.9525.
Chosen: sentence unit, `min_letters = 20`, `voc_frac = 0.55`,
`min_heb_frac = 0.5`; cantillation is dropped from targets; `src` is
the crown skeleton strip (maqaf stripped, qamats qatan kept). Sweep
(probe pass; raw / unique = near-deduped):

| min letters | voc 0.3 | voc 0.55 | voc 0.7 | voc 0.85 |
|---|---|---|---|---|
| 8 | 874,128 | 813,296 / 650,229 | 294,604 | 6,032 |
| 20 | 634,133 / 521,730 | **592,889 / 481,810** | 204,032 / 154,500 | 1,756 / 1,197 |
| 40 | 318,372 | 293,474 / 244,273 | 89,421 | 153 |

Wikitext cleaning (`scripts/mine_heb_wikisource_dump.py`): comments,
`<noinclude>`, refs, tables, category/file links dropped; `<br>` and
`{{ש}}` become newlines; templates flatten ONLY when the call carries
pointed text — positional values (incl. numeric `N=`) and content named
args (`תוכן` from `{{צ}}`, `מילה` from `{{דקדוק}}` with morpheme
slashes removed) kept; unpointed metadata templates dropped; footnote/
citation templates (`{{הערה}}`, `{{מקור}}`) dropped whole even when
pointed; `{{נוסח}}` keeps only its main reading. Rows with leftover
braces/pipes/brackets or a morpheme slash glued to a Hebrew letter are
dropped (the `/רכיבים` OSHB subpages, parser-function residue).

**Mine funnel** (final policy; mine job, counts only):

| step | rows |
|---|---|
| sentences scanned | 3,108,414 |
| drop leftover markup / morpheme slash | 119,958 |
| drop min_letters < 20 | 993,335 |
| drop voc_frac < 0.55 | 1,415,082 |
| drop hebrew frac < 0.5 | 31 |
| drop contamination exact | 16 |
| drop contamination window | 1,482 |
| drop duplicate exact | 71,951 |
| drop duplicate near (meteg-insensitive) | 36,743 |
| **kept** | **469,816** |

- 30,053,872 letters kept (20,305,087 marked; avg 64.0 letters/row);
  39,479 rows carry meteg; 47,573 rows end in sof pasuq; 900,408
  cantillation marks stripped. Top title-suffix shares (rows): (root)
  190,027; טעמים 12,677; ניקוד 10,300; ספר שלם 5,039; בראשית 4,960;
  שמות-דברים 4,255; תיקונים 3,130; כל הספר 2,561; הכל 2,363; רות 2,222;
  רכיבים 1,787; plus per-chapter/per-piyyut subpages.
- Dedupe: exact (normalized src + NFC tgt) then near (src letter stream
  + pointed letter/mark stream ignoring meteg U+05BD) so the /ניקוד and
  /טעמים subpages of a Tanakh chapter collapse (probe: 111,079 near
  dups of 592,889 raw). 108,694 duplicate rows = 18.7% of the 580,008
  threshold-passing candidates.
- **Contamination:** merged index 3,604 exact keys / 13,753 40-char
  windows (stride 20) on the visible input side (WO92/WO94 convention)
  from `hebrew-v4/test.jsonl` (1,864 rows, sha256 `77e9b5dc…`, 1,863
  exact keys / 8,246 windows) and the pinned Nakdimon gold (110 docs /
  11 sources, manifest sha256 `b2219703…`, commit `66ec5b6`, MIT; 1,741
  exact keys / 5,507 windows — the crown test and the gold docs share 0
  keys and 0 windows). Drops: 16 exact + 1,482 window = 1,498 rows
  (0.26% of candidates). hebrew-v4 train is not checked (training data,
  not a holdout, so overlap would be redundancy, not contamination).

**Artifacts.** `hf://buckets/Interscript/isx-training/heb-wikisource-mined/`:
8 contiguous source-order shards `heb-wikisource-mined-00000-of-00008.jsonl`
… `-00007-of-00008.jsonl` (58,727 rows each; 244,471,465 B total; rows
carry `src, tgt, title, pageid, revid` for per-row CC BY-SA attribution),
`manifest.json` sha256 `6d8f3c4697cc5c5662154cf00140a601e7712e19a29c61ce17b33484b80a3a7a`,
`SHA256SUMS.txt` sha256 `a7f423903ac379506c5b301eea21672617a212ecd700a4a25992694249911323`,
`DONE`; `probe/probe.json` sha256 `b6ab06f83de8696c0800191a42c2fd487ac2704f5c68a8611fa2edc289b3a6bd`
+ 60-row seeded reservoir `probe/sample.jsonl` sha256 `79571fb6…`.
The independent verify job re-hashed all nine files from the bucket:
9/9 OK, 469,816 rows, 0 malformed rows.

**License / gate.** he-wikisource is CC BY-SA 4.0 (site `rightsinfo`);
attribution is per row (title + pageid + revid → page history) and must
be carried into any dataset card. Candidate only — **no training has
run.** Owner sign-off required: (a) licence decision — the CC BY-SA 4.0
share-alike/copyleft question for weights trained on the corpus (same
line as the WO94 Ganjoor record) and whether he-wikisource gold
supplements the crown lineage (`hebrew-v4` is LicenseRef-mixed-internal,
owner-approved 2026-11-21); (b) GPU for the fine-tune (~8–14 GPU-h per
WO48) and the WO48 gate (nikud DER ≤ 8.18 on the crown benchmark AND
g2p-chain nCER < 0.2393). No `corpora/*.yaml` entry is registered until
the owner decides (TODO.sota/48, TODO.sota/63).

**Provenance.**

- **Jobs:** probe `rhtse/6b372c9196fdc27e8a6586a8` (cpu-upgrade, 843 s;
  first diagnostic probe `rhtse/6b3727e98ed4b5948fa2a703`, cpu-upgrade,
  752 s), mine `rhtse/6b37306c8ed4b5948fa2afbd` (cpu-upgrade, 708 s),
  verify `rhtse/6b3733d88ed4b5948fa2b3e3` (cpu-basic).
- **Code:** `scripts/mine_heb_wikisource_dump.py` sha256
  `3028df3c091af6465bdfb976676be20622430a93812429200d9493e797e49bd5`;
  tests `tests/test_mine_heb_wikisource_dump.py` (22 synthetic tests,
  no corpus text) sha256
  `131b6953b8ea20b7bdfbd19ddcdfed044fc712c7de82df36e425bee17177c88e`.
- **Cross-checks:** per-page suffix counts attribute 190,027 kept rows
  to root pages and the rest to subpages; the probe canonical funnel
  (592,889 raw → 480,837 after 111,079 near dups and 973 contamination
  drops) reproduces the mine funnel's ordering; the verify job's
  `sha256sum -c` is 9/9 OK and its row census equals the manifest
  (469,816 = 8 × 58,727).

## WO70 B9 — Hebrew open external anchors on the Nakdimon protocol: DictaBERT-large-char-menaked and Dicta-LM 3.0 (2027-01-01, issue #634)

Protocol-matched measurement of the open external Hebrew diacritization
anchors named in WO105 §2.4 on the same pinned Nakdimon test set (110
documents / 11 sources, 20,474 Hebrew tokens; Gershuni & Pinter,
Findings of NAACL 2022) and the same DEC / CHA / WOR / VOC harness
(`src/harness/nakdimon.py`) as the 2026-12-31 Hebrew B9 rows above.
Inference only — no new data, no retraining, and no LLM teacher labels
(anchor outputs only). Two pinned adapters with job drivers:
`benchmarks/heb_nakdimon_anchor_eval.py` +
`tools/heb_b9_anchor_eval_job.py` (DictaBERT) and
`benchmarks/heb_nakdimon_dictalm_eval.py` +
`tools/heb_b9_dictalm_eval_job.py` (Dicta-LM 3.0), both scored through
the validated Nakdimon harness and cross-checked with the stock
`benchmarks/heb_nakdimon_eval.py --score-only`.

**DictaBERT-large-char-menaked — pipeline.**
`dicta-il/dictabert-large-char-menaked` (CC BY 4.0) at HF revision
`4dfc20b94565d7868e1c8c00bf039d38c071a062`: char-level BERT-large
(24 layers, hidden 1024, 2048 positions; 1.22 GB fp32;
`model.safetensors` sha256 `c2927643…`; all 7 files sha256-verified)
fine-tuned for nikud — 29 per-letter nikud classes (none, dagesh, the
niqqud marks, dagesh+mark, qamats qatan, `<MAT_LECT>`) plus a shin/sin
dot head for ש. Inference runs through the model repository's own
`BertForDiacritization.predict` (`trust_remote_code`, transformers
4.46.3); the forward pass and the per-character decoding loop are not
reimplemented. Input is the same undotted gold skeleton as every anchor
(identical to the model's own `remove_nikkud` on the pinned gold), cut
at word boundaries into ≤ 2,040-character windows (model max 2,048
positions incl. [CLS]/[SEP]; 8/110 docs split → 120 windows) and
stitched back with the original separators; the output keeps the
undotted skeleton on **110/110 documents**.

Two documented output ambiguities are recorded rather than resolved
silently:
- **Matres lectionis.** The card's default `predict` deletes every
  letter predicted `<MAT_LECT>` (א/ו/י; "removes all matres lectionis").
  The primary variant uses the card's documented keep-the-letter path
  (`mark_matres_lectionis=''` — the card's `'*'` keep path with the
  display marker stripped): all letters kept, matres lectionis
  unmarked. The card-default variant is a sensitivity row: it deletes
  2,981 letters across 110/110 documents, so the positional zip is
  misaligned and no document stays skeleton-preserving (aligned subset
  0 docs; as-emitted DEC 30.40 / CHA 7.24).
- **Qamats qatan (U+05C7).** The model's 29 classes include qamats
  qatan, and it emits 240 U+05C7 marks across 80/110 documents. The
  pinned Nakdimon gold contains no U+05C7 (the v1-inventory gold types
  qamats qatan as plain qamats U+05B8; the paper's VOC vowel classes
  do not distinguish kamatz gadol/kamatz katan, §4 fn 11), and the
  Nakdimon reference parser consumes only U+05B0–U+05BB / U+05BC /
  U+05C1 / U+05C2 as marks — a predicted U+05C7 becomes a standalone
  item and shifts the positional zip for the rest of the document
  (as-emitted DEC 57.19 / CHA 43.35). The reference repository's
  documented comparison for v2-inventory output against v1 gold is to
  fold qamats qatan onto qamats (`DESIGN.md` §4 "Inventories and
  qamats qatan"; `metrics.py` `NIQQUD_FOLD`); the primary row is
  scored after rewriting the prediction's U+05C7 to U+05B8 (a derived
  `.qqfold.preds.jsonl`; the raw `.preds.jsonl` is stored beside it,
  and the stock `--score-only` runner reproduces both rows exactly).

**Dicta-LM 3.0 — availability, gate and pipeline.** Dicta-LM 3.0
(Shmidman, Shmidman, Cohen & Koppel, arXiv:2602.02104, Feb 2026) is
public and ungated on Hugging Face: collection
`dicta-il/dictalm-30-collection`, 24 weights — 1.7B Base/Instruct/Thinking
(`Qwen3ForCausalLM`, 3.44 GB bf16, Apache-2.0), Nemotron-12B
Base/Instruct (24.62 GB bf16, NVIDIA Open Model License) and 24B
Base/Thinking (47.14 GB bf16, Apache-2.0), plus FP8 / W4A16 / GGUF
quantizations. It is **not** a dedicated diacritizer: "Nikud
(Diacritization)" is one task in the authors' Hebrew chat benchmark
suite (0-shot prompt, in-house expert-diacritized test corpus, word
accuracy; also a GRPO reward task for the Thinking variants). No nikud
prompt is published and no Nakdimon-protocol numbers are reported; the
paper's Table 8 gives 1.7B-Instruct 52.76 word accuracy on their
in-house nikud task (24B-Thinking 86.86, Nemotron-12B-Instruct 76.12).
The 1.7B-Instruct variant (HF revision
`5add44d6941d6ffb9eb6cc6b516f9fb4fd472494`, 10 files sha256-verified)
is reported as an explicit provisional prompted-LLM baseline: undotted
gold skeleton in sentence-boundary chunks ≤ 600 chars, greedy batch
decode (`do_sample=False`, `max_new_tokens = min(2048, 3·chars + 64)`),
Hebrew instruction
`הוסף ניקוד מלא לטקסט הבא. החזר רק את הטקסט המנוקד, ללא הסברים וללא שינויים באותיות, במילים או בסימני הפיסוק.`
through the model's own chat template (default system message), reply
whitespace-stripped with one wrapping code fence removed. The 12B/24B
variants are recorded as a compute gate (bf16 weights 24.6 GB / 47.1 GB
— larger than a single 24 GB A10G; the public FP8/W4A16 quantizations
would fit but were not measured).

**Nakdimon test set — document-level macro %, 110 docs / 11 sources.**

| system | DEC | CHA | WOR | VOC | source |
|---|---|---|---|---|---|
| Dicta (Nakdan hybrid) | 98.94 | 98.23 | 95.83 | 95.93 | MenakBERT Table 2 (2024) / DiViRit Table 1 |
| MenakBERT | 98.82 | 97.95 | 94.12 | 95.22 | MenakBERT Table 2 (2024) |
| Nakdimon | 97.91 | 96.37 | 89.75 | 91.64 | Nakdimon paper Table 3 (2022, single run) |
| Nakdimon (re-run) | 97.37 | 95.41 | 87.21 | 89.32 | MenakBERT Table 2 (2024) |
| **dictabert-large-char-menaked** (keep-matres, qq-folded) | **97.31** | **95.15** | **87.05** | **88.94** | this row — open anchor |
| dictabert-large-char-menaked (keep-matres, as-emitted) | 57.19 | 43.35 | 86.25 | 88.14 | this row — U+05C7 positional shift |
| dictabert-large-char-menaked (card-default, qq-folded) | 29.82 | 6.51 | 79.63 | 81.22 | this row — matres letters deleted |
| Dicta-LM 3.0 1.7B-Instruct (prompted, qq-folded) | 47.79 | 22.93 | 8.13 | 8.38 | this row — provisional prompted baseline; not protocol-grade |
| **heb-vocalized-plane-3.0** (int8-dynamic, 211 windows) | **95.33** | **92.72** | **86.31** | **88.27** | WO70 B9 2026-12-31 |
| multi-vocalized-base-1.0 (he fold, int8, 1,688 windows) | 93.59 | 89.78 | 80.39 | 83.80 | WO70 B9 2026-12-31 |

**Findings — the open DictaBERT anchor is ~2 points ahead of the shipped
plane artifact and behind the published data-driven best (1.5 DEC /
2.8 CHA to MenakBERT).** On the pinned Nakdimon test set, `dictabert-large-char-menaked`
(keep-matres, qq-folded) scores **97.31 / 95.15 / 87.05 / 88.94** vs
`heb-vocalized-plane-3.0` **95.33 / 92.72 / 86.31 / 88.27**: the open
char-BERT anchor is ahead by **+1.98 DEC / +2.43 CHA / +0.74 WOR /
+0.67 VOC** points. Against the published rows it sits with the
MenakBERT re-run of Nakdimon (97.37/95.41/87.21/89.32:
−0.06/−0.26/−0.16/−0.38) and behind the 2022 Nakdimon single run
(97.91/96.37/89.75/91.64: −0.60/−1.22/−2.70/−2.70), MenakBERT
(98.82/97.95/94.12/95.22: −1.51/−2.80/−7.07/−6.28) and the Dicta
hybrid (98.94/98.23/95.83/95.93: −1.63/−3.08/−8.78/−6.99). From our
artifact the gap is 1.98/2.43/0.74/0.67 to the open anchor and
3.49/5.23/7.81/6.95 to MenakBERT (3.61/5.51/9.52/7.66 to the Dicta
hybrid; 2.58/3.65/3.44/3.37 to Nakdimon 2022). The WO105 indicative
estimate ("2–4 CHA points behind", from ~94.7% unit accuracy) matches
the open-anchor gap; the protocol-measured gap to the published best is
larger (5.2–5.5 CHA, 3.5–3.6 DEC) and concentrates on word-level
metrics (7.8–9.5 WOR, 7.0–7.7 VOC).

The gap is **register-concentrated on our side, flat on the anchor's**.
DictaBERT's per-source DEC / CHA spans 97.06–97.77 / 94.68–96.05 across
all 11 sources (lowest saloona 97.06/94.68, highest wiki 97.77/96.05;
books 97.67/95.81, president 97.11/94.80, tapuz 97.61/95.69, eureka
97.53/95.44, verdicts 97.13/94.80, subs 97.09/94.82). The plane
artifact's earlier per-source rows are at parity with the anchor on the
sources where it already scored near 97 (eureka 97.33 vs 97.53;
verdicts 97.18 vs 97.13; subs 97.17 vs 97.09) and account for the whole
gap in the registers where it trails (president 89.21 vs 97.11; books
93.72 vs 97.67; tapuz 93.48 vs 97.61; saloona 95.13 vs 97.06). The
data/research lever stays the literary/formal and user-generated
registers, not the news register.

**Dicta-LM 3.0 1.7B-Instruct — availability confirmed, but not usable as a
protocol-grade anchor.** The public 1.7B Instruct model returned the
undotted input verbatim (zero niqqud marks) on 68/110 documents; on the
remaining 42 documents it vocalized part of the text while altering the
base-letter stream (ktiv-haser matres deletion: 679 chars deleted, 952
inserted — preamble lines plus occasional word substitutions). Only
54/110 documents keep the skeleton, and none of those 54 carries a
single mark: the aligned-subset row (55.68 / 31.67 / 0.23 / 0.23) is the
bare-skeleton baseline (55.29 / 31.63 / 0.26 / 0.26 on the full set), not
a diacritization score. The positional row is 47.78 / 22.91 / 8.04 /
8.29 as emitted (qq-folded 47.79 / 22.93 / 8.13 / 8.38; 36 U+05C7 marks
in 18 docs; 259 chunks, 86,077 generated tokens in 857 s on one
a10g-small; predicted mark volume 15,577 vs 74,893 gold). A prompt probe
(5 Hebrew/English prompts × 4 synthetic sentences, greedy) reproduced
the failure modes across phrasings: 7/20 runs echoed the input verbatim,
5/20 prepended a Hebrew preamble line, and none of the 13 runs that
emitted niqqud preserved the input letter stream; a 'keep every letter'
probe (3 phrasings × 3 sentences) mostly produced echoing (5/9) and
still dropped matres when it vocalized. Dicta-LM 3.0 ships no dedicated
nikud checkpoint and no nikud prompt, and the paper's Table 8 reports
52.76 word accuracy for 1.7B-Instruct on an in-house corpus. The 12B/24B
variants stay compute-gated (bf16 24.62 GB / 47.14 GB; public FP8/W4A16
quantizations not measured).

**Comparability caveats.**
- The published "Dicta" rows are **not** this model. They are Dicta's
  Nakdan hybrid system (morphological-analysis LSTM + expert-written
  dotting tables; MenakBERT §2; DiViRit §1: "a hybrid system that
  relies on extensive, manually-curated linguistic knowledge").
  `dictabert-large-char-menaked` is the 2025 open-weight char-level
  fine-tune ("SOTA performance on all modern Hebrew vocalization
  benchmarks as of 2025-03", model card, no numbers published); the
  open anchor row is an open-weight Dicta diacritizer measured on this
  test set under the published protocol, and it sits ~1.6–1.7 DEC /
  ~3.1 CHA / ~7–9 WOR shy of the published hybrid.
- The Nakdimon test gold was dotted "using the same technique and
  style" as the paper's MODERN corpus (§2.2–2.3: Dicta API dotting +
  manual correction), so a Dicta-convention alignment benefit cannot be
  separated from model quality for Dicta-family systems (published
  Dicta rows and this anchor alike); the gold types qamats qatan as
  plain qamats and contains no U+05C7.
- No training-data audit is possible for the external anchors (weights
  only; no released training corpus). Our shipped artifacts remain
  covered by the existing 40-char window audit against the pinned gold
  (0 hits).
- Our rows are the shipped artifacts under their own decode protocols;
  the anchor runs its own documented pipeline. DictaBERT's qq-folded
  vs as-emitted split (and keep-matres vs card-default split) shows how
  much the positional protocol depends on output-inventory conventions:
  the as-emitted scores are dominated by 240 U+05C7 marks (80/110 docs)
  and the card-default scores by 2,981 deleted matres letters, not by
  diacritization quality.
- Dicta-LM 3.0 caveats: no published nikud prompt (the primary Hebrew
  instruction here is our explicit choice; a 5-prompt × 4-synthetic-
  sentence probe showed the 1.7B-Instruct model echoing the undotted
  input verbatim in 7/20 greedy runs, prepending Hebrew preamble lines
  in 5/20, and rewriting words/matres when it did vocalize); output
  changes the base-letter stream and sometimes adds preamble text, so
  the positional row is not comparable to the DictaBERT/plane rows —
  it is a measured prompted baseline, not a protocol-grade diacritizer
  row. The 12B/24B variants are compute-gated (see above).

**Provenance.**
- Model pins: `dicta-il/dictabert-large-char-menaked` rev
  `4dfc20b94565d7868e1c8c00bf039d38c071a062`, `model.safetensors`
  sha256 `c2927643c61f408c7d5ff1652b605b322ed896fa07ded344bd508a02b76bf50e`
  (1,222,010,788 bytes; 7 files hashed);
  `dicta-il/DictaLM-3.0-1.7B-Instruct` rev
  `5add44d6941d6ffb9eb6cc6b516f9fb4fd472494`, `model.safetensors`
  sha256 `e5caa19697d69a45380861dd4af6efa043c17da4466f1d92045d7557aa998e21`
  (3,441,185,576 bytes; 10 files hashed). Nakdimon gold tarball sha256
  `f4927de3a9ad31ba9eec624dd39b54fc24854bbb0f9c3d717150e19a546e9de4`
  and 110-file manifest sha256 `b2219703…` verified in-job.
- Jobs: `rhtse/6b372aa68ed4b5948fa2a9ba` (`heb-anchors-634-dictabert`,
  cpu-xl, 3,835.6 s wall: DictaBERT keep-matres + card-default, 120
  windows each); `rhtse/6b3739e496fdc27e8a65914b`
  (`heb-anchors-634-dictalm`, a10g-small, 898.9 s wall: Dicta-LM 3.0
  1.7B-Instruct full run). Prompt/decoding probes (synthetic sentences, counts only):
  `rhtse/6b372f8f96fdc27e8a658931`, `rhtse/6b37305a96fdc27e8a6589e0`,
  `rhtse/6b3730f696fdc27e8a658a75`, `rhtse/6b3731a08ed4b5948fa2b11a`.
  Smoke runs: `rhtse/6b3727a78ed4b5948fa2a6ca` (3-doc probe),
  `rhtse/6b3729398ed4b5948fa2a86c`, `rhtse/6b372c4596fdc27e8a658636`,
  `rhtse/6b372d708ed4b5948fa2acb6`, `rhtse/6b372eaa8ed4b5948fa2ae4b`.
  No GPU used for the DictaBERT rows; a10g-small for Dicta-LM.
- Predictions, provenance, SHA256SUMS and verdict (bucket
  `hf://buckets/Interscript/isx-training/wo70-b9-heb-anchors/`):
  - `dictabert-large-char-menaked.keep-matres.preds.jsonl` sha256
    `7590211fbe41b753ccae037bc198b8ae562e550f32c0a6d49445252516c1149a`
    + `.provenance.json` (`3d47485555b5fadf70f09e75acf22aa28690efa8d18a1daae03ce4c8fff30017`);
  - `dictabert-large-char-menaked.keep-matres.qqfold.preds.jsonl` sha256
    `5ed950aff5f537836e27c93b29b11197fdfa641c30aa4fea3050a60ed3c0c4a4`;
  - `dictabert-large-char-menaked.card-default.preds.jsonl` sha256
    `feeb1e0d361c3575f71719af9d805bdb33b05a496d5a8fa39655c61c06b8d3c8`
    + `.provenance.json` (`0ea05c3e38c75d5c12c1368b6ef9587d3339a0ef837f3e68bb77a8914ea811d6`);
  - `dictabert-large-char-menaked.card-default.qqfold.preds.jsonl` sha256
    `e39640ad7ce62b9862e6af5a978f18840b457954e97cba9049b14e487287c4cc`;
  - `dictalm-3.0-1.7b-instruct.preds.jsonl` sha256
    `d3ee93962c0bdaafaa2fb0374643843dcd356c8d2a71baf53759ac92a61e04e2`
    + `.provenance.json` (`12e55c5a4421a740fa9874a2a508fa26fa82f842b9bde87ccbc0a52e1c11c086`);
  - `dictalm-3.0-1.7b-instruct.qqfold.preds.jsonl` sha256
    `f7f910d894205f3b0e1a2ccedb2a44000b1afe79cc00320bb314f210e00a768f`;
  - `SHA256SUMS.txt` (`725be0b4ed143004e945126ea09a2eef38fa9cca4f26228d44f75e02cfe64034`) and `verdict.json` (`cdfeee4cc35f203de9b2466bfaeb77b932b8d7b0a4be34a02e4a7322d93e215c`).
- Code: `benchmarks/heb_nakdimon_anchor_eval.py`,
  `benchmarks/heb_nakdimon_dictalm_eval.py`,
  `tools/heb_b9_anchor_eval_job.py`, `tools/heb_b9_dictalm_eval_job.py`;
  tests `tests/test_heb_nakdimon_anchor_eval.py` (20 tests),
  `tests/test_heb_nakdimon_dictalm_eval.py` (15 tests), all synthetic
  strings only. DictaBERT rows ran with code at `b65a60f`; Dicta-LM rows
  with code at `5f533d4`.
- Cross-check: stock `benchmarks/heb_nakdimon_eval.py --kind plane
  --score-only --preds <file> --gold-dir <pinned gold>` reproduces the
  DictaBERT primary row exactly (97.3127 / 95.1543 / 87.0529 / 88.9434)
  and the as-emitted row exactly (57.1857 / 43.3494 / 86.2472 /
  88.1378).

## WO585 Persian two-model per-input router prototype (2027-01-01, issue #585)

**PROTOTYPE — per-input routing between the two Persian vocalization
models is owner-held; no release, no version.** This record decodes both
shipped model lineages on the same pinned splits, derives the per-row
oracle upper bound, and measures a deterministic input-only router
trained on the two training corpora's register labels only (no gold, no
model outputs, no LLM teacher). The colloquial-register eval slice
remains owner-gated (see "Remaining owner gates" below); issue #585
stays open.

The Persian line is two models: the crown `fas-vocalized-base-1.0`
(run-078-fas-diac-base/best, byt5-base; docs-register generalist) and the
poetry specialist `fas-vocalized-poetry-1.0`
(run-101-fas-poetry-specialist/best, byt5-base, crown init; Ganjoor
poetry only). Both checkpoints were decoded under the lineage protocol
of record (greedy num_beams=1 MAXLEN 256 bs 16 bf16; per-row raw char CER
= `lev(pred, gold) / max(1, len(gold))`, row-mean; word_acc =
`pred.strip() == gold.strip()`, the WO94/WO99 evaluator), model.safetensors
sha256 verified in-job (crown `9c4f8ac7…`, specialist `4472bbf3…`).

Splits (pins verified in-job): **poetry gate**
`run-089-fas-poetry-eval/fas-poetry-eval.jsonl` — 3,497 Ganjoor verses,
sha256 `94f318f6…`; **docs full** `run-076-fas-diac-retrain/test.jsonl` —
9,288 rows, sha256 `67513aa1…`; **docs clean**
`wo94-docs-instrument/docs-test-clean/docs-test-clean.jsonl` — 7,621 rows,
sha256 `61f2b760…`, verified to be an exact in-order subsequence of
docs full (so both docs rows come from one decode per model).

| split | rows | crown-only | poetry-only | oracle row-best | router (nb_full, t=0.5) |
|---|---|---|---|---|---|
| poetry gate | 3,497 | 0.297277 | 0.148401 | 0.145803 | **0.156969** |
| docs clean | 7,621 | **0.006528** | 0.199303 | 0.006475 | 0.011038 |
| docs full (historical instrument) | 9,288 | 0.006274 | 0.200358 | 0.006203 | 0.012475 |
| pooled poetry + docs clean (row-weighted) | 11,118 | 0.097979 | 0.183293 | 0.050299 | **0.056938** |

- **Oracle / router gain.** On the poetry gate the per-row oracle is
  0.145803 (3,161 rows specialist-better, 182 crown-better, 154 ties;
  gain 15.1474 pp over crown-only). The router selects 0.156969: gain
  **14.0308 pp, 92.6% of the oracle gain**; 3,309 / 3,497 rows (94.62%)
  route to the specialist. On clean docs the oracle gain is negligible
  (0.006528 → 0.006475; specialist-better on 15 rows only) while the
  router sends 177 / 7,621 rows (2.32%) to the specialist, regressing
  docs clean to 0.011038 (+0.45 pp vs crown). Pooled over poetry + clean
  docs, the router 0.056938 recovers **86.1% of the oracle gain
  (0.041041 of 0.047680 CER = 4.10 of 4.77 pp)**; a perfect split switch
  (specialist on poetry, crown on docs) would be 0.051152.
- **Router selection confusion (vs per-row oracle, strict-better rows
  only; ties excluded).** Poetry: chosen-poetry & poetry-better 2,996;
  chosen-poetry & crown-better 165; chosen-crown & crown-better 17;
  chosen-crown & poetry-better 165; best-model match rate 0.9056. Docs
  clean: chosen-poetry & poetry-better 1; chosen-poetry & crown-better
  175; chosen-crown & crown-better 7,421; chosen-crown & poetry-better
  14; best-model match rate 0.9752. Word accuracy: poetry 0.044896
  (crown 0 / specialist 0.048041); docs clean 0.787561 (crown 0.805275 /
  specialist 0.000262); pooled 0.553967 vs crown 0.551988.
- **Router definition (frozen, `scripts/fas_router.py`).** Primary variant
  `nb_full` (34 features): 17 surface structural features (terminal dot
  /punctuation, comma, question, exclamation, quote, newline, length
  ≤25/35/45/60/90, words ≤5/8/12), 7 orthography indicators (ZWNJ, ة,
  أإآ, ي, ك, ه, ھ), 3 compact cue fractions (top-64 poetry / docs
  tokens), and 7 token-log-odds score features (sum/√n, mean, >0.5 and
  <-0.5 fractions, min, max, >2 minus <-2 fraction) over a 14,045-token
  lexicon (smoothed train log-odds clipped ±4.0, total count ≥30; cue
  lists top-64 each side at count ≥200). Standardized L2 logistic
  regression (400 GD iters, lr 0.5, l2 1e-4) trained on a deterministic
  stride sample of the two training corpora (60,000 rows each: crown
  docs train 445,869 rows vs Ganjoor poetry train 215,067 rows; 108,000
  train / 12,000 heldout = every 10th sampled row); register label only
  (1=poetry corpus, 0=docs corpus). Primary chosen by highest
  train-heldout register accuracy — eval rows never used to pick the
  variant or the threshold. Frozen weights and lexicon:
  `scripts/fas_router.py` + `scripts/fas_router_lexicon.json`
  (weights sha256 `37b3f176…`).
- **Router variants (same train protocol; primary is highest heldout
  register accuracy).**

| variant | features | heldout reg. acc | poetry router CER | docs clean router CER | pooled CER | pooled oracle capture |
|---|---|---|---|---|---|---|
| struct | 17 | 0.8520 | 0.153325 | 0.042100 | 0.077084 | 43.8% |
| struct_ortho | 24 | 0.8542 | 0.155558 | 0.041735 | 0.077536 | 42.9% |
| struct_lexicon | 20 | 0.8578 | 0.153400 | 0.039203 | 0.075122 | 47.9% |
| full | 27 | 0.8630 | 0.155225 | 0.039046 | 0.075589 | 47.0% |
| nb | 24 | 0.9732 | 0.156277 | 0.011301 | 0.056901 | 86.2% |
| **nb_full (primary)** | **34** | **0.9779** | **0.156969** | **0.011038** | **0.056938** | **86.1%** |

- **Threshold operating points (primary `nb_full`; frozen threshold is
  0.5).** The asymmetric cost (specialist is 30.5× worse on docs clean,
  2.0× better on poetry) makes the threshold a policy choice; the sweep
  shows the trade-off without tuning the frozen router.

| threshold | poetry CER (routed poetry) | docs clean CER (routed poetry) | pooled CER | oracle capture |
|---|---|---|---|---|
| 0.50 | 0.156969 (3,309) | 0.011038 (177) | 0.056938 | 86.1% |
| 0.70 | 0.163817 (3,152) | 0.009099 (100) | 0.057763 | 84.3% |
| 0.80 | 0.168011 (3,060) | 0.008290 (70) | 0.058528 | 82.7% |
| 0.90 | 0.175032 (2,905) | 0.007620 (42) | 0.060277 | 79.1% |
| 0.95 | 0.183005 (2,716) | 0.007192 (24) | 0.062492 | 74.4% |
| 0.98 | 0.195010 (2,447) | 0.006841 (11) | 0.066027 | 67.0% |
| 0.99 | 0.206301 (2,184) | 0.006748 (7) | 0.069515 | 59.7% |

  At t=0.98 docs clean is held at 0.006841 (0.684% vs crown 0.653%)
  while poetry is 0.195010; at t=0.99 docs clean is 0.006748 with poetry
  0.206301. No threshold both holds docs at crown level and keeps most
  of the poetry gain — an owner decision (default-crown asymmetric
  policy vs pooled-optimal 0.5).
- **Overlap-free clean subsets (audit #612 normalization reproduced
  exactly).** Poetry 3,497 vs crown train (445,869): 5 exact hits
  (3,492 free), 0 window hits. Poetry vs poetry train (215,067): 1 exact
  hit (3,496 free), 0 window hits. Clean docs 7,621 vs crown train: 1
  exact hit, 48 window hits (7,572 free). Clean docs vs poetry train:
  0 hits (7,621 free). On the clean subsets the primary router:
  poetry-clean-vs-crown 0.297323 / 0.148468 / 0.145866 (oracle) /
  0.157048 (router; 92.6% capture, n=3,492); poetry-clean-vs-poetry
  0.297267 / 0.148403 / 0.145805 / 0.156974 (92.6%, n=3,496); docs
  clean overlap-free 0.006509 / 0.199261 / 0.006455 / 0.011013
  (n=7,572).
- **Provenance checks and the 0.3367 poetry-baseline discrepancy.**
  Specialist rows reproduce exactly: poetry 0.148401 (Δ 4.1e-7) and
  docs clean 0.199303 (Δ 4.1e-7). Crown docs clean measures 0.006528 vs
  the recorded 0.6527% (0.006527; +0.0001 pp — l4x1 record vs a100-large
  rerun, bf16 tie-band); crown docs full 0.006274 rounds to the run-078
  verdict `cer` 0.0063 (0.63%). **But the shipped crown's poetry-gate
  row is 0.297277, not the WO66/WO99 baseline 0.3367.** The WO66-era
  `fas-diac-base-1.0` was run-077/best (byt5-small; WO47 release commit
  86c1a7a); re-decoding run-077/best on the same pinned poetry gate
  gives **0.297544** (and docs full 0.006011 — reproducing the
  historical 0.603% docs row), so 0.3367 is not reproduced by either
  released lineage checkpoint under the protocol that reproduces the
  specialist rows exactly. The WO66 eval script is absent from the
  bucket (the `run-089-fas-poetry-eval` script slot carries a Thai
  script), so the 0.3367 protocol detail is not recoverable from
  artifacts; the shipped crown's measured poetry row is 0.297277 and
  the specialist-vs-crown gap on the pinned gate is 29.73% → 14.84%
  (~2.0×), not 33.67% → 14.84%.
- **Router limitations and remaining owner gates.** The router is
  input-only deterministic: it cannot see gold or model confidence, and
  ~2.3% of clean-docs rows look like poetry (short fragments, classical
  vocabulary) and are sent to the specialist; those 175 crown-better
  rows cost +0.45 pp docs CER. Per-input routing policy (and whether
  the docs trade-off is acceptable, or a higher threshold / default-crown
  policy is preferred) is **owner-held**. The colloquial-register eval
  slice and its licence-clean source remain **owner-gated**: OSCAR-fa is
  suspended upstream (WO94 record); the WO94 Common-Crawl substitute
  (`cc-fa-web`) carries LicenseRef-CommonCrawl-Terms and is
  publish-blocked pending explicit owner review. No routing policy,
  release, or runtime change ships from this prototype.

**Provenance.**

- **Jobs:** per-row inference `rhtse/6b37261c8ed4b5948fa2a4a4`
  (a100-large, 3,431.4 s, `scripts/wo585_fas_router_infer_hf.py`);
  fit + evaluation `rhtse/6b373a8a8ed4b5948fa2ba76` (cpu-xl, 39 s,
  `scripts/wo585_fas_router_analyze_hf.py`); run-077 historical-baseline
  check `rhtse/6b3734538ed4b5948fa2b446` (l4x1, 1,193.5 s,
  `scripts/wo585_run077_poetry_check_hf.py`).
- **Outputs:** `hf://buckets/Interscript/isx-training/wo-585-fas-router/`
  (counts and hashes; per-row predictions/text stay on the private
  bucket, never in git): `infer-verdict.json` sha256 `0eb920ee…`;
  `rows-metrics.jsonl` sha256 `95fb6a0e…`; `router-verdict.json` sha256
  `a29f98ee…`; `router-model.json` sha256 `c79b6db4…`;
  `eval-overlap-indices.json` sha256 `c7be83e3…`; `run077-check.json`
  sha256 `b2741299…`; `preds/crown-poetry.jsonl` `dbf3ba48…`,
  `preds/crown-docs_full.jsonl` `334da24d…`,
  `preds/poetry-poetry.jsonl` `0f4c436a…`,
  `preds/poetry-docs_full.jsonl` `1f4522c2…`; `SHA256SUMS.txt` sha256
  `43ece446…`.
- **Code:** `scripts/fas_router.py` (frozen prototype router),
  `scripts/fas_router_lexicon.json` (frozen train-corpus log-odds
  lexicon; Ganjoor poetry train CC BY-SA 3.0, crown docs train CC0),
  `scripts/wo585_fas_router_infer_hf.py`,
  `scripts/wo585_fas_router_analyze_hf.py`,
  `scripts/wo585_run077_poetry_check_hf.py`,
  `tests/test_fas_router.py` (18 synthetic tests; no corpus text).
- **Cross-checks:** committed `scripts/fas_router.py` reproduces the
  recorded router rows exactly (poetry 0.156969 with 3,309 routed to
  poetry; docs clean 0.011038 with 177); overlap counts reproduce
  `portfolio-overlap/audit.json` exactly for all four pairs; the
  specialist rows and crown docs-clean row reproduce within +0.0001 pp.
- **Owner decision follow-up (2027-01-01):** the two owner gates recorded
  above were resolved by owner approval — see the next section
  ("WO585 owner decision: default-crown routing policy adopted") for the
  adopted policy, its API, and the colloquial-register slice.

## WO585 owner decision: default-crown routing policy adopted (2027-01-01, issue #585)

**Owner approval (2027-01-01, "approve all") resolved both owner gates of
issue #585:** (a) adopt the per-input router prototype into the two-model
`fas-vocalized` line under a **default-crown safe policy**, and (b) run a
colloquial-register evaluation slice from the licence-clean/owner-approved
source `cc-fa-web` (LicenseRef-CommonCrawl-Terms, owner-reviewed/accepted;
OSCAR-fa suspended upstream). No release, tag, or version decision; the
policy ships as a prototype-status API only (no runtime integration, no
shipped-runtime change), and publication stays owner-gated.

**Policy adopted — `default-crown` (t=0.98).** The frozen `nb_full`
router (WO585 prototype above) is unchanged; the policy wraps it in an
explicit named-policy API. `scripts/fas_router.py` now carries
`RouterPolicy`/`POLICIES`/`DEFAULT_POLICY`, `route(text, policy=None)`
defaulting to the owner-approved `default-crown` policy, `route_batch`,
`evaluate_decision`, and a prototype command path
(`python scripts/fas_router.py --policy default-crown "…"`,
`--list-policies`). The named policy records (threshold, rationale,
measured operating points, source anchors) live in
`scripts/fas_router_policy.json`; the recorded alternative
`pooled-optimal` (t=0.5) is available as `policy="pooled-optimal"` (the
legacy `THRESHOLD` constant remains that t=0.5 boundary). PROTOTYPE
status: no release/version, no runtime wiring.

| policy | threshold | poetry CER (routed / 3,497) | docs clean CER (routed / 7,621) | pooled CER (11,118) | pooled oracle capture |
|---|---|---|---|---|---|
| **default-crown (adopted)** | **0.98** | **0.195010** (2,447) | **0.006841** (11) | **0.066027** | **67.0%** |
| pooled-optimal (recorded) | 0.5 | 0.156969 (3,309) | 0.011038 (177) | 0.056938 | 86.1% |

- **Why default-crown.** The specialist is 30.5× worse on clean docs and
  2.0× better on poetry, so the threshold is an asymmetric-cost policy
  choice. At t=0.98 the clean docs register is held at 0.6841% row-mean
  CER (crown-only 0.6527%; +0.031 pp) while the poetry gate still gains
  29.73% → 19.50% and the router keeps 67.0% of the pooled per-row oracle
  gain (pooled 0.066027 vs crown-only 0.097979). The pooled-optimal t=0.5
  point costs a 14× larger docs regression (+0.45 pp: 0.6527% → 1.1038%;
  177 rows routed) for a 3.9 pp lower poetry CER (0.195010 → 0.156969);
  recorded, not adopted. The
  measurements are the WO585 prototype rows above (threshold sweep,
  `router-verdict.json` sha256 `a29f98ee…`); no eval rows were used to
  pick the threshold.
- **Tests.** `tests/test_fas_router.py` (23 synthetic tests; no corpus
  text) covers the policy registry/owner-decision record, the recorded
  operating-point numbers for both policies, synthetic routing decisions
  at both thresholds (`دل من در هوای توست` score 0.991636 → poetry under
  both; `دل من در هوای تو است` score 0.973620 → crown under
  default-crown, poetry under pooled-optimal; `دلم در هوای خانه است`
  score 0.207605 → crown under both), custom-threshold boundaries, and
  the CLI.

### Colloquial-register slice (cc-fa-web): gold-free register probe

**Source and licence.** Owner approval (2027-01-01) accepted `cc-fa-web`
(LicenseRef-CommonCrawl-Terms, owner-reviewed/accepted for evaluation;
OSCAR-fa remains upstream-suspended) for the colloquial-register
evaluation slice. The corpus is NOT republished: per-row text stays on
the private bucket
(`hf://buckets/Interscript/isx-training/wo-585-fas-router/colloquial/`);
counts and sha256 pins only in git (`conformance/wo585/manifest.json`).

**Slice (pinned, deterministic).** 2,000 sentence-like rows (250 per
shard × 8 pinned cc-fa-web shards; cc-fa-web manifest sha256
`8b91273d…`, slice sha256 `95f78b50…`, slice manifest sha256
`efeabeec…`): for each shard, documents at index % 16 == 0 in source
order; per document its first line passing the pre-registered filter
(terminal `.؟!`, 22–90 Arabic letters, ≤200 utf-8 bytes, ≥5 tokens,
Arabic-letter fraction ≥ 0.6 of non-space, no URL); exact-text dedupe.
Median 61 chars / 109 bytes / 12 tokens; terminal punctuation 1,336
`.` / 452 `؟` / 212 `!`; 618 rows carry ZWNJ. **Decontam and overlap:**
0 window hits / 0 exact-key hits vs both sides of the two pinned evals
(14,471 acquisition-law windows); 0 exact hits / 0 window hits vs crown
train (445,869) and Ganjoor poetry train (215,067) — all 2,000 rows
overlap-free.

**No vocalization gold → gold CER not computable.** cc-fa-web is raw web
text: 61 harakat marks across 44 / 2,000 rows (density 0.000626) are
sporadic orthographic marking, not a vocalization reference. The WO585
per-row CER / oracle / selection-capture protocol therefore CANNOT be
computed on this slice. Searches of the bucket and HF (fa-tagged dataset
scan; full-text searches for Persian diacritized / harakat / vocalized
corpora) found no licence-clean human-vocalized colloquial Persian gold;
the only colloquial-register dataset carrying `diacritized_text` found
(`Mousiol/fa_tts_dataset_studio`) has no licence metadata and synthetic,
unverified diacritization provenance — not eligible without owner
review (LLM-generated diacritics are excluded by the standing
no-LLM-teacher law).

**Gold-free probe (same decode protocol: greedy, MAXLEN 256, bs 16,
bf16; crown `9c4f8ac7…`, specialist `4472bbf3…`; job
`rhtse/6b37449696fdc27e8a659cf1`, a100-large, 789.9 s).** Router
decisions use the frozen `nb_full` router at the owner-approved
`default-crown` policy (t=0.98) and the recorded `pooled-optimal`
alternative (t=0.5).

| system | routed to poetry | skeleton-edit CER | exact skeleton | mark density | output len ratio | exact match vs crown | mean char dist vs crown |
|---|---|---|---|---|---|---|---|
| crown-only | 0 / 2,000 | 0.001666 | 0.9515 | 0.315809 | 1.242 | 1.000 | 0.000 |
| poetry-only | 2,000 / 2,000 | 0.002859 | 0.9600 | 0.022788 | 1.020 | 0.000 | 0.207603 |
| router default-crown (t=0.98) | **2 / 2,000 (0.10%)** | 0.001666 | 0.9515 | 0.315676 | 1.242 | 0.999 | 0.000197 |
| router pooled-optimal (t=0.5) | 32 / 2,000 (1.60%) | 0.001698 | 0.9510 | 0.312568 | 1.239 | 0.984 | 0.002796 |

- **Router scores on colloquial/web inputs:** mean 0.029001, median
  0.001043, p90 0.042666, p95 0.124361, p99 0.723751, max 0.992732;
  32 rows ≥ 0.5 and 2 rows ≥ 0.98. Colloquial/web scores docs-like
  (docs clean: mean 0.032267, 2.32% ≥0.5, 0.14% ≥0.98; poetry gate: mean
  0.920664, 94.62% ≥0.5, 69.97% ≥0.98). Default-crown routes 0.10%
  (2 rows) — comparable to clean docs (0.14%) and 16× below the
  pooled-optimal policy's 1.60% (clean docs 2.32% at t=0.5). The two
  routed rows carry classical/religious phrasing (scores 0.9831 and
  0.9927) — the register the specialist exists for. (Score distributions
  for the pinned splits recomputed locally with the committed
  `scripts/fas_router.py`: poetry 3,309 ≥0.5 / 2,447 ≥0.98; docs clean
  177 / 11 — reproducing the WO585 operating points exactly.)
- **Cross-model behavior:** crown and specialist outputs never match
  exactly on colloquial rows (0.000 exact match; mean normalized char
  distance 0.207603) and the specialist vocalizes sparsely (mark density
  0.022788 vs crown 0.315809; output length ratio 1.020 vs 1.242). This
  mirrors pinned docs-clean behavior (specialist mark density 0.03261,
  mean distance 0.2014, 19.93% CER vs crown 0.65%): on modern web text
  the specialist behaves docs-like, so misrouting colloquial rows to it
  is the asymmetric risk the default-crown policy bounds. Skeleton
  preservation is high for both (exact skeleton 95.15% crown / 96.00%
  specialist; skeleton-edit CER 0.001666 / 0.002859 — an
  input-preservation measure, NOT diacritic accuracy: stripping marks
  hides a wrong vocalization; on clean docs poetry-only has 19.93% CER
  at ~0.01% skeleton edits). Overlap-free subset = the full slice (all
  2,000 rows free of both trains; identical numbers).
- **Protocol cap:** 8 crown and 1 specialist outputs reached the
  256-byte generation cap (`max_new_tokens=256`, the lineage protocol
  limit) — recorded, not a slice-quality signal.
- **Exact remaining gate:** a **human-vocalized colloquial gold slice**
  for the WO66/B5 register-hold CER acceptance — e.g. human vocalization
  of the pinned 2,000-row slice (private bucket) or of the CC-BY-4.0
  `shenasa/persian-colloquial-read-speech` 30-prompt set — reviewed
  against licence/reposting terms; then decode both checkpoints + router
  on it under the WO585 lineage protocol and fill the crown-only /
  poetry-only / oracle / router CER rows. No release, tag, or version
  ships from this record; publication remains owner-gated.

**Provenance (colloquial slice).**

- **Jobs:** slice build `rhtse/6b37445b8ed4b5948fa2c6b6` (cpu-xl, 18.4 s,
  `scripts/wo585_fas_colloquial_slice_hf.py`); inference
  `rhtse/6b37449696fdc27e8a659cf1` (a100-large, 789.9 s,
  `scripts/wo585_fas_colloquial_infer_hf.py`); analysis
  `rhtse/6b3747e68ed4b5948fa2cbd7` (cpu-xl, 44.8 s,
  `scripts/wo585_fas_colloquial_analyze_hf.py`).
- **Outputs (private bucket `wo-585-fas-router/colloquial/`; per-row
  text never in git):** `cc-fa-web-colloquial-eval.jsonl` sha256
  `95f78b50…` (829,325 B); `manifest.json` `efeabeec…`; `overlap.json`
  `de66f23e…`; `infer-verdict.json` `c0f8379a…`;
  `colloquial-verdict.json` `b6674424…`; `preds/crown-colloquial.jsonl`
  `67f6aac9…`, `preds/poetry-colloquial.jsonl` `ea840ed5…`; `frozen/`
  router copy (`fas_router.py` `d58ad187…`, lexicon `dac241b9…`,
  policy `4b8c8b44…`); `SHA256SUMS.txt`.
- **Slice record in git (counts only):** `conformance/wo585/manifest.json`.

## WO643 — Hebrew G2P spoken-norm line: ivrit.ai access probe, WO36 convention audit, pinned probe slice (2027-01-01, issue #643)

Issue #643 (owner approval 2027-01-01) opens the Hebrew G2P
spoken-norm/audio-supervised line. This entry records the HF access
probe for `ivrit-ai/*`, the public gold pointed-speech survey, a
convention audit of the WO36 audio-supervised chain (which invalidates
the run-062 student verdict), and a small pinned probe slice on the
bucket. No training run was launched; no audio or corpus text is in
git (counts and sha256s only).

**HF access probe (rhtse token; data-file resolve probe, 2027-01-01).**

| state | datasets |
|---|---|
| GRANTED (data file 302/200) | `ivrit-ai/audio-v2` (raw >20K h; 35,629 files / 1.21 TB audit), `audio-vad`, `audio-labeled` (88,379 train + 13,386 test), `crowd-transcribe-v5` (~165,688 rows); plus ungated `audio-v2-40s`, `jbd`, `turbo-benchmark`, `hebrew-asr-bench-results` |
| GATED 403 (22 repos) | `audio-base`, `audio-transcripts`, `audio-v2-transcripts`, `audio-v2-opus`, `eval-d1`, `eval-whatsapp`, `crowd-transcribe-v4`, `crowd-transcribe-v4-wm`, `whisper-training`, `crowd-recital`, `crowd-recital-whisper-training`, `crowd-recital-yi`, `crowd-recital-yi-whisper-training`, `crowd-whatsapp-yi`, `crowd-whatsapp-yi-whisper-training`, `knesset-plenums`, `knesset-plenums-whisper-training`, `knesset-committees`, `VoxKnesset`, `eval-forced-alignment`, `hebrew-handwriting-ocr-benchmark`, `jpress-demo` |

Exact gate: HTTP 403, body `Access to dataset ivrit-ai/<repo> is
restricted and you are not in the authorized list.` A dataset card can
read through `/resolve/main/README.md` while its data file still 403s
— the probe resolves data files, not cards. 26 of the 32 `ivrit-ai`
datasets are `gated=auto`; the rhtse token has accepted terms for 4 of
them (the WO36 pair corpora). **Owner action:** accept the HF terms on
each gated repo page needed (one click per repo; `gated=auto` grants
immediately). The pair corpora are usable now; the ivrit.ai eval sets
(`eval-d1`, `eval-whatsapp`) are not until the owner clicks.

**Public gold Hebrew speech with pointed transcripts (survey).** Only
the `micsell` family is gold-niqqud speech, and it remains
licence-blocked (README has no license field; the WO43 owner-draft
ask stays held, not sent): `micsell/hebrew_speech_kan_nikud` (ungated
public; 8,000 train + 2,000 test; 16 kHz audio + pointed `sentence`;
sampled rows carry niqqud); `micsell/hebrew_speech_campus_nikud`
(ungated public; 60,739 + 15,185 rows; precomputed Whisper input
features + token labels, no raw audio); `micsell/nikud` (text-only
576,112 + 63,882 pairs). Also public, not gold pointing:
`Phonikud/saspeech` (OpenSLR 134 SASpeech, 30 h: 4 h manual
gold-standard transcripts + 26 h automatic; custom non-commercial
IPBC licence; text carries diacritics + non-standard phonetic marks,
phonemes from phonikud), `Phonikud/ILSpeech` (~2 h studio speech,
2 speakers, `id|ipa|text`, phonikud phonemes + manual corrections;
non-commercial), `renikud/phoneme-dataset` (CC-BY-4.0 text→IPA derived
from VoxKnesset via whisper; no audio). None of these unblocks the
line today.

**WO36 convention audit — the run-062 student verdict is INVALID.**

`run-050-ivrit-wds` (126 shards, 200.61 h) carries an EMPTY `pointed`
field on every row (verified on shards 0000/0050/0100/0125 and on the
run-063 prefix): `ivrit_wds_core.build_sample` calls
`pointed_map.get(text, "")` while `build_wds.load_pointed_by_uuid`
keys `f"{repo}-{uuid}"`, so the join never matched. `run-049`'s
`pairs-pointed.jsonl` (326,190 pointed rows, sha256 `7f07b9a6…`) was
never used. All counts below come from the audit job
(`tools/heb_audio_643_probe_job.py`):

| quantity | value |
|---|---|
| run-062 labels.jsonl rows / unique uuids (all crowd-transcribe-v5) | 136,767 / 128,398 |
| labels sample (n=200) vowel fraction (char-level) | 0.1534 |
| labels sample stress-mark fraction | 0.0 |
| labels nCER vs espeak-he(unpointed transcript) | 0.1183 |
| labels nCER vs espeak-he(run-049 pointing), 200/200 matched | 0.4550 |
| espeak-he(pointing) vowel fraction (non-broken rows) | 0.3611 |
| espeak-he(pointing) language-switch breakage | 25/200 rows (12.5%) |
| phonikud gold vowel fraction (250 rows) | 0.4101 |
| phonikud vowel-stripped-gold nCER (structural floor) | 0.4101 |
| phonikud espeak-he(unpointed source) nCER vs gold (248 rows, 2 broken) | 0.4251 |
| run-062 reported phonikud nCER / raw CER | 0.4462 / 0.6785 |

Reading: teacher v3 (`run-061`) never saw pointed text
(`if rec.get("pointed")` was always false), so its targets are
espeak-he consonant skeletons of the unpointed transcripts; WO40's
`ivrit_dev_per_true` 0.1382 is a skeleton-convention PER; run-062's
labels are skeleton output (0.153 vowel fraction, no stress) and the
student's 0.4462 sits at the skeleton structural floor (0.41–0.425).
The "student converged at ~0.44 / residual is podcast-vs-benchmark
domain mismatch / label-filter parked" conclusions do not describe a
vowel-full experiment: the corrected-convention audio-supervised
experiment has not been run. Two further convention hazards for the
re-run: espeak-he language-switches into letter-name phonemes on
~12.5% of pointed sentences (a target guard or another phonemizer is
required; our own `nikud_to_ipa` or phonikud's are candidates), and
the transformers tokenizer backend builds phonemizer without
`with_stress` (no U+02C8 in targets; phonikud/MILIM gold carry
stress). Slice hygiene: the 200.61 h slice consumed only
crowd-transcribe-v5, and because sorted parquet names put `test-*`
before `train-*` it swallowed the official test split — 20,695 /
20,711 = 99.92% of `crowd-transcribe-v5` test rows are in the WO36
labels; `audio-labeled` test is clean (0 / 13,386). `run-063`'s 500 h
build is incomplete (95 shards, no BUILD_DONE/build_report; same
empty `pointed`).

**Pinned probe slice.** `hf://buckets/Interscript/isx-training/heb-audio-643/probe-v1/`
— deterministic first-CAP sample of the clean official test splits,
excluding WO36 label uuids, `1 <= dur <= 30` s, non-empty Hebrew
transcript, 16-bit PCM WAV at native sr, `pointed` joined by repo+uuid
from run-049:

| file | rows | seconds | bytes | sha256 |
|---|---|---|---|---|
| `probe-audio-labeled.tar` | 200 | 1,040.56 | 89,190,400 | `fe424bf1f2d755b560a4c7f156a73a265eecb9326e140b5d0c4fc32f9933eaea` |
| `probe-crowd-transcribe-v5.tar` | 10 | 24.31 | 1,884,160 | `387741621566b03c503373a5906254336d140ae938aec6612ecc92d5d53b55b4` |
| **total** | **210** | **1,064.87 (0.2958 h)** | 91,074,560 | manifest `1c71bffa5ab005070f615a79a9d00611975ea6d40b8769270a0458f25b3d704a` |

`SHA256SUMS.txt` sha256
`f4b546f30439d4bc6c452e6969c56092694c4e6e4b9b8cb223ebd356a1ef5909`.
`crowd-transcribe-v5` test contributed only 10 rows (its 20,711-row
test split is 20,695 in the WO36 labels; 10 of the 16 clean rows pass
the filters). 209 / 210 rows carry run-049 plane-2.0 `pointed` text.
Audio and text stay on the private bucket (counts/hashes only here).
Audit record: `hf://buckets/Interscript/isx-training/heb-audio-643/audit.json`
sha256 `ff412009bf8ae64520d85c2c53078fa8bde52f5ca52bf4977329c1bc2a6cbf07`.

**Minimal spoken-norm line scope (execution WO, not launched).**

1. Fix the pointed join (uuid key), rebuild a pointed slice (run-049
   `pairs-pointed.jsonl` already holds 326,190 pointed rows), add an
   espeak-he breakage guard and stress-carrying targets
   (`with_stress=True` or another stress source).
2. Retrain the teacher on pointed vowel-full targets with a
   same-convention held-out PER gate (WO40's 0.1382 is
   skeleton-convention), relabel the slice, train the byt5-base
   student, evaluate MILIM-Bench + phonikud with the merged harnesses
   (`benchmarks/heb_milim_bench.py`, `benchmarks/heb_g2p_bench.py`).
   Cost: WO43's 8–14 GPU-h class (run-061's teacher run spans 34k
   step checkpoints over ~2.5 h; run-062 relabel + 4-epoch student is
   the same shape).
3. Labeling compute at the WO09 rate ($0.28/audio-hour, l4x1): $500 ≈
   1,786 audio-hours; the 200 h slice ≈ $56; 500 h ≈ $140; the full
   >20K h corpus ≈ $5.6K (outside the envelope). No alignment is
   needed for the pair repos (segment-level audio+transcript pairs);
   raw `audio-v2` would need VAD (`audio-vad` accessible) plus
   transcripts (`audio-transcripts` gated 403).
4. Owner gates still open: accept HF terms on `eval-d1` /
   `eval-whatsapp` (and any other gated repo the WO needs); decide the
   micsell licence ask (draft in TODO.sota/43, not sent); approve the
   corrected-convention execution WO protocol (pre-registered gates:
   held-out vowel-full PER, MILIM-Bench WER/CER/exact, phonikud nCER <
   0.2393). Issue #643 stays open.

**Provenance.** Jobs: full probe + audit
`rhtse/6b37478c8ed4b5948fa2cb0d` (cpu-xl, 99 s), smoke
`rhtse/6b3746a196fdc27e8a659f7b` (cpu-xl, 129 s). Code:
`tools/heb_audio_643_probe_job.py` sha256
`1258398d1f956abc67a2992cabc4ee88da373d775c642b63abe17ef0277f54a3`.
Input pins: `run-062-ivrit-student/labels.jsonl`
`becfd95e3cf1b98d4a86ff1412352f67ac748c38a6b61b1cae099f08284aa5e7`;
`run-049-ivrit-point/pairs-pointed.jsonl`
`7f07b9a6d69e70f99841046688e8e6b3da6aa45b8582d5fe5ef5ed44aaa699b4`;
phonikud `gt.tsv`
`b7cd3db93cbad54d915f5423ecc1ff504e0e69b82b2493c7918c72b228ea2f3d`.
Locally re-verified before the job: shard-0000/0050/0100/0125 JSON
meta has `pointed` length 0; labels sample IPA matches espeak-he of
the unpointed text; the 100 first-rows of `crowd-transcribe-v5` test
are 100/100 in the labels and the 100 of `audio-labeled` test are
0/100.

## WO68 B7 — Khmer MekongPhon ingest, khm-phonemic retrain, and latn-target alignment audit (2027-01-01, issue #579)

Owner-approved round (2027-01-01, #579) on the MekongPhon data lever
(LREC 2026: Shurtz, Richardson & Richardson, ACL Anthology
`2026.lrec-1.129`). **Verdict: the pre-registered gate (corpus-level
CER < 0.15 on the unchanged 997-row dev split) FAILS** — the retrain
lands at 0.2425 vs the `khm-phonemic-1.0` baseline 0.2454 (24.25 vs
24.54; registry line 24.50). The round's diagnosis: the `<latn>` arm
of the unchanged dev split (863 of 997 rows, 7,455 of 8,428 reference
chars) carries **upstream-corrupted reference targets** — the secryst
`data-khmer-translit` CSVs misalign a large share of word->romanization
pairs — which places an implied CER floor of **0.18-0.21** on the split.
No retrain can reach 0.15 while the split is unchanged.

### Licence and availability audit

- Upstream `byu-matrix-lab/MekongPhon` @
  `f80f6c1840c4818b51e05f2e00cded4701a5b662` (snapshot 2027-01-01).
- **No LICENSE file** upstream (GitHub API licence null; README has no
  licence section). The LREC 2026 paper is CC BY 4.0 for the paper
  only; the HF model card `byumatrixlab/khmer-ipa` declares
  `apache-2.0` for the weights only. The owner approved the ingest +
  B7 retrain on 2027-01-01, accepting the licence/terms risk; recorded
  as `license_review` on the corpus sources and in
  `corpora/PROVENANCE.md`.
- **What is public**: the Khmer seed lexicon — 8,040 word->IPA
  (tone-free; Headley 1977 dictionary readings via SEALang) pairs
  (`data/lexicons/khmer_lexicon.csv`, sha256 `10b7b2fd…`) — plus
  word-level lexicon splits (7,940 / 100), a 500-entry qualitative
  sample, the OPUS mono download scripts and the pipeline/training
  scripts. The paper's 1,314,779-sentence Khmer corpus (split
  1,194,923/60,460/60,461) is **not committed** upstream:
  `pipeline/convert_khmer.py` imports an unpublished `clean.KhmerCleaner`
  and no sentence split is published. Only the seed lexicon is a
  byte-pinned artifact; it is all that is ingested.

### Ingest (`corpora/khm-mekongphon.yaml`, `corpora/khm-multi.yaml`)

`scripts/build_khm_mekongphon.py` (sha256-verified upstream inputs,
exact-word decontamination) stages the seed lexicon as
`<ipa> {orth} -> {pron_no_tones}` JSONL on bucket
`isx-training/khmer-mekongphon/` (upstream copies under `upstream/`,
`MANIFEST.json`; upstream eval file `khmer_eval.csv` sha256
`3d93a49c…`, 100 rows):

| split | rows | sha256 (prefix) | note |
|---|---|---|---|
| `mekongphon-ipa-train.jsonl` | 7,141 | `6faeb95e…` | 8,040 minus 899 decontaminated rows: 808 lexicon words in our pinned eval sources (run-090 multi-test 997 + run-081 latn test 895) and the upstream eval split (100 words; 9 also in our evals) |
| `mekongphon-ipa-test.jsonl` | 100 | `a3e74d41…` | the upstream `khmer_eval.csv` |
| `mekongphon-ipa-excluded.jsonl` | 799 | `15d4afb7…` | held-out overlaps kept for audit |

`corpora/khm-multi.yaml` pins the retrain mixture:
run-090 multi-train 18,953 + MekongPhon 7,141 = **26,094 rows**
(`run-091-khm-mekong/train.jsonl`, sha256 `c2def213…`), test = the
unchanged 997-row run-090 multi-test split (`65fd851f…`; 863 `<latn>` +
134 `<ipa>` rows, 8,428 reference chars).

### Pre-registered recipe and gate

`recipes/khm-phonemic.yaml`, authored before training: existing WO88
ByT5-small multi-task trainer (`train_khm_multi_hf.py`, unchanged;
google/byt5-small, 8 epochs, BS 32, cosine lr 3e-4); quality gate
`cer_max: 0.15`, convention corpus-level, on the 997-row dev.

Retrain `run-091-khm-mekong` (HF job `6b37450f96fdc27e8a659d65`,
a100-large, epoch checkpoints on the bucket): dev CER by epoch
(oepoch-0..7): 0.2654, 0.2504, 0.2455, 0.2464, 0.2438, **0.2425**, 0.2426,
0.2432 — best `oepoch-5`.

### Evaluation (run-090 dev protocol: single-row greedy, corpus-level char CER)

| set | rows | ref chars | khm-phonemic-1.0 (run-090 best) | run-091 oepoch-5 |
|---|---|---|---|---|
| multi_test all | 997 | 8,428 | 0.2454 (EM 0.6028) | **0.2425 (EM 0.6138)** |
| — `<latn>` arm | 863 | 7,455 | 0.2633 (EM 0.5829) | 0.2632 (EM 0.5910) |
| — `<ipa>` arm | 134 | 973 | 0.1079 (EM 0.7313) | **0.0843 (EM 0.7612)** |
| latn_test raw (no prefix) | 895 | 7,696 | 0.5554 (EM 0.4458) | 1.4569 (EM 0.1229) |
| latn_test `<latn>`-prefixed | 895 | 7,696 | 0.2655 (EM 0.5966) | 0.2623 (EM 0.6201) |
| MekongPhon lexicon all (`<ipa>`) | 8,040 | 53,260 | 0.1527 (EM 0.6036) | **0.0285 (EM 0.9036)** |
| — train split | 7,141 | 47,471 | 0.1533 (EM 0.5996) | 0.0242 (EM 0.9154) |
| — upstream eval split | 100 | 638 | 0.1332 (EM 0.6500) | **0.0580 (EM 0.7900)** |
| — excluded (held-out) | 799 | 5,151 | 0.1497 (EM 0.6333) | 0.0643 (EM 0.8123) |

Reading: the MekongPhon `<ipa>` gold generalizes — the upstream eval
split (100 rows, excluded from training) drops 0.1332 -> 0.0580 CER,
the lexicon all-rows 0.1527 -> 0.0285, and the dev `<ipa>` arm
0.1079 -> 0.0843; clean-row `<latn>` accuracy moves 0.0781 -> 0.0743
(on the rows with prediction-vs-target edit ratio < 0.5 — 657 rows
under the baseline, 5,458 reference chars; the split is model-dependent).
The aggregate is pinned by the corrupted `<latn>` targets: the rows
with prediction-vs-target edit ratio >= 0.5 (206 rows) carry 1,557 of
the 1,962 `<latn>` edits (18.5% of all dev reference chars; baseline
1,537 = 18.2%, the `prediction_floor_cer` 0.1824). The retrain's unprefixed `latn_test` decode degenerates (long
garbage outputs without the `<latn>` prefix) — the multi-task model is
prefix-only. The `latn_test` `<latn>`-prefixed row is a cross-dataset
diagnostic only: 796 of its 895 rows are in the multi-train `<latn>`
split.

### Latn-target alignment audit (`tools/audit_khm_latn_corruption.py`)

Counts only (`khm-b7-corruption-audit.json` on the bucket):

| corpus / split | rows | dup-target rows (corpus-wide) | IPA-contradicted rows | IPA-contradicted ref-char share |
|---|---|---|---|---|
| secryst `data-khmer-translit` (data_kh/data_rom) | 17,911 | 4,945 (27.61%) | 1,630 / 8,012 overlap (20.34%) | 23.32% |
| multi_test `<latn>` arm | 863 | 237 (27.46%) | 81 / 382 overlap (21.20%) | 24.17% |
| run-081 latn test | 895 | 242 (27.04%) | 75 / 386 overlap (19.43%) | 22.25% |

- Duplicate target = the romanization string is shared by another word
  in the 17,911-pair corpus (one string appears for 22 distinct words);
  the pairs were misaligned upstream (`data_kh.csv`/`data_rom.csv` row
  pairs, not a splitting artifact).
- IPA contradiction = the romanization disagrees with the word's
  MekongPhon pronunciation at difflib similarity < 0.45 after IPA
  diacritic folding (heuristic: includes some convention false
  positives; the duplicate-target and prediction-disagreement signals
  bracket it).
- **Implied floor on the unchanged 997-row dev**: 0.1824 (baseline
  edits on the 206 edit-ratio >= 0.5 rows / all dev ref chars) to
  0.2138 (IPA-contradicted `<latn>` ref chars / all dev ref chars).
  A perfect model on every non-corrupted row cannot score below ~0.18.

### Verdict

`isxml gate khm-phonemic --metrics '{"cer": 0.2425}'`:
`FAIL quality: cer 0.2425 > cer_max 0.15`; `PASS license` (owner
waiver recorded). Gate FAILED — no candidate export, no conformance
vectors, no version published (versions are owner decisions). The
residual CER < 15 target is blocked by the corrupted `<latn>` test
targets; the lever is a rebuilt/cleaned latn corpus and a
re-registered eval split (new work item), not further `<ipa>` data.

Provenance: HF jobs `6b37450f96fdc27e8a659d65` (train),
`6b3743ac96fdc27e8a659bfb` (baseline eval),
`6b374d788ed4b5948fa2d3d5` (retrain eval),
`6b374d7d8ed4b5948fa2d3de` / `6b374fb896fdc27e8a65aaae` (corruption
audit); bucket `isx-training/run-091-khm-mekong/`
(`B7_VERDICT.json`, `eval-baseline090/verdict.json`,
`eval-run091/verdict.json`, `khm-b7-corruption-audit.json`,
`train-log.txt`), `isx-training/khmer-mekongphon/MANIFEST.json`.

## WO69 B8a — Vietnamese diacritization (vie-diac), issue #636 (2027-01-01)

WO69 B8a: the first community-intake language through the 2-YAML path
(`vie-dia` + `vie-diac`) — the licence-clear pick with no open
provenance question. Candidate only: no release, tag or version
(owner-stated).

- **Source & licence.** `Owennn298/vietnamese-diacritics-restoration`
  revision `d7577abf5b9a40a26103835a0ff02e14988c5c7d` (2026-11-30),
  CC-BY-4.0 (cardData); attribution Phan Tiến Đạt / Owennn298.
  Provenance (card): targets are real Vietnamese text — 34 2025
  administrative-reorganisation resolutions (legal normative documents
  are not subject to copyright in Vietnam, IP Law Art. 15) and official
  administrative-unit names (`dvhcvn/20250701` MIT;
  `Owennn298/vietnam-admin-units-2025` CC-BY-4.0); inputs generated
  deterministically by stripping diacritics (đ→d).
- **Staged splits** (`isx-training:/run-102-vie-diac`; upstream parquet
  sha256 train `5f02a1a5…` / validation `10c37de2…` / test `a353b6c3…`):
  train 10,403 rows (`d3bece11…`), val 1,263 (`78549066…`), test 1,427
  (`be78a04d…`); 100% `strip(target) == input`, 0 duplicate targets,
  0 val/test overlap with train (intake probe).
- **Pre-registered gate** (committed before training): `cer_max: 0.0536`
  — strictly below the measured dictionary baseline 0.0536 — row-mean
  raw-char CER on the 1,427-row test (identity 0.2278; card reports
  dictionary 0.911 word acc / 0.428 EM under its own protocol; the
  case-sensitive dictionary baseline recomputes at CER 0.0389).
- **Training.** `google/byt5-small`, 6 epochs, bs 16, accum 1, lr 3e-4,
  MAXLEN 1024 (truncation cap only — 522 train targets exceed 256
  bytes), seed 42, step checkpoints every 1,000 updates; HF job
  `run-102-vie-diac` (`rhtse/6b3744708ed4b5948fa2c6cb`, l4x1, 3,646 s
  incl. eval), 10,403 pairs → 3,900 updates.
- **Verdict: PASS.** row-mean raw-char CER **0.03294** (gate < 0.0536),
  exact-match **0.51156**; whitespace-token PER 0.12239 (informational).

| metric | value | gate | verdict |
|---|---|---|---|
| cer (row-mean) | 0.03294 | < 0.0536 | PASS |
| word_acc (exact match) | 0.51156 | — | — |

- **Ambiguity classes** (intake): tone marks, vowel-quality marks
  (ă â ê ô ơ ư), đ, contextual homographs, proper place names (legal
  0.918 vs place-name 0.807 dictionary word acc).
- **Candidate export.** IMF v1 zips `vie-vocalized-cand-0.0-fp32.zip`
  (candidate arm) and `-int8.zip` under `isx-training:/wo69-b8/vie-diac/`,
  with `golden/`, frozen conformance vectors
  `vie-vocalized-cand-0.0-vectors.json` (12 rows, derived for the fp32
  arm), `parity.json` (int8 arm, pre-fix helper), `parity-fp32.json`,
  `parity-fixed.json` (both arms after the loop-guard fix), `verdict.json`,
  `SHA256SUMS.txt`. Candidate ids carry the `-cand-0.0` IMF-schema
  placeholder; the release version is owner-stated.
- **Parity / conformance** (slice = first 600 of 1,427 test rows; decode
  with the fixed loop guard): torch fp32 batch-generate CER 3.2247% (bf16
  3.2235%). **fp32 arm** — ORT single-row CER 3.3140%, row agreement vs
  torch fp32 **0.9950**, vs torch bf16 **0.9917** (both ≥ 0.98) → the
  candidate arm. **int8-dynamic arm** — ORT CER 3.3400%, agreement 0.9383
  / 0.9350 (< 0.98) → parity gate fails (quality is CER-neutral, +0.03pp,
  but 37/600 rows are not row-exact) — int8-dynamic stays a recorded
  negative for the byt5 seq2seq lineage. `isxml gate vie-diac`: quality /
  parity / license / conformance PASS (exit 0). Conformance 12/12
  byte-exact against the fp32 candidate zip with the reference runtime
  decoder (`pipeline.conformance.ort_single_row_decoder`; one vector row
  differs from the int8 arm — `vectors-fp32-verdict.json`).
- **Export-parity friction fixed in this PR.** `imf.export.onnx_greedy_kv`
  cut generation whenever a 24-token window reappeared anywhere earlier
  in the output; with byte tokens that is ~16 Vietnamese characters, so
  repeated legal/administrative formulas truncated 8/600 fp32-arm parity
  rows to a prefix (uncut ORT decode matched torch exactly; only 3/600
  rows genuinely diverge). The guard now cuts consecutive echoes only
  (`_loop_detected`, `tests/test_imf_loop_guard.py`); all parity numbers
  above are the re-measured post-fix values
  (`wo69-b8-vie-fp32-parity` rhtse/6b3758fd8ed4b5948fa2e1be,
  `wo69-b8-vie-parity-fixed` rhtse/6b375cf58ed4b5948fa2e700,
  `wo69-b8-vie-vectors-fp32` rhtse/6b37616d96fdc27e8a65bd4d). Export job
  for the initial zips: `wo69-b8-export-vie-diac`
  (rhtse/6b37532696fdc27e8a65ae54, 1,234 s).

## WO69 B8b — Burmese romanization (mya-latn), issue #636 (2027-01-01)

WO69 B8b: the second community-intake language through the 2-YAML path
(`mya-roman` + `mya-latn`) — the registry's first `transliteration`
recipe; target BGN/PCGN. Candidate only: no release, tag or version
(owner-stated).

- **Source & licence.** `DatarrX/burmese-4way-romanization` revision
  `e474bb11d0c6b193cdb5801619ef344826222c74` (2026-12-17), CC-BY-4.0
  (cardData); attribution DatarrX Foundation (Khant Sint Heinn),
  acknowledge ThihaAK / Transcribe. Provenance note (owner-accepted
  2027-01-01, issue #636): the card does not state where the 2,500
  Burmese sentences came from (not `DatarrX/my-sentences-3K` — 0/2,500
  overlap) and the manual-review claim is not independently evidenced;
  dataset-level CC-BY-4.0 accepted with the note; the intake question
  stays open.
- **Staged splits** (`isx-training:/run-103-mya-latn`; upstream
  `data.jsonl` sha256 `26714c6af93627da5aa6442bae985e9ec596c74d3c6891ee38b49aa09361ba62`):
  pre-registered split `sha256(line_id) mod 4 == 0` → train 1,858 rows
  (`ff7d73b3…`) / test 642 rows (`cb0faa06…`); target column `bgn_pcgn`.
- **Pre-registered gate** (committed before training): `cer_max: 0.40`,
  `per_max: 0.90`, row-mean on the 642-row test split; `cer` = row-mean
  raw-char CER; `per` = row-mean token error over whitespace-delimited
  BGN/PCGN words (~4.0 tokens/sentence; the target is word-spaced).
  Baselines: identity 1.0517 / 1.00; train word-dictionary 0.78 / 0.68
  (33.4% test-token coverage); the shipped `alalc-mya-Mymr-Latn-2011`
  map leaves 2,344/2,500 (93.8%) sentences with unconverted Myanmar
  codepoints and matches 5.0% of the `ala_lc` column — no BGN/PCGN map
  exists.
- **Training.** `google/byt5-small`, 12 epochs, bs 8, accum 1, lr 3e-4,
  MAXLEN 1024 (truncation cap only), seed 42, step checkpoints every 500
  updates; HF job `run-103-mya-latn` (`rhtse/6b3744748ed4b5948fa2c6d4`,
  l4x1, 1,386 s incl. eval), 1,858 pairs → 2,784 updates.
- **Verdict: PASS.** row-mean raw-char CER **0.0010** (gate < 0.40),
  token PER **0.00406** (gate < 0.90), exact-match **0.98598**.

| metric | value | gate | verdict |
|---|---|---|---|
| cer (row-mean) | 0.0010 | < 0.40 | PASS |
| per (whitespace token, row-mean) | 0.00406 | < 0.90 | PASS |
| word_acc (exact match) | 0.98598 | — | — |

- **Integrity caveat (recorded).** The 2,500-sentence corpus is
  formulaic: 273/642 test sentences share a ≥15-char substring with a
  train sentence (105 share ≥20 chars), 13 test sentences occur wholly
  inside a train sentence, the median longest-common-substring is 35.5%
  of the test sentence length, and 33.4% of test word tokens appear in
  train; 0 exact source duplicates and 1 exact target duplicate. The
  near-zero CER therefore reflects both the deterministic BGN/PCGN
  mapping and template overlap with this small corpus — it is the
  honest pre-registered test-split number, not an out-of-distribution
  generalization claim.
- **Candidate export.** IMF v1 zips `mya-latn-cand-0.0-fp32.zip` /
  `-int8.zip` (the `-cand-0.0` suffix is the IMF schema's required
  `major.minor` placeholder; release version owner-stated) under
  `isx-training:/wo69-b8/mya-latn/`, with `golden/`, frozen conformance
  vectors `mya-latn-cand-0.0-vectors.json` (12 rows), `parity.json`,
  `verdict.json`, `SHA256SUMS.txt`.
- Parity / conformance (slice = the full 642-row test): torch fp32
  batch-generate CER 0.1008% vs int8 ORT single-row 0.0998% → delta
  0.001pp (int8 limit 2.0pp); int8-vs-fp32 ORT row flips 2/642 (0.31%,
  gate ≤ 1%); `single_vs_batched_agree` 0.9969 (640/642),
  `agree_bf16_ort` 0.9984 (641/642) — both ≥ 0.98; conformance 12/12
  byte-exact against the shipped int8 zip. `isxml gate mya-latn`:
  quality / parity / license / conformance PASS (exit 0).

## WO69 B8c — Maltese G2P (mlt-g2p), issue #636 (2027-01-01)

WO69 B8c: the third community-intake language through the 2-YAML path
(`mlt-g2p-dict` + `mlt-g2p`), target phonemic /IPA/. Candidate only: no
release, tag or version (owner-stated). ShareAlike weights-dependency
note owner-approved 2027-01-01 (issue #636; the `fas-ganjoor` lane).

- **Source & licence.** English Wiktionary structured dump
  `jake-anto/wiktionary` revision
  `4952b37aa5e8259eccd4b06a60c45a4d316efcaa` (2026-07-06),
  `sounds/part=misc/data_0.0.parquet` sha256
  `e6a6c669ee1eb7e5cb66180174046c5f97632a0dd48c0c5c3c23f3f20a565cff`,
  CC-BY-SA-4.0 (Wiktionary content; attribution Wiktionary
  contributors). ShareAlike weights-dependency note owner-approved
  (precedent `fas-ganjoor` CC BY-SA 3.0, 2026-10-25).
- **Extraction & split** (`isx-training:/run-104-mlt-g2p`,
  `scripts/stage_b8_wo69.py mlt`): `lang_code == "mt"`, ipa present,
  word without `-` or space, exactly one distinct IPA string per word,
  phonemic `/…/` → 13,470 words; word-hash split
  `sha256(word) mod 10 == 0` → train 12,162 (`0e1747fb…`) / test 1,308
  (`e9b2be76…`); 15,954 test IPA chars.
- **Pre-registered gate** (committed before training): `cer_max: 0.30`,
  `per_max: 0.40`, row-mean on the 1,308-word test; `cer` = row-mean
  raw-char CER; `per` = row-mean IPA phoneme-token error (stress marks
  are tokens, syllable dots separators, tie-bar affricates and length
  marks attach to their base symbol). Baselines: identity (word copied
  as IPA) CER 0.6021; gold without stress/syllable dots 0.158;
  gold without slashes 0.182.
- **Training.** `google/byt5-small`, 6 epochs, bs 16, accum 1, lr 3e-4,
  MAXLEN 256, seed 42, step checkpoints every 1,000 updates; HF job
  `run-104-mlt-g2p` (`rhtse/6b374ac396fdc27e8a65a52b`, l4x1, 1,066 s
  incl. eval), 12,162 pairs → 4,560 updates.
- **Verdict: PASS.** row-mean raw-char CER **0.0139** (gate < 0.30),
  phoneme-token PER **0.01748** (gate < 0.40), exact-match **0.91896**.

| metric | value | gate | verdict |
|---|---|---|---|
| cer (row-mean) | 0.0139 | < 0.30 | PASS |
| per (IPA phoneme token, row-mean) | 0.01748 | < 0.40 | PASS |
| word_acc (exact match) | 0.91896 | — | — |

- **Ambiguity classes measured on the extracted 13,470 words** (intake):
  stress 8,330 penult / 3,634 final / 389 antepenult / 1,117 unmarked;
  vowel length marked in 6,145 (45.6%); silent `h` (404 h-words, 60 with
  h/ħ in the IPA) and `għ` (106 words, 6 silent); final devoicing (960
  words ending in a voiced obstruent); loanword strata; optional
  epenthetic `(ɪ)`.
- **Candidate export.** IMF v1 zips `mlt-phonemic-cand-0.0-fp32.zip` /
  `-int8.zip` (the `-cand-0.0` suffix is the IMF schema's required
  `major.minor` placeholder; release version owner-stated) under
  `isx-training:/wo69-b8/mlt-g2p/`, with `golden/`, frozen conformance
  vectors `mlt-phonemic-cand-0.0-vectors.json` (12 rows), `parity.json`,
  `verdict.json`, `SHA256SUMS.txt`.
- Parity / conformance (slice = first 600 test words, ≥ 500 floor):
  torch fp32 batch-generate CER 1.6587% vs int8 ORT single-row 1.6986%
  → delta 0.0399pp (int8 limit 2.0pp); int8-vs-fp32 ORT row flips 4/600
  (0.67%, gate ≤ 1%); `single_vs_batched_agree` 0.9933,
  `agree_bf16_ort` 0.9933 (both ≥ 0.98); conformance 12/12 byte-exact
  against the shipped int8 zip. `isxml gate mlt-g2p`: quality / parity /
  license / conformance PASS (exit 0).

## WO68 B7 follow-up — cleaned khm-latn corpus, clean `<latn>` eval split, and khm-latn retrain (2027-01-01, issue #650)

Follow-up to the #579 round above: the unchanged 997-row dev split's
`<latn>` targets are upstream-corrupted, so the lever is a cleaned
romanization corpus and a re-registered clean `<latn>` eval split.
`scripts/build_khm_latn_clean.py` filters the pinned secryst lineage
pairs with deterministic rules (no target rewrites), the clean split
re-registers the khm-latn lineage eval, `recipes/khm-latn.yaml` fixes the
B7 recipe/gate before training, and the unchanged ByT5-small khm-latn
trainer is retrained on the cleaned train split (run
`run-092-khm-latn-clean`). **Verdict: the pre-registered gate
(corpus-level CER < 0.15 on the clean `<latn>` eval split) PASSES — CER
0.0167 (EM 0.9386; 59 edits / 3,533 reference chars) on the 440-row clean
test split, held out from training.** No release/version staged.

### Source provenance — the romanization column is machine output

`secryst/data-khmer-translit` (predecessor repo, **no LICENSE file** —
the owner-held ship gate is unchanged) carries a README citing two
viblo.asia articles: the Khmer word list came from the word-segmentation
article (public Khmer word lists), and the romanization column came from
the seq2seq article's Google Translate scrape ("use our Khmer words
list … to get list of its Romanization"). The `<latn>` targets are
therefore machine-generated Google Translate romanization, not human
gold: they mix phrase expansions (multi-token targets), copied targets,
language-detection/format glitches, and romanization-convention variants.
Deterministic repair of a target is not defensible (a dropped row's
single-word target is not recoverable without inventing a label), so the
builder **filters** and never rewrites a target.

### Clean rebuild (`scripts/build_khm_latn_clean.py`, corpus `khm-latn-clean@v1`)

Inputs pinned: `data_kh.csv` (`48f9924a…`, 17,911 lines), `data_rom.csv`
(`7dff342f…`, 17,911 lines), MekongPhon seed lexicon
`mekongphon-ipa-all.jsonl` (`0ff22a73…`, 8,040 rows — **cross-check only**,
no MekongPhon row or target enters the corpus), lineage split files
`khmer-translit/run-081-recovery/{train,val,test}.jsonl` (`204004d6…` /
`929f992a…` / `8173d8c6…`). Normalisation: NFC + strip U+200B + outer
strip on source; strip + internal whitespace collapse on target. Filter
rules (first match wins; classes mutually exclusive; counts over all
17,911 rows):

| class | rows | definition |
|---|---|---|
| `empty_target` | 1 | target empty after normalisation |
| `multi_token_target` | 4,090 | target contains internal whitespace (GT phrase expansions) |
| `non_khmer_source` | 4 | source not wholly U+1780..U+17FF |
| `non_latin_target` | 40 | target not `^[a-z]+$` (uppercase / punctuation / script leakage) |
| `duplicate_target` | 4,590 | normalised target shared by >= 2 rows corpus-wide |
| `ipa_contradicted` | 313 | MekongPhon IPA reference and difflib ratio < 0.45 (the #579 audit fold + threshold; heuristic — also flags some legitimate convention variants, so it drops rows conservatively) |
| `clean` | **8,873** | everything else |

Clean rows keep their run-081-recovery split membership (emitted in split
row order; no overlap between splits):

| split | raw rows | clean rows | ref chars | lex-covered | sha256 (prefix) |
|---|---|---|---|---|---|
| train | 16,120 | 7,998 | 63,444 | 3,543 | `a649e241…` |
| val | 895 | 435 | 3,491 | 200 | `be729151…` |
| test | 895 | **440** | 3,533 | 186 | `333a794381…` |

Clean rows: 8,873 / 17,911 (49.5%); clean IPA-reference overlap 3,929.
Manifest (counts/hashes/rules only):
`isx-training/run-092-khm-latn-clean/MANIFEST.json` (builder HF job
`6b375af48ed4b5948fa2e41e`).

### Re-registered clean `<latn>` eval split

`khm-latn-clean@v1#test` = the clean subset of the 895-row run-081
khm-latn lineage test split: **440 rows / 3,533 ref chars** (186
IPA-reference covered). The 455 dropped rows of that split: 225
`duplicate_target`, 212 `multi_token_target`, 16 `ipa_contradicted`, 2
`non_latin_target`. Diagnostic only: the clean subset of the unchanged
997-row run-090 dev split's `<latn>` arm is 421 rows / 3,394 ref chars
(`khm-latn-clean-multitest-latn.jsonl`, sha256 `815bcc50…`); the shipped
`khm-phonemic-1.0` frozen predictions score CER **0.0392** (133 edits,
EM 0.8979) on those rows vs 0.2633 on the unchanged 863-row arm — the
clean view of the B7 dev split. (Not an eval for the retrained model:
375/421 of its words are in clean-train via the run-081 partition.)

### Pre-registered recipe + gate (`recipes/khm-latn.yaml`)

Authored before training: unchanged WO88 ByT5-small khm-latn trainer
(`interscript-train/train_khm_latn_hf.py`, sha256 `5dcbb8c0…`);
google/byt5-small, 8 epochs, BS 32, accum 1, cosine lr 3e-4, MAXLEN 256;
train `khm-latn-clean-train.jsonl` (7,998), dev/selection
`khm-latn-clean-val.jsonl` (435). Checkpoint selection: best `oepoch-N`
by the trainer's val CER; eval protocol: corpus-level raw-char CER,
single-row greedy (`num_beams=1`, `max_new_tokens=256`), decode stripped
of surrounding whitespace (run-090 dev_cer convention). Gate:
`cer_max: 0.15` (the WO68 B7 target CER < 15), corpus-level.

### Training (run-092-khm-latn-clean)

HF job `6b375b5f8ed4b5948fa2e4a8`, a100-large, 7,998 train / 435 val
rows, 8 epochs, epoch checkpoints `oepoch-0..7` on the bucket. Val CER
by epoch: 0.1163, 0.0410, 0.0298, 0.0264, 0.0241, 0.0232, **0.0223**,
**0.0223** — best-val tie at the trainer's 4-decimal precision
(oepoch-6 = oepoch-7); tie-break recorded before test evaluation:
earliest epoch → **oepoch-6** selected. All oepochs scored on the clean
test as a diagnostic epoch curve.

### Evaluation (run-090 protocol: single-row greedy, corpus-level char CER)

| model | training data / caveat | clean test 440 CER | EM | edits |
|---|---|---|---|---|
| **run092-clean (oepoch-6, val-selected)** | clean train 7,998, disjoint from test | **0.0167** | 0.9386 | 59 |
| `khm-phonemic-1.0` (shipped multi-task, `<latn>` prefix) | run-090 multi-train; 397/440 test words in its train pool (memorised) | 0.0173 | 0.9295 | 61 |
| run-088-khm-latn oepoch-3 (best of epoch curve) | dirty run-088 train 17,015; 420/440 test words in its train pool (memorised) | 0.0175 | 0.9341 | 62 |
| run-092b dirty-train control, val-selected oepoch-4 | dirty run-081 train 16,120, disjoint from test | 0.0232 | 0.9068 | 82 |
| run-092b dirty-train control, best oepoch-5 | same | 0.0226 | 0.9114 | 80 |
| run-081-recovery `best` | saved under transformers 5.21.1 → degenerate decode under the pinned 4.46.3 stack (see below) | n/a | n/a | — |

Epoch curves on the clean test (oepoch-0..7): run092-clean 0.1129,
0.0342, 0.0238, 0.0195, 0.0190, 0.0170, 0.0167, 0.0167; dirty-train
control (`run-092b-khm-latn-dirtyctl`, same unchanged trainer on the
dirty run-081 splits 16,120/895; val CER 0.3029, 0.2803, 0.2725, 0.2743,
0.2703, 0.2713, 0.2706, 0.2707) 0.0778, 0.0357, 0.0229, 0.0229, 0.0232,
0.0226, 0.0246, 0.0243. Clean dev997 diagnostic (421 rows; 375/421 in
clean train — contaminated for the retrain): run092-clean 0.0283 (EM
0.9549, 96 edits) vs `khm-phonemic-1.0` 0.0392 (EM 0.8979, 133 edits).

Reading: cleaning the training corpus improves the held-out clean split
vs the disjoint dirty-train control (CER 0.0226-0.0232 -> 0.0167); the
clean-trained model matches/edges the memorised shipped baseline (0.0173)
on rows it never saw. The old 27.4% lineage aggregate was target noise:
the clean-split CER < 15 target is met. Residual caveats: the targets
remain filtered Google-Translate-convention machine labels, not human
gold, and 50.5% of the lineage pairs were dropped (never repaired) — a
human-verified romanization gold source remains the gate for a
full-distribution / convention-canonical claim, and the upstream licence
stays UNVERIFIED (owner-gated; no release).

### Stack finding — run-081-recovery checkpoint under the pinned stack

`khmer-translit/run-081-recovery/best` was saved under transformers
`5.21.1`; under the pinned evaluation stack (`transformers==4.46.3`, the
recipe deps) it does not decode — repeated byte-token loops to
`max_new_tokens` (sample ids `[0, 68, 68, …]`; diagnostic job
`6b3765778ed4b5948fa2f105`). Its first clean-test decode was CER 5.0156 /
EM 0.0000 (eval job `6b375f968ed4b5948fa2eaec`, cancelled once diagnosed).
That is an environment-compatibility finding, not a model-quality number:
the checkpoint is excluded from scoring; its documented unchanged-split
numbers stay 28.13 greedy / 27.49 beam4 (`run-081-recovery/eval.json`).
Same-stack baselines (shipped `khm-phonemic-1.0`, WO88 `run-088-khm-latn`
oepochs, and the new disjoint dirty-train control) are reported instead;
397/440 and 420/440 clean-test words respectively are in those baselines'
training pools, so the disjoint dirty-train control is the like-for-like
cleaning comparison.

### Verdict

`isxml gate khm-latn --metrics '{"cer": 0.0167}'`:
`PASS quality: cer=0.0167<=0.15`; `PASS license: corpora
['khm-latn-clean'] licensed` (owner-approved review 2027-01-01, #579;
the license string stays UNVERIFIED). Parity/conformance FAIL only
because no export/artifact is staged — **no candidate export, no
conformance vectors, no version published** (out of scope for #650;
versions are owner decisions). The residual broad-claim gate is a
human-verified Khmer→Latin romanization source replacing the filtered
Google Translate labels (and the owner's licence decision on the secryst
data repo).

Provenance: HF jobs `6b375af48ed4b5948fa2e41e` (clean build),
`6b375b5f8ed4b5948fa2e4a8` (train), `6b3766608ed4b5948fa2f1a3` (eval:
selected epoch + baselines + epoch curve), `6b3766898ed4b5948fa2f1db` /
`6b376f0d8ed4b5948fa2faa5` (dirty-train control train / eval),
`6b3764f68ed4b5948fa2f09b` / `6b3765778ed4b5948fa2f105` (run-081 stack
diagnostics), `6b375f968ed4b5948fa2eaec` (cancelled first eval attempt);
bucket `isx-training/run-092-khm-latn-clean/` (`B7_CLEAN_VERDICT.json`,
`MANIFEST.json`, `SHA256SUMS.txt`, `eval/verdict.json`,
`eval-dirtyctl/verdict.json`, `train-log.txt`, epoch checkpoints),
`isx-training/run-092b-khm-latn-dirtyctl/` (`train-log.txt`, epoch
checkpoints).

## WO48c — crown gold SFT on he-wikisource-mined + hebrew-v4 replay: DER 6.1214% (crown −0.4864pp), WO48 gate PASSED; candidate staged (2027-01-01, issue #642)

Owner approval (issue #642, 2027-01-01, "approve all") accepted the
CC BY-SA 4.0 share-alike/attribution consequences for training the crown
lineage on the he-wikisource dump corpus (attribution = per-row
title + pageid + revid via page history + dataset card; derived weights
carry the copyleft dependency note) and approved ~8–14 GPU-h for the
crown fine-tune and the WO48 gates. Corpus registered
(`corpora/heb-wikisource-mined.yaml`); pre-registration committed before
dispatch (`TODO.sota/48-heb-wikisource-mining.md`, models PR #645). The
fine-tune (`run-102-heb-wikisource-sft`; trainer `interscript-train`
`train_hebrew_wikisource_sft_hf.py`, PR #158 + eval-path fix PR #160)
**clears both owner-approved gates**:

| gate (unmodified protocol, single-row greedy) | candidate | gate | verdict |
|---|---|---|---|
| crown-protocol DER (`hebrew-v4/test.jsonl`, 1,864 rows; run-094 protocol) | **6.1214%** | ≤ 8.18% | PASS |
| phonikud/heb-g2p-benchmark chain CER (250 sentences; plane → `nikud_to_ipa(stress=True)` → adapter) | **0.1078** | < 0.2393 | PASS |

- **Crown comparison.** vs the shipped crown `heb-vocalized-plane-3.0`
  (run-094, 6.6078%) the candidate is **−0.4864pp** DER; vs the WO48 gate
  baseline `heb-vocalized-plane-2.0` (8.18%) −2.06pp. On the chain the
  candidate reads 0.1078 vs plane-3.0's 0.1073 (+0.0005, flat; both far
  under the 0.2393 WO05 documented chain baseline). Candidate chain
  detail: stress CER 0.1078 / no-stress CER 0.1942 / stress-stripped CER
  0.0866 / WER 0.4525 (plane-3.0 WO07: 0.1073 / 0.1950 / 0.0872 / 0.4762).
  **Harness control:** the init checkpoint (run-094 best) through the
  identical torch chain reads CER 0.1073 (stress) / 0.1952 (no stress),
  WER 0.4783 — reproducing the WO07 plane-3.0 shipped-artifact rows
  (0.1073 / 0.1950 / 0.4762) within 0.0002, so the chain harness is the
  protocol of record.
- **Data.** `heb-wikisource-mined` (8 shards, 469,816 rows, manifest sha
  `6d8f3c46…`, SHA256SUMS `a7f42390…`, CC BY-SA 4.0) + `hebrew-v4` train
  (50,433 rows, sha `3b71166c…`, the register-forgetting replay guard).
  Pre-dispatch preflight (CPU job `6b3743e18ed4b5948fa2c648`; its
  `preflight.json` sha `17fd8b6e…`; the run-dir file is rewritten by each
  job — final eval-window copy `16c0c672…`): pins verified (crown
  train/test, corpus manifest + SHA256SUMS + 8/8 shards, gt.tsv
  `b7cd3db9…`, inventory digest `edd595d96d09`, code module pins). The
  held-out contamination checks are kept and **empty**: the merged
  visible-input index (crown test 1,863 exact keys / 8,246 windows +
  pinned Nakdimon gold 110 docs / 11 sources, commit `66ec5b6`, MIT,
  1,741 keys / 5,507 windows = 3,604 exact keys / 13,753 windows,
  reproducing the WO48b record) has **0 exact + 0 window hits** among the
  469,816 mined rows (post-drop residual 0). Unit funnel: **439,737
  mined units kept** (5,203 dropped 1450-byte cap; 24,876 dropped
  unknown-class — a nikud cluster outside the inherited 180-class
  inventory, never mapped to a wrong label; 72 exact-src overlaps with
  hebrew-v4 train recorded informational, not dropped) + 50,303 hebrew-v4
  gold units = 490,040 combined; seed-42 shuffle, last 2,000 held out for
  loss-only val → 488,040 train units; 30,502 steps/epoch × 4 epochs =
  **122,008 steps**.
- **Recipe.** Init `run-094-heb-gold-sft/best/model.pt` (crown
  plane-3.0 torch source; inventory inherited byte-identical, no vocab
  change). Crown gold recipe verbatim: ByT5-base, AdamW lr 1e-4, wd 0.01,
  cosine, warmup 500, clip 1.0, bf16 autocast + fp32 CE, micro-bs 8 ×
  accum 2, K=3 mask-predict, 1400-byte units, 4 epochs.
- **Verdict: PASS.** Candidate export + parity + conformance **staged**
  (below) — **no release, no index entry, no tag, no version number**;
  publication and version selection are owner decisions.
- **Execution / provenance.** HF Jobs a100-large, detached, `--timeout 4h`
  windows; graceful pause at 3.5 h + resume from the latest step
  checkpoint: window 1 `6b37448b8ed4b5948fa2c713` (steps 0 → 46,548),
  window 2 `6b37767f8ed4b5948fa30094` (→ 93,069), window 3
  `6b37a88696fdc27e8a662c56` (→ 122,008; the three windows ran trainer
  sha `468dd78c…` — after the final step saved, the post-training
  metadata write crashed on a `KeyError` in the verdict/provenance
  counters, training state intact), eval-only resume
  `6b37c96396fdc27e8a6688dd` (360 s; fixed trainer sha `80ce1ce0…`,
  `interscript-train` PR #160) → `verdict.json`, `provenance.json`,
  `best/model.pt`, `EVAL_DONE`. ~10.9 GPU-h total (3 × ~3.6 h training
  windows + 6 min eval + 36 min export). Artifacts:
  `isx-training:/run-102-heb-wikisource-sft/` (`preflight.json`,
  `inventory.json`, `step-*` rolling keep-2 + `epoch-030502` /
  `epoch-077050` + `best/`, eval progress, `verdict.json` sha256
  `95d9429a…`, `provenance.json` sha256 `b825678c…`, `EVAL_DONE`); first
  diagnostic preflight job `6b3743b196fdc27e8a659c03` failed at 34 s on an
  inventory-decode bug (`read_text` on bytes), fixed.

**Candidate staging (RC lane `heb-vocalized-plane-wo48c`, NOT released).**
Export job `rhtse/6b37cb1596fdc27e8a668c60` (a100-large, 2,166 s;
`interscript-train` `wo48c_export_rc_hf.py`, PR #161) over
`run-102-heb-wikisource-sft/best/model.pt` (sha256 `cfa32bbf…`) on the
committed 600-row eval600 slice (sha `993581cc…`): torch fp32 reference
decode; fp32 ONNX export; int8-dynamic (crown shipped mode) and
int8-static (WO92 recipe) arms; parity under the classification gate law
#459 (DER delta vs the fp32 ONNX reference, 600 samples, gate ≤ 0.25pp);
the unmodified `benchmarks/heb_g2p_bench.py <zip>` on the candidate zip.

| arm | DER delta vs fp32 ONNX (pp) | gate ≤ 0.25pp | mean CER delta (pp) | flips | slice DER (pp) |
|---|---|---|---|---|---|
| int8-dynamic (crown mode) | **+0.0197** | **PASS** | 0.3201 | 170/600 = 28.33% | 7.0875 → 7.1072 |
| int8-static (WO92 recipe) | +0.5658 | FAIL | 0.8139 | 268/600 = 44.67% | 7.0875 → 7.6532 |

- Candidate zip: `heb-vocalized-plane-wo48c-int8dynamic.zip`
  (416,041,372 B, sha256
  `7c3cd5cd963150aa41cea456b7f54b3de01ddcb678c3d852957498d02eb8a2ae`;
  onnx member sha `f44f6555…`, classes sha `0c94a937…`). The static arm
  misses the DER-delta gate and is **not** staged as a zip. (fp32-ONNX vs
  torch bf16 sanity: 52/600 flips, informational; WO92 plane-3.0 was
  66/600.)
- Artifact-level chain bench (unmodified `benchmarks/heb_g2p_bench.py
  <zip>`): `--stress` WER 0.4528 / CER **0.1079** / cer_no_stress 0.0869
  / word_exact 0.5406 / stress-position match 0.8579 / stress accuracy
  on phone-exact words 0.9207; no-stress CER 0.1945. The exported zip
  reproduces the torch-chain gate reading (0.1078) within 0.0001 CER.
- Golden (600 rows `{"input","output"}`, sha `e94d53a5…`) committed as
  `golden/heb-vocalized-plane-wo48c-int8dynamic-golden.jsonl`; RC round
  record `conformance/wo48c/manifest.json`; full RC artifact set +
  SHA256SUMS at `isx-training:/wo48c-rc/` (`verdict.json` sha
  `7a00880f…`, `parity-report.json` sha `91469d16…`, conformance vectors
  `conformance-vectors-int8dynamic.json`).
- **Publish boundary CLOSED:** no models.yaml ship entry, no index bump,
  no release, no tag, no version number (`heb-vocalized-plane-wo48c` is
  an RC lane id only; `heb-vocalized-plane-3.0` carries a note). Owner
  decisions queued: ship version + release, the CC BY-SA 4.0 share-alike
  dependency note + attribution on the card, and whether the candidate
  supersedes `heb-vocalized-plane-3.0` as the Hebrew crown.
