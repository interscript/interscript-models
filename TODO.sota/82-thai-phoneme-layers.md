# WO82 — Thai IPA and IPA+tone layers (the TTS layer)

Status: IN_PROGRESS — tone-accuracy eval of `tha-phonemic-1.0` DONE
(2026-12-31); IPA/IPA+tone layer supply still open · Plane B (B6 layers
2–3; layer 1 RTGS shipped in maps#204)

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
  asking for more data).
- Learned-IPA fallback for novel tokens: ByT5 arm conditioned per the
  lexicon-first doctrine (hit-rate first-class).
- Tone accuracy metric: consonant-class × syllable-type computed tone
  vs lexicon tone, declared per C2.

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
computed-tone TTS rule check, which stays pending. Ledger:
`docs/RESULTS.md` (WO82 section); job `6b36110196fdc27e8a630adc`;
verdict at `isx-training:/run-080-thai-tone-eval/verdict-tha-phonemic-1.0.json`.
