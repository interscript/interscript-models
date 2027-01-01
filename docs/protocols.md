# External-protocol CLI (WO70 B9)

The `interscript-ml-tools` distribution ships the external-benchmark
protocols every WO70 B9 claim reconciles to: the scoring harnesses under
`interscript_ml_tools.harness` and the evaluation runners under
`interscript_ml_tools.runners`, exposed as console commands. The Nakdimon,
MILIM-Bench, SentenceBench and thai-g2p-v4 datasets are pinned to immutable
revisions with sha256 checks before scoring; `interscript-sadeed-eval`
resolves SadeedDiac-25 from its Hugging Face dataset id.

## Install

```sh
pip install "interscript-ml-tools[sadeed]"          # Arabic SadeedDiac-25
pip install "interscript-ml-tools[nakdimon]"        # Hebrew Nakdimon DEC/CHA/WOR/VOC
pip install "interscript-ml-tools[milim]"           # Hebrew MILIM-Bench G2P
pip install "interscript-ml-tools[sentencebench]"   # Persian SentenceBench G2P
pip install "interscript-ml-tools[thai-g2p-v4]"     # Thai PyThaiNLP thai-g2p-v4 G2P
```

Scoring needs only the base dependencies (`numpy`, `pyyaml`, `tqdm`,
`pydantic`); the `thai-g2p-v4` extra adds `pyarrow` for its pinned parquet
splits. Model *decode* (everything except `--score-only`) additionally
requires the Python IMF runtime importable — `interscript.ml.*`
(`interscript-py`) for the Hebrew Nakdimon/MILIM runners, or
`interscript_ml` (source in this repo's `runtime/`) for the Persian and
Thai runners. `--score-only` rescores an existing predictions file with no
model runtime.

## Protocol commands and pinned datasets

| Protocol | Command | Gold dataset (pinned source) | Scoring definition |
|---|---|---|---|
| SadeedDiac-25 (Arabic diacritization) | `interscript-sadeed-eval score --preds <file> --data Misraj/SadeedDiac-25` | Hugging Face `Misraj/SadeedDiac-25` (fetched by dataset id) | windowed zero-skip DER-CE (`sadeedbench` + vendored Misraj evaluator; window split/projection in `interscript_ml_tools.harness.sadeed`) |
| Nakdimon (Hebrew diacritization) | `interscript-nakdimon-eval --kind plane --score-only --preds preds.jsonl` | github.com/elazarg/nakdimon (MIT), commit `66ec5b615b448f442565bf8b13320ae8565f9c4b`, gold `tests/new/expected` (110 docs / 11 sources; tarball sha256 `f4927de3a9ad31ba9eec624dd39b54fc24854bbb0f9c3d717150e19a546e9de4`, manifest sha256 `b22197032471054e31923e359eb2f3a5a7406ab851a5a2f19e5e0ab68a1f61d9`) | DEC / CHA / WOR / VOC, document-level macro (Gershuni & Pinter 2022, arXiv 2105.05209 §2.3/§4) |
| MILIM-Bench (Hebrew G2P) | `interscript-milim-bench --kind plane --score-only --preds preds.tsv --column interscript-plane-3.0` | Hugging Face `renikud/MILIM-Bench` (MIT), revision `8bf223bf7dd844e660a74bf2545f05440267ad9f`, `data/gold.tsv` sha256 `3168f4658d50dab2fcb66d6313a67e6aa0119035d3b00b66a4f8c867caea0e5b` (1,653 sentences / 3,110 target words / 11 categories) | WER / CER / exact match, micro + category macro (ReNikud, arXiv 2606.20179 §III-B) |
| SentenceBench (Persian G2P) | `interscript-sentencebench-eval --score-only --preds preds.jsonl` | Hugging Face `MahtaFetrat/SentenceBench` (GPL-3.0), revision `7662d421ac3ba5b63952c74df70332dfc98095a6`, `SentenceBench.csv` sha256 `858e42f4e223ae68e9abe9cc79785b5d7fd2e87740ff4e468efb4a3540aabf5e` (400 rows: 100 mana-tts + 88 commonvoice + 212 homograph) | PER (mean per-sentence jiwer-4.0.0 CER x 100) + substring homograph accuracy, from MahtaFetrat/Persian-G2P-Tools-Benchmark (MIT) commit `8ca3e7e9ae907cc5654bd705c6e4c25930c443ef`, `Benchmark_Homo_GE2PE.ipynb` |
| thai-g2p-v4 (Thai G2P) | `interscript-tha-g2p-v4-eval --score-only --preds preds.jsonl --split test` | Hugging Face `pythainlp/thai-g2p-v4-dataset` (CC0-1.0), revision `a85c204f8893ee58d1d33b2ca708fd3be6476a74`; test 8,076 rows sha256 `9b61ee354b6203ade616e8b362a1463cf8e4e963b3dddafd3f2aa8e07d05af2a`, validation 10,055 sha256 `c66f52083262a38da9ea4ef282477e3458280dd4d103766e2724540a5c6b1684`, train 126,718 sha256 `880618f66e3f4e1f201d450651b352184e97646ea5da4e65e62b9a0dfd3a2518` | exact match + corpus/row-mean character CER + token PER (dataset source Apache-2.0; anchor `pythainlp/thaig2p-v4` rev `3e16d5f70f34398f6f915c1af714f871082f315f` validation exact-match 88.29%) |

Every runner writes only hashes, counts and metrics to its provenance
JSON; predictions can carry corpus text — for SentenceBench (GPL data)
keep prediction files in the private bucket, never in git. Each runner's
`--help` lists the decode options (`--model`, `--kind`, `--workers`,
`--shard-index`/`--shard-count`, `--strip-sensitivity`, ...).

## Python import paths

```python
from interscript_ml_tools.harness import nakdimon, milim, sentencebench, thai_g2p_v4, sadeed
from interscript_ml_tools.runners import nakdimon_eval, milim_bench, sentencebench_eval, thai_g2p_v4_eval
```

Inside the interscript-models repository, `src/harness/*` remains as
compatibility shims re-exporting `interscript_ml_tools.harness.*`, and the
`benchmarks/heb_nakdimon_eval.py`, `benchmarks/heb_milim_bench.py`,
`benchmarks/fas_sentencebench_eval.py` and `benchmarks/tha_g2p_v4_eval.py`
paths delegate to the packaged runner mains. Both are repo-only; the
distribution ships `interscript_ml_tools`.
