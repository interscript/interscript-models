# WO106 — Sindhi / Punjabi Shahmukhi vocalization: source-availability probe (SOTA-2027 R5)

**Priority:** P2 · **Cost:** zero-GPU · **Run:** none (desk probe,
2026-12-31) · **Owner gate:** any acquisition.

## Position in the campaign

ROADMAP-2027 R5 (`TODO.sota/ROADMAP-2027.md`): Sindhi / Punjabi
Shahmukhi (parked pair) — both ALA-2 rows with a real but moderate
omission need; parked pending a licensed gold source. Gated on a
source-availability probe: does public, redistributable, fully
harakat-vocalized Sindhi (Arabic script) or Punjabi Shahmukhi running
text exist, and is it sentence-level human-vocalized gold?

## Probe (zero-GPU, 2026-12-31) — NO VERIFIED SOURCE

**Method (counts-only; no corpus text retained or printed).** Every
candidate text is scanned in memory. Metrics: *harakat density* =
harakat codepoints (U+064B–U+0652, U+0670, U+0656–U+0658,
U+06D6–U+06ED, U+0610–U+061A) per Arabic-block letter; *token-with-mark
share* = Arabic tokens carrying at least one harakat; *marked-letter
share* = Arabic letters immediately followed by a harakat; *line
density* = marks per letter on lines of ≥20 Arabic letters. NFKC is
applied so PDF/OCR presentation forms (U+FExx / U+FBxx) resolve to base
letters. Language is verified by counts: Sindhi-specific letters (ٻ ٺ
ٿ ٽ ڀ ڃ ڄ ڇ ڌ ڊ ڍ ڏ ڙ ڦ ڪ ڳ ڱ ڻ ۽ ۾), Shahmukhi-specific letters
(ݨ ݪ ے ۓ) and function-word probes. Calibration on fully-vocalized
Quranic Arabic (the Arabic verses in the Tilford drafts below): density
0.945, token-with-mark 1.000, marked-letter 0.613.

**Searches run.** Web search; Archive.org advancedsearch (21 queries,
6,098 unique text identifiers — `language:snd` 1,782, `language:pan`
24,670, `shahmukhi` 70, `شاہ مکھی` 5, `سنڌي` 663, `پنجابی` 379, quran /
tafsir / primer / poetry / bible queries — plus per-item `*_djvu.txt`
streaming over 2,591 priority items); Wikisource / Wikipedia / Wiktionary
APIs (`wikisource.org`: 272 Sindhi-letter titles and 801
Shahmukhi-letter titles fetched and analyzed; `sd.wikipedia`,
`pnb.wikipedia`, `pa.wikisource`, `pnb.wiktionary`; `sd.wikisource` and
`pnb.wikisource` do not exist as separate wikis); Hugging Face datasets
API (81 + 150 datasets across `sindhi` / `shahmukhi` / `punjabi` /
script-native queries; parquet / CSV / JSONL / raw sampling); GitHub
repo + raw-content inspection; Zenodo and figshare APIs; OpenITI corpus
listings (OpenITI Vectors v2: 9,507 works, mostly Arabic, some Persian;
no Sindhi or Shahmukhi collection surfaced); Quran.com
translations API (Sindhi translation 238 unvocalized); and the Sindhi
diacritization literature (SURJ 2011, IJACSA 2017, HAL 2010 thesis,
HEC-Khairpur 2019).

### The candidates

**1. Wikisource.org `شاھ جو رسالو` (Shah Jo Risalo, Trumpp 1866
edition) — the only public, redistributable, near-vocalized Sindhi text
(near-miss).**
URL `https://wikisource.org/wiki/شاھ_جو_رسالو` plus 14 sur subpages
(I–XI, XIII, XVI, XXV); all created 2023-07-08 by one editor. Index
page carries `{{PD-old}}`; header `override_editor = ارنيسٽ ٽرمپ
(1828-1885)`, `year = 1866`; author Shah Abdul Latif Bhittai
(d. 1752). Wikisource site licence CC BY-SA 4.0. **Volume:** 13,164
Arabic letters, 3,540 tokens (1,743 unique types; 1,732 carry marks),
7,721 harakat. **Vocalization:** density 0.587; token-with-mark share
0.959; marked-letter share 0.584; 440 lines of ≥20 letters — 421 at
≥0.5 marks/letter, 52 at ≥0.7, none at ≥0.9; line density p50 0.615,
p90 0.704; marks by codepoint: fatha 3,297, kasra 1,807, damma 1,072,
subscript alef (U+0656) 646, sukun 473, U+06E1 393, shadda 33.
**Language:** Sindhi — 411 Sindhi-specific letters (3.1% of letters),
zero Shahmukhi-specific letters, 240 Sindhi function-word probe hits
(6.8% of tokens; counts 116/81/33/6/3/1). **Gaps:** poetry only (11 of
the 30 surs, and only 14 subpages — page I carries 6,182 of the 13,164
letters); 4.1% of tokens (146; 11 types, one frequent type accounts for
120) carry no mark; per-letter mark rates for common consonants (noon
0.48, beh 0.50, teh 0.52) sit below the Arabic calibration
(0.56–0.65), while others match or exceed it (meem 0.95, reh 0.82,
seen 0.78, lam 0.70 vs 0.69/0.73/0.60/0.37). It is a small
near-vocalized poetic seed — **not** a fully vocalized running-text
corpus.

**2. Archive.org scan of the same Trumpp 1866 edition.**
`the-diwan-of-abd-ul-latif-shah-known-by-the-name-of-shaha-jo-risalo`
(creator Ernest Trumpp, date 1866, `language:snd`, collection
`opensource`; no `licenseurl`/`rights` field — public domain by date).
Full-edition OCR text layer (535,034 B, analyzed whole): 173,785 Arabic letters,
35,805 marks, density 0.206, token-with-mark 0.407, marked-letter 0.188;
line split: 171 lines ≥0.5 density (4,112 letters, 0.546), 3,563 lines
0.15–0.5 (88,869 letters, 0.275), 1,892 lines <0.15 (47,346 letters,
0.081); p50 0.207. The printed edition is vocalized, but the OCR layer
retains only a third of the marks — machine-OCR quality, not gold. It
is, however, the full public-domain scan behind the Wikisource
transcription.

**3. AMBILE Shah Jo Risalo (HF · Zenodo · GitHub) — partial
vocalization and a four-way licence conflict (fails both gates).**
- HF `ambile-official/AMBILE_Shah_Jo_Risalo_Labeled` (4,767 verses; card
  licence `cc-by-nc-4.0`; README: CC BY-NC 4.0): `Sindhi Arabic Perso`
  column samples at density 0.434, token-with-mark 0.867, marked-letter
  0.433 (320 rows across 5 row groups; 24,669 letters, 10,715 marks;
  fatha 4,789, kasra 3,911, damma 1,884, U+0656 36, U+06E1 28, shadda
  24, U+0657 19, sukun 18, U+0670 5).
- HF `ambile-official/Shah_Jo_Risalo_labeld` (43,779 verses; card
  licence `cc-by-nc-sa-4.0`): `poetry_text` column samples at density
  0.469, token-with-mark 0.851, marked-letter 0.468 (32,945 letters,
  15,445 marks).
- Zenodo 16991254 (4,767-verse CSV) and 16981361 (43,779-verse CSV)
  declare **CC BY 4.0**; GitHub repos
  `ambile-official/AMBILE_Shah_Jo_Risalo_Labeled` (LICENSE.md) and
  `ambile-official/Shah-Jo-Risalo-Labaeled` (LICENSE) carry **GPL-3.0**,
  while both READMEs state CC BY-NC 4.0; ambile.pk offers the data free
  of cost under site terms. Licence state contradictory → UNVERIFIED;
  owner decision required even before the partial-vocalization
  objection.
- Sibling `ambile-official/Wordnet_dataset` (GPL-3.0): the `word`
  column is word-level vocalized (density 0.397, token-with-mark 1.000,
  marked-letter 0.397; 2,019 letters sampled) — lexicon headwords, not
  running text. `ambile-official/Sindhi_Mega_Corpus_118_Million_Tokens`
  (card LGPL-3.0) links its data to a multi-GB Google Drive file (not
  downloaded).

**4. `amarfayazburiro/shah-sachal-sindhi-language` (GitHub) — matched
with/without-airab Risalo + Sachal poetry; partial and unlicensed.**
`Risalo(with-airab).txt`: 121,190 letters, 43,791 marks, density 0.361,
token-with-mark 0.724, marked-letter 0.361; matched
`Risalo(without-airab).txt`: same 121,190 letters, 412 marks, density
0.0034 (a parallel diacritized/undiacritized pair).
`ShahJoRisalo(Complete).txt`: 124,075 letters, density 0.353,
token-with-mark 0.706. `Sachal_Jo_Sindhi_Kalam(Complete).txt`: 202,943
letters, density 0.131, token-with-mark 0.382. `Corpus.txt`: 198,183
letters, density 0.134. No LICENSE file in the repo; `Read me.txt`
points only to fonts/installers. Fails licence and vocalization.

**5. Wikisource.org `سچل جو رسالو` (Sachal Sarmast Risalo).** 44 pages,
203,298 letters, 26,783 marks, density 0.132, token-with-mark 0.383,
23,515 Sindhi-specific letters (11.6%); partial only.

**6. Archive.org full-text sweep (2,591 priority items — quran /
tafsir / primer / poetry / bible queries plus licensed `language:snd`
and `language:pan` items).** 2,318 items yielded a `*_djvu.txt` text
layer (150 no djvu, 123 fetch errors); 969 carry a licence field. 883
items carry Sindhi script (≥3% Sindhi-specific letters; 873 with ≥1,000
Arabic letters: median density 0.0155, p90 0.038, max 0.387); 239 carry
Shahmukhi script (≥3% Shahmukhi-specific letters; 234 with ≥1,000
letters: median 0.0049, max 0.344). **Zero items in either script pass
density ≥0.4 with token-with-mark ≥0.7** (≥200 letters); 58 items have
≥5 lines at ≥0.5 density, all Arabic-verse carriers or partially marked
poetry/religious prose:
- the two Tilford Quran drafts (below) — density is entirely Arabic
  Quran verses;
- `the-diwan-of-abd-ul-latif-shah-known-by-the-name-of-shaha-jo-risalo`
  (Trumpp 1866 scan, 0.226; candidate 2);
- Sindhi poetry / religious scans: `shah-jo-risalo-shawani-sur-kaamod`
  0.133, token-with-mark 0.286, 51,013 letters, 39 lines ≥0.5;
  `20240701_20240701_1321` 0.131, 0.183, 66,617 letters, 49 lines
  ≥0.5; `deewan-e-parween` 0.099, 0.157, 104,511 letters, 5 lines
  ≥0.5 (public domain); `20240701_20240701_1324` 0.080, 0.166;
  `sd_hisn_almuslim` 0.075, 0.148 — partially marked, not vocalized
  running text;
- Shahmukhi/Urdu Quran translations
  (`al-quran-tarjama-ashraf-ali-thanvi` 0.091, token-with-mark 0.103,
  182,658 letters, 249 lines ≥0.5; `al-quran-shah-rafi-uddeen-dhelvi`
  0.081; the `quran-urdu-*` sets 0.060–0.063): vocalized Arabic verses
  inside unvocalized Urdu/Shahmukhi translation (the ≥0.5 lines are the
  Arabic ayat).
- The Tilford drafts (`ayah-companion-tilford-punjabi-manuscript`,
  `ayah-companion-tilford-sindhi-manuscript`): revision drafts, "not
  reviewed by native speakers", no licence field. Line-level split:
  vocalized lines are Arabic Quran verses (Punjabi draft: 5,770 lines
  ≥0.7 density = 298,885 letters at 0.960, zero Shahmukhi-specific
  letters; Sindhi draft: 2,380 lines ≥0.5 = 173,509 letters at 0.771,
  zero Sindhi-specific letters), while the Shahmukhi/Sindhi translation
  lines are unvocalized (8,630 lines / 556,058 letters at 0.00079;
  3,262 lines / 173,210 letters at 0.0099).

**7. Wikimedia projects (all unvocalized).**
- `sd.wikipedia`: random 30 pages — 47,364 letters, 596 marks, density
  0.0126, token-with-mark 0.045; 500 harakat-matching pages — 2,026,183
  letters, 16,135 marks, 0.0080, 0.029; highest-page density 0.158
  (Arabic names/Quranic content).
- `pnb.wikipedia` (Shahmukhi): random 30 pages — 103,238 letters, 1,090
  marks, 0.0106, 0.038; 500 harakat-matching pages — 3,545,571 letters,
  47,336 marks, 0.0134, 0.030; highest 0.146 (Arabic quotes).
- `pa.wikisource`: 75 harakat Page-namespace pages — 13,885 letters,
  119 marks, 0.0086, 0.027; max 0.138 (a 160-letter primer page).
- `pnb.wiktionary`: 30 harakat pages — 1,951 letters, 71 marks, 0.036
  (word-level entries).
- `wikisource.org` enumeration: 272 Sindhi-letter titles fetched — only
  the three `شاھ جو رسالو` pages pass (letters ≥200, density ≥0.4,
  token-with-mark ≥0.7); 801 Shahmukhi-letter titles fetched — zero
  pages pass (top 200+-letter page: 1,003 letters, density 0.155,
  token-with-mark 0.366; the rest are single-couplet snippets <200
  letters).

**8. Hugging Face datasets (all unvocalized).**
- `arnizamani/Sindhi-texts-big-dataset` (MIT): blogs 0.012; dictionary
  vol 1–3 0.016/0.011/0.014; sindhiadabiboard.org Articles 0.008–0.056;
  Dictionaries 0.007–0.034; quran.sindhsalamat.com 14 Sindhi
  Quran/tafsir files: 0.0086–0.082, max `noorul_quran.txt` 0.082 at
  token-with-mark 0.259 (Arabic ayat included); all others 0.009–0.027.
- `aakashMeghwar01/sindhi-corpus-505m` (Apache-2.0): 0.0096 / 0.0094
  (454,452 + 359,185 chars sampled).
- `Kashif786/sindhi-multilingual-gold-corpus-raw` (MIT): 0.0083,
  0.0187; `Kashif786/Sindhi-Wikipedia-Clean-CPT-2026` (MIT): 0.0101
  (1.11M letters).
- `wafaali786/sindhi-text-corpus`: 0.0121, 0.0104;
  `sherrycodes911/Sindhi-NLP-Corpus` (CC BY-SA 4.0): 0.0118.
- `SindhiLanguageorg/Sindhi-Open-Lexicon` (CC BY 4.0): definitions
  0.011; headword-variant column 0.075 (word-level).
- `fahadqazi/sindhi-parallel-scripts` (CC BY 4.0): gated (HTTP 401);
  `InfoBayAI/Punjabi-Non-STEM-Textbook-Dataset` (CC BY 4.0): gated (not
  probed); `SLPG/Punjabi_Transliteration_Corpus`: empty repo;
  `shoaibtahir72/Punjabi-Shahmukhi-Sentences` (MIT): empty repo (only
  .gitattributes + README).

**9. Shahmukhi text repositories (all unvocalized).**
- `suhail-datascience-ai/punjabi-shahmukhi-nlp-rag` train split (MIT;
  Shahmukhi confirmed — 8,287 Shahmukhi-specific letters in 163,756
  letters): density 0.0054, token-with-mark 0.019.
- `KokunoYumeto/OpenLogic-pnb-Arab-PK` (CC BY 4.0): 0.0142, 0.050.
- `harkseehra/masnavi_shahmukhi`: 0.001–0.0065 (six books, ~195k
  letters each).
- `sabdul111/Punjabi-Simplification-Corpus` (PUSIM): 0.035 / 0.024.
- `toqeerehsan/Punjabi-Word2Vec-Embeddings` (GPL-3.0): models only;
  `amarfayazburiro/sindhi-corpus` word_list.txt: 0.303, token-with-mark
  0.599 (word-list, not running text; no licence);
  `muteeurahman/RawSindhiCorpus`: .rar archive not extracted.
- Zenodo 22714462 `Urdu-Punjabi Eval v0.1` (Apache-2.0): items.jsonl
  2,551 chars, 408 Arabic letters, 0 marks; Zenodo 19614245
  Urdu–Shahmukhi lemmatization (CC BY 4.0): 1,128,582 letters, 11,927
  marks, 0.0106, no line ≥0.5; Zenodo 15868719 SMAjram (CC BY 4.0):
  synthetic Shahmukhi OCR character images — not running text; Zenodo
  23426722 (MUKHI paper — states Shahmukhi is unvocalized and builds
  rule-generated Shahmukhi from Gurmukhi over FLORES+ 2,009 sentences).
- `vernacula-phonemizer` PR #788: ~7k gated Wikipedia-title + Kaikki
  Shahmukhi word→IPA pairs — pronunciation lexicon, not harakat gold.
- Figshare `sindhi` / `shahmukhi` searches: papers/figures only.

**10. Academic (unreleased — the only known fully-diacritized Sindhi
mass).**
- Mahar, Memon & Shaikh 2011, *Sindh Univ. Res. J.* 43(2):119–126:
  CSJR (Shah Jo Risalo) 27,360 words / 10,894 types / 1,809 critical;
  CMSL (modern Sindhi) 2.92M tokens / 146,118 sentences. No download
  link, repository or licence statement.
- Shaikh, Mahar & Mahar 2017, *IJACSA* 8(4) paper 22: manually built
  265,257-word corpus — 49,462 fully diacritized words (8,326
  sentences), 93,188 partially diacritized, 122,607 undiacritized; no
  public release.
- Shaikh 2019 (HEC/Khairpur thesis, `prr.hec.gov.pk` 16504): same
  corpus; explicitly notes no systematically developed Sindhi
  diacritized corpus was available online.
- Malik 2010 (HAL `tel-00502192`): Punjabi/Shahmukhi–Gurmukhi test set
  — 500 couplets / 5,069 words of Waris Shah's *Heer* typed in 2004 and
  supplied with the necessary diacritics, plus a stripped twin; Seraiki
  set 500 sentences / 2,087 words with diacritics restored. Thesis says
  resources are "freely available on the Web" at `puran.info/PMT`, but
  the domain is now repurposed (dead) and no data file or licence was
  retrievable.

**Verdict: NO VERIFIED SOURCE; nothing staged.** No public,
redistributable, fully harakat-vocalized Sindhi or Punjabi Shahmukhi
corpus of running text exists in any source checked. **Shahmukhi** has
no vocalized text of any size (all corpora and Wikisource snippets are
unvocalized or a few marked words). **Sindhi** has one genuinely public,
redistributable, near-vocalized poetic text (Wikisource `شاھ جو رسالو`,
Trumpp 1866; PD-old + CC BY-SA 4.0; 3,540 tokens; 95.9% tokens marked)
and one partial, licence-conflicted large dataset (AMBILE Shah Jo
Risalo). Neither is a fully vocalized running-text corpus; R5 stays
parked and the record is not planned (the probe is complete).

## What would unblock

- A public release, with a licence record, of a Sindhi diacritization
  corpus (the SURJ/IJACSA CSJR+CMSL or the 265k-word Khairpur corpus) —
  the only known fully-diacritized Sindhi mass — or an authored
  fully-vocalized Shahmukhi text (e.g. the Malik 2010 5,069-word Heer
  set).
- A community intake (B8) offer of licensed vocalized Sindhi or
  Shahmukhi running text (prose, not only classical poetry).
- Owner decision on whether a poetry-only small seed is worth pursuing:
  the Wikisource Trumpp Risalo (3,540 tokens, 421 lines ≥0.5 density)
  could be the start of a small Sindhi poetry eval slice *if* the
  partial marking (4.1% unmarked tokens; consonant gaps) and the
  single-register caveat are acceptable; the full Trumpp 1866 scan on
  Archive.org would need re-transcription (OCR density 0.206 only).
  A Shahmukhi eval slice has no source at all — human annotation (the
  R2/R4 seed-kit path) is the only route, and Shahmukhi's loose
  vocalization conventions make gold stability the binding problem.
- Re-probe when a candidate source is offered.

## Steps

1. [x] Desk probe (this file).
2. [ ] Re-probe when a candidate source is offered (community intake
       B8 / a licensed source).
3. [ ] On a verified source: unit census + conventions law + eval
       slice build → clean-room direct-gold.
