# WO82 — Thai IPA and IPA+tone layers (the TTS layer)

Status: IN_PROGRESS — tone-accuracy eval (#574), tone/IPA data-supply
audit (counts only), computed-tone rule check, and three-layer tracking
in models.yaml DONE (2026-12-31); licensed IPA+tone data supply remains
an OWNER ASK · Plane B (B6 layers 2–3; layer 1 RTGS shipped in maps#204)

WO56 requires three separately-tracked Thai target layers: RTGS
(toneless, DONE — deterministic .isc encodings), IPA (toneless), and
IPA+tone (TTS). The phoneme layers need a tonal data supply that is not
yet identified.

Goal: `tha-phonemic` eval reporting IPA layer v0 and IPA+tone v0 with
tone accuracy; published PER < 2 on the RTGS layer stands from B6.

Method:
- Data supply (OWNER ASK): Royal Institute dictionary entries carry
  pronunciation + tone; identify the machine-readable source and its
  license (the 28,644-row staged lexicon covers orthographic→phonemic
  without tone marks — audit whether tone is recoverable from it before
  asking for more data). **Audited 2026-12-31 — see below.**
- Learned-IPA fallback for novel tokens: ByT5 arm conditioned per the
  lexicon-first doctrine (hit-rate first-class). Not started (IPA layer
  metric is defined below).
- Tone accuracy metric: consonant-class × syllable-type computed tone
  vs lexicon tone, declared per C2. **Landed 2026-12-31 — see below.**

Acceptance: three layers tracked in models.yaml; IPA+tone v0 shipped
with tone accuracy reported; RTGS layer unchanged.

**WO82 tone-accuracy update (2026-12-31):** the skeleton-aligned tone
metric is implemented (`scripts/eval_thai_tone.py`, issue #574) and
`tha-phonemic-1.0` (`run-080-thai-lex-v6a/oepoch-3`) is measured on
the clean v1 split (3,210 rows, sha `dfd748b7…`, single-row greedy):
PER 0.1929 (6,350/32,923 token errors) and string CER 0.1679 reproduce
the eval of record; tone accuracy **0.9769** over 21,429 aligned
base-token pairs (20,933 exact, 496 tone errors) and **0.9379** over
the 6,050 gold-toned aligned pairs (5,674 exact; 151 missing, 225
wrong; 120 spurious tones on gold-untoned pairs). Scope: gold-tone
reproduction on base tokens that align identically; it excludes tones
on substituted/inserted/deleted base tokens (1,294 of the 7,344 gold
toned tokens), and is not the consonant-class × syllable-type
computed-tone TTS rule check (landed 2026-12-31, see below). Ledger:
`docs/RESULTS.md` (WO82 section); job `6b36110196fdc27e8a630adc`;
verdict at `isx-training:/run-080-thai-tone-eval/verdict-tha-phonemic-1.0.json`.

## Three target layers (definitions; tracked in models.yaml)

| layer | target | eval rows | per-layer metric (C2-declared) | status |
|---|---|---|---|---|
| RTGS | toneless Royal Thai General System of Transcription | deterministic maps#204 rule composite (`bgnpcgn-tha`); no model artifact in models.yaml | none — deterministic encodings; B6 standing target PER < 2 | shipped (maps#204), unchanged |
| IPA | toneless phonemic IPA (gold phonemic body tokens, pure Chao tone tokens stripped) | clean v1 split, 3,210 rows, sha `dfd748b7…` | toneless phoneme-token PER, single-row greedy (convention defined; needs a decode scored on tone-stripped tokens) | defined; measurement PENDING |
| IPA+tone | phonemic IPA with Chao tone letters (TTS) | clean v1 split, 3,210 rows, sha `dfd748b7…` | `skeleton_aligned_tone_accuracy_v1` (all aligned pairs / gold-toned pairs) + `thai_computed_tone_rule_agreement_v1` | MEASURED: tone accuracy 0.9769 / 0.9379 (#574); rule agreement 0.9595 |

**models.yaml schema (tracking landed).** SPEC §1's normative keys are
unchanged; entries already carry non-normative metadata (`scripts`,
`metrics`, `parity`, `license`, `trained_from`) and no validator rejects
extra keys (verified: test suite + contract validation). `tha-phonemic-1.0`
now carries a `layers:` block (list of `{id, target, status, ...}` for
`rtgs`, `ipa`, `ipa_tone`; `ipa_tone.metrics` names the metric entries)
and three new `metrics:` entries — `tone_accuracy` 0.9769,
`tone_accuracy_gold_toned` 0.9379, `computed_tone_rule_agreement` 0.9595
— each with C2 protocol + RESULTS anchor. The legacy Kaikki-line entries
(`tha-phonemic-base-1.0`, `tha-phonemic-small-1.0`,
`tha-phonemic-small-1.0-int4`) are not layer-tagged: they have no
clean-v1 measurements.

## Tone/IPA data-supply audit (counts only, 2026-12-31)

Script `scripts/audit_thai_tone_supply.py` (streams JSONL, hashes input,
prints counts only; verdicts at `isx-training:/run-080-thai-tone-audit/`).

| file | rows | rows toned | syllables toned | tone tokens | canonical share | defect rows (repeated-syllable / dot-run) | defect share of tone tokens |
|---|---|---|---|---|---|---|---|
| v1 train (`run-080-thai-lexicon/tha-phonemic-train.jsonl`; 28,644; sha `68a79971…`) | 28,644 | 28,631 (99.95%) | 62,231 / 64,196 (96.94%) | 62,283 | 99.46% (338 non-canonical) | 593 / 65 (2.30%) | 8.06% |
| v1 raw test (`run-080-thai-lexicon/tha-phonemic-test.jsonl`; 3,225; sha `a5abe80b…`) | 3,225 | 3,225 (100%) | 7,378 / 7,611 (96.94%) | 7,380 | 99.51% (36) | 91 / 3 (2.91%) | 10.64% |
| clean v1 eval split (`run-080-thai-evalclean/tha-phonemic-test.jsonl`; 3,210; sha `dfd748b7…`) | 3,210 | 3,210 (100%) | 7,342 / 7,567 (97.03%) | 7,344 | 99.51% (36) | 90 / 3 (2.90%) | 10.57% |
| v5 train (`run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl`; 92,669; sha `0083788a…`) | 92,669 | 92,547 (99.87%) | 195,363 / 198,158 (98.59%) | 195,425 | 99.29% (1,393) | 654 / 321 (1.05%) | 1.34% |
| v5 dev (1,223; sha `ed3e193e…`, byte-identical to v2/v3 dev) | 1,223 | 1,223 (100%) | 5,173 / 5,456 (94.81%) | 5,173 | 97.93% (107) | 337 / 3 (27.80%) | 60.00% |
| v5 test (11,119; sha `e0e58034…`, byte-identical to v2/v3 test) | 11,119 | 11,119 (100%) | 56,196 / 60,638 (92.67%) | 56,284 | 98.10% (1,069) | 4,493 / 59 (40.94%) | 70.19% |

Canonical per-tone counts (mid U+02E7 / low U+02E8 U+02E9 / falling
U+02E5 U+02E9 / high U+02E6 U+02E5 / rising U+02E9 U+02E9 U+02E6):
clean eval 2,784 / 2,584 / 717 / 544 / 679 (36 non-canonical, 9
non-canonical token types); v5 train 72,829 / 40,583 / 29,161 / 35,331 /
16,128 (1,393 non-canonical); v1 train 23,368 / 13,433 / 8,402 / 10,863 /
5,879 (338).
All five canonical tones occur on live and dead-short syllables in the
clean split; dead-long syllables carry four (no rising). Syllable types:
live 4,273, dead-short 2,710, dead-long 459, unparsed 125 (empty
syllables 78, no-vowel bodies 35, unknown coda 8, multi-nucleus 2,
mixed tone/base token 2). Orthographic tone-mark cross-tab (clean split):
1,092 rows carry ่/้/๊/๋ (ek 453, tho 651, tri 65, chattawa 28); 0 rows
have a tone mark but no phonemic tone; 2,118 rows are toned without a
mark (expected for unmarked-tone syllables). v5 train: 33,503 marked
rows, 31 marked-but-untoned rows; v1 train: 9,685 marked, 10
marked-but-untoned.

**What the supply is (provenance finding).** The tone tokens exist and
are dense (99.9–100% of rows toned; 93–98.6% of syllables; all five
tones) — but they are **model-generated**, not Royal Institute
dictionary tone annotations. The corpus builders called pythainlp
`transliterate(word, engine="royin")`; in pythainlp 5.3.5
`transliterate()` has no `royin` engine branch and falls through to the
default `thaig2p` engine — a PyTorch seq2seq G2P model (corpus
`thai-g2p`) that emits IPA + Chao tone letters. The rule-based `royin`
module is the `romanize()` RTGS engine and emits Latin letters
(`romanize("กา", engine="royin")` → `ka`), not phonemic+tones. The
staged lexicon's phonemic strings are therefore neural-model output:
hence the non-canonical tone tokens, the mixed tone/base tokens, and
the adjacent repeated-syllable loops / dot-runs counted above (the same
`thaig2p` model loops on long compounds in our synthetic engine check).
The ORST word list supplied words only; no licensed RID pronunciations
or tones were used.

**Supply verdict.** For training/distillation and for the tone metric,
the staged lexicon encodes tones *sufficiently in coverage* (all five
tones, dense on all syllable types, canonical token forms ≥99.3% in the
v1/v5 train and clean eval splits; v5 dev/test 97.93% / 98.10%) with
the defect rates above. As a *gold* source for the TTS IPA+tone layer
it is NOT sufficient: the Royal Institute dictionary machine-readable
pronunciation+tone source and its licence remain unidentified → **OWNER
ASK stands**. Additional audit findings: (a) the v5 corpus (92,669-row
train) has no `corpora/*.yaml` entry although models.yaml's
`trained_from` cites `corpora/tha-phonemic-v5.yaml`; (b) v5 dev/test
are byte-identical to v2/v3 and carry the repeat-loop defect in 27.8%
(dev) / 40.9% (test) of rows (70.2% of test tone tokens; volubilis-heavy
test: 6,913 of 11,119 rows) — they must not be used as clean eval
splits; the eval of record remains the clean v1 split; (c) the clean v1
split still carries 93 defect rows (90 repeated-syllable + 3 dot-run;
776 of 7,344 tone tokens = 10.57%); its 15-row clean filter removed
only 1 repeated-syllable row by this definition; (d) the corpus
comments naming the "royin engine" are inaccurate (see above).

## Computed-tone rule check (2026-12-31)

`scripts/thai_tone_rules.py` + `scripts/eval_thai_tone_rule.py`;
metric `thai_computed_tone_rule_agreement_v1`, convention + anchor
declared in the verdict (C2). Standard Thai tone rules — consonant
class (mid/high/low) × tone mark (none/ek/tho/tri/chattawa) × syllable
type (live, dead long, dead short) → tone — computed per aligned
syllable against the gold tone of the clean v1 split.

- Consonant class + tone mark: read from the orthographic syllable
  (pythainlp 5.3.5 `pronunciate` pronunciation spelling split on `-`,
  w2p model `thai_w2p_npz 0.2`, used when its syllable count equals the
  gold count; fallback `syllable_tokenize(engine="dict")` bundled
  syllable dictionary when its count matches).
- Syllable type + vowel length: read from the gold phonemic syllable
  body (pure Chao tone tokens stripped; live = sonorant coda or open
  long vowel; dead = stop coda, glottal coda, or open short vowel;
  diphthong with the non-syllabic glide a̯ counts long).
- Alignment: positional, verified per syllable by onset compatibility
  (expected onset from the first Thai consonant, leading ห/อ + low
  sonorant, or clusters; must equal the phonemic onset tokens).
- Excluded: rows with an empty dot-run syllable or an adjacent repeated
  syllable (identical body + tone tokens) — 93 rows (90 + 3); rows
  whose syllable counts differ — 489; onset-mismatched syllables — 845;
  unparsable bodies — 10; gold untone — 2; non-canonical gold tones — 18.

**Result on the clean v1 split (3,210 rows, sha `dfd748b7…`):**
2,628 / 3,117 eligible rows aligned (2,397 pronunciate + 231 dict);
5,417 aligned syllables; 4,562 onset-verified; **4,542 scored, 4,358
agree, 184 disagree → agreement 0.9595**. Secondary dict-only
alignment: 2,332 rows, 3,950 onset-verified, 3,931 scored, 3,779 agree
→ 0.9613. By class: mid 0.9769 (2,508), high 0.9590 (1,121), low
0.9124 (913). By type: live 0.9654 (2,630), dead-short 0.9577 (1,584),
dead-long 0.9207 (328). By mark: none 0.9679 (3,733), ek 0.9076 (303),
tho 0.9361 (454), tri 0.8780 (41), chattawa 0.8182 (11). Top error
cells: low|none|dead_short → computed high, gold low (23);
high|none|live → rising, gold mid (14); low|none|dead_long → falling,
gold low (14); high|none|dead_short → low, gold high (10);
low|none|live → mid, gold rising (8); mid|none|dead_short → low, gold
mid (8).

**Limits.** The metric is agreement between the standard rule and the
lexicon's tones on onset-verified aligned syllables — not an
attribution of errors: disagreements mix gold-model tone errors, rule
exceptions (irregular initial readings, loanwords), and
syllabification/pairing errors. Syllable type/length come from the
gold phonemic body (not the orthography); the orthographic side
supplies only consonant class + tone mark. Glide-diphthong length
sensitivity: treating the glide diphthong as short gives 0.9586 and
excluding glide syllables gives 0.9623 (default long = 0.9595).
Non-canonical gold tones, untone syllables, multi-tone syllables and
mixed tokens are excluded and counted. pythainlp 5.3.5's
`tone_detector` is not a complete implementation of the rule (on
synthetic canonical syllables it returns rising for high+tri and mid
for low+tri / low+chattawa; the standard table gives high / high /
rising), which is why the evaluator implements the full 3×5×3 table
(`tests/test_thai_tone_rules.py`, synthetic syllables only).

**Provenance.** Local streamed run: the bucket file was piped through
the evaluator and hashed in-stream (no local corpus copy); Python
3.10.5, pythainlp 5.3.5, `thai_w2p_npz 0.2`, bundled `syllables_th.txt`;
`eval_thai_tone_rule.py` sha256 `0fe7bce0…`; verdict at
`isx-training:/run-080-thai-tone-rule-eval/verdict-tha-phonemic-1.0-computed-tone.json`;
ledger `docs/RESULTS.md` (WO82 computed-tone section).

## Remaining blockers

1. **Licensed IPA+tone data supply (OWNER ASK):** Royal Institute
   dictionary machine-readable source + licence — not in the staged
   lexicon (tones there are neural `thaig2p` output).
2. **IPA (toneless) layer measurement — DONE (2026-12-31):** metric
   `thai_toneless_ipa_per_v1` (`scripts/eval_thai_ipa_layer.py`) on
   `tha-phonemic-1.0` clean v1 split: **PER 0.1961**, string CER 0.1717
   (5,016 errors / 25,579 gold toneless tokens; HF job
   `6b367cac8ed4b5948fa103a2`). models.yaml layer `ipa` status
   `measured`; ledger `docs/RESULTS.md` WO82 toneless IPA section.
3. **Learned-IPA fallback for novel tokens — DONE (2027-01-01):** the
   ByT5 fallback `tha-phonemic-1.0` evaluated under lexicon-first doctrine
   on the clean v1 split (`scripts/eval_thai_lexicon_first.py`): lexicon
   hits 783/3,210 (24.39%, all exact); novel-word fallback PER **0.2222**
   (string CER 0.1985); composite PER **0.1770** / CER 0.1545 (job
   `6b369dea96fdc27e8a644b8b`). Finding: the clean v1 split is not
   disjoint from the v5 training lexicon — shipped 0.1929 includes 24.39%
   seen words; WO20u/syllable comparisons stay like-for-like. Re-scored
   on the disjoint split (783 hit rows excluded → 2,427 rows): baseline
   novel-word PER 0.2222 (reproduced exactly), syllable-boundary arm
   **0.2186** (#610; see below). Ledger: `docs/RESULTS.md` WO82
   lexicon-first and disjoint-split sections.

**WO82 disjoint-split re-evaluation (#610, 2027-01-01):** clean v1 split
minus the 783 v5-lexicon hit rows → **2,427 rows** (26,227 gold tokens;
raw sha `dbc44f3d…`; syllable-marked sha `6fa90cbb…`; 2,172 rows with
boundary, 3,346 boundaries; retained marked rows byte-identical to the
pre-registered marked split `fd08ada8…`, 0 mismatches). Single-row greedy
re-score (`eval_thai_disjoint.py`, `score_pairs` unchanged from
`eval_thai_tone.py` `8ccfa38a…`; job `6b36eea28ed4b5948fa253a3`):
shipped `tha-phonemic-1.0` novel-word PER **0.2222** (5,827 / 26,227;
string CER 0.1985; tone 0.9747 all / 0.9306 gold-toned);
syllable-boundary arm **0.2186** (5,732; CER 0.1951; tone 0.9736 /
0.9304) — the WO20u syllable PASS holds on novel words (−0.36pp, 95
fewer errors; full-split −0.26pp / 84 errors; on the 783 seen rows the
arm is 523 vs 534 errors, so the full-split gain is entirely novel-word).
Lexicon-first composite with the marked fallback (derived): **0.1741**
PER (5,732 / 32,923) vs 0.1770 baseline fallback. Deduplicated-corpus
retrain recorded NOT warranted for improvement: the disjoint split is
already out-of-training for both arms and removing the 783 overlap rows
cannot change disjoint predictions (recipe noted in `docs/RESULTS.md` if
an uncontaminated full-split release candidate is wanted). Ledger:
`docs/RESULTS.md` WO82 disjoint-split section; run dir
`isx-training:/run-080-thai-evaldisjoint/`; jobs
`6b36ee6f96fdc27e8a6539c4` (data prep), `6b36eea28ed4b5948fa253a3`
(eval).
