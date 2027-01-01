#!/usr/bin/env python3
"""WO68 B7 follow-up (issue #650) — clean khm-latn evaluation job.

Scores ByT5 seq2seq checkpoints on the re-registered clean Khmer->Latin
eval split (`khm-latn-clean-test.jsonl`, 440 rows: the clean subset of
the run-081 khm-latn lineage test split) with the run-090 protocol
unchanged:

  * raw-char CER, corpus-level: total Levenshtein edits / total
    reference chars over the split;
  * single-row greedy decode (num_beams=1, max_new_tokens=256), decode
    stripped of surrounding whitespace before scoring;
  * exact-match (EM) rate reported alongside.

Sets scored (sha256-pinned in the printed verdict):
  clean_test                 khm-latn-clean-test.jsonl (440 rows) — the
                             pre-registered clean `<latn>` eval split
  clean_multitest_diagnostic khm-latn-clean-multitest-latn.jsonl (421
                             rows) — diagnostic only: the clean subset of
                             the unchanged 997-row run-090 dev split's
                             `<latn>` arm; shares words with clean-train
                             via the run-081 partition, NOT an eval for
                             the retrained models (baseline comparison
                             only)

Models (each row decoded once per model; arm metrics derived from the
same predictions):
  khm-phonemic-1.0  /ckpt/run-090-khm-multi/best                <latn> prefix
                    (the shipped multi-task baseline; its protocol
                    requires the `<latn> ` prefix)
  run092-clean      $EVAL_NEW_CKPT (the pre-registered retrain's
                    val-selected oepoch)                       raw
                    when EVAL_NEW_CKPT is unset the new model is skipped
  (extra)           EVAL_EXTRA_CKPTS tag=path entries, raw mode

Note: the run-081-recovery checkpoint (transformers 5.21.1-saved) does
not decode under the pinned transformers 4.46.3 stack (degenerate token
loops to max_new_tokens) and is deliberately not in the default set;
the same-stack WO88 khm-latn retrain checkpoints (run-088-khm-latn/
oepoch-*) are passed via EVAL_EXTRA_CKPTS as the clean-lineage baseline.

Env:
  EVAL_CKPT_DIR     run dir (default /ckpt/run-092-khm-latn-clean)
  EVAL_TEST         test file (default $EVAL_CKPT_DIR/khm-latn-clean-test.jsonl)
  EVAL_DIAG         diagnostic file
                    (default $EVAL_CKPT_DIR/khm-latn-clean-multitest-latn.jsonl)
  EVAL_OUT          output dir (default $EVAL_CKPT_DIR/eval)
  EVAL_NEW_CKPT     checkpoint dir of the retrained model
  EVAL_NEW_TAG      label for it (default run092-clean)
  EVAL_EXTRA_CKPTS  ";"-separated tag=path list of extra raw-mode
                    checkpoints to score (e.g. baseline epoch curves)
  EVAL_ALL_OOEPOCHS set 1 to also score every oepoch-* in EVAL_CKPT_DIR
                    (diagnostic epoch curve; raw mode)

Outputs per model: <tag>.preds.jsonl (src/tgt/pred, never printed) and
verdict.json (counts/hashes/metrics only) under EVAL_OUT.

Usage (a100-large, isx-training bucket mounted rw at /ckpt):
  -v hf://buckets/Interscript/isx-training:/ckpt:rw
  python /ckpt/run-092-khm-latn-clean/khm_latn_clean_eval_job.py
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

import torch

CKPT_DIR = Path(os.environ.get("EVAL_CKPT_DIR", "/ckpt/run-092-khm-latn-clean"))
TEST = Path(os.environ.get("EVAL_TEST", str(CKPT_DIR / "khm-latn-clean-test.jsonl")))
DIAG = Path(os.environ.get("EVAL_DIAG",
                           str(CKPT_DIR / "khm-latn-clean-multitest-latn.jsonl")))
OUT = Path(os.environ.get("EVAL_OUT", str(CKPT_DIR / "eval")))
NEW_CKPT = os.environ.get("EVAL_NEW_CKPT", "").strip()
NEW_TAG = os.environ.get("EVAL_NEW_TAG", "run092-clean")
SKIP_BASE = os.environ.get("EVAL_SKIP_BASE", "") == "1"
ALL_OOEPOCHS = os.environ.get("EVAL_ALL_OOEPOCHS", "") == "1"
EXTRA_CKPTS = os.environ.get("EVAL_EXTRA_CKPTS", "").strip()
MAXLEN = 256

BASE_MODELS = [
    ("khm-phonemic-1.0", "/ckpt/run-090-khm-multi/best", "latn_prefix"),
]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def lev(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def load_rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in
            path.read_text(encoding="utf-8").splitlines() if line.strip()]


def score_items(items: list[dict]) -> dict:
    edits = 0
    ref_chars = 0
    exact = 0
    for item in items:
        pred = item["pred"].strip()
        tgt = item["tgt"]
        edits += lev(pred, tgt)
        ref_chars += max(len(tgt), 1)
        exact += int(pred == tgt)
    n = len(items)
    return {
        "rows": n,
        "ref_chars": ref_chars,
        "edits": edits,
        "cer": round(edits / max(ref_chars, 1), 6),
        "em": round(exact / max(n, 1), 6),
    }


@torch.no_grad()
def decode_rows(model, tok, pairs: list[tuple[str, str]]) -> list[str]:
    model.eval()
    preds = []
    for src, _tgt in pairs:
        ids = tok(src, return_tensors="pt", truncation=True,
                  max_length=MAXLEN).input_ids.to(model.device)
        out = model.generate(ids, max_new_tokens=MAXLEN, num_beams=1)
        preds.append(tok.decode(out[0], skip_special_tokens=True))
    return preds


def eval_model(model, tok, name: str, rows: list[dict], mode: str,
               out_dir: Path) -> list[dict]:
    pairs = []
    for row in rows:
        src = row["src"]
        if mode == "latn_prefix":
            src = f"<latn> {src}"
        pairs.append((src, row["tgt"]))
    preds = decode_rows(model, tok, pairs)
    items = [{"src": src, "tgt": tgt, "pred": pred}
             for (src, tgt), pred in zip(pairs, preds, strict=True)]
    with (out_dir / f"{name}.preds.jsonl").open("w", encoding="utf-8") as fh:
        for item in items:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    stats = score_items(items)
    print(f"[khm-latn-clean-eval] {name} rows={stats['rows']} "
          f"cer={stats['cer']:.4f} em={stats['em']:.4f}", flush=True)
    return items


def main() -> None:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    models: list[tuple[str, str, str]] = []
    if not SKIP_BASE:
        models += BASE_MODELS
    if NEW_CKPT:
        models.append((NEW_TAG, NEW_CKPT, "raw"))
    for chunk in EXTRA_CKPTS.split(";"):
        if chunk.strip():
            tag, path = chunk.split("=", 1)
            models.append((tag.strip(), path.strip(), "raw"))
    if ALL_OOEPOCHS:
        for ep in sorted(CKPT_DIR.glob("oepoch-*"),
                         key=lambda p: int(p.name.split("-")[1])):
            models.append((ep.name, str(ep), "raw"))

    test_rows = load_rows(TEST)
    sets = {"clean_test": test_rows}
    diag_rows = load_rows(DIAG) if DIAG.is_file() else None
    if diag_rows is not None:
        sets["clean_multitest_diagnostic"] = diag_rows

    verdict: dict = {
        "run": "run-092-khm-latn-clean-eval",
        "issue": "interscript/interscript-models#650",
        "protocol": "raw-char CER, corpus-level (edits/ref chars); "
                    "single-row greedy num_beams=1 max_new_tokens=256; "
                    "decode stripped of surrounding whitespace before "
                    "scoring (run-090 dev_cer formula)",
        "datasets": {
            name: {"path": str(path), "sha256": sha256_file(path),
                   "rows": len(rows)}
            for name, rows, path in (
                ("clean_test", test_rows, TEST),
                *([("clean_multitest_diagnostic", diag_rows, DIAG)]
                  if diag_rows is not None else []),
            )
        },
        "sets": {name: {} for name in sets},
        "models": {},
        "wall_s": None,
    }
    print("[khm-latn-clean-eval] datasets:",
          json.dumps(verdict["datasets"], sort_keys=True), flush=True)

    for tag, ckpt_str, mode in models:
        ckpt = Path(ckpt_str)
        if not ckpt.is_dir():
            print(f"[khm-latn-clean-eval] MISSING checkpoint {tag}: {ckpt}",
                  flush=True)
            verdict["models"][tag] = {"missing": str(ckpt)}
            continue
        model = AutoModelForSeq2SeqLM.from_pretrained(ckpt).cuda()
        tok = AutoTokenizer.from_pretrained(ckpt)
        entry: dict = {
            "checkpoint": str(ckpt),
            "mode": mode,
            "checkpoint_files": {
                f.name: sha256_file(f)
                for f in sorted(ckpt.iterdir()) if f.is_file()
                and f.name in ("model.safetensors", "config.json",
                               "tokenizer_config.json")
            },
            "sets": {},
        }
        for set_name, rows in sets.items():
            items = eval_model(model, tok, f"{tag}.{set_name}", rows, mode,
                               OUT)
            stats = score_items(items)
            entry["sets"][set_name] = stats
            verdict["sets"][set_name][tag] = stats
        verdict["models"][tag] = entry

    verdict["wall_s"] = round(time.time() - t0, 1)
    (OUT / "verdict.json").write_text(
        json.dumps(verdict, indent=2) + "\n", encoding="utf-8")
    print("KHM_LATN_CLEAN_EVAL_VERDICT_BEGIN", flush=True)
    print(json.dumps(verdict, indent=2), flush=True)
    print("KHM_LATN_CLEAN_EVAL_VERDICT_END", flush=True)


if __name__ == "__main__":
    main()
