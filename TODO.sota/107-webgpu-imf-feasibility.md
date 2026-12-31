# WO107 — WebGPU / ORT-WebGPU browser inference for IMF vocalization models: feasibility

**Priority:** P3 (SOTA-2027 candidate; interscript/interscript-ts#197) ·
**Cost:** zero-GPU (one headless-Chrome benchmark, ~30 min wall on a busy
shared host) ·
**Owner gate:** any WebGPU opt-in flag or site UI change; any artifact
re-export (aliasing workaround); any ONNX Runtime Web version bump.

## Position in the campaign

WO105 (`TODO.sota/105-sota-2027-landscape.md`, §1 runtime/edge row and §2.10)
lists the optional WebGPU IMF path for the browser as the one browser-side
serving gap: the browser vocalization path runs ONNX Runtime Web **WASM**
(CPU, single-threaded), while the 2026 edge landscape moved to ORT-WebGPU and
transformers.js v4 (WebNN is a W3C Candidate Recommendation, Chromium-only so
far). Issue interscript/interscript-ts#197 asks for the evaluation: artifact
compatibility (opset 14, int8/int4, KV decoder), parity against CPU-WASM,
memory/latency on the pinned conformance vectors, the opt-in integration
point, and the risks; prototype behind an opt-in flag if viable, otherwise
record the no-go with measurements.

WO104 (`TODO.sota/104-int4-q4-cpu-tier-feasibility.md`) fixes the artifact
facts this record builds on: int8 is the canonical tier and int4 a size tier
(int4 is 1.89× slower than int8 on x86 CPU, 2.5–4× on arm64); the shipped
int4 `MatMulNBits` graphs run on every ORT surface tested there, including
`onnxruntime-web` 1.29.0 WASM; dynamic-int8 graphs are decode-framing-sensitive
(`docs/RESULTS.md` 2026-09-12) and cross-runtime parity is precision-scoped
(`docs/RESULTS.md` 2026-09-07): byte-exact for fp32/fp16, quality parity +
prefix consistency for quantized artifacts. The browser decode mode is
single-row greedy (`conformance/CONFORMANCE.md`).

## Disposition (page 1)

**NO-GO today for the ORT-WebGPU execution provider on shipped IMF v1
vocalization artifacts (`onnxruntime-web` 1.31.1, the current site pin).**
Measured, not inferred: a headless Chrome 159 (Apple M1 Max, Metal 3) running
the real `interscript/ml` runtime loads and executes the graphs on the WebGPU
EP, but computes deterministically **wrong** encoder and decoder outputs for
all three artifacts tried, producing garbage decodes. The failure is an ONNX
Runtime WebGPU EP buffer-aliasing defect (the ORT issue #32134 pattern: an
int64 arithmetic → `Cast(float)` → `Div` branch running in parallel with
`Pow → ReduceMean → Add` normalization branches); the issue's own 7-node
synthetic repro reproduces on the same stack. It is not artifact-specific,
not intermittent, and not changed by graph optimization level.

- **Loads and runs:** opset 14 graphs; int4 `MatMulNBits` (bits=4,
  block_size=64; 42 encoder / 45 decoder-kv nodes) and int8 dynamic
  `MatMulInteger` + `DynamicQuantizeLinear` (42/44 + 24/25 nodes) both create
  sessions on a strict `["webgpu"]` EP for `encoder.onnx` and
  `decoder-kv.onnx`; the KV decoder contract is intact (`past_key_0..3`,
  `present_key_0..3`; encoder hidden width 1472, heads 6, d_kv 64).
- **Wrong numerics:** encoder hidden-state error vs CPU-WASM is relL2
  **1.59–2.24** (layerdrop int8/int4 1.64/1.59, norms 11.58 → 15.06–15.25;
  urd 2.24, norms 6.08 → 12.19) and is bit-identical across 8 fresh sessions
  and all four `graphOptimizationLevel`s; decoder logits computed from
  *correct* CPU encoder states differ by relL2 **0.61–1.57** and flip the
  first argmax (layerdrop: CPU token 220, gap 11.9–12.4 → WebGPU token
  147/175, gap ≤ 0.15; urd: CPU token 220, gap 0.64 → token 200, gap 0.11).
  Greedy output: **0/45** exact matches vs CPU-WASM (int8 0/5, int4 0/5,
  urd 0/40); CPU-WASM reproduces the frozen `urd-vocalized-2.1` conformance
  vectors 39/40 (row 35 is a pre-existing TS input-normalizer discrepancy,
  §7).
- **Root cause reproduced:** the ORT issue #32134 repro (`synth_depth3`)
  corrupts `D` on this stack (WASM `[0, 0, 0, 0]`; WebGPU `[3302.08, 2476.21,
  1856.89, 1392.47]`, i.e. `(mean(X²)+ε)/timescale`), while `synth_depth1/2`
  and the float-input workaround are clean. Both IMF T5 graphs contain the
  trigger structure: the `Range → Unsqueeze → Sub → Abs → Cast(float) → Div`
  relative-position bucket branch runs in parallel with 13 (encoder) / 13
  (decoder) `Pow → ReduceMean → Add` RMSNorm chains.
- **Speed (for the record only):** where WebGPU did execute, the int4
  artifact (`MatMulNBits` on the GPU EP) decoded at **65.9 vs 4.54
  tokens/s** (14.5×) and was **12.8× faster** teacher-forced; the int8
  dynamic artifacts (`DynamicQuantizeLinear` / `MatMulInteger` are not
  WebGPU EP operators in the 1.31.1 support table, so those matmuls fall
  back to the CPU EP) were *slower* than WASM on the same host — layerdrop
  **8.35 vs 18.38 tok/s** (0.45×; teacher-forced 1.9× slower), urd **14.12
  vs 30.61 tok/s** (0.46×; teacher-forced 2.8× slower). No speed claim is
  usable until numerics are correct.
- **Mitigation status (measured):** not fixed in released `onnxruntime-web`
  1.31.1. The ORT nightly `1.33.0-dev.20261112-74f861c52` (the build
  microsoft/onnxruntime#35040 reports as fixed for the initializer bug) fixes
  the #32134 aliasing for the **int8-dynamic** artifacts: the synthetic repro
  is clean (`synth_depth3` D max abs diff 1.5e-5), encoder relL2 drops from
  1.637 to 0.0296, and greedy decode matches CPU-WASM 40/40 on the pinned
  `urd-vocalized-2.1` vectors and 4/5 on the Arabic rows (one near-tie word
  alternative; teacher-forced 290/291 positions agree). But the **int4
  `MatMulNBits`** artifact still produces garbage on the nightly (encoder
  relL2 1.589, identical to 1.31.1; 0/5 greedy rows) — a second,
  MatMulNBits-side defect distinct from the aliasing fix. And the fixed
  int8-dynamic path is **slower than CPU-WASM** on this host (0.45–0.63×
  greedy throughput; 1.8–2.5× slower teacher-forced) because
  `DynamicQuantizeLinear` / `MatMulInteger` run on the CPU EP, not the GPU.
  Only the int4 GPU path showed GPU speed (bench 65.9 vs 4.5 tok/s on
  1.31.1; 12.8× faster teacher-forced) — and it is the path still broken on
  the nightly. The #32134 workaround is graph-side (feed positions as a
  float input instead of the int64 chain) and would require re-exporting
  every IMF artifact and re-running the strict validator + golden/conformance
  parity gates — an owner decision. Until a fixed ORT release (both defects)
  or a re-export passes the protocol in §9, the browser path stays WASM and
  the `webgpu` option stays opt-in, default `false`.

## 1. Artifacts evaluated

The two smallest IMF vocalization artifacts (the browser-budget tiers) and
the pin-carrying Urdu conformance model:

| model id | zip sha256 (prefix) | zip B | precision | decoder | opset | graph members (B) | frozen vectors |
|---|---|---:|---|---|---|---|---|
| `ara-vocalized-layerdrop-1.0-int4` | `352e0210…` | 145,195,702 | int4 | kv | 14 (+`com.microsoft` 1) | encoder 62,762,405 · decoder-kv 47,758,512 · decoder 47,756,701 | none in repo (CPU-WASM reference) |
| `ara-vocalized-layerdrop-1.0-int8` | `68dcc06c…` | 191,603,048 | int8 (dynamic) | kv | 14 | encoder 110,330,171 · decoder-kv 84,788,641 · decoder 84,787,151 | none in repo (CPU-WASM reference) |
| `urd-vocalized-2.1-int8-dynamic` | `993a4411…` | 261,179,496 | int8 (dynamic) | kv | 14 | encoder 219,829,820 · decoder-kv 86,267,886 · decoder 86,261,054 | `conformance/urd-vocalized-2.1-vectors.json` (600 rows) |

Graph op inventory (ONNX, `opset_import` verified in each zip):

| model | encoder nodes | decoder-kv nodes | quantization ops | other notable |
|---|---:|---:|---|---|
| `…-int4` | 658 | 818 | `com.microsoft:MatMulNBits` ×42 / ×45 (bits=4, block_size=64, 3-input: A, packed uint8 B, scales) | `MatMul` ×12/×16, `Pow` 19/17, `ReduceMean` 13/13, `Softmax` 6/8, `Tanh` 6/4, `Div` 15/15 |
| `…-int8` | 808 | 975 | `MatMulInteger` ×42 / ×44, `DynamicQuantizeLinear` ×24 / ×25 | same T5 encoder-decoder skeleton |
| `urd-vocalized-2.1` | 1411 | 1038 | `MatMulInteger` ×84 / ×44, `DynamicQuantizeLinear` ×48 / ×25 | plus `ScatterND` ×1 (decoder) |

**Pinned conformance vectors.** `conformance/urd-vocalized-2.1-vectors.json`
(file sha256 `bc0052c5ea…`; source slice `conformance/wo20/eval600/urd_eval_600.jsonl`
sha256 `a06c8a2d…`; candidate zip sha256 `993a4411…`, graph sha256s match the
zip `metadata.yaml`). Rows 0–39 were used: the first 40 of 600 vectors.

**Arabic rows.** No frozen conformance vectors exist for the layerdrop
artifacts. Inputs were taken from `golden/ara-diac-small-int8static-2.1-int8.jsonl`
(25 rows; file sha256 `d41437f7…`), indices 5, 6, 24, 2, 1 (34, 55, 208, 85,
152 UTF-8 bytes; CPU decode 60, 91, 137, 151, 256 tokens at the 256-token
cap). Only the input text is reused; the golden file's outputs belong to a
different artifact and are not compared.

**Side finding (separate fix, not caused by this evaluation).** The release
assets for the layerdrop artifacts are named
`ara-diac-layerdrop-1.0-{fp32,int4,int8}.zip` on tag
`ara-diac-layerdrop-1.0`, but `models.yaml` and the published index-v21
(index `models-index.yaml` sha256 `80889819…`) declare `filename`/`url`
`ara-vocalized-layerdrop-1.0-{int4,int8}.zip` — HTTP 404. The downloaded
release assets match the index `sha256` and `size` exactly (`352e0210…` /
145,195,702 and `68dcc06c…` / 191,603,048). The playground's "Arabic lite
(int4, 145 MB)" entry resolves via that index, so it currently cannot
download. This record downloaded by release-asset name.

## 2. Environment, harness and row sets

- **Host:** macOS Darwin 23.1.0, Apple M1 Max, 10 cores, 32 GB, Metal 3.
  The host was *heavily shared* (load average 390–660 during the runs — other
  agents on the same machine), so absolute latencies are not comparable to
  earlier quiet-host numbers in `docs/RESULTS.md`; quote same-session ratios
  and the load averages recorded in §6.
- **Browser:** Google Chrome 159.0.8154.113 (Playwright 1.63, `channel:
  "chrome"`, headless/new-headless), page served from `http://127.0.0.1` with
  `Cross-Origin-Opener-Policy: same-origin` + `Cross-Origin-Embedder-Policy:
  require-corp` (secure context + `crossOriginIsolated` so
  `performance.measureUserAgentSpecificMemory()` is available).
  `navigator.gpu` present; adapter `{vendor: "apple", architecture:
  "metal-3"}`; adapter limits 4 GiB `maxBufferSize` / 4 GiB
  `maxStorageBufferBindingSize` (a `requestDevice()` with no `requiredLimits`
  yields the WebGPU default device limits: 256 MiB buffer / 128 MiB storage
  binding — ORT-web 1.31 segments large tensors).
- **Runtime:** `interscript` npm (the site pins `^6.1.3`; the harness used
  the site's installed 6.1.0 — the `IMFModel.fromZipBytes(zip, { webgpu })`
  path is identical in 6.1.0, 6.1.3 and 6.1.5) and `onnxruntime-web`
  **1.31.1** (site pin `^1.31.1`; default `ort.bundle.min.mjs` build, JSEP
  WASM glue served locally). The harness is a page bundling the real
  `interscript/ml` module and `onnxruntime-web` with esbuild, with
  `ort.env.wasm.numThreads = 1`, `ort.env.wasm.simd = true` (matching the
  site's `vocalization-worker.ts`). Model zips are fetched from localhost
  and SHA-256-verified before use.
- **Paths compared:** CPU-WASM `IMFModel.fromZipBytes(bytes)` (the runtime
  default, `webgpu: false`) vs WebGPU `IMFModel.fromZipBytes(bytes, { webgpu:
  true })`, which creates `onnxruntime-web` sessions with
  `executionProviders: ["webgpu", "wasm"]` (`src/ml/session/onnx-web.ts:101`).
  Direct-ORT probes additionally created sessions with `["webgpu"]` alone and
  `["wasm"]` on `encoder.onnx` / `decoder-kv.onnx` (the same bytes).
- **Measurements per (model, EP) in a fresh browser:**
  fetch/verify/hash; `IMFModel` session-create time; warm-up (16-token decode,
  discarded); per-row encode time (`model.encode`) and greedy decode time
  (`model.translate(row, 256)` + streaming callbacks); UA memory
  (`performance.measureUserAgentSpecificMemory()` at baseline, after fetch,
  after session create, after warm-up, after decode, after teacher-forced) and
  browser-process RSS (sum over the Chrome process tree, noisy under host
  load); teacher-forced probe: both EPs are fed the *same* reference token
  sequence (the CPU-WASM greedy output re-encoded to bytes + EOS) one token
  at a time through `IMFModel.cursor`, and per-position argmaxes are compared.
- **Compatibility probes per artifact:** strict `["webgpu"]` session create
  for `encoder.onnx` and `decoder-kv.onnx`; encoder hidden-state diff
  (CPU-WASM vs WebGPU on the same input ids); decoder first-step logits diff
  given the *CPU-WASM* encoder hidden states; 8× repeated fresh session
  determinism; `graphOptimizationLevel` sweep (`disabled` / `basic` /
  `extended` / `all`); the ORT issue #32134 7-node synthetic repro
  (`synth_depth1..5`, `synth_workaround`; builder script from the issue).

## 3. Artifact compatibility

Loading is **not** the blocker:

- **Strict WebGPU EP sessions succeed** for `encoder.onnx` and
  `decoder-kv.onnx` on all three artifacts (`InferenceSession.create` with
  `executionProviders: ["webgpu"]`; ORT logs the routine "Some nodes were not
  assigned to the preferred execution providers" note — shape/control ops on
  the CPU EP, not an error). Session-create times are in §6.
- **Operator coverage** (shipped `onnxruntime-web` 1.31.1
  `docs/webgpu-operators.md`): `MatMulNBits` (`com.microsoft` 1+) is listed;
  `MatMulInteger` and `DynamicQuantizeLinear` are **not** in the WebGPU EP
  table (the int8-dynamic matmuls therefore execute on the CPU EP even when
  `webgpu` is listed first). Standard ops in the T5 skeleton (`MatMul`,
  `Gather`, `Softmax`, `LayerNormalization`/`Pow`/`ReduceMean`, `Where`,
  `Tanh`, `Expand`, `Reshape`, `Transpose`, `Concat`, …) are listed.
- **KV decoder contract intact:** inputs `input_ids` (int64, `[batch,
  cur_seq]`), `encoder_hidden_states` (`[batch, enc_seq, 1472]`, float32),
  `past_key_0..3` / `past_value_0..3` (`[batch, 6, past_seq, 64]`, float32);
  outputs `logits` (`[batch, cur_seq, 259]`) + `present_key_*` /
  `present_value_*`. The runtime's `IMFModel` picked the KV path (`kv: true`)
  on every artifact under both EPs.
- Conclusion: opset 14 + int4 `MatMulNBits` + int8-dynamic + KV all *load*
  and *execute* under ORT-web 1.31.1 WebGPU. The no-go is numeric (§4–§5).

## 4. Parity

Parity contract used (from `docs/RESULTS.md` 2026-09-07 and
`conformance/CONFORMANCE.md`): **single-row greedy** is the decode contract;
for quantized artifacts the expected relation is quality parity (the
artifact's `parity.cer_delta` budget: 2.0pp int8 / 3.0pp int4 in
`docs/imf-v1.md`) plus prefix consistency, not byte equality; for
fp32/fp16 artifacts it is byte equality. **Teacher-forced agreement** is the
diagnostic that isolates per-position numerics from greedy divergence
cascades (same gate shape as the WO104 flip gate: reference margin ≥ p10
counts as confident; gate ≤1% confident flips). Both are reported.

### 4.1 Single-row greedy, WebGPU vs CPU-WASM

| artifact | rows | CPU-WASM vs frozen vectors | WebGPU exact vs CPU-WASM | prefix-consistent | row-mean CER delta | WebGPU non-Arabic/non-printable share |
|---|---:|---|---|---|---|---|
| `ara-vocalized-layerdrop-1.0-int8` | 5 | n/a (CPU-WASM is the reference) | 0/5 | 0/5 | 104.72pp | 88.9% |
| `ara-vocalized-layerdrop-1.0-int4` | 5 | n/a (CPU-WASM is the reference) | 0/5 | 0/5 | 125.92pp | 75.3% |
| `urd-vocalized-2.1-int8-dynamic` | 40 | 39/40 (row 35; see §7) | 0/40 | 2/40 (both empty outputs) | 417.24pp | 14.2% |

`CER delta` = row-mean code-point CER of the WebGPU output against the
CPU-WASM output. Against the frozen `urd-vocalized-2.1` vectors: CPU-WASM
39/40 exact (the one discrepancy is the TS input normalizer — §7), WebGPU
0/40 exact, CER 417.2pp. `non-Arabic / non-printable share` = mean fraction
of output code points outside the Arabic blocks, printable ASCII and space
(a garbage detector).

- CPU-WASM reproduces the frozen `urd-vocalized-2.1` conformance vectors
  **39/40** (row 35 is a pre-existing TS input-normalizer discrepancy, §7; the
  other 39 rows byte-exact) and is the reference for the layerdrop rows.
- WebGPU vs CPU-WASM: **0/45 rows exact across the three artifacts (int8 0/5, int4 0/5, urd 0/40; the 2/40 urd "prefix-consistent" rows are empty outputs); CER delta 104.7pp / 125.9pp / 417.2pp against the 2.0pp int8 / 3.0pp int4 parity budgets**.
- Examples: int8 layerdrop `ara-5` ("وهذا قول مرغوب عنه."): CPU-WASM
  `وَهَذَا قَوْلُ مَرْغُوبٍ عَنْهُ.` (60 tokens), WebGPU 11 × U+FFFD
  (repetition-guard cut); int4 layerdrop same row: WebGPU `\x11` + 2 ×
  U+FFFD + `@@@` + U+FFFD + `5%%` + 40 × `{` (48 tokens); Urdu `urd-0`
  (`فاسد العقیدہ`): CPU-WASM / frozen vector `فْاسْدِ الْعُقْیدْہَ`,
  WebGPU 48 × `k`.

### 4.2 Teacher-forced agreement (same reference sequence, both EPs)

Rows: Arabic `ara-5`, `ara-6`, `ara-24` (int8 layerdrop) and Urdu
`urd-0..4` (urd-vocalized-2.1); reference = CPU-WASM greedy output (+EOS),
single-step feeding through `IMFModel.cursor`.

| artifact | rows | positions | WebGPU vs CPU-WASM argmax agreement | first divergence | CPU-WASM self-consistency | CPU-WASM total ms | WebGPU total ms | ratio |
|---|---:|---:|---|---|---|---:|---:|---|
| `ara-vocalized-layerdrop-1.0-int8` | 3 | 291 | 5/291 (1.7%) | position 0 on every row | 290/291* | 13,474 | 25,699 | 1.9× slower |
| `ara-vocalized-layerdrop-1.0-int4` | 3 | 291 | 1/291 (0.3%) | position 0 on every row | 290/291* | 58,120 | 4,531 | 12.8× faster |
| `urd-vocalized-2.1-int8-dynamic` | 5 | 138 | 1/138 (0.7%) | position 0 on every row | 138/138 | 3,078 | 8,665 | 2.8× slower |

\* `ara-24`'s greedy row was cut by the repetition guard at 137 tokens, so its
last forced prediction is not EOS; every other CPU-WASM forced prediction
equals the greedy token. The forced protocol feeds `[PAD]` then one token at a
time (see the `DecodeCursor.seed()` note in §7) — the same framing as greedy.

### 4.3 Determinism and optimization-level invariance

- 8 fresh WebGPU encoder sessions on the int8 layerdrop artifact and the
  same input gave bit-identical hidden states (relL2 `1.63738786324197`,
  max abs diff `0.4602746143937111`, WebGPU norm `15.247649127351227`,
  first four values identical across all 8 runs). The corruption is
  deterministic, not the intermittent #35040 initializer-zeroing class.
- `graphOptimizationLevel` = `disabled`, `basic`, `extended`, `all` gave
  identical WebGPU encoder outputs (relL2 `1.63738786324197` every time);
  `executionProviders: ["webgpu"]` and `["webgpu", "wasm"]` gave identical
  outputs.

### 4.4 Upstream nightly (`onnxruntime-web` 1.33.0-dev.20261112-74f861c52): partial fix

The dev nightly replaces the released 1.31.1 bundle in the same harness
(same Chrome/device/rows); all comparisons are within the dev build (its WASM
and WebGPU EPs):

| artifact | rows | greedy exact vs CPU-WASM | prefix | mean CER delta | dev WebGPU decode / tokens | CPU-WASM decode / tokens | note |
|---|---:|---|---|---|---|---|---|
| `ara-vocalized-layerdrop-1.0-int8` | 5 | 4/5 | 4/5 | 1.22pp | 59.8 s / 695 | 37.8 s / 695 | `ara-6`: `عَمْرٍ` → `عُمَرَ` (near-tie alternative word) |
| `urd-vocalized-2.1-int8-dynamic` | 40 | 40/40 | 40/40 | 0 | 68.6 s / 1,039 | 34.0 s / 1,039 | 39/40 vs frozen vectors = the same row-35 normalizer row as CPU-WASM |
| `ara-vocalized-layerdrop-1.0-int4` | 5 | 0/5 | 0/5 | 125.92pp | 4.76 s / 280 | 153.0 s / 695 | **still garbage**; encoder relL2 1.589 (unchanged from 1.31.1) |

- Synthetic repro `synth_depth3`: clean (max abs diff 1.5e-5) — the #32134
  aliasing is fixed in the nightly.
- Encoder diff vs WASM: int8 layerdrop relL2 **0.0296** (max abs 0.0088;
  norms 11.577 → 11.572); int4 layerdrop relL2 **1.5892** (max abs 0.4051;
  norms 11.575 → 15.058 — unchanged).
- Teacher-forced: int8 layerdrop **290/291** positions agree (99.66%; the
  single divergence is position 34 of `ara-6`, the same near-tie word);
  urd-vocalized-2.1 **138/138** (100%). Same-run TF totals: int8 WASM 13.45 s
  vs WebGPU 23.71 s (1.76× slower); urd WASM 3.04 s vs WebGPU 7.71 s (2.5×
  slower).
- Reading: the nightly fixes the int8-dynamic corruption, but on this host
  that path is slower than CPU-WASM (its `DynamicQuantizeLinear` /
  `MatMulInteger` matmuls run on the CPU EP with GPU↔CPU transfers around
  them); the int4 GPU `MatMulNBits` path — the only one that showed a large
  speedup — is still numerically broken. Dev runs were concurrent (two
  browsers, host load ~600): compare same-run ratios only.

## 5. Root cause evidence (ORT issue #32134)

The T5 encoder-decoder graphs contain the exact structural ingredients of
ORT issue #32134 ("intermediate buffer reused before its consumer reads it —
corrupted Div output (int64 Sub→Unsqueeze→Cast→Div chain + parallel
ReduceMean branch)"):

- encoder and decoder-kv both carry
  `SelfAttention/Range → Unsqueeze → Sub → Abs → Cast(float) → Div`
  (traced upstream from `SelfAttention/Cast_3` / `Cast_2` in the int4/int8
  graphs) — the relative-position bucket computation, which is an int64
  arithmetic chain converted to float and divided by a constant — running in
  parallel with 13 (encoder) / 13 (decoder) `Pow → ReduceMean → Add` RMSNorm
  chains (urd model: 25 encoder chains).
- ORT issue #32134 reported deterministic, bit-identical corruption in
  ort-web 1.22.0/1.27.0 at every `graphOptimizationLevel`, with a 7-node
  synthetic repro; the issue was closed by a stale bot (no fix recorded).
  That repro, rebuilt from the issue's builder script and run on **this**
  stack (Chrome 159 / Metal 3 / `onnxruntime-web` 1.31.1, `["webgpu"]` vs
  `["wasm"]`, same inputs):

| graph | WASM `D[0..3]` | WebGPU `D[0..3]` | max abs diff | status |
|---|---|---|---|---|
| `synth_depth1` | `[0, 0, 0, 0]` | `[0, 0, 0, 0]` | 1.5e-5 | clean |
| `synth_depth2` | `[0, 0, 0, 0]` | `[0, 0, 0, 0]` | 1.5e-5 | clean |
| `synth_depth3` | `[0, 0, 0, 0]` | `[3302.08, 2476.21, 1856.89, 1392.47]` | **3553.54** | **corrupted** = `(mean(X²)+ε)/timescale` |
| `synth_depth4` | `[0, 0, 0, 0]` | `[3302.08, 2476.21, 1856.89, 1392.47]` | **3553.54** | **corrupted** |
| `synth_depth5` | `[0, 0, 0, 0]` | `[57.46, 43.09, 32.31, 24.23]` | **135.30** | **corrupted** |
| `synth_workaround` (float input) | `[0, 0, 0, 0]` | `[0, 0, 0, 0]` | 0 | clean, bit-exact |

On `onnxruntime-web` 1.33.0-dev.20261112-74f861c52, `synth_depth3` is clean
(max abs diff 1.5e-5).

The synthetic repro reproduces exactly (on `synth_depth3`: WebGPU `D` =
`(mean(X²)+ε)/timescale`; WASM `D` = `0`), and the float-input workaround is
bit-exact. Since the corruption appears in the encoder (relL2 1.59–2.24
across the three artifacts) and independently in the decoder given correct CPU
encoder states (logits relL2 0.61–1.57), and both graphs share the structure
above, the diagnosis is an ORT-WebGPU execution-plan buffer-aliasing bug
triggered by the T5 graph shape. On 1.31.1 both quantization variants fail
with the same magnitude and independently of the model language; the nightly
(§4.4) fixes the int8-dynamic graph but leaves the int4 `MatMulNBits` graph
broken, so the int4 variant carries an additional, not-yet-identified defect.

Distinct from ORT issue #35040 (WebGPU EP initializer upload zeros, 1.30.0 /
1.31.1 `ort.webgpu.min.mjs`, intermittent ~20/90 loads; 0/90 on JSEP
`ort.all.min.mjs` and on 1.33.0-dev): ours is deterministic 8/8 and appears
on the default JSEP bundle (`ort.bundle.min.mjs`).

## 6. Latency and memory

| artifact | EP | create ms | warm-up ms | rows | total decode s | mean ms/row | median ms/row | tokens | tokens/s | host load avg (start→end) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `ara-vocalized-layerdrop-1.0-int8` | CPU-WASM | 15,111 | 519 | 5 | 37.82 | 7,563 | 6,501 | 695 | 18.38 | 392 → 456 |
| | WebGPU | 18,531 | 1,436 | 5 | 22.52 | 4,504 | 2,485 | 188 | 8.35 | 591 → 573 |
| `ara-vocalized-layerdrop-1.0-int4` | CPU-WASM | 10,175 | 3,416 | 5 | 153.02 | 30,604 | 31,555 | 695 | 4.54 | 487 → 574 |
| | WebGPU | 8,937 | 349 | 5 | 4.25 | 849 | 826 | 280 | 65.93 | 503 → 514 |
| `urd-vocalized-2.1-int8-dynamic` | CPU-WASM | 23,226 | 644 | 40 | 33.95 | 849 | 869 | 1,039 | 30.61 | 558 → 624 |
| | WebGPU | 22,713 | 1,633 | 40 | 123.68 | 3,092 | 3,301 | 1,746 | 14.12 | 663 → 590 |

| artifact | EP | after fetch MB | after create MB | peak UA MB | peak vs CPU-WASM |
|---|---|---:|---:|---:|---:|
| `ara-vocalized-layerdrop-1.0-int8` | CPU-WASM | 194.9 | 557.0 | 557.5 | — |
| | WebGPU | 194.9 | 557.4 | 558.9 | +0.3% |
| `ara-vocalized-layerdrop-1.0-int4` | CPU-WASM | 148.4 | 332.2 | 332.7 | — |
| | WebGPU | 148.4 | 302.3 | 304.0 | −8.6% |
| `urd-vocalized-2.1-int8-dynamic` | CPU-WASM | 264.4 | 743.6 | 744.1 | — |
| | WebGPU | 264.4 | 744.1 | 745.8 | +0.2% |

UA = `performance.measureUserAgentSpecificMemory()` bytes (baseline before
fetch: 3.2 MB on every run).

Notes:

- Host load average during the runs: 392–624 (per-run values in the table;
  other agents shared the machine); compare columns within a model, not
  against quiet-host figures.
- CPU-WASM `createMs` includes zip unzip + per-member SHA-256 + ORT session
  creation for encoder and decoder; WebGPU `createMs` includes the same
  SHA-256 + WebGPU session creation/shader compilation. First decode after
  create (warm-up) includes remaining pipeline compilation.
- WebGPU greedy timings are **not** quality-comparable on 1.31.1: garbage
  outputs hit the runtime's repetition guard early (12–48 tokens vs 60–256
  for CPU-WASM on the same row), so WebGPU "decode ms" measures fewer tokens.
  The fair same-work evidence is the teacher-forced run (identical token
  counts on both EPs, §4.2): int4 `MatMulNBits` on the GPU is **12.8×
  faster**; int8 dynamic is **1.9–2.8× slower**. Per-token greedy rates tell
  the same story: int4 65.93 vs 4.54 tok/s (14.5×), int8 8.35 vs 18.38 (0.45×),
  urd 14.12 vs 30.61 (0.46×) — because `DynamicQuantizeLinear` /
  `MatMulInteger` fall back to the CPU EP. The §4.4 nightly reproduces the
  same ordering with correct int8 outputs.
- Memory: UA bytes are from `performance.measureUserAgentSpecificMemory()`
  (includes JS heap, WASM linear memory and GPU-side accounting Chrome
  attributes to the page); RSS is the process-tree sum and is noisy under
  host load (not used for comparison). The WebGPU path held 0.91–1.003× the
  peak UA bytes of CPU-WASM on these artifacts (int8 +0.3%, int4 −8.6%, urd
  +0.2%), and the device-limit question (default 256 MiB buffer / 128 MiB
  binding vs 4 GiB adapter limits here) did not block any of the three
  artifacts.

## 7. Integration point and opt-in flag

**Runtime library (interscript-ts) — the switch already exists.**
`SessionOptions.webgpu` is part of the public session contract
(`src/ml/session/index.ts:50`), `createWebSession` maps it to
`executionProviders: ["webgpu", "wasm"]` (`src/ml/session/onnx-web.ts:101`),
and both IMF entry points accept session options and default `webgpu: false`
with an explicit conformance comment: `IMFModel.fromZipBytes(zipBytes,
sessionOpts)` (`src/ml/imf/model.ts:76-78`) and `PlaneModel.fromZip(zipBytes,
sessionOpts)` (`src/ml/models/plane/plane-model.ts:126-129`). An opt-in flag
therefore needs **no library API change**: callers pass `{ webgpu: true }`.

**Site (interscript.github.io) — where an opt-in flag would be wired.**
`src/scripts/vocalization-worker.ts` is the browser path: it is "WASM only,
single-threaded, deliberately" (`:10`), sets `ort.env.wasm.wasmPaths` to the
JSEP binary (`:27`), and calls `PlaneModel.fromZip(resolved.bytes)` /
`imf.IMFModel.fromZipBytes(resolved.bytes)` without session options
(`:83-84`). Its RPC is `load | transform | dispose` with args `[modelId,
kind]`; the client is `src/scripts/vocalization-client.ts` (`load(modelId,
kind, onProgress)`), consumed by `src/pages/playground.astro` (the
`#vocalize` select and `ensureModel`) and `src/pages/vocalization.astro`.
The opt-in shape, when a build passes §9:

1. add an explicit `webgpu?: boolean` request field to the worker `load` RPC
   (default omitted/false) and thread it to `{ webgpu: true }` on
   `IMFModel.fromZipBytes` / `PlaneModel.fromZip`;
2. gate it on `navigator.gpu` + `requestAdapter()` feature detection and a
   `?webgpu=1` URL parameter / unchecked-by-default UI toggle (the playground
   already carries `?voc=` and `?sys=` in the URL);
3. fall back to the WASM session on session-create error or `device.lost`
   (never surface a partially-correct GPU session);
4. keep the default path WASM; the frozen conformance vectors remain a
   WASM/pinned-runtime contract until a browser conformance gate exists
   (`test/conformance.test.ts` runs in Node today).

**Runtime bug found while testing this switch.** `createSession` selects the
backend as `const backend = (opts.backend ?? detectBackend() === "node") ?
"node" : "web"` (`src/ml/session/index.ts:83`). Because `??` binds looser than
`===` but tighter than `?:`, an explicit `opts.backend` string is always
truthy and selects `"node"`: `{ backend: "web" }` in a browser tries
`onnxruntime-node` and throws "onnxruntime-node is required…". The site (and
this harness) never pass `backend`, so the bug is latent; fix by comparing
the value (`(opts.backend ?? (detectBackend() === "node" ? "node" : "web"))
=== "node"`) when touching this area.

**Runtime bug found while building the teacher-forced probe.** `DecodeCursor.seed()`
in `src/ml/imf/model.ts` consumes `[PAD]` and returns the first prediction but
does **not** store the PAD step's KV presents (`present = r.presents` is set
only in `feed()`); for a KV model the first `feed([token])` after `seed()`
therefore runs from empty pasts and the PAD position is lost. `SpeculativeModel`
calls `seed()` then `feed()` on both cursors, and any cursor-based
teacher-forcing does too. The harness works around it by calling `feed([0])`
instead of `seed()`; the greedy `translate` path (`greedyKv`) is unaffected.
Store `present = r.presents` in `seed()` when fixing.

**Runtime bug found on the frozen conformance vectors.** CPU-WASM reproduces
`conformance/urd-vocalized-2.1-vectors.json` 39/40: `urd-35`
(`سردی کا نقطۂ وقوف`) expects `…نْقْطْۂُ…` but the TS runtime emits
`…نْقْطْہُ…` because `normalizeArabicInput` (`src/ml/imf/guards.ts`) treats
U+0654 ARABIC HAMZA ABOVE as a haraka to strip (the regex
`[ً-ْٰٓ-ٕٖ-ٟۖ-ۭ]` includes U+0653–U+0655), while the Urdu reference
convention keeps U+0654 as skeleton (`scripts/sota_feas_lexicon_coverage.py`:
"strip U+064B..U+0652 (src keeps U+0654/U+0670)"). The Python runtime has no
input normalizer; the vectors were generated from raw `src`. Independent of
WebGPU and pre-dating this evaluation; the env-gated TS conformance test
(test/conformance.test.ts) would fail on row 35. Direct check:
`normalizeArabicInput("سردی کا نقطۂ وقوف")` returns the same string with
U+0654 removed (`نقطہ` without the hamza); `translate(src, 256, { raw: true })`
bypasses the normalizer. Not fixed here.

## 8. Risks and landscape

- **WebGPU availability** (as reported, not fetched at primary text): caniuse
  ~88.5% global (Nov 2026; ~82–85% earlier in 2026; Hugging Face docs quote
  ~85% as of Mar 2026); Chrome/Edge 113+, Chrome Android 121+, Safari 26+
  (macOS Tahoe 26 / iOS 26), Firefox 141+ (Windows; macOS Apple Silicon 145,
  all macOS 147; still unsupported on Linux/Android/Intel Macs and listed as
  disabled by default). It is not Baseline (blocked by Firefox) and MDN calls
  it "limited availability"; Chrome Platform Status reports ~9.6% of page
  loads use it. It requires a secure context (HTTPS/localhost) — already true
  for the site. A WebGPU path would always need the WASM fallback.
- **WebNN:** W3C Candidate Recommendation (refreshed 22 Jan 2026), but
  Chromium-only, flag/origin-trial-gated on Windows-centric backends; not a
  near-term path (reported timeframe 2027+). No action.
- **ORT-WebGPU correctness maturity:** in addition to #32134 (this record),
  #35040 (intermittent initializer zeroing on 1.30.0/1.31.1
  `ort.webgpu.min.mjs`; 0/90 on JSEP `ort.all.min.mjs` and 1.33.0-dev),
  #33755 (LayerNorm zeroing past `maxStorageBufferBindingSize`, fixed in
  1.31.1), and the decode-framing sensitivity of dynamic-int8 graphs
  (`docs/RESULTS.md` 2026-09-12) mean a WebGPU backend would need a
  determinism/repeatability probe in addition to a parity gate, and must
  stay single-row greedy (no batch, no speculative decode).
- **Memory/device limits:** default device limits (256 MiB buffer / 128 MiB
  binding) are below the unquantized models; the INT4 145 MB and INT8 191 MB
  browser tiers fit (measured §6). Adapter limits on the test device were
  4 GiB; mobile devices typically report the 128 MiB default and rely on ORT
  1.31 tensor segmentation. Long-lived GPU buffers plus WASM heap coexist
  (UA bytes 0.91–1.003× CPU-WASM here).
- **Shifts in the ecosystem (context):** transformers.js v4 (Feb 2026)
  replaced its JS WebGPU path with a C++ ORT-WebGPU runtime (contrib
  `MatMulNBits`/`GQA`/`QMoE`, reported ~4× BERT speedups, 20B q4f16 at ~60
  tok/s on an M4 Pro Max); ORT-web 1.31.1 is the release that carries the
  sliding-window flash-attention fix (transformers.js #1839). The stack is
  moving; the blocker is correctness of the T5 graph execution, not
  availability of the API.

## 9. Re-runnable browser benchmark protocol and acceptance criteria

### Protocol (runs in a real browser; ~10 min on a quiet host)

Prerequisites: Chrome/Chromium ≥ 159 (or any WebGPU-capable Chrome/Safari/
Firefox), Node ≥ 22, `playwright`, `esbuild`, `onnxruntime-web@1.31.1` (pin
exactly), `interscript@6.1.x`, the three zips above (verify their SHA-256),
and the conformance vector file. Everything is served from `127.0.0.1`.

1. **Page + harness** (localhost, secure context, `COOP: same-origin` /
   `COEP: require-corp` if measuring UA memory):
   ```js
   import { imf } from "interscript/ml"
   import * as ort from "onnxruntime-web"
   ort.env.wasm.wasmPaths = {
     mjs: "/ort/ort-wasm-simd-threaded.jsep.mjs",
     wasm: "/ort/ort-wasm-simd-threaded.jsep.wasm",
   }
   ort.env.wasm.numThreads = 1
   ort.env.wasm.simd = true
   const zip = new Uint8Array(await (await fetch(`/models/${id}.zip`)).arrayBuffer())
   const rows = /* 40 conformance vectors (urd) or golden inputs (ara) */
   const out = {}
   for (const webgpu of [false, true]) {
     const model = await imf.IMFModel.fromZipBytes(zip, { webgpu })
     out[webgpu] = []
     for (const row of rows) {
       const t0 = performance.now()
       const text = await model.translate(row.input, 256)
       out[webgpu].push({ id: row.id, text, ms: performance.now() - t0 })
     }
     await model.dispose()
   }
   ```
   Bundle for the browser with esbuild (`--bundle --format=esm
   --platform=browser --external:node:fs --external:node:fs/promises
   --external:node:crypto --external:onnxruntime-node --external:node:module
   --external:node:path`). Launch with Playwright
   `chromium.launch({ channel: "chrome", headless: true, args:
   ["--enable-precise-memory-info"] })`. Run each EP in a **fresh browser**
   for memory measurement; record `navigator.gpu` adapter info and
   `performance.measureUserAgentSpecificMemory()` at baseline / after fetch /
   after session create / after decode, plus process-tree RSS.
2. **Compatibility probes** (direct ORT, same zip bytes): create sessions for
   `encoder.onnx` and `decoder-kv.onnx` with `executionProviders: ["webgpu"]`
   (expect success); compare encoder hidden states on a fixed input and one
   decoder step given *the CPU encoder's* hidden states: report relL2, max
   abs diff, norms, argmax. Repeat session creation 8× on a fresh session and
   compare outputs bit-for-bit (determinism); repeat with
   `graphOptimizationLevel` `disabled`/`basic`/`extended`/`all`.
3. **Parity:** (a) single-row greedy per step 1: row-exact, prefix-consistent,
   row-mean code-point CER delta (WebGPU vs CPU-WASM; and both vs the frozen
   vectors where they exist); (b) teacher-forced: force both EPs through the
   CPU-WASM greedy token sequence (+EOS) with `IMFModel.cursor` — feed
   `[PAD]` first and then one token at a time (`cursor.feed([0])`, not
   `cursor.seed()`, which currently drops the PAD KV cache; §7) — and compare
   per-position argmax; report agreement rate, first divergence, and flips
   on positions where the CPU-WASM top1–top2 margin ≥ p10 (the WO104
   gate-v2 confident-flip shape).
4. **Latency/memory:** session-create ms, warm-up ms, per-row decode ms and
   tokens, encode ms, UA bytes and RSS at the checkpoints above. Record host
   load average next to the numbers; quote same-session ratios on a loaded
   host.
5. **Regression probe for ORT-WebGPU aliasing** (optional but decisive when
   the ORT version changes): rebuild the 7-node repro from ORT issue #32134
   (`synth_depth3`, `synth_workaround`), run `["webgpu"]` vs `["wasm"]` on
   identical random inputs (seed 12345, X uniform[-100,100], P = 1..194):
   `synth_depth3` must match WASM within float noise (max abs diff ≤ 1e-4;
   measured 1.5e-5 clean) and `synth_workaround` must be bit-exact.

### Acceptance criteria (all must pass before a WebGPU opt-in can ship)

- **A. Compatibility/determinism:** strict `["webgpu"]` sessions create for
  encoder + decoder of every target artifact; repeated fresh creates (N ≥ 8)
  produce bit-identical outputs; no node-assignment errors.
- **B. Greedy parity** (single-row greedy; ≥ 500 rows where a frozen set
  exists, otherwise a frozen ≥ 500-row CPU-WASM reference set):
  - row-mean CER delta vs the CPU-WASM reference within the artifact's
    `imf-v1` parity budget — fp32 ≤ 0.2pp, fp16 ≤ 1.0pp, int8 ≤ 2.0pp,
    int4 ≤ 3.0pp;
  - quantized artifacts: 100% prefix-consistent (every divergent row is a
    prefix of the reference) — the published quantized contract; fp32/fp16:
    byte-exact, or an explicit owner-approved relaxation;
  - the artifact's frozen conformance vectors: same pass rate as CPU-WASM
    (byte-exact for the models that declare byte-exact vectors).
- **C. Teacher-forced gate:** over ≥ 500 rows × positions, confident-flip
  rate ≤ 1% (confidence = CPU-WASM top1–top2 margin ≥ p10 of the reference
  run); report absolute flips and low-margin share.
- **D. Performance/memory:** median short-row decode must beat same-device
  CPU-WASM by a material margin (target ≥ 2×) to justify an opt-in, and
  session-create + first decode must not regress by more than 1.5× vs
  CPU-WASM; peak UA bytes ≤ 1.25× CPU-WASM on the same artifact; no
  device-limit OOM at the default 256 MiB/128 MiB device limits on the target
  devices.
- **E. Integration:** opt-in only (default `false`), feature-detected
  (`navigator.gpu` + `requestAdapter()`), transparent fallback to WASM on
  create error/device loss, and the WASM conformance suite unchanged.
- Device matrix for the gate: at least one Apple Silicon macOS, one Windows
  Chrome (D3D12), one Android Chrome; record browser/GPU/ORT versions.

## 10. Next steps

1. **No opt-in from this record.** `webgpu` stays opt-in and default-off; the
   browser path stays WASM; no runtime/site/artifact change ships from this
   evaluation. The current release (`onnxruntime-web` 1.31.1) is a NO-GO.
2. **ORT path (owner: watch/re-test):** the 1.33.0-dev nightly fixes the
   #32134 aliasing for int8-dynamic graphs but (a) is unreleased, (b) leaves
   the int4 `MatMulNBits` graph broken (second defect), and (c) the fixed
   int8-dynamic path is *slower* than CPU-WASM on this host because its
   matmuls fall back to the CPU EP. A WebGPU opt-in only pays off once the
   int4 GPU path is numerically correct AND a release carries the fixes;
   re-run the §9 protocol on a 1.33+ release (device matrix: Apple Silicon,
   Windows Chrome, Android Chrome) — and add a synthetic MatMulNBits probe
   (the int4 artifact's encoder diff + greedy) next to the #32134 repro.
3. **Artifact-side workaround (owner decision, not done):** re-export IMF
   artifacts with the T5 relative-position bucket chain computed without the
   int64→`Cast`→`Div` branch parallel to RMSNorm (the #32134 float-input
   workaround is bit-exact). This would target 1.31.1's aliasing, not
   necessarily the int4 `MatMulNBits` failure (unknown whether the int4
   corruption shares that cause — the nightly's aliasing fix does not remove
   it). Cost: a full artifact release round (all zips change sha256) plus
   regenerated goldens/conformance vectors, strict validation and parity/flip
   gates. Only worth it if it also repairs the int4 GPU path.
4. **Separate fixes (recorded, not done here):** `createSession` backend
   precedence bug; `DecodeCursor.seed()` PAD-KV loss; `normalizeArabicInput`
   stripping U+0654 (urd-vocalized-2.1 vector row 35); index-v21 /
   `models.yaml` 404 URLs for the layerdrop int4/int8 assets.
5. **If a future build passes §9:** wire the site opt-in flag as in §7
   (worker RPC field → `?webgpu=1` / UI toggle → feature detection +
   fallback), with a browser conformance gate in the same PR.

## Record

- Issue: interscript/interscript-ts#197 (evaluated; verdict comment posted).
- Related: WO105 `TODO.sota/105-sota-2027-landscape.md` (§1 runtime/edge,
  §2.10); WO104 `TODO.sota/104-int4-q4-cpu-tier-feasibility.md`; `docs/RESULTS.md`
  (2026-09-07 cross-runtime byte-parity; 2026-09-12 decode framing; E1/E2
  runtime benchmarks); `docs/imf-v1.md`; `conformance/CONFORMANCE.md`.
- Artifacts (SHA-256 verified): `ara-vocalized-layerdrop-1.0-int4.zip`
  `352e0210…`, `ara-vocalized-layerdrop-1.0-int8.zip` `68dcc06c…`,
  `urd-vocalized-2.1-int8-dynamic.zip` `993a4411…`; index
  `models-index.yaml` (index-v21) `80889819…`; vectors
  `conformance/urd-vocalized-2.1-vectors.json` `bc0052c5ea…`; Arabic input rows
  from `golden/ara-diac-small-int8static-2.1-int8.jsonl` `d41437f7…`
  (indices 5, 6, 24, 2, 1).
- Environment: Chrome 159.0.8154.113 headless (Playwright 1.63), Apple M1 Max
  (Metal 3), macOS Darwin 23.1.0, `onnxruntime-web` 1.31.1 (default bundle,
  JSEP) and `1.33.0-dev.20261112-74f861c52` (npm `dev` dist-tag, same harness),
  `interscript` 6.1.0 (site install; 6.1.3/6.1.5 identical on this path).
  Host load average 390–660 during runs (shared host).
- Parity protocol notes: single-row greedy via `IMFModel.translate(row, 256)`;
  teacher-forced via `IMFModel.cursor` feeding `[PAD]` then one token at a
  time (same framing as greedy; see the `seed()` note in §7); CER is
  code-point row-mean against the CPU-WASM output; conformance = the frozen
  vector file's `out` compared byte-exact.
- Upstream issues: microsoft/onnxruntime#32134 (buffer aliasing; repro script),
  microsoft/onnxruntime#35040 (intermittent initializer zeros),
  microsoft/onnxruntime#33755 (LayerNorm segmentation, fixed 1.31.1);
  transformers.js#1839 (ORT-web 1.31.1 flash-attention fix).
- External figures (web search, ≤ 2026-12-31; not fetched at primary text):
  caniuse/WebGPU ~88.5% global (Nov 2026), ~85% (Mar 2026); web-features
  "Baseline blocked by Firefox"; WebNN W3C CR 22 Jan 2026 (Chromium-only);
  transformers.js v4 (Feb 2026) C++ WebGPU runtime with ORT, reported ~4×
  BERT speedup / 20B-q4f16 ~60 tok/s on M4 Pro Max.
