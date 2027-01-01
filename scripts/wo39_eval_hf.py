#!/usr/bin/env python3
"""WO39 re-launch evaluation + WO81 VRR reporting (issue #584).

Scores one or more checkpoints under the unchanged WO39 protocols:

* WikiNews-2024 multiref (356 rows) — first-alternative WER / DER
  (plus raw-protocol WER / DER), WINDOW=600, greedy, bf16 autocast,
  haraqat projection on stitched windows (the run-047/run-055/run-065
  in-job surface).
* SadeedDiac-25 (1,200 paragraphs) — Misraj evaluator Total DER /
  Morph DER / WER, zero-skip, haraqat projection, under TWO declared
  windowings:
    - ``sadeed_wo39``: WINDOW=600, batch 32, max_length 600,
      max_new_tokens 1200 (the run-047/run-055/run-065 in-job loop);
    - ``sadeed_published``: 1400-byte words windows (all 1,200 rows
      are single-window), batch 8, tokenizer max_length 1600,
      max_new_tokens 3200 (the published teacher loop of #622).
* WO81 VRR (word-level, lexicon = Interscript/arabic-r8
  tashkeela-full/train-001..003, declared source) alongside DER/WER
  for every surface scored here.

Counts only leave the job: no corpus text / predictions are printed
or persisted.

Env:
  E_CKPT   comma-separated checkpoint dirs (or hub ids)
  E_TAGS   comma-separated tags (same order; default basenames)
  E_OUT    output dir (default /ckpt/wo39-relaunch/eval)
  E_SKIP   comma-separated surfaces to skip: wikinews,sadeed_wo39,
           sadeed_published,vrr

Usage (a100-large; arabic-r8 dataset at /data-arabic, isx-training
mounted rw at /ckpt, code dir at /job):
    python /job/wo39_eval_hf.py
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import warnings
from pathlib import Path

import torch

sys.path.insert(0, "/job")
sys.path.insert(0, Path(__file__).resolve().parent)

import eval_wikinews_multiref as WN  # noqa: E402
from sadeed_evaluator import ArabicDiacritizationEvaluator  # noqa: E402
from vrr import score_text_vrr, strip_harakat  # noqa: E402

DATA = Path(os.environ.get("E_DATA", "/data-arabic"))
OUT = Path(os.environ.get("E_OUT", "/ckpt/wo39-relaunch/eval"))
CKPTS = [p.strip() for p in os.environ.get("E_CKPT", "").split(",") if p.strip()]
TAGS = [p.strip() for p in os.environ.get("E_TAGS", "").split(",") if p.strip()]
SKIP = {s.strip() for s in os.environ.get("E_SKIP", "").split(",") if s.strip()}

DIACRITICS_RE = re.compile("[ؐ-ًؚ-ٰٟۖ-ۜ۟-۪ۨ-ۭ]")
WINDOW_WO39 = 600
LEXICON_FILES = [f"tashkeela-full/train-00{i}.txt" for i in (1, 2, 3)]
COUNT_FIELDS = ("words", "letters", "nvw", "wer_total",
                "wer_morph", "der_total", "der_morph")


def split_windows(text: str, budget: int) -> list[str]:
    if len(text.encode("utf-8")) <= budget:
        return [text]
    cur, n, wins = [], 0, []
    for w in text.split():
        c = len(w.encode("utf-8")) + 1
        if cur and n + c > budget:
            wins.append(" ".join(cur))
            cur, n = [], 0
        cur.append(w)
        n += c
    if cur:
        wins.append(" ".join(cur))
    return wins


def project_haraqat(pred: str, text: str) -> str:
    from difflib import SequenceMatcher

    pred_haraqat = [""]
    for ch in pred:
        if DIACRITICS_RE.match(ch):
            pred_haraqat[-1] += ch
        else:
            pred_haraqat.append("")
    pred_haraqat = pred_haraqat[1:]
    pred_letters = [c for c in pred if not DIACRITICS_RE.match(c)]
    text_letters = [c for c in text if not DIACRITICS_RE.match(c)]
    sm = SequenceMatcher(None, text_letters, pred_letters, autojunk=False)
    out = []
    for op, i1, i2, j1, j2 in sm.get_opcodes():
        if op == "equal":
            for k in range(i2 - i1):
                out.append(text_letters[i1 + k] + pred_haraqat[j1 + k])
        else:
            for k in range(i1, i2):
                out.append(text_letters[k])
    return "".join(out)


def generate_windows(model, tok, inputs: list[str], budget: int,
                     batch: int, max_len: int,
                     max_new: int) -> list[str]:
    """Windowed greedy decode -> haraqat-projected paragraphs."""
    windows, counts = [], []
    for text in inputs:
        ws = split_windows(text, budget)
        counts.append(len(ws))
        windows.extend(ws)
    preds: list[str] = []
    with torch.no_grad():
        for i in range(0, len(windows), batch):
            chunk = windows[i:i + batch]
            enc = tok(chunk, return_tensors="pt", padding=True,
                      truncation=True, max_length=max_len).to("cuda")
            with torch.autocast("cuda", torch.bfloat16):
                gen = model.generate(**enc, max_new_tokens=max_new,
                                     num_beams=1)
            preds.extend(tok.batch_decode(gen, skip_special_tokens=True))
    paragraphs: list[str] = []
    k = 0
    for text, c in zip(inputs, counts):
        paragraphs.append(project_haraqat(" ".join(preds[k:k + c]), text))
        k += c
    return paragraphs


def score_sadeed(preds: list[str], gts: list[str]) -> dict:
    """Misraj evaluator counts, zero-skip, warnings suppressed."""
    items = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for pred, gt in zip(preds, gts):
            try:
                wc, lc, nvw, wtw, wmw, wtd, wmd = (
                    ArabicDiacritizationEvaluator
                    .caculate_error_on_single_sentence(
                        pred.strip(), gt.strip(),
                        gt_missing_diacritic_is_error=False))
            except RuntimeError:
                items.append(None)
                continue
            if wc == 0 or lc == 0:
                items.append(None)
                continue
            items.append({"words": int(wc), "letters": int(lc),
                          "nvw": int(nvw), "wer_total": int(wtw),
                          "wer_morph": int(wmw), "der_total": int(wtd),
                          "der_morph": int(wmd)})
    scored = [c for c in items if c is not None]
    words = sum(c["words"] for c in scored)
    letters = sum(c["letters"] for c in scored)
    totals = {f: sum(c[f] for c in scored) for f in COUNT_FIELDS}
    return {
        "n": len(items),
        "n_scored": len(scored),
        "n_skipped": len(items) - len(scored),
        "words": words,
        "letters": letters,
        "der_ce": round(totals["der_total"] / letters * 100, 4) if letters else 0.0,
        "der_morph": round(totals["der_morph"] / letters * 100, 4) if letters else 0.0,
        "wer_total": round(totals["wer_total"] / words * 100, 4) if words else 0.0,
        "wer_morph": round(totals["wer_morph"] / words * 100, 4) if words else 0.0,
        "nvwr": round(totals["nvw"] / words * 100, 4) if words else 0.0,
    }


def build_lexicon() -> dict[str, set[str]]:
    from collections import defaultdict

    lex: dict[str, set[str]] = defaultdict(set)
    for name in LEXICON_FILES:
        p = DATA / name
        for line in p.read_text(encoding="utf-8").splitlines():
            for w in line.split():
                s = strip_harakat(w)
                if w != s:
                    lex[s].add(w)
    return dict(lex)


def vrr_over(srcs: list[str], preds: list[str], lex) -> dict:
    valid = total = 0
    for src, pred in zip(srcs, preds):
        v, t = score_text_vrr(src, pred, lex)
        valid += v
        total += t
    return {"valid": valid, "total": total,
            "vrr": round(valid / total, 4) if total else 0.0}


def main() -> int:
    import pyarrow.parquet as pq
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    OUT.mkdir(parents=True, exist_ok=True)
    if len(CKPTS) != len(TAGS):
        TAGS = [Path(c).name or c.replace("/", "_") for c in CKPTS]
    assert len(CKPTS) == len(TAGS), (CKPTS, TAGS)

    lexicon = None
    if "vrr" not in SKIP:
        t0 = time.time()
        lexicon = build_lexicon()
        print(f"[vrr] lexicon skeletons={len(lexicon)} "
              f"({time.time() - t0:.0f}s)", flush=True)

    table = pq.read_table(DATA / "sadeeddiac-25.parquet")
    sadeed_in = [DIACRITICS_RE.sub("", t)
                 for t in table.column("input").to_pylist()]
    sadeed_gt = table.column("output").to_pylist()
    bench = [l for l in (DATA / "wikinews/WikiNews_2024_Multi_Ref.txt.diac")
             .read_text(encoding="utf-8").splitlines() if l.strip()]
    wn_in = [DIACRITICS_RE.sub("", l) for l in bench]

    for ckpt, tag in zip(CKPTS, TAGS):
        t0 = time.time()
        print(f"[eval] {tag} <- {ckpt}", flush=True)
        tok = AutoTokenizer.from_pretrained(ckpt)
        model = AutoModelForSeq2SeqLM.from_pretrained(ckpt).cuda()
        model.config.use_cache = True
        model.eval()

        result: dict = {
            "tag": tag,
            "checkpoint": ckpt,
            "issue": "interscript/interscript-models#584",
            "protocols": {
                "wikinews_wo39": (
                    "WikiNews-2024 multiref (356 rows), diacritics "
                    "stripped, WINDOW=600 word-boundary split, greedy "
                    "decode (max_new_tokens 1200, batch 32, bf16 "
                    "autocast), haraqat projection; raw protocol and "
                    "first-alternative protocol (prediction word "
                    "alternates '/' -> first), EvalDiac port scorer "
                    "skip_last=False"),
                "sadeed_wo39": (
                    "SadeedDiac-25 (1,200 rows), zero-skip, WINDOW=600 "
                    "word-boundary split, greedy (max_new_tokens 1200, "
                    "batch 32, tokenizer max_length 600, bf16 autocast), "
                    "haraqat projection, Misraj evaluator Total DER "
                    "(gt_missing_diacritic_is_error=False) — the "
                    "run-047/run-055/run-065 in-job loop"),
                "sadeed_published": (
                    "SadeedDiac-25 (1,200 rows), zero-skip, 1400-byte "
                    "word-boundary windows (single window per row), "
                    "greedy (max_new_tokens 3200, batch 8, tokenizer "
                    "max_length 1600, bf16 autocast), haraqat "
                    "projection, Misraj evaluator — the published "
                    "teacher loop of #622"),
                "vrr": (
                    "WO81 word-level valid-reading-rate: per row, "
                    "zip(src arabic words, pred arabic words); valid iff "
                    "the exact vocalized prediction form is a licensed "
                    "reading of the skeleton in the declared lexicon "
                    "(tashkeela-full train-001..003); vrr = "
                    "sum(valid)/sum(src words)"),
            },
        }

        if "sadeed_wo39" not in SKIP:
            paras = generate_windows(model, tok, sadeed_in,
                                     WINDOW_WO39, 32, 600, 1200)
            result["sadeed_wo39"] = score_sadeed(paras, sadeed_gt)
            if lexicon is not None:
                result.setdefault("vrr", {})["sadeed_wo39"] = vrr_over(
                    sadeed_in, paras, lexicon)
            print(f"[eval] {tag} sadeed_wo39 "
                  f"{json.dumps(result['sadeed_wo39'])}", flush=True)

        if "sadeed_published" not in SKIP:
            paras_pub = generate_windows(model, tok, sadeed_in,
                                         1400, 8, 1600, 3200)
            result["sadeed_published"] = score_sadeed(paras_pub, sadeed_gt)
            if lexicon is not None:
                result.setdefault("vrr", {})["sadeed_published"] = vrr_over(
                    sadeed_in, paras_pub, lexicon)
            print(f"[eval] {tag} sadeed_published "
                  f"{json.dumps(result['sadeed_published'])}", flush=True)

        if "wikinews" not in SKIP:
            wparas = generate_windows(model, tok, wn_in,
                                      WINDOW_WO39, 32, 600, 1200)
            raw = WN.score(wparas, bench, skip_last=False)
            fa = [" ".join(w.split("/", 1)[0] for w in p.split())
                  for p in wparas]
            firstalt = WN.score(fa, bench, skip_last=False)
            result["wikinews"] = {
                "rows": len(bench),
                "raw": raw,
                "firstalt": firstalt,
                "gate_wer_firstalt": 3.5607,
                "stretch_wer": 2.70,
            }
            if lexicon is not None:
                result.setdefault("vrr", {})["wikinews_firstalt"] = \
                    vrr_over(wn_in, fa, lexicon)
            print(f"[eval] {tag} wikinews firstalt "
                  f"{json.dumps(firstalt)} raw {json.dumps(raw)}",
                  flush=True)

        if lexicon is not None:
            result["vrr"]["lexicon"] = {
                "source": ("Interscript/arabic-r8@main "
                           "tashkeela-full/train-001..003"),
                "skeletons": len(lexicon),
                "note": ("classical community-vintage vocalization; "
                         "declared source, not an authority"),
            }
        result["wall_s"] = round(time.time() - t0, 1)
        out = OUT / f"{tag}.json"
        out.write_text(json.dumps(result, indent=1, ensure_ascii=False)
                       + "\n", encoding="utf-8")
        print(f"[eval] {tag} wrote {out} wall={result['wall_s']}s",
              flush=True)
        del model
        torch.cuda.empty_cache()
    return 0


if __name__ == "__main__":
    sys.exit(main())
