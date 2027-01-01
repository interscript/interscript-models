# WO69 — B8: prove the contribution story (3 community languages)

Status: COMPLETE (candidates) — owner approved 2027-01-01 (issue #636 "approve all"); three languages trained + evaluated, all three gates PASS; IMF candidate zips + conformance vectors staged at `isx-training:/wo69-b8/`; release/versions owner-gated
Intake doc: WO86 — landed (`docs/contributing-language.md`; #593, #597)

Goal: three external-contributor languages go end-to-end through the
2-YAML path (corpora + recipe), landing as shipped models without
framework forks.
Method: pick 3 candidate languages with licensable corpora and clear
ambiguity classes; run the doctrine (WO62) to recommend recipes;
execute via the spine; document friction; fix the spine, not the fork.
Acceptance: 3 languages shipped; friction log resolved into spine PRs.

## Scope status (2027-01-01)

- WO86 landed: the intake guide (#593) and the two dry-run gaps it found
  (#591/#592, fixed in #597). The guide names **no candidate languages**;
  its worked example is the shipped `fas-dia` + `fas-diac` pair, and the
  full onboard of a new language is explicitly left as needing "a real
  licensed dataset + GPU time".
- WO105 item 10 records B8 (WO69) as PLANNED. ROADMAP-2027's R1–R5
  lines are separately tracked and none is a candidate here (R2/R4 are
  in human annotation; R3 has no verified source; R5 parked; Khmer
  B7/WO68 has an unverified MekongPhon licence). None of the ROADMAP §5
  rejected/deferred candidates is proposed.
- No open `Data offer` issues exist in the tracker (searched 2027-01-01).
  The shortlist is drawn from public, licence-clean corpora; a real
  contributor offer takes precedence over it.
- Zero-GPU probe run 2027-01-01 (public downloads only; no training, no
  GPU, no staging): exact URLs/revisions/licences, row counts, integrity
  checks, ambiguity measurements and baselines are recorded below.

## Shortlist — 3 picks (owner/source pick required)

| # | language | task | source (revision) | licence | status |
|---|---|---|---|---|---|
| 1 | Vietnamese (`vie`) | diacritization | `Owennn298/vietnamese-diacritics-restoration` (d7577abf5b9a40a26103835a0ff02e14988c5c7d) | CC-BY-4.0 | VERIFIED — no waiver, no open provenance question |
| 2 | Burmese (`mya`) | transliteration (romanization) | `DatarrX/burmese-4way-romanization` (e474bb11d0c6b193cdb5801619ef344826222c74) | CC-BY-4.0 | VERIFIED — sentence-origin provenance question (intake to contributor) |
| 3 | Maltese (`mlt`) | g2p | `jake-anto/wiktionary` `sounds/part=misc/data_0.0.parquet` (4952b37aa5e8259eccd4b06a60c45a4d316efcaa) | CC-BY-SA-4.0 | VERIFIED (SPDX-open) — ShareAlike weights note needs owner review |

The three cover the three contract task kinds (`diacritization`,
`transliteration`, `g2p`) and three script situations (Latin with tone
marks; Myanmar script with an existing ALA-LC map; Latin with a
community IPA lexicon). All three are small ByT5 direct-gold models and
encode in the 2-YAML path with **no framework fork** (the existing
generic `{src,tgt}` seq2seq trainer is reused; see Friction).

**Reserve (swap candidates; fully probed where noted):** Māori `mri`
diacritization (Wikipedia plaintext, CC-BY-SA-4.0; probed below);
Hawaiian `haw` diacritization (same family, smaller); Welsh `cym` g2p
(Wiktionary; 6,408 clean single-pronunciation words); Kabyle `kab` g2p
(CC0 card but rule-generated labels + upstream no-licence → gate only);
two gated CC-BY-4.0 HF datasets (Bambara/Mossi/Dyula; Sindhi).

### Pick 1 — Vietnamese (`vie`) · diacritization

**Source & licence.** https://huggingface.co/datasets/Owennn298/vietnamese-diacritics-restoration
revision `d7577abf5b9a40a26103835a0ff02e14988c5c7d` (last modified
2026-11-30). Licence **CC-BY-4.0** (HF cardData read 2027-01-01).
Provenance (card): targets are real Vietnamese text — sentences from 34
2025 administrative-reorganisation resolutions (legal normative
documents are not subject to copyright in Vietnam, IP Law Art. 15) and
official administrative-unit names (sources `dvhcvn/20250701`, GitHub
MIT, and `Owennn298/vietnam-admin-units-2025`, HF CC-BY-4.0); inputs
are generated deterministically by stripping diacritics (đ→d). Author:
Phan Tiến Đạt (Owennn298). Attribution required (CC-BY).
Fetched 2027-01-01: `train.parquet` sha256
`5f02a1a5cbac21bb8585e170cc8e4f77013827144dafdd9721c14b6784cd40b1`,
`validation.parquet`
`10c37de2b68741ecdf63a7938f00e3ca06d2ceb864012d2bef804fed5c32ed4f`,
`test.parquet`
`a353b6c3cdc51fddf85892f9f3959e21688a15f95c17ec4e6053f9d96035b54d`.

**Probe (2027-01-01).** Splits: train 10,403 (legal 2,879 / place
7,524), validation 1,263 (334 / 929), test 1,427 (413 / 1,014); 13,093
rows total. 100% of rows satisfy `strip_diacritics(target) == input`;
token counts align 1:1 (0 mismatches); 0 duplicate `target` strings; 0
validation/test `target` overlap with train. Test = 1,427 rows /
73,693 chars (≥ 500 parity floor).
Local baselines on test: identity (copy input) word accuracy 0.108,
EM 0.000, CER 0.2278; dictionary baseline (train most-frequent
case-insensitive token map) word accuracy 0.898, EM 0.387, CER 0.0536
(per source: legal 0.918, place-name 0.807). The dataset card reports
dictionary 0.911 / 0.428 and a BiLSTM 0.955 word acc / 0.581 EM; our
recomputation differs from the card's dictionary protocol, so the WO
must recompute and freeze the anchor.

**Ambiguity classes.** Vietnamese tone marks (ngang unmarked / huyền /
sắc / hỏi / nặng), vowel-quality marks (ă â ê ô ơ ư), đ; contextual
word-sense homographs; proper place names (hardest: dict 0.807 vs legal
0.918); legal-administrative register. Rows carry a per-row `ambiguity`
ratio and `difficulty` tier (test: easy 253 / medium 371 / hard 803).

**Recipe & eval.** `corpora/vie-dia.yaml` (id `vie-dia`, task
`diacritization`): upstream `hf-dataset` source (`revision: d7577abf…`,
CC-BY-4.0, attribution) + staged bucket splits
(`Interscript/isx-training/<run-id>/{train,test}.jsonl`, `{src,tgt}`
rows, sha256-pinned). `recipes/vie-diac.yaml` (id `vie-diac`, model
`byt5-small`), stage `sft` → `legacy:interscript-train/train_fas_diac_hf.py`
(the existing generic jsonl trainer reads `/ckpt/<run-id>/{train,test}.jsonl`
unchanged), params `{epochs: 3, bs: 16, accum: 2, gate: <pre-registered>}`.
Gates: `quality: {cer_max: <pre-registered, < dictionary 0.0536>}` (e.g.
≤ 0.03, fixed before training), `convention: row-mean`, `anchor:` this
WO's pre-registration, `parity: {mode: single-row, agree_min: 0.98,
three_way: true}`. Eval split = the dataset's 1,427-row test; report
`legal_text` vs `place_name` separately (plus difficulty tiers).
Release naming: `vie-vocalized-…` (target tag `vocalized`; version
owner-stated).

**Effort.** Staging minutes; ByT5-small on 10.4K rows, 3 epochs ≈ 1
GPU-h class; export + conformance vectors + gates < 1 GPU-h; total
≤ 0.5 GPU-day.

**Gate.** Owner source pick + GPU launch approval. Licence verified
clear — no waiver, no open provenance question: this pick can run
end-to-end on the documented path once the owner approves.

### Pick 2 — Burmese (`mya`) · transliteration (romanization)

**Source & licence.** https://huggingface.co/datasets/DatarrX/burmese-4way-romanization
revision `e474bb11d0c6b193cdb5801619ef344826222c74` (last modified
2026-12-17). Licence **CC-BY-4.0** (HF cardData read 2027-01-01).
Publisher: DatarrX Foundation (Khant Sint Heinn). Provenance (card):
Burmese sentences paired with four romanization systems; romanizations
generated with Transcribe (ThihaAK) and "manually reviewed and checked
by the DatarrX team". Attribution: DatarrX Foundation; acknowledge
ThihaAK / Transcribe. File `data.jsonl` sha256
`26714c6af93627da5aa6442bae985e9ec596c74d3c6891ee38b49aa09361ba62`
(1,227,782 B).
**Provenance gap (gate):** the card does not state where the 2,500
Burmese sentences came from (not `DatarrX/my-sentences-3K` — 0/2,500
overlap) and the depth of the manual review is claimed, not evidenced —
intake question to the contributor plus a spot-check against the
authority table/map in triage.

**Probe (2027-01-01).** 2,500 rows (unique `line_id` 0001–2500), columns
`line_id, burmese, ala_lc, bgn_pcgn, mlcts, okell`; no duplicate
`burmese`; no held-out split supplied. Mean whitespace items: burmese
3.9, ala_lc 15.01, bgn_pcgn 4.0, mlcts 15.04, okell 4.0.
Map probe: ran the shipped `interscript` 3.9.6 + `interscript-maps`
3.3.2 `alalc-mya-Mymr-Latn-2011` over all 2,500 sentences — 2,344
(93.8%) outputs still contain unconverted Myanmar codepoints (the WO20
coverage-audit finding groups: the ဈ jha family, ည ဋ ဌ ဍ ဎ အ missing
rules, ဲ, ော်, …), only 156 convert completely, and 126 (5.0%) match
the dataset `ala_lc` after space/case normalisation (the fully converted
ones differ only in word division/spacing). The existing map is a
partial baseline, not a reproduction of the column; only ALA-LC has a
Burmese map (`alalc-mya-Mymr-Latn-2011.isc`) — no BGN/PCGN, MLCTS or
Okell map exists in maps.

**Ambiguity classes.** Orthographic vs phonetic standards: ALA-LC 2011
and MLCTS 1980 (spelling-based, syllable-spaced) vs BGN/PCGN 1970 and
Okell 1969 (sound-based, word-spaced; Okell marks tone with accents);
Burmese voicing/sandhi, reduced vowels, tones, word division; map
underdetermination documented by the WO20 audit.

**Recipe & eval.** `corpora/mya-roman.yaml` (id `mya-roman`, task
`transliteration`), upstream hf-dataset + staged bucket splits. Target
pick: **BGN/PCGN** (`bgn_pcgn`) for the `latn` model — sound-based, the
practical romanization standard, no existing map; keep `ala_lc` as the
map baseline / map+model lane. Pre-registered split (no split in the
card): `sha256(line_id) mod 4 == 0` → 642 test / 1,858 train (≥ 500
parity floor; 23,306 test BGN/PCGN chars, 25,237 test Burmese chars).
`recipes/mya-latn.yaml` (model `byt5-small`, stage `sft` →
`legacy:interscript-train/train_fas_diac_hf.py`, params `{epochs: 3,
bs: 16, accum: 2, gate: <pre-registered>}`), gates:
`quality: {per_max|cer_max: <pre-registered before training>}`,
`convention: row-mean`, anchor = this WO's pre-registration, parity
`{mode: single-row, agree_min: 0.98, three_way: true}`. Release naming:
`mya-latn-…` (target tag `latn`; version owner-stated). A second recipe
on `okell` or `ala_lc` is optional after the first ships.

**Effort.** Staging minutes (deterministic split + 4-column targets; sha
pin). ByT5-small on 1,858 sentence pairs ≈ < 1 GPU-h; export +
conformance + gates < 1 GPU-h; total ≤ 0.5 GPU-day. Risk: small corpus
(2,500 sentences) — a path-proof model, not a SOTA claim; pre-register
the gate realistically.

**Gate.** Owner source pick + contributor provenance answer (or owner
acceptance of the dataset-level CC-BY-4.0 with the provenance note) +
GPU launch approval. Licence verified (CC-BY-4.0) — no waiver.

### Pick 3 — Maltese (`mlt`) · g2p

**Source & licence.** English Wiktionary structured dump:
https://huggingface.co/datasets/jake-anto/wiktionary revision
`4952b37aa5e8259eccd4b06a60c45a4d316efcaa` (last modified 2026-07-28;
English Wiktionary dump 2026-07-06, parsed with wiktextract); table
`sounds`, file `sounds/part=misc/data_0.0.parquet` sha256
`e6a6c669ee1eb7e5cb66180174046c5f97632a0dd48c0c5c3c23f3f20a565cff`
(25,006,769 B; 1,956,772 rows). Licence **CC-BY-SA-4.0** (HF cardData
read 2027-01-01; Wiktionary content; attribution to Wiktionary
contributors).
**Extraction rule.** `lang_code == "mt"`, `ipa` present; drop words
containing `-` or spaces (affixes/phrases); keep words with exactly one
distinct IPA string and that string phonemic `/…/` → **13,470 words**
(from 21,529 `mt` rows with IPA / 15,926 raw `mt` words).

**Probe (2027-01-01).** Word-level hash split
`sha256(word) mod 10 == 0` → 12,162 train / 1,308 test (test 15,954 IPA
chars; ≥ 500 parity floor). Ambiguity classes (measured on the 13,470
words): stress is not predictable — 8,330 penultimate / 3,634 final /
389 antepenultimate / 1,117 unmarked; vowel length marked in 6,145
(45.6%); silent `h` (404 words with h, only 60 with h/ħ in the IPA) and
`għ` (106 words, 100 /ħ/, 6 silent); final devoicing (960 words end in
a voiced-obstruent letter; e.g. `bajd` → /bajt/, `Albaniż` →
/al.baˈniːs/, `drenaġġ` → /drɛˈnat͡ʃ/); loanword strata
(Sicilian/Italian/English; e.g. `kċina`, `boksing`, `Chad`); optional
epenthetic `(ɪ)`; `q` = /ʔ/, `x` = /ʃ/.

**Recipe & eval.** `corpora/mlt-g2p-dict.yaml` (id `mlt-g2p-dict`, task
`g2p`) with upstream hf-dataset + staged bucket word-pair splits
(`{src: word, tgt: /ipa/}`). `recipes/mlt-g2p.yaml` (model `byt5-small`,
stage `sft` → `legacy:interscript-train/train_fas_diac_hf.py`, params
`{epochs: 3, bs: 16, accum: 2, gate: <pre-registered>}`), gates:
`quality: {cer_max|per_max: <pre-registered before training>}`,
`convention: row-mean`, anchor = this WO's pre-registration, parity
`{mode: single-row, agree_min: 0.98, three_way: true}`. Eval = the
1,308 held-out word types. Release naming: `mlt-phonemic-…` (broad
`/…/` target; target tag assigned from decode evidence per WO87;
version owner-stated).

**Effort.** Staging minutes (filter + canonicalise + sha pin). ByT5-small
on 12.2K short pairs ≈ < 1 GPU-h; export + conformance + gates < 1
GPU-h; total ≤ 0.5 GPU-day.

**Gate.** Owner source pick + CC-BY-SA-4.0 ShareAlike weights note owner
review (precedent: `fas-ganjoor` CC BY-SA 3.0 owner-reviewed 2026-10-25;
`tashkeela` copyleft lane) + GPU launch approval. SPDX-open: no
`license_review` waiver needed.

## Reserve candidates (swap options)

### Māori (`mri`) · diacritization (macron restoration)

- Source: https://huggingface.co/datasets/ffatty/plaintext-wikipedia-full-maori
  revision `95f9b6fbdcf6e1a9f592b0fa2c71253df26f3f94` (2026-12-20);
  `data/miwiki_01_of_01.txt.gz` sha256
  `face078435858e02ac8cb8b39eddb09bb91caf226e8e98c0c7378a4b46783be8`
  (818,869 B); **CC-BY-SA-4.0**; Wikimedia `miwiki` dump via the
  PlainTextWikipedia converter (cheeseonamonkey/PlainTextWikipedia; code
  MIT); attribution to Wikimedia contributors + ShareAlike note.
- Probe (2027-01-01): 8,117 articles, 4,373,977 chars, 748,537 tokens;
  18.25% of tokens carry a macron; 1,410 ambiguous base types (4.7%)
  covering 56.7% of tokens (te/tē, o/ō, he/hē, ko/kō, ki/kī
  19,058/3,329, i/ī, e/ē, a/ā 8,809/3,587, nga/ngā 10,305/821, whānau
  1,645/89, kōrero 1,413/58); 0.79% of tokens are bare variants where
  the macron form dominates (label noise).
- Split: article-level `sha256(title) mod 10 == 0` → 793 test articles;
  drop articles with macron density < 2% (122) and sentences < 8 chars;
  sentence rows 38,365 train / 3,976 test (663,145 / 63,403 tokens).
  Baselines on test: identity (bare input) CER 0.0467; dictionary
  baseline (train most-frequent marked surface per bare word) token
  accuracy 0.9066, token-edit char error 0.0215.
- Recipe: `mri-diac` (diacritization), model `byt5-small`; eval = 3,976
  sentence rows; prep script needed (sentence split, heading/markup
  clean, dedupe, sha-pinned shards).
- Effort: ~2–4 GPU-h class; ≤ 1 GPU-day with staging + export.
- Gate: owner source pick + CC-BY-SA-4.0 ShareAlike note + GPU. Swap
  this in for pick 3 if the owner wants an Indigenous/revitalization
  language and a second diacritization line.

### Hawaiian (`haw`) · diacritization

- https://huggingface.co/datasets/ffatty/plaintext-wikipedia-full-hawaiian
  revision `64f07af1dfa389546ccc65e4391d2b37327d2992`;
  `data/hawwiki_01_of_01.txt.gz` sha256
  `79b939466c4ca8d3ae0db48aed0780666b6cf34fcad3e61d0cdbb0146b1b24f4`;
  CC-BY-SA-4.0.
- Probe: 3,013 articles, 469,741 tokens, 14.48% macron tokens; 559
  ambiguous base types (1.9%) covering 48.1% of tokens (ka/kā
  29,291/183, i/ī, ma/mā, o/ō, na/nā, a/ā, ʻo/ʻō, ke/kē); 0.62% bare-
  variant noise; heavier wiki-table residue (`{|` 151) and smaller
  corpus → reserve behind Māori.

### Welsh (`cym`) · g2p

- Same `jake-anto/wiktionary` `sounds` file, `lang_code == "cy"`:
  6,408 single-pronunciation phonemic non-hyphen words (of 15,055
  phonemic words; 8,647 multi-variant, mostly North/South Wales dialect,
  only 2.2% tagged); CC-BY-SA-4.0. Minority/community language with a
  clean untagged single-pronunciation set; ambiguity: unmarked vowel
  length, stress, `y`. Smaller than Maltese → reserve.

### Kabyle (`kab`) · g2p (licence gate)

- `taqbaylit/kabyle-g2p-training-data` revision
  `88418677e1fa1c6edcbad8c59af1e2b05c8eb33f` (2026-07-22; same SHA as
  `boffire/kabyle-g2p-training-data`), **CC0-1.0** on the card, 59,461
  pairs (59,462 lines); Kabyle (Berber) community language; README
  documents clear ambiguity classes (spirantisation of k/g/b/d/t with
  blocking contexts, gemination, emphatics, schwa/allophony).
- Gate: labels are generated by the rule-based `orthography2ipa` (not
  human gold), and the upstream audio dataset
  `boffire/kabyle-piper-22khz` declares no licence (`license: null`)
  while the G2P card claims CC0 "inherited from source"; text sources
  include Tatoeba (CC-BY-2.0). Not licence-clean / authority-derived
  until the owner rules; ask for a human-verified eval slice as well.

### Gated HF datasets (owner access acceptance needed)

- `Uriath/g2p-african-languages` — Mooré (`mos`), Bambara (`bam`),
  Dioula (`dyu`); CC-BY-4.0; 10K<n<100K; `gated: manual`; unreviewed
  (README 401).
- `DanishMahdi/SND_G2P` — Sindhi; CC-BY-4.0; 99,676 train rows;
  `gated: manual`; unreviewed (README 401). Sindhi G2P is orthogonal to
  the parked R5 vocalization line.

## Considered and rejected / blocked (probe evidence)

| source | licence state | why not |
|---|---|---|
| `bumie-e/Yoruba-diacritics-vs-non-diacritics` (rev 689665cc…, 676,908 rows) | GPL-3.0 declared | content is Watch Tower (JW.org) Yoruba literature — probe rows show Jèhófà, Ìwé Mímọ́, iṣẹ́ ìwàásù; the uploader's GPL-3.0 claim is unsupported and JW content is terms-of-use restricted (MENYO-20k excludes JW for that reason) → not licence-clean |
| `Natashadonoh/yoruba-diacritic-restoration-dataset` | CC-BY-NC-4.0 | non-commercial → blocked; derived from MENYO-20k (non-commercial) |
| `alakxender/dhivehi-transliteration-pairs` (rev f695b378…, 187,908 rows) | MIT declared | card README says content remains the property of owners, "research and educational purposes"; six Maldivian news sources (hex-decoded `src`: avas.mv, mihaaru, sun.mv, vaguthu, oneonline, adduLive); accuracy self-assessed by automatic checks → licence claim contradicted; not clean |
| MekongPhon Lao/Khmer (`byu-matrix-lab/MekongPhon`) | UNVERIFIED | GitHub API `license: null`; repo has no LICENSE; LREC 2026 paper states release without a licence; Khmer is WO68's line; Lao blocked until terms read (Wiktionary Lao only 2,307 words with dialect variants) |
| `ctnlpr/tamil-g2p-pairs` | none | no licence; labels declared silver (rule-generated) |
| `ta4tsering/Tibetan_transliteration_wylie_datasets`, `surafelabebe/amharic_new_with_phonemes-v1`, `yammdd/vietnamese-diacritic-restoration-corpus`, `TutlaytAI/AjamiXTranslit`, `TigreGotico/mirandese_g2p` | none | no licence on the card; several trivially small |
| `ghanaopenai/ghana-speech-ipa` (369,347 clips, 42 languages), `AfriSpeech/african-speech-ipa` (141 languages) | CC-BY-4.0 | IPA is machine-derived (CTC ASR recogniser / rule phonemiser) → weak supervision only, no human gold eval; curriculum material, not direct-gold |
| `GoktugD/turkish-diacritics-restoration-1m` | CC0-1.0 | template-based synthetic generation (`source_type=synthetic_rule_based`), not natural text; not a community-intake language |
| `Saugatkafley/Nepali-Roman-Transliteration` (MIT, 2.4M word pairs) | MIT | README has no prose; provenance of the word list undocumented; reserve only if provenance is confirmed |

## Owner decision required (exact)

Nothing below has been trained, staged or published. The issue stays
open until the owner decides and the execution WO runs.

1. **Source pick.** Confirm the three languages/sources from the
   shortlist. Recommended default: Vietnamese (`vie-diac`), Burmese
   (`mya-latn`, BGN/PCGN target), Maltese (`mlt-g2p`). If the owner
   prefers an Indigenous/revitalization language or a second
   diacritization line, swap pick 3 → Māori (`mri-diac`, reserve,
   fully probed).
2. **Licence acknowledgements.** (a) CC-BY-4.0 attribution strings:
   Vietnamese — Phan Tiến Đạt / Owennn298; Burmese — DatarrX Foundation
   (Khant Sint Heinn), acknowledge ThihaAK/Transcribe. (b) CC-BY-SA-4.0
   ShareAlike weights-dependency note for the Wikimedia-derived pick
   (Maltese Wiktionary or Māori Wikipedia) — owner review as for
   `fas-ganjoor` (CC BY-SA 3.0, owner-reviewed 2026-10-25). No source
   on the shortlist needs a `license_review` waiver (all SPDX-open; the
   licence gate clears).
3. **Burmese provenance closure.** Authorise the intake question to
   DatarrX on the origin of the 2,500 Burmese sentences (not stated in
   the card), or record owner acceptance of the dataset-level CC-BY-4.0
   with that provenance note.
4. **GPU launch approval.** Three small ByT5 direct-gold runs (≤ 2
   concurrent big-GPU apps; HF Jobs `--detach`, `--timeout >= 4h`, step
   checkpoints; est. ~1–2 GPU-h class each, ~3–6 GPU-h total).
5. **Versions and model ids** are owner-stated at release
   (`vie-vocalized-…`, `mya-latn-…`, `mlt-phonemic-…`;
   `mri-vocalized-…` if swapped). No version number is picked here.

**Licence-clear without a waiver:** Vietnamese has a verified CC-BY-4.0
licence with no open provenance question (legal texts public-domain by
statute; admin-unit inputs MIT / CC-BY-4.0) and can go end-to-end once
the owner approves the source pick and the GPU launch. None of the three
picks is blocked by a licence, so the gate is a decision, not a waiver.

## Proposed next WO (owner opens; not launched here)

WO108 — B8a: Vietnamese `vie-diac` end-to-end (the first of the three):
1. Stage `Interscript/isx-training/<run-id>/{train,test}.jsonl`
   (`{src,tgt}`) from the pinned HF parquet; sha256 + rows recorded in
   `corpora/vie-dia.yaml` (upstream source rev `d7577abf…`, attribution).
2. Pre-register `recipes/vie-diac.yaml` gate before any training:
   `cer_max` below the measured dictionary baseline 0.0536 (e.g. ≤ 0.03),
   convention `row-mean`, anchor this ledger, parity single-row 0.98
   three-way; `isxml validate` + `isxml plan` dry-run.
3. HF Jobs ByT5-small SFT (3 epochs), export IMF, frozen conformance
   vectors (the shipped template has 11 rows; the validator requires
   ≥ 1), `isxml gate`, owner-gated publish.
4. Then B8b `mya-latn` (BGN/PCGN) and B8c `mlt-g2p` (or `mri-diac`),
   recording friction into spine PRs.

## Friction found while scoping (carry into spine PRs; not fixed here)

1. **Trainer routes are bucket-resident and language-named.**
   `isxml plan` derives the script basename from `route:` and runs
   `python /ckpt/<run>/<script>`; the `legacy:` path is not resolved from
   interscript-train. `recipes/urd-g2p.yaml` names
   `legacy:interscript-train/train_urd_g2p_hf.py`, which is not present on
   interscript-train main (gh API 404, 2027-01-01). The repo-hosted
   generic seq2seq trainer is
   `train_fas_diac_hf.py` (reads `/ckpt/<run>/{train,test}.jsonl`
   `{src,tgt}`, computes row-mean CER, `U_GATE`); it is reusable as-is
   for diacritization, G2P and transliteration, but the name, default
   `U_RUN` and verdict text are Persian/Urdu-specific.
   Spine ask: register a language-agnostic ByT5 seq2seq stage/route.
2. **No `transliteration` recipe exists yet** even though the contract
   accepts the task kind; `mya-latn` would be the first (validate in the
   WO; the contract path is already in place).
3. **Registry is partial:** `corpora/` holds 14 YAML entries (+ 2
   eval-slice dirs), `recipes/` only 5 (ara/fas/heb/urd-diac + urd-g2p);
   many shipped models have no 2-YAML pair. The intake guide's "smallest complete pair" is
   `fas-dia` + `fas-diac`, i.e. the contributor path has one template.
4. **Recipe pin vs source revision:** the recipe corpus ref must be
   `name@YYYY-MM-DD` or `@v1`; the upstream HF revision SHA goes in the
   corpus source `revision:`; the staging WO must record both.
5. **Map coverage (Burmese):** `alalc-mya-Mymr-Latn-2011` leaves 93.8%
   of the 4-way sentences with unconverted Myanmar codepoints (the WO20
   audit's 8 finding groups); if the Burmese pick proceeds, decide
   whether the missing rules are a maps-side PR (authority table) in
   addition to the learned model.


## B8 execution — owner approval and pre-registration (2027-01-01)

Owner decision (2027-01-01, issue #636 "approve all"): the three recommended
picks confirmed — Vietnamese (`vie-diac`), Burmese (`mya-latn`, BGN/PCGN),
Maltese (`mlt-g2p`); the attribution strings accepted (Vietnamese — Phan
Tiến Đạt / Owennn298; Burmese — DatarrX Foundation, Khant Sint Heinn,
acknowledge ThihaAK/Transcribe); the CC-BY-SA-4.0 ShareAlike
weights-dependency note owner-approved (Maltese; the `fas-ganjoor` lane);
Burmese provenance question **accepted with note** (dataset-level
CC-BY-4.0 with the card-gap note recorded in `corpora/mya-roman.yaml`; the
intake question to the contributor stays open); GPU launch approved.
Versions/model ids remain owner-stated at release — nothing here picks a
version.

Staging (2027-01-01): `scripts/stage_b8_wo69.py` rebuilt the pinned
`{src,tgt}` splits from the upstream files after re-verifying every
upstream sha256 against the probe record (`vie` parquet `5f02a1a5…` /
`10c37de2…` / `a353b6c3…`, `mya` data.jsonl `26714c6a…`, `mlt`
data_0.parquet `e6a6c669…`); the splits were uploaded to the training
bucket beside a copy of the trainer (`train_byt5_seq2seq_hf.py`):

| corpus | run dir | splits (rows / sha256) |
|---|---|---|
| `vie-dia` | `isx-training:/run-102-vie-diac` | train 10,403 `d3bece110cfe385b4da929caed5d8a9a9850902dcfa5f90bb83331ed0f251daf`; val 1,263 `785490665fa81aa08f5e83684a2eb8ff2e913ab31935a95d31d7c7e79b042681`; test 1,427 `be78a04d8f720b55d6a1a04520b56a6bed4565af326ce8e9716aaa282dbd7844` |
| `mya-roman` | `isx-training:/run-103-mya-latn` | train 1,858 `ff7d73b3905b468c5e2a26f2f0edd0129c0c51b8ea2fd5d12a3f760e0adae0ea`; test 642 `cb0faa0694d56894157d444e96c1d3e61bcce65509b24984571fb4cfd471b45d` |
| `mlt-g2p-dict` | `isx-training:/run-104-mlt-g2p` | train 12,162 `0e1747fb4507f395e6174e8814ae6698943b1c1d97fb31b84702d7c5266b9243`; test 1,308 `e9b2be76c9018cf5465b2f3ec0a8158f6179e78c61148a1774381440a6d122c2` |

### Pre-registered gates (fixed before any training run)

The recipes `recipes/vie-diac.yaml`, `recipes/mya-latn.yaml`,
`recipes/mlt-g2p.yaml` and their corpora were committed before the three
training jobs were launched. A 32-row smoke fixture (1 epoch) verified the
trainer mechanics before GPU; no gate number is derived from it.

| recipe | metric convention | quality gate | training params |
|---|---|---|---|
| `vie-diac` | row-mean raw char CER on the 1,427-row test | `cer_max: 0.0536` — strictly below the measured dictionary baseline 0.0536 (identity 0.2278) | `google/byt5-small`, 6 epochs, bs 16, accum 1, lr 3e-4, maxlen 1024, seed 42, step ckpt every 1,000 updates |
| `mya-latn` | row-mean CER + row-mean token PER on the pre-registered 642-row test (`sha256(line_id) mod 4 == 0`), target `bgn_pcgn` | `cer_max: 0.40`, `per_max: 0.90` (baselines: identity 1.05 / 1.00; word-dictionary 0.78 / 0.68) | `google/byt5-small`, 12 epochs, bs 8, accum 1, lr 3e-4, maxlen 1024, seed 42, step ckpt every 500 updates |
| `mlt-g2p` | row-mean CER + row-mean IPA phoneme-token PER on the 1,308-word test (`sha256(word) mod 10 == 0`), target phonemic `/IPA/` | `cer_max: 0.30`, `per_max: 0.40` (baselines: identity 0.6021; gold-without-stress-dots 0.158; gold-no-slash 0.182) | `google/byt5-small`, 6 epochs, bs 16, accum 1, lr 3e-4, maxlen 256, seed 42, step ckpt every 1,000 updates |

Metric definitions (`train_byt5_seq2seq_hf.py`, `U_PER_CONVENTION`):
`cer` = mean over rows of `lev(pred, gold) / len(gold)` on stripped
strings; `per` = mean over rows of `lev(tokens(pred), tokens(gold)) /
len(tokens(gold))` — `whitespace` tokens for `mya-latn` (BGN/PCGN is
word-spaced: ~4.0 tokens/sentence) and `ipa` phoneme tokens for `mlt-g2p`
(stress marks are tokens, syllable dots are separators, tie-bar affricates
and length marks attach to their base symbol). Both `cer_max` and
`per_max` are recorded in each recipe's `gates.quality`; the trainer's
`verdict.json` gate test is strict `<` on the pre-registered primary
metric (`U_GATE_METRIC=cer` for all three).

Friction fixed in the same commit: `isxml plan`'s `bash -c` dep bootstrap
emitted `accelerate>=1.1.0` unquoted — inside `bash -c`, `>` is a
redirection (`=1.1.0`), so the dep installed unpinned and a junk file
appeared in the workdir. The planner now shell-quotes every dep specifier
(`src/pipeline/planner.py`, test in `tests/test_pipeline_plan_gate.py`).
## B8 execution — results (2027-01-01, issue #636)

All three picks went end-to-end through the 2-YAML path on the spine
(`isxml validate` → `isxml plan` → HF Jobs → candidate IMF export →
`isxml gate`). Pre-registration commit `5aa44ba` (corpora + recipes +
the gate table above) predates every training job. Three training jobs
+ three export jobs on l4x1; **all three quality gates PASS**.

| language | recipe | corpus | train / test rows | pre-registered gate (row-mean) | result | verdict |
|---|---|---|---|---|---|---|
| Vietnamese | `vie-diac` (diacritization) | `vie-dia` | 10,403 / 1,427 | `cer_max 0.0536` (< dictionary baseline) | **CER 0.03294**, word_acc 0.51156 | **PASS** |
| Burmese | `mya-latn` (transliteration, BGN/PCGN) | `mya-roman` | 1,858 / 642 | `cer_max 0.40`, `per_max 0.90` | **CER 0.0010**, **PER 0.00406**, word_acc 0.98598 | **PASS** |
| Maltese | `mlt-g2p` (g2p, /IPA/) | `mlt-g2p-dict` | 12,162 / 1,308 | `cer_max 0.30`, `per_max 0.40` | **CER 0.0139**, **PER 0.01748**, word_acc 0.91896 | **PASS** |

Training (`google/byt5-small`, greedy decode, `--detach`, `--timeout 4h`,
step checkpoints):
- `run-102-vie-diac` — `rhtse/6b3744708ed4b5948fa2c6cb`, 3,650 s
  (6 epochs bs 16 accum 1 MAXLEN 1024; 3,900 updates)
- `run-103-mya-latn` — `rhtse/6b3744748ed4b5948fa2c6d4`, 1,397 s
  (12 epochs bs 8 accum 1 MAXLEN 1024; 2,784 updates)
- `run-104-mlt-g2p` — `rhtse/6b374ac396fdc27e8a65a52b`, 1,076 s
  (6 epochs bs 16 accum 1 MAXLEN 256; 4,560 updates)
- trainer smoke `wo69-b8-smoke` — `rhtse/6b3743b496fdc27e8a659c06`,
  175 s (32-row fixture, 1 epoch — mechanics only, no gate number)

Candidate artifacts (`isx-training:/wo69-b8/<recipe>/`, candidate only —
no release/tag/version): `*-fp32.zip` + `*-int8.zip`, `golden/`, frozen
conformance vectors `<id>-vectors.json` (12 rows), `parity.json`,
`verdict.json`, `SHA256SUMS.txt`, `EXPORT_DONE`. Candidate ids
`vie-vocalized-cand-0.0`, `mya-latn-cand-0.0`, `mlt-phonemic-cand-0.0` —
`-cand-0.0` is the IMF schema's required `major.minor` placeholder
(`ID_PATTERN`); the release version is owner-stated.

Export / gates (all three): `isxml gate <recipe> --metrics --parity
--conformance --registry models.yaml` → quality / parity / license /
conformance PASS, exit 0. Parity (candidate arm, ≥ 500-row slice):
- vie: candidate arm is the **fp32** zip (int8-dynamic arm fails the
  agreement gate — CER-neutral +0.03pp but 37/600 rows not row-exact;
  agreement 0.9383/0.9350 < 0.98 → recorded negative). fp32 arm, slice
  600 rows with the fixed loop guard: torch fp32 batch-generate CER
  3.2247% (bf16 3.2235%); ORT single-row CER 3.3140%; agreement vs
  torch fp32 0.9950, vs torch bf16 0.9917; conformance 12/12 against the
  fp32 zip (vectors re-derived for the fp32 arm; 1 of 12 rows differs
  from the int8 arm). The pre-fix helper truncated 8/600 fp32 rows to a
  prefix (repeated legal formulas); `imf.export.onnx_greedy_kv` now cuts
  consecutive echoes only (`_loop_detected`; tests/test_imf_loop_guard.py).
- mya: slice 642 rows; int8 arm; torch fp32 CER 0.1008% vs int8 ORT
  0.0998% → delta 0.001pp; flips 2/642 (0.31%); agree 0.9969 / 0.9984;
  conformance 12/12.
- mlt: slice 600 rows; int8 arm; torch fp32 CER 1.6587% vs int8 ORT
  1.6986% → delta 0.0399pp; flips 4/600 (0.67%); agree 0.9933 / 0.9933;
  conformance 12/12.

Export jobs: `wo69-b8-export-mya-latn` (`rhtse/6b374af596fdc27e8a65a59f`,
1,280 s), `wo69-b8-export-mlt-g2p` (`rhtse/6b3752298ed4b5948fa2d9e1`,
448 s), `wo69-b8-export-vie-diac` (`rhtse/6b37532696fdc27e8a65ae54`,
1,234 s). The first mlt export attempt (`rhtse/6b374f5f96fdc27e8a65aa64`)
errored at the in-job conformance import (`pipeline/__init__` → pydantic
missing); the job bootstrap now installs pydantic and the relaunch is
green. Follow-ups for vie: `wo69-b8-vie-fp32-parity`
(`rhtse/6b3758fd8ed4b5948fa2e1be`), `wo69-b8-vie-parity-fixed`
(`rhtse/6b375cf58ed4b5948fa2e700`), `wo69-b8-vie-vectors-fp32`
(`rhtse/6b37616d96fdc27e8a65bd4d`), and the mya conformance check
`wo69-b8-conformance-mya` (`rhtse/6b37547196fdc27e8a65af82`, 12/12).

Recorded caveats (in `docs/RESULTS.md`):
- mya: the 2,500-sentence corpus is formulaic — 273/642 test sentences
  share a ≥15-char substring with a train sentence (13 wholly inside a
  train sentence; median longest-common-substring 35.5% of test-sentence
  length; 33.4% test word-token coverage); 0 exact source duplicates.
  The 0.0010 CER is the honest pre-registered test-split number, not an
  out-of-distribution generalization claim.
- mlt: word-level hash split — train/test word types disjoint; 13,470
  extracted words; CC-BY-SA-4.0 ShareAlike weights-dependency note
  owner-approved (issue #636).
- vie: dataset-native splits, 0 leakage; WER/informational PER 0.12239
  not gated (recipes gates cer only).
- Burmese provenance question to DatarrX stays open; owner accepted
  dataset-level CC-BY-4.0 with the note.

Friction fixed on the spine during the execution: planner dep-specifier
shell quoting (`src/pipeline/planner.py`, PR #646); the language-
agnostic trainer `train_byt5_seq2seq_hf.py` (interascript-train PR #159;
`U_PER_CONVENTION=whitespace|ipa`, `U_GATE_METRIC`, MAXLEN 1024 default,
step checkpoints). Remaining friction recorded: the trainer script must
still be copied into the run dir (`isxml plan` resolves the route to a
basename only); candidate model ids need a `major.minor` suffix.

Owner-held next steps: versions/model ids (`vie-vocalized-…`,
`mya-latn-…`, `mlt-phonemic-…`); release (models.yaml entry, index tag,
GH Releases + sha256 sidecar, HF mirror, model cards). models.yaml is
untouched — no release entry exists until the owner names the version.
