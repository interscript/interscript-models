# WO99 — fas poetry-register specialist (SOTA-2027 R1, WO17 two-model line)

**Priority:** P1 · **Cost:** ~6–10 GPU-h (a100-large) + in-job evals ·
**Owner go:** 2026-12-21 (owner selected the R1 next GPU arm) ·
**Run:** run-101-fas-poetry-specialist · **Trainer:**
`interscript-train` PR #153 (`train_fas_poetry_specialist_hf.py`).

## Position in the campaign

WO94's proportion curve closed the single-model curriculum lever: from
0.330 to 0.150 Ganjoor share moved docs clean 0.8526% → 0.7988% while
poetry went 15.1375% → 16.7797% — no share clears the docs gate
(≤ 0.70%) at useful poetry. The remaining open levers (WO94 record):
more gold-scale poetry mass, human-verified poetry eval expansion, or
the **two-model register-specialist line (the WO17 doctrine)**.

This WO is the specialist arm: a model specialised on the poetry
register shipped beside the crown (`fas-vocalized-base-1.0`), routing
per input a later owner decision. Owner approved the launch 2026-12-21.

## Pre-registration (before dispatch)

- **Init:** `/ckpt/run-078-fas-diac-base/best` — the crown lineage
  torch source (fas-vocalized-base-1.0's torch source), not
  `google/byt5-base`.
- **Data:** vocalized Ganjoor poetry ONLY — fas-ganjoor train shards
  0–6 (215,067 rows), after the pinned-eval holdout exclusion (same
  law as run-099: drop + record to `dropped-rows.jsonl`, hard residual
  assertion). `docs` = 0; the crown carries the general register.
- **Recipe** the crown recipe verbatim: AdamW lr 1e-4, cosine, warmup
  500, clip 1.0, bf16, bs 16 × accum 2, MAXLEN 256, EPOCHS 3, step-1000
  ckpts + resume, greedy decode only.
- **Primary gate (poetry):** pinned Ganjoor 3,497-verse eval (sha
  94f318f6…) row-mean raw CER **≤ 0.151375** — run-099-fas-vocalized-sft's
  poetry number (the SOTA line). A specialist must clear it.
  Reference: baseline 33.67% · register arm 16.55% · run-099 15.1375%.
- **Informational (not gated):** the clean docs instrument
  (`wo94-docs-instrument/docs-test-clean`, 7,621 rows; pin verified
  in-job) — a specialist may regress on docs; the crown stays the
  general model. Ganjoor held-out shard 7 (5k rows) reported.
- **Kill criteria:** non-finite loss > 50 skips → ABORT. Poetry gate
  FAIL → closed negative (no ship); record with the same care.

## Launch

```
hf jobs uv run --flavor a100-large -d --timeout 16h --attempts 2 \
  -s HF_TOKEN \
  -v hf://buckets/Interscript/isx-training:/ckpt:rw \
  -e FAS_RUN=run-101-fas-poetry-specialist \
  -e FAS_BACKBONE=/ckpt/run-078-fas-diac-base/best \
  --name run-101-fas-poetry-specialist train_fas_poetry_specialist_hf.py
```

Artifacts: `isx-training:/run-101-fas-poetry-specialist/` (best/,
step-* ckpts, verdict.json, dropped-rows.jsonl).

## Launch record (2026-12-21)

Job `rhtse/6b2868e21ba84414f28814c5`
(a100-large, detached, --timeout 16h --attempts 2, name
run-101-fas-poetry-specialist) submitted 2026-12-20T23:46Z from
interscript-train PR #153's script; `FAS_RUN=run-101-fas-poetry-specialist`,
`FAS_BACKBONE=/ckpt/run-078-fas-diac-base/best`. Fleet at dispatch: no
other Interscript big-GPU jobs running.

## Result — VERDICT PASS (2026-12-21)

Job `rhtse/6b2868e21ba84414f28814c5` COMPLETED 2026-12-21T01:47:40Z
(a100-large, 2.0 h, 20,160 steps, 3 epochs, nan_skips 0). Verdict
VERBATIM (verdict.json sha256
498d11df6e38640a87b17716e08ee32325a3957421c77f7cdb15de4493049700):

```json
{"run": "run-101-fas-poetry-specialist", "backbone": "/ckpt/run-078-fas-diac-base/best", "curriculum": {"ganjoor": 215067, "docs": 0}, "epochs": 3, "steps": 20160, "nan_skips": 0, "poetry_gate": {"tag": "poetry", "rows": 3497, "cer_row_mean": 0.148401, "word_acc": 0.048041, "gate_row_mean_max": 0.151375, "gate_pass": true, "baseline": 0.3367, "register_arm_precedent": 0.1655, "run_099_precedent": 0.151375}, "docs_clean_informational": {"tag": "docs-clean", "rows": 7621, "cer_row_mean": 0.199303, "word_acc": 0.000262, "instrument": "wo94-docs-instrument/docs-test-clean (7,621 rows)", "note": "informational — a register specialist may regress on docs; the crown stays the general model"}, "ganjoor_val": {"tag": "ganjoor-val5k", "rows": 5000, "cer_row_mean": 0.037071, "word_acc": 0.4698}, "verdict": "PASS"}
```

- **Poetry gate PASS**: pinned Ganjoor 3,497-verse row-mean raw CER
  **0.148401** (word_acc 0.048041) — clears the pre-registered bar
  (≤ 0.151375) by 0.0030 and beats the run-099 precedent (15.1375%) and
  the register-arm precedent (16.55%); baseline 33.67%.
- **Informational**: clean docs instrument 7,621 rows — 19.93%
  (word_acc 0.0262%) — the expected specialist trade against the
  crown's 0.6527%; the crown stays the general model. Ganjoor held-out
  shard 7 (5,000 rows): 3.7071% (word_acc 46.98%).
- Holdout exclusion: 0 ganjoor rows dropped (0 curriculum rows overlap
  the pinned evals).
- **Disposition**: the poetry specialist ships BESIDE the crown
  (`fas-vocalized-base-1.0`) under the WO17 two-model line; routing per
  input is a later owner decision; export/release naming owner-held.
- Artifacts: `isx-training:/run-101-fas-poetry-specialist/` (best/
  model.safetensors 2.33 GB, epoch-0/1/2, step-0001000…020000 ckpts,
  verdict.json sha 498d11df…, curriculum-train.jsonl 38,041,385 bytes,
  DONE).

## Ship — fas-vocalized-poetry-1.0 (2026-12-22)

- **Name:** `fas-vocalized-poetry-1.0` (WO87 naming law
  `{lang}-{target}[-{tier}]-{major.minor}`, register tier `poetry`,
  beside the crown `fas-vocalized-base-1.0`).
- **Slice (models#542):** `conformance/wo99/fas_poetry_eval_600.jsonl`
  + `manifest.json` — seed-42 sample (600 of 3,497) of the pinned
  Ganjoor poetry gate instrument; sha `ab2b9005…`; specialist
  state-dict pin `4472bbf3…` (2,326,643,632 B).
- **Export (`interscript-train` #154):** job
  `6b293add1ba84414f289033e` (a100-large, 3.1 h) — torch ref vs gold
  15.4951pp; fp32 zip 15.5377pp; int8 zip 15.4767pp; int8 parity
  cer_delta 0.0184pp PASS; row flip rate 45/600 = 7.5% → the WO03 1%
  flip gate FAIL.
- **Gate v2 (`interscript-train` #155; job
  `6b29678a1934d40f2283c51c`, 1878 s):** teacher-forced single-step
  top-1 agreement torch vs fp32 ONNX **1.0** (0/38,872) — defect gate
  PASS; int8 teacher-forced 0.994546 (212/38,872) all at margin < p10
  (flip_low_margin_share 1.0; confident flip rate 0.0); quality gate
  int8 CER 15.4767 ≤ 15.4951 + 3.5 PASS → `gate_v2_pass: true`.
- **Artifact:** `fas-vocalized-poetry-1.0-int8.zip` (1,770,324,142 B,
  sha256 `ab48dc8b4597d645d025a45d630aa4333a9524cc1907582ad008b00b002b8999`;
  metadata repacked to add the RESULTS anchor, ONNX members
  byte-identical); strict validator green.
- **Ship:** GH release `fas-vocalized-poetry-1.0`; models.yaml entry;
  conformance vectors `conformance/fas-vocalized-poetry-1.0-vectors.json`;
  HF mirror `Interscript/fas-vocalized-poetry-1.0`; record
  `docs/RESULTS.md#wo99-fas-vocalized-poetry-10-ship-poetry-register-specialist-beside-the-crown-2026-12-22`.
