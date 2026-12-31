# WO97 — Jawi / Malay vocalization: mining-verification probe (SOTA-2027 R3)

**Priority:** P2 · **Cost:** zero-GPU · **Run:** none (desk probe,
2026-12-21) · **Owner gate:** any acquisition.

## Position in the campaign

ROADMAP-2027 R3 (`TODO.sota/ROADMAP-2027.md`): Jawi / Malay
(`jawi-vocalized`, new line) — heavy vowel omission; the Track A side
is paved (ALA-2 rows + the landed jawi map). Gated on a
mining-verification probe: does a public, redistributable,
fully-vocalized Jawi Quran text exist, and how many unique vocalized
units does it yield after dedupe?

## Probe (zero-GPU, 2026-12-21) — NO VERIFIED SOURCE

Searches run: web search; Hugging Face datasets API (`search=jawi`,
`jawi diacrit`, `jawi vocal`, `quran jawi`, `mushaf jawi`); GitHub
repository search.

- **HF datasets**: no vocalized Jawi text dataset. The `jawi` hits are
  Japanese-wiki noise (`jawiki`), Rumi↔Jawi transliteration pairs
  (goodmami/rumi-jawi, mohtar/transjawi, mesolitica's jawi pairs —
  transliteration, not vocalization), and Jawi OCR/image datasets.
- **Web**: no dedicated diacritized-Jawi corpus surfaced. DPJ / DHJ
  are OCR character datasets; Jawi-OCR-v1 is no longer publicly
  available; Riddell's Majmūʿ al-gharāʾib edition is only sporadically
  vocalized; the "diacritized" hits are Arabic audio datasets.
- **GitHub**: no public Jawi Quran text repository surfaced.

**Verdict: the mining gate did not verify.** No public,
redistributable, fully-vocalized Jawi text was found in this probe.
Nothing is staged.

## What would unblock

- A public-domain fully-vocalized Jawi Quran edition (the Tashkeela
  pattern) with a license record; probe yields: unique vocalized units
  after dedupe, letter inventory, conventions per edition.
- A **second, non-Quranic eval slice** is mandatory (register
  coverage); a Quran-only model is not a Jawi model.
- Promotion rule (ROADMAP): if this probe verifies while R2's license
  work is open, R3 promotes ahead.

## Steps

1. [x] Desk probe (this file).
2. [ ] Re-probe when a candidate source is offered (community intake
       B8 / a Track A batch signal).
3. [ ] On a verified source: unit census + conventions law + eval
       slice build → clean-room direct-gold.

## Re-probe (2026-12-31) — two candidates examined, still NO VERIFIED SOURCE

A follow-up search surfaced two Jawi candidates; both were probed
(zero-GPU, read-only; counts only, no text retained) and both fail the
mining gate:

- **Turath-Nusantara v0.2** (`ridloabelian/turath-nusantara`, HF,
  **Apache-2.0**, 240 items; arXiv:2612.34617) — a clean-room benchmark
  across four tracks (60 each): `SCRIPT_NORMALIZATION`,
  `PEGON_JAWI_TRANSLITERATION`, `MAKNA_GANDUL_PARSING`,
  `KITAB_KUNING_AUTO_TASHKEEL`. Jawi appears only as script-
  normalization / transliteration fragments; the tashkeel track is
  Arabic kitab kuning. Whole dataset carries ~2,987 harakat codepoints
  across all tracks — a 240-item benchmark, **not** a sentence-level
  vocalized Jawi corpus.
- **ArabicPersian Jawi Quran JSON**
  (`dfordev1/ArabicPersian`, `data/source/jawi/quranjawifinal.json`,
  3,348,102 B) — 6,236 ayah rows (`surahNumber`, `ayahNumber`,
  `rumiTranslation`, `jawiTranslation`). The Jawi field (887,781
  chars; 706,931 Arabic-block chars) carries 2,950 harakat codepoints =
  **0.42% harakat per Arabic-block char** — an essentially unvocalized
  Jawi Quran *translation*. The repository also carries **no license
  file and no redistribution grant** in its README (source state
  UNVERIFIED).
- Other leads (e.g. `mesolitica/rumi-jawi` Wikipedia pairs) are
  unvocalized Rumi↔Jawi transliteration pairs.

**Verdict unchanged: the mining gate did not verify.** Nothing staged;
R3 remains gated on a public, redistributable, fully-vocalized Jawi
source.
