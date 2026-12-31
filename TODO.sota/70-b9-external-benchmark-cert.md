# WO70 — B9: external-benchmark certification

Status: IN_PROGRESS (SadeedDiac protocol shipped as interscript-ml-tools; Hebrew Nakdimon + MILIM protocols shipped; protocol-package consolidation pending)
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

Remaining B9 rows: Thai (published split), Khmer (MekongPhon test),
Persian G2P PER, Urdu anchor (Zabar Mini), plus protocol-package
consolidation.
