# Ottoman Turkish vocalization eval slice — annotation guidelines (WO96 · SOTA-2027 R2)

The human-vocalized gold eval for Ottoman Turkish vocalization: the
prerequisite for any `ota-vocalized` model (ROADMAP-2027 R2). The WO96
census (2026-12-21) found **no publicly available harakat-annotated
Ottoman dataset** — the active research line ships transcriptions, not
vocalized text. This kit turns undiacritized Ottoman sentence skeletons
into that eval slice.

Not a training corpus. **No LLM-generated labels** (the registry law):
rows are human-vocalized only.

## The task

Each row starts as a skeleton `src` — an undiacritized Ottoman Turkish
sentence in Arabic script. The annotator produces `tgt` by adding
short-vowel diacritics (hareke / harakat) to the written skeleton.

- **Marks only.** Never change base letters, spelling, spacing,
  punctuation, or ZWNJ. `strip_harakat(tgt)` MUST equal `src` exactly
  — the validator refuses the row otherwise.
- Harakat set this slice annotates: **U+064B–U+0652** (tanwin,
  fatha, damma, kasra, shadda, sukun) + **U+0670** (superscript alef).
- Where the orthography already writes the vowel (alif, waw, ye, …),
  no mark is added.
- Follow the late-Ottoman reading of the sentence — the row's Latin
  reference (`latin_reference` in the seed candidates, from the UD
  treebank transcription) is a guide, not the gold.
- Mark what the standard reading makes explicit. Where a short vowel
  is ambiguous, leave the position unmarked rather than guess.
- Shadda (U+0651) doubles a consonant; sukun (U+0652) marks a
  consonant with no vowel.

## Era and register — declared per row, never hidden

- `era`: `late_ottoman` (1900–1928, the seed's provenance) ·
  `classical` · `unspecified`.
- `register`: `news` · `literary` · `religious` · `poetry` · `other`.
- The slice declares its era/register split per split in the manifest;
  never silently mix.

## Row schema (one JSON object per line)

```json
{"id": "ota-0001", "src": "<undiacritized skeleton>",
 "tgt": "<vocalized; strip_harakat(tgt) == src>",
 "era": "late_ottoman", "register": "literary",
 "source": "UD_Ottoman_Turkish-BOUN test <sent_id> (CC BY-SA 4.0)",
 "latin_reference": "<UD transcription>", "annotator": "A1", "notes": ""}
```

Required fields: `id`, `src`, `tgt`, `era`, `register`, `source`
(`latin_reference`, `annotator`, `notes` optional).

## QC

- **Double annotation** on a 10% slice; disagreements adjudicated;
  report the inter-annotator agreement.
- Row rejection: a skeleton that would change, unclear era/dialect,
  broken text → drop the row; do not patch it.
- Validator: `python3 scripts/validate_ota_eval_slice.py <slice>.jsonl`
  — refuses missing fields, harakat in `src`, `strip_harakat(tgt) !=
  src`, `tgt` with no marks, unknown era/register values, duplicate
  ids or srcs, malformed JSON; prints the era/register split and the
  harakat density.

## Seed candidates and license

`corpora/ota-eval-slice/seed-candidates.jsonl` — 378 undiacritized
Ottoman Turkish sentence skeletons from the full harakat-free pool of
**UD_Ottoman_Turkish-BOUN** (`text_arabic` column; test 400 sentences →
296 kept, train 114 → 82 kept; the rows that already carry sporadic
harakat are excluded), 15–300 chars. The treebank is licensed
**CC BY-SA 4.0** (Universal Dependencies) — the derived slice inherits
the share-alike; the owner's license call is recorded in WO96.
