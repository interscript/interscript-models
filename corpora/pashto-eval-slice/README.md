# pashto-eval-slice — seed candidates (WO98 · SOTA-2027 R4)

`seed-candidates.jsonl` — 500 undiacritized Pashto sentences from
Mozilla Common Voice Pashto (CC0; the `SherwinDesouza/pashto-common-voice-20`
HF export), filtered to 15–200 characters and harakat-free skeletons —
the first 500 unique filtered sentences in dataset order (train split,
3,368 rows → 3,223 unique candidates), the design's first-tranche size.
`cv_sentence_id` / `cv_up_votes` carry the Common Voice provenance.

These are **skeleton candidates**, not gold: the gold eval is the
human-vocalized slice annotated under
`docs/annotation/pashto-eval-slice-guidelines.md` and validated with
`scripts/validate_pashto_eval_slice.py`. Re-verify the license at
intake.
