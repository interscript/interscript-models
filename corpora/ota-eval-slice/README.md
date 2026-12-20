# ota-eval-slice — seed candidates (WO96 · SOTA-2027 R2)

`seed-candidates.jsonl` — 296 undiacritized Ottoman Turkish sentence
skeletons from the test split of UD_Ottoman_Turkish-BOUN
(`text_arabic`, 400 test sentences; the 97 that carry sporadic harakat
are excluded), 15–300 characters. `latin_reference` carries the UD
transcription as an annotator aid. **License: CC BY-SA 4.0** (the
treebank's); the derived slice inherits share-alike.

These are **skeleton candidates**, not gold: the gold eval is the
human-vocalized slice annotated under
`docs/annotation/ota-eval-slice-guidelines.md` and validated with
`scripts/validate_ota_eval_slice.py`.
