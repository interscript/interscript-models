# WO70 — B9: external-benchmark certification

Status: IN_PROGRESS (SadeedDiac protocol shipped as interscript-ml-tools; Hebrew Nakdimon + MILIM, Persian SentenceBench and Thai thai-g2p-v4 protocols shipped and consolidated into interscript-ml-tools extras + console entry points, issue #633, docs/protocols.md; Urdu/Khmer at public-availability gates)
Goal: no self-graded SOTA claims — every headline reconciles to an
external leaderboard/protocol package.
Method: per language, pin the external protocol (Arabic: SadeedDiac +
ALTensor; Hebrew: ReNikud; Thai: PyThaiNLP G2P suite; Persian: published
papers' splits; Urdu: published baselines) as protocol packages in
interscript-ml-tools; publish prediction files for every claim (the
frontier-predictions release pattern); multiref handled per WO01
lessons with VRR.
Acceptance: claims matrix where every row links predictions + protocol.

## Hebrew rows — LANDED 2026-12-31 (issue #578)

RESULTS anchor:
`docs/RESULTS.md#wo70-b9--hebrew-external-protocol-reconciliation-nakdimon-decchaworvoc--milim-bench-g2p-2026-12-31`.

Protocol packages (pinned, tested, in this repo):
- **Nakdimon DEC/CHA/WOR/VOC** — `src/harness/nakdimon.py`,
  `benchmarks/heb_nakdimon_eval.py`. Gold `tests/new/expected`, 110 docs
  / 11 sources, from github.com/elazarg/nakdimon (MIT) at commit
  `66ec5b615b448f442565bf8b13320ae8565f9c4b`; tarball sha256
  `f4927de3…`, manifest sha256 `b2219703…`. Port reproduces
  `spec/golden/metrics_v2.json` exactly (delta 0.0 at 1e-9).
- **MILIM-Bench G2P** — `src/harness/milim.py`,
  `benchmarks/heb_milim_bench.py`. Gold `data/gold.tsv` from
  huggingface.co/datasets/renikud/MILIM-Bench (MIT) at revision
  `8bf223bf7dd844e660a74bf2545f05440267ad9f`, sha256 `3168f465…`;
  1,653 rows / 3,110 target words / 11 categories. Public availability
  verified (WO05 "awaiting release" note resolved); port reproduces the
  public `data/predictions.tsv` columns exactly.

Measured (shipped artifacts, inference only, own decode protocols of
record; no GPU):
- Nakdimon DEC/CHA/WOR/VOC — `heb-vocalized-plane-3.0`: 95.33 / 92.72 /
  86.31 / 88.27 (best shipped row; 2.6–3.7 DEC/CHA points behind
  Nakdimon 2022, 3.5–5.5 behind MenakBERT/Dicta 2024; WOR/VOC 3.4–9.5
  behind). `multi-vocalized-base-1.0` he fold: 93.59 / 89.78 / 80.39 /
  83.80 (below the majority baseline; 6/110 docs non-skeleton-preserving)
  — the external protocol reverses the in-house crown-protocol ordering.
- MILIM-Bench WER / CER / exact — pre-#595 runtime (interscript-py
  `a442b47`): `heb-vocalized-plane-3.0` chain 100.00 / 26.22 / 0.00
  (WER/exact structural: no stress; stress-stripped CER 14.93);
  `multi-vocalized-base-1.0` he fold 100.00 / 27.91 / 0.00
  (stress-stripped CER 17.12). Current chain (word-local rules +
  stress layer v0, #595; interscript-py `6dc0158`): plane-3.0 no-stress
  100.00 / 24.30 / 0.00 (stress-stripped CER 12.63); **with stress
  layer v0: 54.41 / 16.77 / 26.26** (macro WER 67.58 / CER 23.13).
  Public columns (current revision): ReNikud 26.43 / 7.83 / 54.51;
  Phonikud 34.66 / 10.31 / 43.32; Gemini-3.1-Pro@p1 15.56 / 3.36 /
  72.05.
- phonikud 250-sentence bench (WO05 protocol), plane-3.0 pre-#595 chain:
  CER 0.2217 / no-stress 0.1180 (plane-2.0 was 0.2393 / 0.1389); the
  #595 section reports the current chain: word-local no-stress 0.1950 /
  0.0872, word-local + stress v0 0.4762 WER / 0.1073 CER.
- Contamination audit (hebrew-v4 vs Nakdimon test gold, 40-char
  windows): 0 hits in train (50,433 rows) and in-house test (1,864
  rows) in 5,488 test windows.

Verdict: the Hebrew diacritization gap the WO105 scan estimated
(2–4 CHA points) is confirmed and quantified (2.6–5.5 DEC/CHA; 3.4–9.5
WOR/VOC); Hebrew G2P is far behind ReNikud/Phonikud on MILIM (with the
stress layer v0: WER 54.41 / CER 16.77 vs ReNikud 26.43 / 7.83 —
segmental/spoken-norm gap remains) — scope follow-ups (data/research)
per WO105 §2.4–2.5 (re-baseline B2 target = owner decision; stress
accuracy + spoken-norm audio line; WO48b gold mining; open external
anchors Dicta-LM 3.0 / dictabert; and the seq2seq skeleton-preservation
defect before further generative Hebrew releases).

Provenance: jobs `rhtse/6b365cc28ed4b5948fa0d772` (heb-b9-external:
Nakdimon rows; hit the 4h timeout at the MILIM step),
`rhtse/6b36605a8ed4b5948fa0ddce` (heb-b9-milim: MILIM + phonikud),
`rhtse/6b36612c96fdc27e8a63de10` (heb-b9-overlap),
`rhtse/6b3696698ed4b5948fa137b7` (heb-b9-milim-stress: current-chain
MILIM rows), parallel-decode cross-checks
`rhtse/6b36879f8ed4b5948fa1139a` (plane) and
`rhtse/6b368f9796fdc27e8a641cf5` (IMF; both byte-identical to serial);
predictions + provenance under
`hf://buckets/Interscript/isx-training/heb-b9/`, `.../heb-b9-milim/`,
`.../heb-b9-milim-stress/`, `.../heb-b9-overlap/` (sha256 in RESULTS +
each `.provenance.json`).

## Persian G2P rows — LANDED 2027-01-01 (issue #588)

RESULTS anchor:
`docs/RESULTS.md#wo70-b9--persian-g2p-external-protocol-sentencebench-per--homograph-accuracy-2027-01-01`.

Protocol package (pinned, tested, in this repo):
- **SentenceBench** — `src/harness/sentencebench.py`,
  `benchmarks/fas_sentencebench_eval.py`,
  `tools/fas_b9_sentencebench_job.py`, `tools/fas_b9_overlap_audit.py`.
  Gold huggingface.co/datasets/MahtaFetrat/SentenceBench (GPL), revision
  `7662d421ac3ba5b63952c74df70332dfc98095a6`, CSV sha256 `858e42f4…`,
  400 rows (100 mana-tts + 88 commonvoice + 212 homograph). Scoring =
  github.com/MahtaFetrat/Persian-G2P-Tools-Benchmark (MIT) commit
  `8ca3e7e9ae907cc5654bd705c6e4c25930c443ef`,
  `Benchmark_Homo_GE2PE.ipynb` ported verbatim: per-sentence jiwer 4.0.0
  CER averaged ×100 (prediction as reference argument, hyphen removal,
  word-only cleaning) and `pronunciation in output` substring homograph
  accuracy. Port validated: the published Homo-GE2PE checkpoint (HF rev
  `9587f1e7…`, weights sha256 `77305197…`, GE2PE.py `c37d7f30…`,
  Parsivar `fe97e364…`) reproduces the notebook rows **exactly**
  (PER 3.9804 / homograph 76.8868, delta 0.0) under transformers 4.52.3
  + torch 2.5.1; 4.49.0 drifts to 4.4492 / 77.3585.

Measured (shipped artifact, inference only, own decode protocol; no GPU):
- **`fas-phonemic-1.0`** (fp32 zip sha256 `b53fd691…`) on SentenceBench
  400 rows: **PER 3.0101% / homograph accuracy 83.9623% (178/212)** vs
  reproduced Homo-GE2PE **3.9804 / 76.8868** (paper Table 3: 3.98 /
  76.89) — ahead on both (+0.97pp PER, +7.08pp homograph). Gold-input
  ceiling of the substring homograph metric: 88.2075% (187/212). Strip
  sensitivity (raw vs stripped grapheme field): 2 rows changed, PER
  2.9989; standard gold-length-denominator PER 3.0103; corpus char error
  rate 2.9185%.
- Contamination audit: SentenceBench 400 rows vs the reproduced seed-42
  HomoRich train split (507,688/10,576/10,576; parquet sha256
  `6003df3d…`): **174/400 rows in train** (mana-tts 96/100, commonvoice
  74/88, homograph 4/212); full HomoRich 180/400 (homograph 5/212).
  Published Homo-GE2PE trains on the entire HomoRich dataset (paper
  dataset docs), so the published reference row shares the same corpus
  leak; the homograph subset leak is small (4 vs 5 of 212), PER is
  confounded.
- **Training-disjoint subset row (issue #611; 226 rows outside the
  model's train split — mana-tts 4, commonvoice 14, homograph 208;
  excluded train-overlap 96/74/4, val/test overlap retained):**
  `fas-phonemic-1.0` **PER 3.3744% / homograph accuracy 83.6538%
  (174/208)** vs reproduced Homo-GE2PE **4.3976 / 76.4423 (159/208)** —
  ahead on both (+1.02pp PER, +7.21pp homograph); the ordering holds
  with the train overlap removed (full set +0.97pp / +7.08pp). Both
  models are easier on the 174 overlap rows (PER 2.5370 / 3.4386, both
  4/4 homographs). Disjoint from `fas-phonemic-1.0`'s train split only:
  published Homo-GE2PE trains on full HomoRich (180/400), which still
  covers 6/226 subset rows (4/1/1) — 220 outside both corpora. Full-set
  row and its overlap caveat unchanged.
- The earlier 77.34% ezafe-normalised SentenceBench row is superseded
  (local word-position-alignment protocol over 203 homograph rows).

Provenance: jobs `rhtse/6b36a3078ed4b5948fa161d5` (fas decode, then the
GE2PE step failed on a Parsivar cwd path), `rhtse/6b36a75596fdc27e8a645bcf`
(GE2PE 4.49.0 drift + overlap), `rhtse/6b36a86396fdc27e8a645d7d` (4.52.3
reproduction experiment), `rhtse/6b36a93096fdc27e8a645f32` and
`rhtse/6b36b44996fdc27e8a649520` (finalize: canonical 4.52.3 reproduction
+ overlap + verdict, SHA256SUMS excluding verdict.json),
`rhtse/6b36eda096fdc27e8a653912` (disjoint-subset rescore, issue #611);
predictions and provenance under
`hf://buckets/Interscript/isx-training/wo70-b9-persian-sentencebench/`
(sha256 in RESULTS + `SHA256SUMS.txt`); disjoint-subset outputs
(`fas-phonemic-1.0.disjoint.preds.jsonl` `a829e940…`,
`homoge2pe-repro.disjoint.preds.jsonl` `7ea203a9…`, `verdict.json`
`305a987a…`, `SHA256SUMS.txt` `cf88ddb5…`) under `.../disjoint-subset/`
(top-level artifacts unchanged).

## Thai G2P rows — LANDED 2027-01-01 (issue #588)

RESULTS anchor:
`docs/RESULTS.md#wo70-b9--thai-g2p-external-protocol-pythainlp-thai-g2p-v4-rows-for-tha-phonemic-10-2027-01-01`.

Protocol package (pinned, tested, in this repo):
- **PyThaiNLP thai-g2p-v4** — `src/harness/thai_g2p_v4.py`,
  `benchmarks/tha_g2p_v4_eval.py`, `tools/tha_b9_eval_job.py`,
  `tools/tha_b9_overlap_audit.py`, `tools/tha_b9_disjoint_subset.py`.
  Dataset huggingface.co/datasets/pythainlp/thai-g2p-v4-dataset
  (CC0-1.0), revision `a85c204f8893ee58d1d33b2ca708fd3be6476a74`: test
  8,076 (sha256 `9b61ee35…`), validation 10,055 (`c66f5208…`), train
  126,718 (`880618f6…`); word → `/.../` IPA. Published anchor: dataset
  authors' model `pythainlp/thaig2p-v4` (Apache-2.0, rev `3e16d5f7…`)
  validation exact-match 88.29% (model card, self-reported).
- **IEEE Access 2026 Thai/Isarn split — NOT public.** Janyoi, Thangthai
  & Seresangtakul, IEEE Access 14:45053–45070 (23 Mar 2026), DOI
  10.1109/ACCESS.2026.3676694: Thai data is Rugchatjaroen et al. 2019
  (102,530 words), Isarn data is Janyoi & Seresangtakul 2018 (4,330 +
  1,598 words); neither redistributed, no code/data repo. Gate recorded.

Measured (shipped artifact, inference only, own decode protocol; no GPU):
- **`tha-phonemic-1.0`** (zip sha256 `cbee359e…`): **test 8,076 rows:
  exact match 42.8306% (3,459) / char CER 25.2801% / token PER
  26.3904%**; **validation 10,055 rows: exact match 39.5724% (3,979) /
  char CER 25.1793% / token PER 26.1323%** vs PyThaiNLP's published
  validation 88.29% — behind. Row-mean char CER 18.1619% / 18.885%;
  row-mean token PER 18.8742% / 19.4897%.
- Error composition (test): 184 non-exact rows become exact dropping
  `ː` only, 200 dropping tone letters only, 422 dropping both; 2,639
  rows have <0.8× gold token count (early EOS on unseen compounds).
- **Training-disjoint subset row (issue #624, rescore of the pinned
  predictions; no inference):** **test 5,557 rows: exact match 33.7952%
  (1,878) / char CER 28.8503% / token PER 29.9358%**; **validation
  6,940 rows: exact match 31.4121% (2,180) / char CER 28.2634% / token
  PER 29.0445%**. Overlap strata: test 2,519 v5-overlap words 62.7630%
  exact vs 5,557 unseen 33.7952%; validation 3,115 overlap 57.7528% vs
  6,940 unseen 31.4121%.
- Contamination/convention audit — corrected to the shipped corpus. The
  original audit measured the **v1** train split (28,644; sha
  `68a79971…`) and is not the shipped model's corpus: `tha-phonemic-1.0`
  (`run-080-thai-lex-v6a`) trained on the **v5** lexicon
  (`run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl`, 92,669; sha
  `0083788a…`; 27,621/28,644 v1 words included). v5 overlap is
  **2,519/8,076 test (31.19%)** and **3,115/10,055 validation
  (30.98%)**; identical targets on 51.8% / 48.9% of overlaps (mean CER
  0.1315 / 0.1524 on the rest). The earlier v1-train figures (1,286 /
  15.92% test, 1,549 / 15.41% validation; 70.53% vs 37.58% stratified)
  are retained only as the superseded v1 measurement.
- Deduplicated-corpus arm not warranted as an improvement lever (same
  reasoning as WO82): the disjoint-subset rescore is already
  out-of-training; removing the 2,519 v4 test-overlap words from v5
  train (90,150 rows; all 5,634 v4 test+validation overlap words →
  87,035 rows) only makes the full v4 split unseen for a future model,
  producing an honest standalone row near the disjoint level (~33.8%
  exact), not below it. No training launched.

**Resolution (2027-01-01, issue #624 / portfolio audit #612; PR #626):**
the overlap correction and the training-disjoint subset row are recorded
above; the v1-train figures are retained only as the superseded lower
bound.

Provenance: shard jobs `rhtse/6b36a56a96fdc27e8a645929`,
`rhtse/6b36a56e8ed4b5948fa165c6`, `rhtse/6b36a57296fdc27e8a645933`,
`rhtse/6b36a5758ed4b5948fa165d3`; merge+overlap
`rhtse/6b36b3ee8ed4b5948fa1a346`; disjoint-subset rescore
`rhtse/6b36fce88ed4b5948fa27436` (issue #624, cpu-xl, 19 s); outputs
under `hf://buckets/Interscript/isx-training/wo70-b9-thai-g2p-v4/`
(`disjoint-subset/` holds the #624 verdict/manifest/v5 overlap audit;
sha256 in RESULTS + `SHA256SUMS.txt`).

## Urdu anchor + Khmer — public-availability gates (2027-01-01)

- **Urdu (Zabar Mini, arXiv 2612.22337, 14 Dec 2026)**: GATED — HF model
  `mahwizzzz/Zabar-Mini` (rev `70a43f3f…`) is `gated: auto` with a
  non-commercial research licence (Zabar Mini Model License v1.0;
  citation + credit obligations; priors derive from the unlicensed Ali &
  Hussain resources); `hf download` returns "requires approval". Test
  data not licence-cleared: dense test reconstructed by the MIT
  `training/prepare.py` from `abbasrazaali/Automatic-Urdu-Diacritization`
  (no licence file) and editorial test from Makhzan (raw-text
  republishing not permitted); the paper itself states no redistribution
  licence has been identified for the historic resources. Metric not
  convertible to CER: letter/word accuracy on 12-class dense mark bundles
  (plus editorial recall) on a different split from our `urd-dia`
  (573,130/11,940 word/subphrase rows, humair025 dictionary IPA→haraqat
  weak labels). No acquisition attempted; `urd-vocalized-2.1` raw-char
  CER 3.632 (11,940 rows; skeleton-disjoint subset 3.515, WO70 B9 #620)
  stays self-protocol. Owner follow-up: decide
  whether to request the HF gate / seek rights clarification.
- **Khmer (MekongPhon)**: licence gate tracked in #579 — no LICENSE file
  in `byu-matrix-lab/MekongPhon` (API licence empty; README no licence
  section), LREC 2026 paper (ACL Anthology `2026.lrec-1.129`) does not
  state repository terms; redistribution unverified pending authors'
  terms. No acquisition attempted; `khm-phonemic-1.0` dev CER 24.50 and
  `khm-latn-1.0` 27.42 CER / 59.66 EM stay self-protocol.

Remaining B9 rows: none unblocked — Thai and Persian are measured;
Khmer and Urdu are at recorded public-availability/licence gates
(MekongPhon #579; Zabar Mini HF approval + Ali & Hussain rights).

Protocol-package consolidation — DONE 2027-01-01 (issue #633): the five
protocol harnesses ship under `interscript_ml_tools.harness`
(`nakdimon`, `milim`, `sentencebench`, `thai_g2p_v4`, `sadeed`) and the
four evaluation runners under `interscript_ml_tools.runners` with console
entry points `interscript-nakdimon-eval`, `interscript-milim-bench`,
`interscript-sentencebench-eval`, `interscript-tha-g2p-v4-eval`
(`interscript-sadeed-eval` unchanged) and extras `nakdimon`, `milim`,
`sentencebench`, `thai-g2p-v4`, `sadeed`; commands and pinned dataset
revisions are listed in `docs/protocols.md`. Repository `harness.*`
imports and `benchmarks/*.py` eval paths remain as compatibility shims.

## Hebrew open external anchors — LANDED 2027-01-01 (issue #634)

RESULTS anchor: `docs/RESULTS.md#wo70-b9--hebrew-open-external-anchors-on-the-nakdimon-protocol-dictabert-large-char-menaked-and-dicta-lm-30-2027-01-01-issue-634`.

Protocol-matched open external anchors on the pinned Nakdimon test set
(110 docs / 11 sources; same DEC/CHA/WOR/VOC harness) — first
protocol-matched open-weight external anchor rows for Hebrew
diacritization (WO105 §2.4).

- **DictaBERT-large-char-menaked** — `benchmarks/heb_nakdimon_anchor_eval.py`,
  `tools/heb_b9_anchor_eval_job.py`. `dicta-il/dictabert-large-char-menaked`
  (CC BY 4.0) pinned to HF rev `4dfc20b94565d7868e1c8c00bf039d38c071a062`
  (model.safetensors sha256 `c2927643…`, 7 files verified); the model
  repo's own `BertForDiacritization.predict` (`trust_remote_code`),
  undotted skeleton in 2,040-char word-boundary windows (120 windows,
  8/110 docs split), skeleton-preserving 110/110 docs. Primary row
  (keep-matres `mark_matres_lectionis=''`, qamats-qatan U+05C7 folded to
  U+05B8 per the Nakdimon reference's DESIGN.md §4 / NIQQUD_FOLD):
  **97.31 / 95.15 / 87.05 / 88.94** — +1.98 DEC / +2.43 CHA / +0.74 WOR
  / +0.67 VOC over `heb-vocalized-plane-3.0` (95.33/92.72/86.31/88.27);
  behind MenakBERT (98.82/97.95/94.12/
  95.22) by 1.51/2.80/7.07/6.28 and the published Dicta Nakdan hybrid
  (98.94/98.23/95.83/95.93) by 1.63/3.08/8.78/6.99. As-emitted (no fold)
  57.19/43.35/86.25/88.14 (240 U+05C7 marks, 80/110 docs); card-default
  matres-deletion variant 30.40/7.24/78.84/80.43 (2,981 letters deleted,
  0 aligned docs).
- **Dicta-LM 3.0** — `benchmarks/heb_nakdimon_dictalm_eval.py`,
  `tools/heb_b9_dictalm_eval_job.py`. Public and ungated family
  (arXiv:2602.02104; `dicta-il/dictalm-30-collection`, 24 weights; 1.7B
  3.44 GB, Nemotron-12B 24.62 GB, 24B 47.14 GB bf16; Apache-2.0 /
  NVIDIA OML; FP8/W4A16/GGUF), not a dedicated diacritizer: no published
  nikud prompt; 1.7B-Instruct (`5add44d…`, 10 files verified) prompted
  baseline (greedy, ≤600-char sentence-boundary chunks, Hebrew
  instruction, default chat template): **47.79 / 22.93 / 8.13 / 8.38**
  (qq-folded; 68/110 docs zero marks — input echoed; 56/110 docs altered
  skeleton; aligned subset is the bare-skeleton baseline). 12B/24B
  recorded as compute gate (bf16 larger than one 24 GB A10G).

Provenance: jobs `rhtse/6b372aa68ed4b5948fa2a9ba` (DictaBERT, cpu-xl) and
`rhtse/6b3739e496fdc27e8a65914b` (Dicta-LM 3.0, a10g-small); predictions,
provenance, SHA256SUMS and merged verdict under
`hf://buckets/Interscript/isx-training/wo70-b9-heb-anchors/` (sha256 in
RESULTS + `SHA256SUMS.txt`).
