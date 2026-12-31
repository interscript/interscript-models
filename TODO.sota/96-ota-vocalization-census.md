# WO96 — Ottoman Turkish vocalization: license-and-availability census (SOTA-2027 R2)

**Priority:** P2 · **Cost:** zero-GPU (desk census) · **Run:** none
(2026-12-21) · **Owner gate:** every license decision; any acquisition.

## Position in the campaign

ROADMAP-2027 R2 (`TODO.sota/ROADMAP-2027.md`): Ottoman Turkish
(`ota-vocalized`, new line) — the extreme omission case: Ottoman
orthography omits short vowels entirely and layers Arabi-i Osmani
letter ambiguity on top. Ranked second (100–200 GPU-h class). Every
license state was UNVERIFIED before this census; this WO is the
zero-GPU license-and-availability census the roadmap's R2 first WO
calls for.

## Census (2026-12-21; public search, license as stated by each source)

NOTHING below is cleared for training or eval — every row is an input
to the owner's license decision.

| source | what it is | size | script / vocalization | license state |
|---|---|---|---|---|
| OTA-BOUN (UD treebank v1.0; v2.0 LREC 2026) | dependency treebank, 1900–1928 texts | 514 sents / 8,834 tokens (v1.0, UD 2.14); 1,742 sents / ~24,954 tokens (v2.0), dual-script (Perso-Arabic + Latin transcription) | transcription, NOT harakat-vocalized | **CC BY-SA 4.0** (UD/GitHub metadata) |
| OTC — Ottoman Text Corpus (`BUCOLIN/OTC-Corpus`) | clean transliterated historical Turkish corpus, 15th–20th c. | not measured here | Latin transliteration | **CC BY-NC 4.0** (HF dataset page) — non-commercial |
| HisTR (`bucolin/HisTR`) | historical Turkish NER dataset, 17th–19th c. | 812 annotated sentences | Latin transcription | not stated on the pages searched — UNVERIFIED |
| SIGTURK 2024, "Towards a Clean Text Corpus for Ottoman Turkish" (Karagöz, Doğan, Özateş) | clean corpus from 1908–1925 periodicals; BERTurk continual pretraining, 885K sentences | 885K sentences | transcription | no explicit dataset license found — UNVERIFIED (authors state the periodicals carry no copyright restrictions) |
| "LLMs in Ottoman Turkish: From MLM to NER" (LREC 2026, Yılandiloğlu) | 11.5M-word corpus, 144 works 15th–20th c., IJMES transliteration; models/code on Zenodo | 11.5M words | transliteration | **CC BY-NC** (Zenodo, per paper) |
| OttomanNLP HF datasets (`ottoman-turkish-printed-pages`, `ottoman-place-names-gazetteer`) | 25,447 images from 62 printed volumes (19th–early 20th c.) / gazetteer | — | scans | **CC BY-NC 4.0** |
| Osmanlica-Bench-v1 (Zenodo 21781872) | 6,500 paired Ottoman (Arabic script) ↔ Modern Turkish samples, transliteration benchmark | 6,500 pairs | transliteration (paired) | "open dataset"; license text not verified — UNVERIFIED |
| Ottoman poetry corpus (DH 2025, Zenodo 15307154) | 15th–19th c., 17,840 poems, 251,069 lines | ~1.57M tokens | transcription | UNVERIFIED |
| Nutuk parallel corpus (TurkLang 2019) | ~29,670 train sentences / ~364K Ottoman tokens | | | UNVERIFIED |
| OtoT/Otol (OCR-derived transliteration benchmark) | 1,000 Ottoman + 1,000 Latin sentences | | | UNVERIFIED |

**Hareke (vocalized) texts.** The scholarship documents the phenomenon
(Kartallıoğlu, *Osmanlı Türkçesi Metinlerinde Hareke-Harf İlişkisi*):
short-vowel marks declined after the 16th century and persisted
sporadically into the 18th–19th — not fully reliable for
backness/frontness harmony. **No publicly available
harakat-annotated Ottoman dataset surfaced in this census.**

## Reading

- **The wall is licensing, not availability.** The active research
  line (OTA-BOUN, OTC, HisTR, SIGTURK) ships transcriptions —
  no vocalized text. The licenses that do exist are CC BY-NC (OTC,
  the LREC 2026 corpus/models, OttomanNLP datasets) or CC BY-SA
  (OTA-BOUN); every other row is UNVERIFIED.
- **No gold vocalized set exists**: the eval must be built — human-
  vocalized editions of public-domain Ottoman prose (pre-1929 prints),
  register-stratified (classical / late Ottoman).
- Nothing enters training or eval until the owner decides each
  license above.

## Steps

1. [x] Desk census (this file, 2026-12-21).
2. [ ] Owner license decisions per source (table above).
3. [ ] Gold-eval build: vocalized editions of public-domain Ottoman
       prose; register-stratified; annotation law for harakat
       conventions; double-annotated adjudication slice.
4. [ ] Then, and only then: curriculum weak-pretrain over
       machine-labeled mass (weak supervision only, knesset law) →
       gold SFT.

## Gates (pre-registered once the eval exists)

- Human-vocalized gold eval, register-stratified; never machine-labeled.
- Semantic invariants on all corpus gates; matched-split Clause 16(e)
  methodology; version owner-stated at ship.

## Ottoman eval-slice seed + annotation kit (2026-12-21)

The census found no harakat-annotated Ottoman dataset and the public
record offered no digital vocalized source (searches: Mızraklı İlmihal
/ Mevlid / archive.org OCR text is unusable — 153 harakat chars in the
92k-char OCR of RE14177). The gold eval is therefore built by human
annotation, on a public-domain-lineage skeleton seed:

- `docs/annotation/ota-eval-slice-guidelines.md` — the annotation law
  (marks only: `strip_harakat(tgt) == src`; harakat set U+064B–U+0652
  + U+0670; era/register per row; QC 10% double annotated).
- `corpora/ota-eval-slice/seed-candidates.jsonl` — **378** undiacritized
  Ottoman skeletons: the full harakat-free pool of
  **UD_Ottoman_Turkish-BOUN** (`text_arabic`; test 400 sentences → 296
  kept, train 114 → 82 kept after the cross-split dup check; rows with
  sporadic harakat excluded), 15–300 chars, with the UD Latin
  transcription as an annotator aid. **License: CC BY-SA 4.0** — the
  derived slice inherits the share-alike (owner license call recorded
  here).
- `scripts/validate_ota_eval_slice.py` — load-time validator.

Next: human annotation (annotator sourcing / budget owner-stated).

## Re-probe (2026-12-31) — no new harakat-annotated source

A follow-up web search surfaced no vocalized Ottoman text: the hits are
transcription/OCR-HTR corpora (e.g. an Osmanlıca.com-derived corpus
built for HTR/transliteration, and thesis transliteration datasets)
with no harakat gold. The census verdict stands: no publicly available
harakat-annotated Ottoman dataset. Gate unchanged — owner license
decisions per source + annotator budget for the gold-eval build.

## Owner decisions (2026-12-31)

The owner has approved the license decisions for the Ottoman campaign and
the annotation budget. Annotation packets for the 378-row seed kit are
staged on the training bucket at `isx-training:/wo96-ota-annotation-packets/`
(annotator slots A1/A2, seed 2026; 38 QC rows: test 30 / train 8; manifest,
adjudication plan and SHA256SUMS included). The next step is human
annotation of the packets; completed packets are merged with
`scripts/merge_annotation_packets.py` and validated with
`scripts/validate_ota_eval_slice.py`. No annotations or gold slice exist
yet, and no model arm runs until the gold eval exists.

## Full-text sweep (2026-12-31) — OCR text layers carry no harakat

Streaming full-text sweep (counts only, no corpus text retained):
Archive.org pre-1928 `language:ota` prints (1,779 items; 50-item systematic
sample: 49 items with at least 1,000 Arabic letters, 11,570,771 Arabic
letters, 10,656 marks; aggregate 0.00092 marks per letter, max 0.0050,
median 0.0006, mean zero-mark-token share 0.9982). Targeted vocalization
genres (turkceelifba00unse 1914: 0.0024; resimlielifbailk008800 1927:
0.0006; mevlidierf00sircuoft 1887: 0.0002; ikyeimevlidnn00sl 1893:
0.0005; hikayeimevlidlne00sl 1893: 0.0004; mizrakli-ilmihal: 0.0013;
kzlaramahsusamel0001ha 1912: 0.0013; muavvertriarb00veci 1897: 0.0010;
four sarf/nahiv grammars 1888–1909: 0.0006–0.0008): 12 items, 1,261,906
Arabic letters, aggregate 0.00096, max 0.0024. Archive.org full-text
search `harekeli AND language:ota` (64 hits; 30 sampled): mostly
Latin-script studies, max 0.0035. tr.wikisource 44 Arabic-script pages:
3,308 letters, 67 marks (0.0203; verse quotes). OpenITI MAKHZAN Ottoman
Lines (HF OttomanNLP/OpenITI-MAKHZAN-Ottoman-Lines; Zenodo 19861912;
CC BY-NC-SA 4.0; 248 Ottoman document parts / 3,762 lines; 230 manual +
18 machine layers; all manuscripts): 669 of 3,512 lines carry any
harakat, 167 fatha, 479 shadda; among 66 fatha lines, 45 reach at least
0.5 marks per letter (average 43 letters, roughly 10 tokens), but the
dense lines are Arabic-style (0 Persian kaf against 70 Arabic kaf; 25 of
45 carry the Arabic al- prefix) — Arabic fragments, not Ottoman running
text. Kotek37/Turkish-ottoman-1m (CC BY-NC 4.0; 1,000,000 rows): 7 rows
with fatha, 8,218 with shadda (44 sampled: 0.0145 per letter, none at or
above 0.15); Kotek37/ottoman-turkish-4m (2,716,746 rows): 42 rows with
fatha (20 sampled: 0.0357 per letter). Other HF Ottoman sets: Akis
Ottoman-Dataset is Latin transliteration (0 Arabic letters in 100 rows);
CHURRO Ottoman subset 0 of 237 rows with fatha; OsmanlicaEkmek 0 of 16;
aselimgul 0 of 758; XyperAI 0. Zenodo "harekeli": one article PDF only
(13980353); figshare, GitHub and HF searches returned no vocalized
dataset.

**Verdict unchanged: no public human-vocalized sentence-level Ottoman
text exists; the gold eval remains human annotation of the 378-skeleton
seed kit, whose packets are staged on
`isx-training:/wo96-ota-annotation-packets/`.**
