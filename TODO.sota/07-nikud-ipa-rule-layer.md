# WO07 — nikud→IPA rule layer

**Priority:** P3 · **Cost:** days · **Gate:** deterministic, documented,
tested rule table over the v4 corpus cluster inventory; composes with
the plane runtime (`heb plane → nikud text → IPA`).

**Status (2026-12-31):** rule layer landed earlier; stress-layer v0
(the #580 zero-GPU step) landed in interscript-py#100 and is
measured on phonikud/heb-g2p-benchmark in
`docs/RESULTS.md#hebrew-g2p-stress-layer-v0-wo07-2026-12-31`.
Word-local phonemization (per-word initial sheva, final heh, qamats-qatan
lexicon) landed with the stress layer. Audio-supervised spoken-norm
variation remains WO09/ReNikud territory.

## Why

ReNikud's target surface is IPA for TTS (lexical stress, spoken norms).
We are not ReNikud — but a deterministic nikud→IPA layer gives TTS
clients a working Hebrew phonemizer TODAY, on top of our shipped plane
model, and unlocks WO05's comparability with heb-g2p-benchmark.

## Design

1. **Rules over the actual corpus inventory** (not theoretical Hebrew):
   enumerate the nikud clusters that occur in hebrew-v4 (the 135-class
   inventory); write letter×cluster→IPA per standard reading.
   - Special cases handled explicitly: שׁ/שׂ dots; dagesh lene in
     בג"ד כפ"ת; dagesh chazaq (doubling) conservative rule; sheva
     (initial → ə; otherwise ə/e per position heuristics, documented as
     heuristic); matres lectionis (vav/yod with holam/hiriq/male);
     final gutturals; qamats qatan (documented as lexicon-resolved).
2. **Lexicon overrides**: a table for the highest-frequency exceptions
   (qamats qatan words, proper names); rules lose to lexicon.
3. **Composition API**: `nikud_to_ipa(text)` in
   `interscript-py` + a `PlaneModel.translate_to_ipa()` convenience
   that chains plane restoration → rules. Stateless, deterministic,
   no ONNX involved.
4. **Tests**: cluster-inventory coverage table (every class → explicit
   rule or explicit lexicon fallback — no silent falls-through);
   round-trip spot checks against our labeled corpus pairs; golden
   examples for each special case.

## Deliverables

- `nikud_ipa.py` + rule doc (the table itself is the doc).
- Tests (TDD, real corpus strings, no doubles).
- Documented limitation: no lexical stress, no spoken-norm variation —
  that is ReNikud's audio-supervised territory; stated in the card/README.

## Non-goals

Learning anything (rules only); stress assignment beyond the
deterministic v0 layer; teamim; audio-supervised spoken-norm variation.

## Stress layer v0 (2026-12-31)

Deterministic lexical stress over the rules: `hebrew_stress.py` in
interscript-py (hand-curated standard Hebrew lexicon + documented
morphophonology; no benchmark-derived entries; `nikud_to_ipa(text,
stress=True)`). Measured on the phonikud 250-sentence benchmark with the
shipped plane artifacts (WER / CER / stress-stripped CER, rules see
`docs/RESULTS.md`): plane-3.0 WER 0.4762, CER 0.1073 (0.0872
stress-stripped); plane-2.0 WER 0.5220, CER 0.1301 (0.1088
stress-stripped; WO05 documented baseline CER 0.2393 / 0.1389). Remaining
limits documented in the module: loanword plurals/adjectives and
antepenultima, construct-state shifts, homographs. The audio-supervised
path (WO09/ReNikud) stays parked behind the data gate.
