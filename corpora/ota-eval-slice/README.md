# ota-eval-slice — seed candidates (WO96 · SOTA-2027 R2)

`seed-candidates.jsonl` — **378** undiacritized Ottoman Turkish sentence
skeletons from UD_Ottoman_Turkish-BOUN (`text_arabic`): the full
harakat-free pool of both splits — test (400 sentences; 97 carry
sporadic harakat → 296 kept) and train (114 sentences; 28 carry harakat
→ 82 kept after the cross-split dup check), 15–300 characters.
`latin_reference` carries the UD transcription as an annotator aid.
**License: CC BY-SA 4.0** (the treebank's); the derived slice inherits
share-alike.

These are **skeleton candidates**, not gold: the gold eval is the
human-vocalized slice annotated under
`docs/annotation/ota-eval-slice-guidelines.md` and validated with
`scripts/validate_ota_eval_slice.py`.
