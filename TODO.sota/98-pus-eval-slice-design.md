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

## Full-text sweep (2026-12-31) — no sentence-level vocalized Pashto text; marks are word-level or Arabic

Streaming sweep (counts only, no corpus text retained). PashtoCorp
(HF ihanif/pashto-corpus, CC BY 4.0; 2,810,913 documents, 1.25 billion
words): 72,110 documents (2.57%) carry any harakat, 30,382 (1.08%)
fatha, 16,681 (0.59%) at least 10 fatha; 84 fatha documents sampled
= 1,441,644 Arabic letters and 30,045 marks (0.0208 per letter;
Pashto-specific letters 4.1%), with per-document marks per letter
distributed as 67 below 0.05, 13 at 0.05–0.15, 3 at 0.15–0.3, 1 at
0.3–0.5 and none at or above 0.5; 60 documents with at least 10 fatha
sampled at 0.0353 per letter; the only row at or above 0.5 is a
Pashto-wiki article on an Arabic honorific (Arabic). Noor-Khan
noor-pashto-corpus-v1.0 (CC BY-SA 4.0; 440,062 documents): fatha 1,417
(0.32%), any harakat 3,267 (0.74%); high rows are Pashto-wiki pages
carrying Arabic duas (0.76–0.78 per letter, at most 1% Pashto letters).
ihanif/pashto-wikipedia-corpus (CC BY-SA 4.0; 21,032 documents): fatha
580, any 1,444; 30 sampled at 0.010 per letter; two rows at 2.03–2.25
per letter are detached mark runs after spaces with no marked tokens.
AliMuhammad73/Pashto-Poetry (CC BY 4.0; 71,292 rows): fatha 202 (0.28%),
damma 408, any 634; 191 fatha rows 0.061 per letter and 203 damma rows
0.0445 per letter; no row at or above 0.5 except one 37-character
entry. Archive.org `language:pus` (39 items; 38 with at least 1,000
Arabic letters; 10,061,735 Arabic letters): 34 non-Quran items median
0.0041 per letter, max 0.0341; high items are Arabic-vocalized
(quran-pashto_202211 0.158 overall, Pashto-like tokens 0.0055, 136 of
45,949 vocalized lines with Pashto letters; Maqame Mahmood 1911 0.1246
overall, Pashto-like 0.0237; Madani Qaida 2025 0.1115 overall,
Pashto-like 0.0105; 20251101_1332 0.0997, Pashto-like 0.0028). Typed
Afghan schoolbooks (github.com/LiaBooks/Afghan-CurriculumBooks):
P_G-1_Pashto.pdf 0.0977 (Pashto-like 0.0137; 325 fully-marked tokens,
8 Pashto-like; 0 vocalized lines), P_G-2 0.046, P_G-3 0.0014, old G1
0.0002, workbook 0.0007, teacher guide 0.0005; CIIL Pashto Primer
0.0025. wikisource.org Pashto (56 pages): 148,005 Arabic letters, 9
marks (0.0001). Pashto Academy Dictionary 0.003; Raverty 1860 0.001.
Zenodo, figshare, GitHub and HF returned no vocalized Pashto dataset
(espeak-ng PR #2466 is word-level only: 3,031 dictionary entries and
763 corpus-attested vocalizations).

**Verdict unchanged: no sentence-level human-vocalized Pashto text
exists; the gold eval remains human annotation of the 500-skeleton seed
kit, whose packets are staged on
`isx-training:/wo98-pus-annotation-packets/`.**
