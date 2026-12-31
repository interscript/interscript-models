#!/usr/bin/env python3
"""WO82 lexicon-first composite evaluation for the Thai phonemic fallback.

Lexicon-first doctrine (WO67/WO82): a deterministic lexicon lookup serves
words present in the training lexicon; the learned ByT5 model
(`tha-phonemic-1.0`) is the fallback for novel tokens. This script audits
the lexicon hit-rate on the clean v1 split, scores the deterministic
lookup on hits, decodes the novel rows with the fallback model, and
reports the lexicon-first composite PER / string CER.

Counts only (no corpus text in logs); decode protocol = single-row greedy,
num_beams=1, max_input_length=256, max_new_tokens=256.

Usage (HF Job, bucket mounted at /ckpt):
  python /ckpt/run-080-thai-tone-eval/eval_thai_lexicon_first.py

Environment: E_LEXICON (v5 train), E_DATA (clean split dir), E_CKPT,
E_OUT (default run-080-thai-tone-eval/verdict-tha-phonemic-1.0-lexicon-first.json).
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

ROOT = Path("/ckpt")
LEXICON = ROOT / os.environ.get("E_LEXICON", "run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl")
DATA = ROOT / os.environ.get("E_DATA", "run-080-thai-evalclean")
CKPT = ROOT / os.environ.get("E_CKPT", "run-080-thai-lex-v6a")
OUT = ROOT / os.environ.get("E_OUT", "run-080-thai-tone-eval/verdict-tha-phonemic-1.0-lexicon-first.json")
TEST_FILE = "tha-phonemic-test.jsonl"


def load_rows(path: Path) -> list[tuple[str, str]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        r = json.loads(line)
        w = (r.get("word") or "").strip()
        p = (r.get("phonemic") or "").strip()
        if w and p:
            rows.append((w, p))
    return rows


def build_lexicon(rows: list[tuple[str, str]]) -> dict[str, str]:
    lex: dict[str, str] = {}
    for w, p in rows:
        lex.setdefault(w, p)
    return lex


def levenshtein(a: list[str], b: list[str]) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def score_pairs(pairs: list[tuple[str, str]]) -> dict:
    n_tok = n_err = n_chars = n_ed = 0
    for pred, gold in pairs:
        pt, gt = pred.split(), gold.split()
        n_tok += len(gt)
        n_err += levenshtein(pt, gt)
        n_chars += max(len(gold), 1)
        n_ed += levenshtein(list(pred), list(gold))
    return {
        "rows": len(pairs),
        "phoneme_tokens": n_tok,
        "token_errors": n_err,
        "per": round(n_err / max(n_tok, 1), 4),
        "string_cer": round(n_ed / max(n_chars, 1), 4),
    }


def main() -> None:
    lex_rows = load_rows(LEXICON)
    lexicon = build_lexicon(lex_rows)
    test_path = DATA / TEST_FILE
    ev = load_rows(test_path)
    sha = hashlib.sha256(test_path.read_bytes()).hexdigest()
    hit = [(w, p) for w, p in ev if w in lexicon]
    novel = [(w, p) for w, p in ev if w not in lexicon]
    hit_exact = sum(1 for w, p in hit if lexicon[w] == p)
    print(f"[lexicon] {len(lex_rows)} entries; eval {len(ev)} rows; "
          f"hit {len(hit)} ({len(hit)/max(len(ev),1):.4f}); novel {len(novel)}; "
          f"hit_exact {hit_exact}/{len(hit)}", flush=True)

    # decode the novel rows with the fallback model
    import torch
    from huggingface_hub import HfApi
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    eps = sorted(CKPT.glob("oepoch-*"), key=lambda p: int(p.name.split("-")[1]))
    if not eps:
        raise SystemExit(f"no oepoch-* in {CKPT}")
    latest = eps[-1]
    model = AutoModelForSeq2SeqLM.from_pretrained(latest).cuda().eval()
    tok = AutoTokenizer.from_pretrained(latest)
    novel_preds = []
    with torch.no_grad():
        for i, (w, _) in enumerate(novel, 1):
            ids = tok(w, return_tensors="pt", truncation=True, max_length=256).input_ids.cuda()
            out = model.generate(ids, max_new_tokens=256, num_beams=1)
            novel_preds.append(tok.decode(out[0], skip_special_tokens=True))
            if i % 500 == 0:
                print(f"[eval] decoded {i}/{len(novel)}", flush=True)
    novel_pairs = list(zip(novel_preds, [p for _, p in novel]))
    hit_pairs = [(lexicon[w], p) for w, p in hit]
    composite_pairs = hit_pairs + novel_pairs
    verdict = {
        "model": "tha-phonemic-1.0",
        "checkpoint": str(latest),
        "split": f"{DATA.name}/{TEST_FILE}",
        "split_sha256": sha,
        "split_rows": len(ev),
        "lexicon_file": str(LEXICON.relative_to(ROOT)),
        "lexicon_entries": len(lexicon),
        "lexicon_hit": {
            "rows": len(hit),
            "hit_rate": round(len(hit) / max(len(ev), 1), 4),
            "lookup_exact": hit_exact,
            "lookup_exact_rate": round(hit_exact / max(len(hit), 1), 4),
        },
        "fallback_novel": score_pairs(novel_pairs),
        "composite": score_pairs(composite_pairs),
        "composite_convention": (
            "lexicon-first: words present in the v5 training lexicon use the "
            "deterministic lexicon phonemic; novel words use tha-phonemic-1.0 "
            "(single-row greedy) outputs; PER = phoneme-token Levenshtein / "
            "gold tokens (tone marks are tokens); string CER on raw phonemic strings"
        ),
    }
    print(json.dumps(verdict, sort_keys=True), flush=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(verdict, indent=2, sort_keys=True))
    HfApi(token=True)


if __name__ == "__main__":
    main()
