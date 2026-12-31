# WO98 — Pashto vocalization: eval-slice design + annotator sourcing (SOTA-2027 R4)

**Priority:** P3 (lead-time item — start with R1/R2) · **Cost:**
zero-GPU · **Run:** none (design, 2026-12-21) · **Owner gate:** design
approval + annotator budget.

## Position in the campaign

ROADMAP-2027 R4 (`TODO.sota/ROADMAP-2027.md`): Pashto
(`pus-vocalized`) — real need (short vowels omitted in running text);
large undiacritized mass exists; **no diacritized gold corpus**. The
binding constraint is the human-annotated eval slice; its zero-GPU
track is the lead-time item and starts in parallel.

## Desk probe (2026-12-21)

- **HF datasets** `search=pashto`: text corpora are undiacritized
  (wikipedia corpus, ZamAI datasets, etc.); speech corpora carry
  unvocalized transcripts — Common Voice Pashto (arXiv 2603.27021;
  107,781 clips, 25,109 validated sentences, CC-0, Northern-skewed),
  ELRA-S0381 (108 h broadcast news), LDC IARPA Babel Pashto
  LDC2016S09 (244 h).
- **LDC Babel Pashto (LDC2016S09)**: running transcripts are
  explicitly unvocalized; the delivered pronunciation *lexicon* is
  vowelized (word-level, restricted access).
- **Schone et al. 2006 (Interspeech)**, "Low-Resource Autodiacritization
  of Abjads": bootstrapped 638 unique diacritized words (2,674
  phonetic symbols) from Penzl 1955 — the only prior autodiacritization
  attempt found.
- **No vocalized Pashto text dataset found.**

## Eval-slice design (proposal)

- **Unit**: sentence-level, human vocalized (harakat on the written
  skeleton — src = skeleton with marks stripped, tgt = vocalized).
- **Size**: first tranche 300–500 sentences; target 500–1,000.
- **Registers**: prose ≥ poetry; news, literary, religious; stratified.
- **Dialect**: Southern / Northern declared explicitly PER SPLIT
  (mandatory — the Common Voice skew is Northern); never hidden.
- **Source text**: public-domain / permissive; **no LLM labels**
  (registry law) — harakat are annotator-added only.
- **Annotation law**: harakat set (fatha, kasra, damma, sukun, shadda;
  Pashto letters ټ ډ ړ ږ ښ ګ ڼ ۍ ې); semantic invariants at load time
  (the Urdu relabel-input lesson): stripping the marks must reproduce
  the source skeleton exactly.
- **Quality control**: double annotation on a 10% slice, adjudication,
  inter-annotator agreement reported.
- **Annotator sourcing**: Pashto language departments / community
  annotators; scope and budget owner-stated.

## Steps

1. [x] Desk probe (this file).
2. [ ] Owner approval: design + annotator sourcing budget.
3. [ ] Eval build; register/dialect stratified; QC + agreement.
4. [ ] Only then: direct-gold training (ByT5-small class precedent).

## Annotation kit (2026-12-21)

- `docs/annotation/pashto-eval-slice-guidelines.md` — the annotation
  law: marks only (`strip_harakat(tgt) == src`), harakat set
  U+064B–U+0652 + U+0670, dialect/register per row, QC (10% double
  annotated, adjudicated).
- `corpora/pashto-eval-slice/seed-candidates.jsonl` — **500** CC0 Common
  Voice Pashto skeleton sentences (candidates, not gold) — the design's
  first-tranche size: the first 500 unique filtered sentences of the
  train split in dataset order (3,368 rows → 3,223 unique candidates).
- `scripts/validate_pashto_eval_slice.py` — the load-time validator
  (schema, skeleton purity, strip equality, vocabularies, dupes;
  prints the dialect/register split + harakat density).

Next: owner approval of the design + annotator budget — then annotation
builds the gold slice.

## Re-probe (2026-12-31) — word-level lead only; no sentence-level gold

A follow-up search surfaced a word-level lead and nothing
sentence-level:

- **espeak-ng Pashto lexicon work** — PR #2444 (merged 2026-07-22;
  regenerated `ps_list`) and PR #2466 (open: 3,031 already-diacritized
  dictionary entries; 763 corpus-attested vocalizations mined from
  diacritized Pashto text — poetry, Quran/hadith quotations, primers).
  This is word-level G2P dictionary data, not a sentence-level
  vocalized corpus; the mined source corpus is not released.
- Afghan MoE Pashto Quran textbooks (PDF) carry the Arabic Quran text
  with Pashto instruction — Arabic vocalization, not Pashto.
- Pashto Quran API/translation repos are unvocalized translations.

**Gate unchanged:** no sentence-level vocalized Pashto gold exists;
the human-annotated eval slice (seed kit: 500 Common Voice skeletons)
still requires owner approval + annotator budget.

## Owner approval (2026-12-31)

The owner has approved the eval-slice design and the annotation budget.
Annotation packets for the 500-row seed kit are staged on the training
bucket at `isx-training:/wo98-pus-annotation-packets/` (annotator slots
A1/A2, seed 2026; 50 QC rows: short 15 / medium 23 / long 12; manifest,
adjudication plan and SHA256SUMS included). The next step is human
annotation of the packets; completed packets are merged with
`scripts/merge_annotation_packets.py` and validated with
`scripts/validate_pashto_eval_slice.py`. No annotations or gold slice exist
yet, and no model arm runs until the gold eval exists.
