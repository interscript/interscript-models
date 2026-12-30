# WO104 — int4/q4 CPU-tier artifact variant: feasibility + gate

**Priority:** P3 (SOTA-2027 candidate) · **Cost:** zero-GPU (CPU-only;
one cpu-upgrade job each for the export/parity run and the shipped-pair
run) · **Runs:** HF CPU jobs `rhtse/6b34b098d7c8c7969f526ba4`
(fresh q4 export of `tha-phonemic-1.0` + flip gate + plain decode
parity), `rhtse/6b34b55e62d8b2d468ced07e` (shipped KV pair
`tha-g2p-small-1.0` int8 vs int4) · **Owner gate:** any new precision
release or index change.

## Position in the campaign

WO100 §5 (`TODO.sota/100-lit-sweep-2026-12.md`): the Compression
Technique Interactions study (arXiv:2611.00464, 120 configurations on
four 2.7–7B SLMs) found INT8 effectively lossless and q4 on CPU
(llama.cpp) 46–54% faster than q8 at <0.5 perplexity points. Issue
#552 asked: (1) does the ONNX Runtime build used by the Python / Ruby /
TS runtimes support the int4 quantized MatMul path for our
encoder-decoder graphs; (2) if yes, a q4 export of one shipped model,
then the existing flip gate (confident flips) + parity protocol before
any release decision. The int8 artifact stays the canonical tier; a q4
variant would be an additional precision, owner-gated.

**Disposition (page 1): feasibility complete — closed; q4 is not a
CPU-speed tier in ORT.** Every runtime's ORT build executes the int4
`MatMulNBits` graphs; the q4 export path works and both the flip gate
and the 600-row parity gate pass; but measured CPU decode of int4 is
*slower* than int8 — **1.89× slower** on an 8-vCPU x86 cloud CPU on the
shipped 600-row Kaikki slice (§4), the same direction as the arm64
result already in `docs/RESULTS.md` (2.5–4× slower). int4 therefore
stays what it is today: a size tier (browser / low-memory), with int8
the canonical/CPU default. No q4 artifact is released by this WO.
Findings (stale `models.yaml` int4 URL; outdated `quantize_int4`
docstring) are recorded below.

## 1. ORT int4 (`MatMulNBits`) support matrix — empirical (2026-12-30)

The shipped `tha-phonemic-small-1.0-int4` zip (sha256 `e5d12a3d…`)
contains `encoder.onnx`, `decoder.onnx`, `decoder-kv.onnx` whose graphs
carry **3-input `MatMulNBits`** nodes (A, packed uint8 B, scales;
attributes `K`, `N`, `bits=4`, `block_size=64`) in the
`com.microsoft` domain, opset imports `('' , 14)` + `('com.microsoft',
1)`. Every runtime surface loaded and executed these graphs:

| runtime surface | ORT build (bundled/pinned) | result on shipped int4 graphs |
|---|---|---|
| Python runtime (`runtime/pyproject.toml` `onnxruntime>=1.17`) | onnxruntime **1.23.2** (macOS arm64) | loads + decodes; output `nak̚˦˥.sa˨˩.kiː˧` etc. |
| Ruby gem `onnxruntime` 0.11.9 | bundled ORT **1.23.2** (`vendor/libonnxruntime.arm64.dylib` version string) | loads + runs encoder/decoder; output identical to Python int4 (`kʰɛːŋ˥˩` on แข้ง) |
| Ruby gem `onnxruntime` 0.10.1 | bundled ORT **1.18.0** | loads + runs the int4 graphs (same output) |
| Ruby gem `onnxruntime` 0.11.8 | bundled ORT **1.22.0** | same ORT family (version verified from vendored dylib) |
| TS runtime — `onnxruntime-node` `^1.27.0` → lock **1.30.0** | 1.30.0 | loads + executes; outputs identical to Python int4 |
| Browser — `onnxruntime-web` `^1.29.0` (website pin) | 1.29.0 WASM | loads + executes in Node-WASM harness; outputs identical |
| ORT source check | OperatorKernels.md | `MatMulNBits` CPU kernel already listed at **v1.16.3** |

Findings:

- The `quantize_int4` docstring in `src/imf/export.py` ("old runtimes
  (the Ruby gem's bundled ORT) cannot execute MatMulNBits") is
  **outdated for current gem builds**: 0.10.1 (ORT 1.18.0) and 0.11.9
  (ORT 1.23.2) both run the shipped int4 graphs. Recorded; no code
  change here (docstring-only).
- **Stale `models.yaml` int4 URL/filename**: the `tha-phonemic-small-
  1.0-int4` entry declares `filename`/`url` `tha-phonemic-small-1.0-
  int4.zip` under tag `tha-g2p-small-1.0`, which 404s. The actual
  release asset is `tha-g2p-small-1.0-int4.zip` (and the HF mirror file
  of the same name has sha256 `e5d12a3d…`, matching the pin). The
  int8 sibling entry (`tha-g2p-small-1.0-int8.zip`) is correct.
  Recorded; fixing the entry/index is a release decision (owner-held).

## 2. Sizes

Shipped KV pair (`tha-g2p-small-1.0`, ByT5-small, run-003):

| artifact | zip (B) | encoder.onnx | decoder-kv.onnx | decoder.onnx | vs int8 |
|---|---|---|---|---|---|
| int8 (`f2cfa93a…`) | 257,468,517 | 219,845,393 | 84,565,591 | 84,564,101 | 1.00× |
| int4 (`e5d12a3d…`) | 201,958,073 | 124,715,316 | 48,598,014 | 48,596,203 | **0.784×** zip (encoder 0.567×, decoder-kv 0.575×) |

Fresh q4 export of `tha-phonemic-1.0` (ByT5-small run-080 v6a, plain
decoder; fp32 asset sha256 `cbee359e…`, zip 1,111,068,394 B):

| member | fp32 (B) | int4 (B) | ratio | quantize time |
|---|---|---|---|---|
| encoder.onnx | 870,818,154 | 124,703,268 | 0.143× | 5.6 s |
| decoder.onnx | 330,330,736 | 48,596,606 | 0.147× | 1.5 s |
| **int4 zip** (packed) | 1,111,068,394 (fp32) | **157,527,423** | **0.142× fp32**, 0.612× the int8 small zip | 14.5 s total (8 vCPU, incl. zip) |

Export method: `imf.export.quantize_int4` (`MatMulNBitsQuantizer`,
block_size=64, symmetric) on each graph; metadata `precision: int4`,
fresh sha256 table; `imf.validator.validate_zip` base check **ok** (no
errors/warnings) on the locally packed zip.

## 3. Fresh q4 export — flip gate + parity (vs the fp32 reference)

Model: `tha-phonemic-1.0` (eval of record = clean v1 test split, 3,210
word entries). Job `rhtse/6b34b098d7c8c7969f526ba4` (8-vCPU x86, ORT
1.23.2, CPU EP, default ORT thread pool):

- **Flip gate** (WO20u/WO92 gate-v2 teacher-forced margin analysis,
  fp32 reference vs int4; seed-42 500-row sample, 15,147 positions):
  flip rate **0.944%**; **confident flips (reference margin ≥ p10 =
  2.7069) = 0 / 15,147 → confident flip rate 0.0%**;
  `flip_low_margin_share` 1.0 (all flips near-tie); margin p50 12.3722;
  KLD mean 0.0080. Gate (confident flip rate ≤ 1%): **PASS**.
- **Greedy decode parity** (plain decoder, single-row greedy, seed-42
  100-row subset — CPU cost of the plain path limited the run; the
  500-sample release floor was not reached):

| precision | decode s/row | row-mean char CER | row-mean token PER |
|---|---|---|---|
| fp32 | 1.864 | 13.19% | 14.46% |
| int4 | 1.304 | 12.27% | 13.62% |

  Row-exact agreement 84/100; CER delta **0.92pp** (int4 limit 3.0pp) —
  within the limit, but the parity gate is **not formally passed**
  (100 < 500 samples). Absolute numbers are a 100-row feasibility
  sample (the published clean-split PER of record is 19.29% on all
  3,210 rows).

## 4. Shipped KV pair int8 vs int4 — CPU decode parity/flip

Model: `tha-g2p-small-1.0` (ByT5-small, run-003; KV decoder). Job
`rhtse/6b34b55e62d8b2d468ced07e` (8-vCPU x86, ORT 1.23.2 CPU EP, 4
intra-op threads), seed-42 600-row sample of the 1,219-row Kaikki test
(≥500-sample gate floor):

| precision | zip (B) | decode 600 rows (s) | s/row | row-mean char CER | row-mean token PER |
|---|---|---|---|---|---|
| int8 (`f2cfa93a…`) | 257,468,517 | 87.29 | 0.1455 | **2.707%** | 12.33% |
| int4 (`e5d12a3d…`) | 201,958,073 | 164.54 | 0.2742 | **3.083%** | 12.00% |

- **CPU latency: int4 is 1.89× slower than int8** (164.5 s vs 87.3 s
  for 600 rows) at 0.784× the zip size — the ORT CPU `MatMulNBits`
  dequantization cost dominates on x86 too, matching the arm64
  measurements (node tier 213ms/6.48s vs 85ms/3.18s ≈ 2.0–2.5×;
  speculative bench 61.5s vs 19.8s ≈ 3.1×).
- **Decode parity**: row-exact agreement 550/600 (91.67%); CER delta
  **0.375pp** (int4 limit 3.0pp), 600 ≥ 500 samples → **CER parity gate
  PASS**.
- **Flip gate** (int8 reference vs int4 candidate; 13,563 teacher-forced
  positions): flip rate 0.973%; **confident flips (reference margin ≥
  p10 = 0.1268) = 1 / 13,563 → confident flip rate 0.000074 (0.0074%)**;
  `flip_low_margin_share` 99.24%; margin p50 0.3026; KLD mean 0.2107.
  Gate (confident flip rate ≤ 1%): **PASS**. (This model's margins are
  much flatter than `tha-phonemic-1.0`'s — p10 0.127 vs 2.71 — so the
  same near-tie flip mechanism moves more non-confident positions.)

## 5. Reading and disposition

- **Support: YES on every ORT surface** used by the runtimes (Python
  1.23.2; Ruby gem 0.10.1/ORT 1.18.0, 0.11.8/1.22.0, 0.11.9/1.23.2;
  node 1.30.0; web 1.29.0 WASM; kernel present since ORT 1.16.3).
- **q4 export: feasible with the existing pipeline** — `quantize_int4`
  over encoder+decoder in 14.5 s, int4 zip 157.5 MB (14.2% of fp32),
  base-valid, confident-flip gate PASS (0 confident flips of 15,147
  positions; all flips near-tie), decode parity delta 0.92pp on a
  100-row sample (within the 3.0pp int4 limit; <500-sample release
  floor).
- **CPU-speed claim: refuted in ORT.** The arXiv llama.cpp result
  (q4 46–54% faster than q8 on CPU) does not transfer to ORT's CPU
  `MatMulNBits` kernels: the shipped-pair run (§4, x86, 600 rows)
  measures int4 **1.89× slower** than int8 (164.5 s vs 87.3 s), and
  `docs/RESULTS.md` already recorded 2.5–4× slower on arm64 CPU (node
  tier 213ms/6.48s vs 85ms/3.18s; speculative bench 61.5s vs 19.8s).
  Where int4 *is* faster is vs fp32 (Part A plain decode 1.30 vs 1.86
  s/row) — that is the size/bandwidth saving, not a q4-vs-q8 CPU win.
- **Disposition: WO104 closed — no q4 release; int8 stays canonical.**
  int4 remains a size tier for memory-constrained clients (the TS
  `pickTier` already picks the smallest variant only when device memory
  is low; browser WASM works). If the owner wants a `tha-phonemic-1.0-
  int4` size variant, the fresh export passes the flip gate already;
  the remaining release steps are the full ≥500-sample parity gate
  (cf. `tools/wo20u_parity600.py`), the stale models.yaml URL fix, and
  an owner version/index decision — none taken here.

## Record

- Issue: interscript/interscript-models#552 (closed with this record).
- Script: `scripts/sota_feas_int4_q4.py` (Part A export+parity+flip and
  Part B shipped-pair, self-contained PEP-723 script; run on HF
  cpu-upgrade).
- Job reports: `hf://buckets/Interscript/isx-training/wo104-feas/`
  (`report.json`, `report-partb.json`), jobs
  `rhtse/6b34b098d7c8c7969f526ba4` (Part A) and
  `rhtse/6b34b55e62d8b2d468ced07e` (Part B, 4 intra-op threads; an
  earlier 64-thread Part B launch `rhtse/6b34b45dd7c8c7969f52733f` was
  cancelled for thread-scaling overhead before it emitted a report).
- Inputs sha256-verified against the published pins:
  `tha-phonemic-1.0.zip` `cbee359e…`; `tha-g2p-small-1.0-int8.zip`
  `f2cfa93a…`; `tha-g2p-small-1.0-int4.zip` `e5d12a3d…`.
- Prior measurements cited: `docs/RESULTS.md` `IMF runtime benchmarks —
  E1 node tier`, `Speculative wall-clock on CPU`, `docs/EXPERIMENTS.md`
  E1 margin table (tha-g2p-small int4 18/6,932 flips, 0.26%, all
  near-tie).
