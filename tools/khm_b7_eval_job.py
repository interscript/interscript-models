#!/usr/bin/env python3
"""WO68 B7 — Khmer MekongPhon evaluation job (run-091-khm-mekong).

Evaluates a ByT5 seq2seq checkpoint (a run-* epoch dir on the mounted
isx-training bucket) on the pinned Khmer evaluation splits and the
MekongPhon Khmer seed lexicon, using the run-090 protocol unchanged:

  * raw-char CER, corpus-level: total Levenshtein edits / total
    reference chars over the split (the run-090 dev_cer formula);
  * single-row greedy decode (num_beams=1, max_new_tokens=256);
  * exact-match (EM) rate reported alongside.

Sets scored (all pinned by sha256 in the printed verdict):
  multi_test   /ckpt/run-090-khm-multi/khm-multi-test.jsonl (997)
               -- the khm-phonemic dev split; report all + <latn>/<ipa>
  latn_test    /ckpt/khmer-translit/run-081-recovery/test.jsonl (895)
               -- the khm-latn 27.42 split; scored raw AND <latn>-prefixed
  mekong_lex   /ckpt/khmer-mekongphon/mekongphon-ipa-all.jsonl (8,040)
               -- the ingested MekongPhon seed lexicon, <ipa>-prefixed;
               subsets by the row's "split" key (train/test/excluded)

Each set is decoded once; the arm/subset metrics are derived from the
same predictions. Outputs per-row predictions (src/tgt/pred, never
printed) and verdict.json (counts/hashes/metrics only) under EVAL_OUT.

Env:
  EVAL_CKPT        checkpoint dir (default /ckpt/run-090-khm-multi/best)
  EVAL_TAG         label for the verdict (default baseline)
  EVAL_OUT         output dir (default /ckpt/run-091-khm-mekong/eval-<tag>)
  EVAL_MULTI_TEST  path (default /ckpt/run-090-khm-multi/khm-multi-test.jsonl)
  EVAL_LATN_TEST   path (default /ckpt/khmer-translit/run-081-recovery/test.jsonl)
  EVAL_MEKONG      path (default /ckpt/khmer-mekongphon/mekongphon-ipa-all.jsonl)
  EVAL_SETS        sets to score (default multi_test,latn_test,mekong_lex)
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

import torch

CKPT = Path(os.environ.get("EVAL_CKPT", "/ckpt/run-090-khm-multi/best"))
TAG = os.environ.get("EVAL_TAG", "baseline")
OUT = Path(os.environ.get("EVAL_OUT", f"/ckpt/run-091-khm-mekong/eval-{TAG}"))
MULTI_TEST = Path(os.environ.get("EVAL_MULTI_TEST",
                                 "/ckpt/run-090-khm-multi/khm-multi-test.jsonl"))
LATN_TEST = Path(os.environ.get("EVAL_LATN_TEST",
                                "/ckpt/khmer-translit/run-081-recovery/test.jsonl"))
MEKONG = Path(os.environ.get("EVAL_MEKONG",
                             "/ckpt/khmer-mekongphon/mekongphon-ipa-all.jsonl"))
SETS = [s.strip() for s in os.environ.get(
    "EVAL_SETS", "multi_test,latn_test,mekong_lex").split(",") if s.strip()]
MAXLEN = 256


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


def strip_prefix(src: str) -> str:
    return src.split(" ", 1)[1] if src.startswith("<") else src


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


def eval_and_write(model, tok, name: str, pairs: list[tuple[str, str]],
                   out_dir: Path) -> list[dict]:
    preds = decode_rows(model, tok, pairs)
    items = [{"src": src, "tgt": tgt, "pred": pred}
             for (src, tgt), pred in zip(pairs, preds, strict=True)]
    with (out_dir / f"{name}.preds.jsonl").open("w", encoding="utf-8") as fh:
        for item in items:
            fh.write(json.dumps(item, ensure_ascii=False) + "\n")
    stats = score_items(items)
    print(f"[khm-b7-eval] {name} rows={stats['rows']} "
          f"cer={stats['cer']:.4f} em={stats['em']:.4f}", flush=True)
    return items


def main() -> None:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    model = AutoModelForSeq2SeqLM.from_pretrained(CKPT).cuda()
    tok = AutoTokenizer.from_pretrained(CKPT)
    verdict: dict = {
        "run": "run-091-khm-mekong-eval",
        "tag": TAG,
        "checkpoint": str(CKPT),
        "checkpoint_files": {
            f.name: sha256_file(f)
            for f in sorted(CKPT.iterdir()) if f.is_file()
            and f.name in ("model.safetensors", "config.json",
                           "tokenizer_config.json")
        },
        "protocol": "raw-char CER, corpus-level (edits/ref chars); "
                    "single-row greedy num_beams=1 max_new_tokens=256; "
                    "run-090 dev_cer formula (decode stripped of "
                    "whitespace before scoring)",
        "datasets": {},
        "sets": {},
    }

    def lset(path: Path) -> dict:
        return {"path": str(path), "sha256": sha256_file(path),
                "rows": len(load_rows(path))}

    if MULTI_TEST.is_file():
        verdict["datasets"]["multi_test"] = lset(MULTI_TEST)
    if LATN_TEST.is_file():
        verdict["datasets"]["latn_test"] = lset(LATN_TEST)
    if MEKONG.is_file():
        verdict["datasets"]["mekong_lex"] = lset(MEKONG)
    print("[khm-b7-eval] datasets:",
          json.dumps(verdict["datasets"], sort_keys=True), flush=True)

    if "multi_test" in SETS and MULTI_TEST.is_file():
        rows = load_rows(MULTI_TEST)
        items = eval_and_write(model, tok, "multi_test",
                               [(r["src"], r["tgt"]) for r in rows], OUT)
        res = {"all": score_items(items)}
        for tag in ("<latn>", "<ipa>"):
            arm = [it for it in items if it["src"].startswith(tag)]
            res[tag.strip("<>")] = score_items(arm)
            print(f"[khm-b7-eval] multi_test {tag} "
                  f"rows={res[tag.strip('<>')]['rows']} "
                  f"cer={res[tag.strip('<>')]['cer']:.4f} "
                  f"em={res[tag.strip('<>')]['em']:.4f}", flush=True)
        verdict["sets"]["multi_test"] = res

    if "latn_test" in SETS and LATN_TEST.is_file():
        rows = load_rows(LATN_TEST)
        raw = eval_and_write(model, tok, "latn_test.raw",
                             [(r["src"], r["tgt"]) for r in rows], OUT)
        pref = eval_and_write(model, tok, "latn_test.latn",
                              [(f"<latn> {r['src']}", r["tgt"])
                               for r in rows], OUT)
        verdict["sets"]["latn_test"] = {
            "raw": score_items(raw),
            "latn_prefix": score_items(pref),
        }

    if "mekong_lex" in SETS and MEKONG.is_file():
        rows = load_rows(MEKONG)
        items = eval_and_write(model, tok, "mekong_lex",
                               [(r["src"], r["tgt"]) for r in rows], OUT)
        # attach each row's staged split label (train/test/excluded)
        for item, row in zip(items, rows, strict=True):
            item["split"] = row.get("split")
        res = {"all": score_items(items)}
        for split in ("train", "test", "excluded"):
            sub = [it for it in items if it["split"] == split]
            if sub:
                res[split] = score_items(sub)
                print(f"[khm-b7-eval] mekong_lex {split} "
                      f"rows={res[split]['rows']} "
                      f"cer={res[split]['cer']:.4f} "
                      f"em={res[split]['em']:.4f}", flush=True)
        verdict["sets"]["mekong_lex"] = res

    verdict["wall_s"] = round(time.time() - t0, 1)
    (OUT / "verdict.json").write_text(
        json.dumps(verdict, indent=2) + "\n", encoding="utf-8")
    print("KHM_B7_EVAL_VERDICT_BEGIN", flush=True)
    print(json.dumps(verdict, indent=2), flush=True)
    print("KHM_B7_EVAL_VERDICT_END", flush=True)


if __name__ == "__main__":
    main()
