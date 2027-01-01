# WO63 — B2: Hebrew to external SOTA (DER < 5, int8 < 6)

Status: PLANNED · BLOCKED-OWNER (data-supply asks, drafts in WO43/WO17)
Goal: ReNikud-protocol DER < 5; int8 artifact < 6 (from 8.18).
Method: plane scale-up (large arm) once data lands; learned-IPA v0
feature layer (r30/31 lines); knesset v6 weak-pretrain (Dicta
machine-label provenance per memory); VRR alongside DER.
Acceptance: external protocol numbers, protocol package published (B9).

## Gold-supply update (WO48b, 2027-01-01): he-wikisource dump candidate staged

The he-wikisource database dump route is PROVEN (WO48 API routes were
exhausted): a 469,816-row / 30.05M-letter gold-niqqud candidate corpus
is staged on `isx-training:/heb-wikisource-mined/` (manifest sha256
`6d8f3c46…`, 8 shards, per-row title+pageid+revid; contamination vs
hebrew-v4 test + Nakdimon gold: 1,498 drops of 580,008 candidates,
0.26%; details in `TODO.sota/48-heb-wikisource-mining.md` and
`docs/RESULTS.md` "WO48b — he-wikisource dump mining probe"). Supply is
no longer the blocker; the remaining gate is OWNER-LEVEL: (a) CC BY-SA
4.0 licence/share-alike decision for training the gold signal (plus the
crown-lineage question), (b) GPU for the WO48 fine-tune and its quality
gate (crown DER <= 8.18 AND g2p-chain nCER < 0.2393). No training run.

## Evaluation-integrity note (issue #623, 2027-01-01)

The crown eval split `hebrew-v4/test.jsonl` (1,864 rows) overlaps
`hebrew-v4/train.jsonl` (50,433 rows): 46 exact normalized rows (2.47%),
38 window-hit rows (55 40-char windows); overlap-free subset **1,784
rows** (exact-free 1,818). Clean-subset rows (unchanged protocols;
`docs/RESULTS.md` "WO70 B9 — Hebrew crown eval overlap"): 
`heb-vocalized-plane-3.0` 6.6078 → **6.7185** (clean-exact 6.6362);
`multi-vocalized-base-1.0` he fold 5.3075 → **5.4206** (5.3364);
`heb-vocalized-plane-2.0` 8.18 → **8.3225** (artifact re-measure
8.1966); `heb-vocalized-plane-1.0` 12.48 → **12.5464** (artifact
re-measure 12.4232; gold-window replay 12.6449). The "from 8.18" baseline and the DER < 5 / int8 < 6
goal stay full-split numbers until the owner re-baselines on the clean
subset. The legacy models named in #623 (`heb-vocalized-1.0`, `-1.1`,
`-int8static-1.1`, `heb-vocalized-small-1.0`) are measured on older
splits that overlap hebrew-v4 train much more heavily (5,095-example
split: 1,502 exact = 29.48%; s46 greedy 16.44 → clean-exact 21.21 /
overlap-free 21.45; `nakdimon/test-imf`: 46 exact, overlap-free 1,783).

## External-anchor measurement (issue #634, 2027-01-01)

Protocol-matched open external anchors on the pinned Nakdimon test set
(110 docs / 11 sources; same DEC/CHA/WOR/VOC harness; `docs/RESULTS.md`
"WO70 B9 — Hebrew open external anchors on the Nakdimon protocol:
DictaBERT-large-char-menaked and Dicta-LM 3.0 (2027-01-01, issue #634)"):

- `dicta-il/dictabert-large-char-menaked` (open-weight char BERT,
  CC BY 4.0; keep-matres, qamats-qatan U+05C7 folded to U+05B8 per the
  Nakdimon reference's DESIGN.md §4 / NIQQUD_FOLD): **97.31 / 95.15 /
  87.05 / 88.94** — ahead of `heb-vocalized-plane-3.0` (95.33 / 92.72 /
  86.31 / 88.27) by +1.98 DEC / +2.43 CHA / +0.74 WOR / +0.67 VOC;
  behind MenakBERT (98.82/97.95/94.12/95.22) by 1.51/2.80/7.07/6.28,
  the published Dicta Nakdan hybrid (98.94/98.23/95.83/95.93) by
  1.63/3.08/8.78/6.99, and Nakdimon 2022 (97.91/96.37/89.75/91.64) by
  0.60/1.22/2.70/2.70. Raw as-emitted (no fold) 57.19/43.35/86.25/88.14
  (240 U+05C7 marks in 80/110 docs); card-default matres-deletion
  variant 30.40/7.24/78.84/80.43 (2,981 letters deleted, 0 aligned docs).
  The plane artifact's deficit is register-concentrated (president 89.21
  vs 97.11, books 93.72 vs 97.67, tapuz 93.48 vs 97.61, saloona 95.13
  vs 97.06 on DEC) while DictaBERT is flat (97.06–97.77 DEC).
- Dicta-LM 3.0 (arXiv:2602.02104) is public and ungated on HF
  (`dicta-il/dictalm-30-collection`: 1.7B 3.44 GB, Nemotron-12B 24.62 GB,
  24B 47.14 GB bf16; Apache-2.0 / NVIDIA OML; FP8/W4A16/GGUF) but is
  not a dedicated diacritizer: no published nikud prompt; 1.7B-Instruct
  prompted baseline 47.79/22.93/8.13/8.38 (qq-folded; 68/110 docs zero
  marks — input echoed; 56/110 docs altered skeleton; aligned subset is
  the bare-skeleton baseline). 12B/24B compute-gated (larger than one
  24 GB A10G in bf16).

## G2P spoken-norm audio line (issue #643, 2027-01-01)

Access probe + WO36 convention audit + pinned probe slice recorded in
`TODO.sota/43-heb-gold-nikud.md` "Audio path probe — issue #643" and
`docs/RESULTS.md` "WO643 — Hebrew G2P spoken-norm line: ivrit.ai access
probe, WO36 convention audit, pinned probe slice".

- **Access:** rhtse token can read `ivrit-ai/audio-v2`, `audio-vad`,
  `audio-labeled`, `crowd-transcribe-v5` today; 22 other gated repos
  (including `audio-base`, `audio-transcripts`, `eval-d1`,
  `eval-whatsapp`) return 403 until the owner accepts HF terms per repo.
- **Convention finding:** the WO36 `run-050` shards carry an empty
  `pointed` field (join keyed by text instead of repo+uuid), so teacher
  v3 / `run-062` labels are espeak-he consonant skeletons (vowel
  fraction 0.1534 vs phonikud gold 0.4101; no stress marks), and the
  0.4462 phonikud nCER sits at the skeleton structural floor (vowel-
  stripped gold nCER 0.4101; espeak-unpointed 0.4251). The vowel-full
  audio-supervised experiment is unrun. The WO36 slice also consumed
  the `crowd-transcribe-v5` test split (20,695/20,711 rows).
- **Probe:** `hf://buckets/Interscript/isx-training/heb-audio-643/probe-v1/`
  (210 rows / 0.2958 h, clean test splits; counts/hashes in RESULTS).
- **Gate:** owner accepts HF terms on the eval repos + approves the
  corrected-convention execution WO (8-14 GPU-h class; $500 ≈ 1,786
  labeling audio-hours at $0.28/h). Issue #643 stays open.

## Crown gold-supply training — owner go (issue #642, 2027-01-01)

Owner approval ("approve all") accepted CC BY-SA 4.0 share-alike /
attribution for training the crown lineage on `heb-wikisource-mined`
and approved ~8–14 GPU-h for the fine-tune + WO48 gates. Corpus
registered in `corpora/heb-wikisource-mined.yaml`; the pre-registered
recipe + gates (crown-protocol DER ≤ 8.18 AND g2p-chain nCER < 0.2393;
unmodified protocols, single-row greedy; combined mined + hebrew-v4
replay) are in `TODO.sota/48-heb-wikisource-mining.md`. Run
`run-102-heb-wikisource-sft` (trainer `interscript-train`
`train_hebrew_wikisource_sft_hf.py`); preflight audit CPU job
`6b3743e18ed4b5948fa2c648` (pins + empty contamination checks).
**Verdict (2027-01-01): PASS** — crown-protocol DER **6.1214%** (gate <= 8.18;
−0.4865pp vs crown plane-3.0 6.6078) and phonikud g2p-chain CER **0.1078**
(gate < 0.2393). Candidate staged at `isx-training:/wo48c-rc/` (RC lane id
`heb-vocalized-plane-wo48c`; NO release/tag/version). Details:
`docs/RESULTS.md` "WO48c — crown gold SFT on he-wikisource-mined +
hebrew-v4 replay".
