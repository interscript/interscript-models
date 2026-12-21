# Pashto vocalization eval slice — annotation guidelines (WO98 · SOTA-2027 R4)

The human-annotated gold eval for Pashto vocalization (diacritization):
the prerequisite for any `pus-vocalized` model (ROADMAP-2027 R4,
`TODO.sota/98-pus-eval-slice-design.md`). There is no diacritized
Pashto gold corpus in the public record (WO98 desk probe, 2026-12-21);
this kit turns source sentences into that slice.

Not a training corpus. **No LLM-generated labels** (the registry
law): rows are human-vocalized only.

## The task

Each row starts as a skeleton `src` — an undiacritized Pashto
sentence. The annotator produces `tgt` by adding short-vowel
diacritics (harakat) to the written skeleton.

- **Marks only.** Never change base letters, spelling, spacing,
  punctuation, or ZWNJ. `strip_harakat(tgt)` MUST equal `src` exactly
  — the validator refuses the row otherwise.
- Harakat set this slice annotates: **U+064B–U+0652** (tanwin,
  fatha, damma, kasra, shadda, sukun) + **U+0670** (superscript alef).
- Where the orthography already writes the vowel (alif, waw, ye, …),
  no mark is added.
- Follow standard Pashto orthography and the row's dialect; do not
  normalize the existing spelling in `src`.
- Mark what the standard reading makes explicit. Where a short vowel
  is ambiguous, leave the position unmarked rather than guess.
- Shadda (U+0651) doubles a consonant; sukun (U+0652) marks a
  consonant with no vowel.

## Dialect and register — declared per row, never hidden

- `dialect`: `south` (Kandahar, Quetta, …) · `north` (Peshawar,
  Mardan, …) · `unspecified`.
  The slice's dialect split is declared **PER SPLIT** in the manifest;
  never silently mix.
- `register`: `news` · `literary` · `religious` · `poetry` · `other`.
- Slice composition: first tranche **300–500** sentences, target
  **500–1,000**; prose ≥ poetry; all four registers represented.

## Row schema (one JSON object per line)

```json
{"id": "pus-0001", "src": "<undiacritized skeleton>",
 "tgt": "<vocalized; strip_harakat(tgt) == src>",
 "dialect": "south", "register": "news",
 "source": "common-voice-pashto (CC0) sentence <id>",
 "annotator": "A1", "notes": ""}
```

Required fields: `id`, `src`, `tgt`, `dialect`, `register`, `source`
(`annotator` and `notes` optional).

## QC

- **Double annotation** on a 10% slice; disagreements adjudicated;
  report the inter-annotator agreement.
- Row rejection: a skeleton that would change, unclear dialect,
  broken text → drop the row; do not patch it.
- Validator: `python3 scripts/validate_pashto_eval_slice.py <slice>.jsonl`
  — refuses missing fields, harakat in `src`, `strip_harakat(tgt) !=
  src`, `tgt` with no marks, unknown dialect/register, duplicate ids
  or srcs, malformed JSON; prints the dialect/register split and the
  harakat density.

## Seed candidates

`corpora/pashto-eval-slice/seed-candidates.jsonl` — 500 undiacritized
Pashto sentences from Mozilla Common Voice Pashto (CC0; the
`SherwinDesouza/pashto-common-voice-20` HF export), 15–200 chars,
harakat-free (the first 500 unique filtered sentences in dataset order).
Re-verify the license at intake. These are skeleton
candidates only — none is gold until a human annotates it.
