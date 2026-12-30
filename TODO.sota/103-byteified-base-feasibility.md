# WO103 — byteified multilingual base: feasibility WO for the next student (SOTA-2027 candidate)

**Priority:** P3 · **Cost:** zero-GPU (desk feasibility) · **Run:** none
(2026-12-30) · **Owner gate:** any training, contract change, or
release.

## Position in the campaign

WO100 §4 (`TODO.sota/100-lit-sweep-2026-12.md`) recorded that byte-level
is the 2026 consensus for diacritic restoration — our IMF v1 ByT5-small
students already ride the consensus base — while byteification can
retrofit subword LLMs to bytes within <1% of a pretraining budget.
Issue #551 asks for a **zero-GPU feasibility WO first**: whether a
byteified multilingual base is the next-generation student backbone
above ByT5-small, its contract/license/size/compute cost, and its ONNX
int8 export feasibility.

**Verdict (page 1): NO-GO for adopting a byteified decoder-only base
now.** The two blockers are structural — the IMF v1 contract is an
encoder-decoder contract, and no small openly licensed multilingual
byteified base exists — and the size/compute envelope is 5–30× the
campaign's. Conditions that would reopen the decision are listed at
the end.

## Sources verified (2026-12-30)

- **Bolmo** — arXiv:2512.15586 (Allen AI): byteifies Olmo 2 1B and
  Olmo 3 7B into byte-level *Latent Tokenizer Language Models* (LTLM):
  bytes are pooled into patches by a local encoder, the global decoder
  transformer runs over patches, and a local decoder + LM head emits
  bytes and patch-boundary symbols. Two-stage procedure: Stage 1
  9.8B tokens (≈43B bytes) trains local encoder/decoder, boundary
  predictor and head with the global model frozen; Stage 2 39.3B
  tokens (≈173B bytes) trains the whole model on the 172B-token Bolmo
  mix (Dolma 3 + 75M CUTE tokens) — <1% of a typical pretraining
  budget. Non-causal patch-boundary prediction (lookahead 1 byte) and
  mLSTM local encoder/decoder (`xlstm==2.0.4`).
- **One Byte, One Token** — arXiv:2611.13607: byteifies Qwen3.8-27B
  (48 Gated-DeltaNet + 16 attention layers) by shrinking the 248,320
  BPE vocab to 384 (256 byte symbols + specials), then continue-trains
  on 4.77GB of supervised bytes (8×H200, 178.6 h ≈ **1,430 H200
  GPU-h**; ≈1e21 FLOPs). Keeps most capabilities, wins character-level
  tasks, loses 4–6 points on some benchmarks, is **3–5× slower per
  byte output** (64K-byte prefill 6.5× slower). **Weights and training
  corpus are not released.**
- **ByT5 studies (WO100 §1):** Koshur Diacritizer (arXiv:2606.15883)
  and Yo-ByT5 (arXiv:2610.01634) are ByT5-small; the Tajik–Persian
  transliteration benchmark (arXiv:2605.02270) ranks ByT5 first among
  six families. The 2026 diacritization literature stays on ByT5-small.
- **HF catalogue (HF API, 2026-12-30):**

| candidate | params | license (card) | architecture / base | card language | notes |
|---|---|---|---|---|---|
| `google/byt5-small` (incumbent) | ~300M (1.2GB fp32) | Apache-2.0 | T5 encoder-decoder, flat bytes, vocab 384 | multilingual (pre-trained on mC4) | shipped IMF v1 base; 261–268MB int8, 202MB int4 |
| `google/byt5-base` | ~580M | Apache-2.0 | same, d_model 1536, 18+6 layers | multilingual | shipped base tier (fas/ara/urd teachers) |
| `allenai/Bolmo-1B` | 1,468,911,776 | Apache-2.0 | BolmoForCausalLM LTLM (OLMo 2 1B) | `en` | 5.88GB fp32 safetensors; `xlstm` dep; vocab 520 |
| `allenai/Bolmo-7B` | 7,633,084,576 | Apache-2.0 | Bolmo LTLM (Olmo-3-7B) | `en` | ~30.6GB fp32 |
| `allenai/Bwen-8B` | 8,313,169,056 | Apache-2.0 | Bolmo LTLM (Qwen3-8B-Base retrofit) | `en` | ~33.2GB fp32 |
| `allenai/Llama-B-8B` | — | **llama3** (Llama 3 licence, not Apache/BSD) | Bolmo LTLM (Llama-3-8B) | `en` | licence outside our BSD-3 gate |
| `facebook/blt-1b` | — | **other**, gated | BLT (patching) | — | licence not permissive/verified; reject |

There is **no small (≤300M) openly licensed byte-level decoder-only
model** on HF: the open byteified family starts at 1.47B parameters,
and every card in that family states `language: en`.

## Contract delta — a byteified decoder-only base does not fit IMF v1

IMF v1 (`docs/imf-v1.md`) is an encoder-decoder contract:

- zip members: `encoder.onnx` (`input_ids` → hidden) **and**
  `decoder.onnx` (`input_ids`, `encoder_hidden_states` → `logits`),
  optional `decoder-kv.onnx` adding `past_*`/`present_*`;
- metadata: `format: imf-v1`, a closed `precision` enum (fp32/fp16/
  int8/int4), `tokenizer: bytes` with the single fixed mapping
  (pad=0, EOS=1, byte id=byte+3, ByT5 convention), `opset <= 14`,
  metrics + parity gates;
- the three runtimes (py/ruby/ts) and the reference runtime all load
  the encoder/decoder pair and drive an encoder→decoder greedy loop.

A decoder-only LM needs a *different* contract. The minimal change
(IMF **v2**, owner-gated like the WO50 external-data proposal):

1. **Single causal graph** `model.onnx` with `input_ids [batch, seq]`
   + `past_key_i`/`past_value_i` → `logits` + `present_key_i`/
   `present_value_i` (no `encoder.onnx`, no `encoder_hidden_states`).
2. **Conditioning by prompt**: our tasks are source→target
   (diacritize / G2P); a decoder-only LM must be given the source as a
   prefix plus a declared separator/control convention (e.g. a task or
   language token between source and target). The template is part of
   the artifact contract, not a runtime heuristic.
3. **Tokenizer change**: the v1 fixed map (`byte+3`, EOS=1) does not
   hold for the open byteified models — e.g. Bolmo declares vocab 520
   with special tokens first (`<pad> <bos> <eos> <bpe_token_end>`).
   v2 must declare the id map/special ids (a new `tokenizer` value),
   or the model must be re-exported to the v1 convention.
4. **Runtime decode loop** in all four runtimes: prefill the prompt
   (KV cache), then step the cache; no encoder call; `past_*` shapes
   must be introspected (the Python runtime's `_zero_past` currently
   defaults to ByT5 heads=4 / d_kv=8 when dims are symbolic).
5. **Gates**: parity reference moves from the encoder-decoder forward
   to a cached decoder-only forward; teacher-forced margin/flip gates
   need the prompt prefix fed; conformance/golden vectors regenerate.
   `format: imf-v2` is required: op. `pack_zip` rejects non-v1 members
   and v1 runtimes must reject a v2 zip loudly (old runtimes load it
   is a v1 guarantee).
6. For an **LTLM** (Bolmo/Bwen/Llama-B) the delta is larger still:
   patch-boundary prediction is non-causal during prefill (future byte
   lookahead), decoding emits `<bpe_token_end>`-style boundary symbols
   and a local encoder/decoder (mLSTM) surrounds the global
   transformer — the IMF graph contract has no notion of patch
   boundaries or boundary symbols. The runtime must implement the
   boundary transducer (host-side logic like the plane family, which
   is already a special `kind: plane` outside the encoder-decoder
   shape).

Wrapping a decoder-only LM as a fake encoder-decoder (dummy encoder +
cross-attention) is rejected: it adds an unused cross-attention path
and still cannot express prompt+cache semantics cleanly.

## Size and training-budget estimates

Artifact size (weights; int8 ≈ params bytes, int4 ≈ 0.5× plus scales):

| base | params | fp32 | bf16 | int8 (est.) | int4 (est.) | vs shipped ByT5-small int8 (261MB) |
|---|---|---|---|---|---|---|
| ByT5-small (incumbent) | 300M | 1.2GB | 0.6GB | 261–268MB zip | 202MB zip | 1× |
| Bolmo-1B | 1.47B | 5.88GB | 2.94GB | ~1.5GB | ~0.8GB | ~5.7× (size); ~22× zip-level overhead incl. kv |
| Bolmo-7B | 7.63B | 30.6GB | 15.3GB | ~7.6GB | ~3.8GB | ~29× |
| Bwen-8B | 8.31B | 33.2GB | 16.6GB | ~8.3GB | ~4.2GB | ~32× |

Even the smallest open byteified base (Bolmo-1B, int4 ≈ 0.8GB) is
outside the client/edge envelope the campaign maintains (tha int4
202MB, urd/ara int8 261–268MB, browser tier ~100–200MB).

Training budget (6·N·D FLOPs, A100 bf16 at 30–50% MFU ≈ 1e14 effective
FLOP/s; campaign runs for scale: urd ByT5-small SFT 573,130 pairs ×
3 epochs ≈ 3.5–3.8 GPU-h a100; multi he+urd ByT5-base ≈ 9–10 GPU-h;
fas poetry specialist 2.0 h wall a100-large):

- **Byteification of a 1B-class base** (Bolmo recipe: 9.8B + 39.3B
  tokens): 6·1.47e9·4.91e10 ≈ 4.3e20 FLOPs → **≈800–1,200 A100
  GPU-h** (7B class: ≈5–6k A100 GPU-h). This is 10–30× the largest
  GPU campaign in this repo (40–80 GPU-h WO94 envelope).
- **Patch-free byteification of a small multilingual subword base**
  (One Byte, One Token recipe, e.g. a 0.6–1B Qwen3-class base): 4.77GB
  supervised bytes → 6·6e8·4.77e9 ≈ 1.7e19 FLOPs → **≈50–100 A100
  GPU-h** at 1B (≈25–50 at 0.6B), *plus* a multilingual byte-level
  corpus we do not hold (the released recipe used Chinese/English
  encyclopedia/chat; our corpora are 50k–573k gold pairs per language)
  and license review; throughput cost 3–5× slower output steps.
- **SFT of an existing Bolmo-1B on our corpora** (no pretraining):
  comparable FLOPs to ByT5-small SFT scaled ~5× → roughly **10–20
  A100 GPU-h per language**, plus eval/export. Cheap, but it fine-tunes
  an English-card model; nothing in its open weights supplies
  Arabic/Urdu/Persian/Hebrew/Thai pretraining (byteification of an
  English subword LM does not add multilingual mass).

## ONNX int8 (and int4) export feasibility

- **Flat byte-level decoder-only transformer** (One Byte, One Token
  style): standard causal attention + MLP + LM head; KV-cache export is
  a routine `torch.onnx` graph with dynamic batch/seq; opset ≤14 is
  reachable; int8 dynamic quantization and int4 `MatMulNBits` target
  `MatMul` nodes exactly as on the encoder-decoder graphs (WO104
  verifies the ORT matrix). No released weights exist.
- **Bolmo-family LTLM** (Bolmo-1B/7B, Bwen-8B, Llama-B-8B): export is
  **unproven and custom**, not a pipeline flag: (a) the local
  encoder/decoder are mLSTM cells implemented by the `xlstm` package
  with custom Triton/CUDA kernels for training — an ONNX export needs a
  pure-PyTorch reference path and recurrent-state graph (Loop/Scan or
  unrolled) within opset 14; (b) the non-causal boundary predictor uses
  future-byte lookahead at prefill, so the prompt cannot be processed
  as a naive causal KV prefill — prefill must compute boundaries over
  the full byte sequence, then decoding emits boundary symbols that the
  host loop must interpret; (c) the vocabulary is 520 with special
  boundary symbols, not the IMF byte map; (d) int8/int4 quantization of
  mLSTM/local modules and the byte head has no measured precedent (the
  E1 lesson keeps the logits head fp32). None of this is validated by
  the existing export/parity/flip tooling.
- **Ruby/old-runtime opset constraint** (opset ≤14) still applies to
  any v2 graph; the current gem builds bundle ORT 1.18/1.22/1.23 so
  standard ops are available, but custom ops outside the ONNX/ORT
  contrib set cannot ship in the three-runtime contract.

## Go / no-go

**NO-GO** for a byteified decoder-only base as the next student now:

1. **No suitable open base exists.** The smallest openly licensed
   byteified LM is 1.47B parameters and English-card; the flat-byte
   27B recipe's weights and corpus are unreleased. ByT5-small (300M,
   multilingual, Apache-2.0) remains the only base at the tier the
   campaign ships — consistent with WO100 §1 ("our base choice is the
   field's") and the 2026 ByT5 Diacritization literature.
2. **Contract cost is a v2 format + four-runtime rewrite.** IMF v1 is
   encoder-decoder-only; a decoder-only/LTLM artifact needs a new
   format version, prompt/tokenizer metadata, runtime decode loops, and
   new parity/flip/golden gates — a release-train-scale change (cf.
   WO50 IMF v2 proposal) for no measured quality gain.
3. **Size and pretraining budget are out of envelope.** Even Bolmo-1B
   int4 (~0.8GB) is 3–4× the shipped int8 client artifacts; byteifying
   a 1B base costs ~800–1,200 A100 GPU-h and a patch-free retrofit
   costs ~50–100 A100 GPU-h plus a multilingual byte corpus we do not
   hold or license.
4. **ONNX int8 export is unproven for the only available family.**
   Bolmo's LTLM (non-causal patch boundaries, mLSTM local models,
   boundary-symbol head) is not exportable by the existing tooling;
   the flat-byte alternative has no weights.
5. **Post-decode throughput and stability costs are documented**:
   byte output is 3–5× slower per step (arXiv:2611.13607), and the
   byte-diffusion efficiency gap (arXiv:2605.12928) cautions against
   byte diffusion for the plane family.

**Reopen conditions (any one):**

- A small (≤300M) openly licensed (Apache-2.0/BSD-compatible)
  byte-level decoder-only base pretrained on multilingual text appears
  and its licence is owner-approved.
- An owner mandate for IMF v2 + runtime v2 is issued (then a pilot
  must still pass the standard pre-registration: frozen vectors +
  held-out slice + parity/flip gates).
- A single-language pilot is scoped against the current ByT5-small
  crown with a pre-registered budget (e.g. ≤20 a100 GPU-h SFT of an
  existing byteified base) and an explicit multilingual-corpus
  licence decision; nothing in this feasibility WO implies shipping a
  pilot.

## Record

- Issue: interscript/interscript-models#551 (closed with this record).
- Evidence: HF model metadata queried 2026-12-30; paper facts from
  arXiv:2512.15586 and arXiv:2611.13607 (abstracts/full text via
  `hf papers read`); WO100 §1/§4; `docs/imf-v1.md`; WO93/WO95/WO99
  cost records.
