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

## Result

(pending)
