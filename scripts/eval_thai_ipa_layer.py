#!/usr/bin/env python3
"""Toneless IPA layer metric for Thai phonemic models (WO82).

The WO82 three-layer acceptance needs a per-layer report: RTGS
(deterministic, shipped), IPA (toneless) and IPA+tone (TTS). This
script measures the toneless IPA layer on the clean v1 split by removing
the Chao tone tokens (U+02E5..U+02E9; pure-tone tokens, and tone
codepoints inside mixed tokens) from both prediction and gold, then
scoring the remaining token sequence:

  metric `thai_toneless_ipa_per_v1`
    * tokens = whitespace-split tone-stripped phonemic strings (base
      phoneme tokens and "." syllable separators remain tokens);
    * per = token Levenshtein / gold tone-stripped tokens;
    * string_cer = character Levenshtein on the whitespace-joined
      tone-stripped strings / gold tone-stripped characters.

Decode protocol: single-row greedy, num_beams=1, max_input_length=256,
max_new_tokens=256 — the eval_thai_lex.py / eval_thai_tone.py protocol;
checkpoint = latest oepoch-* of E_CKPT on the E_DATA split.

Usage (HF Job, bucket mounted at /ckpt):
  python /ckpt/run-080-thai-tone-eval/eval_thai_ipa_layer.py

Environment:
  E_DATA  split dir under /ckpt (default run-080-thai-evalclean)
  E_CKPT  run dir under /ckpt (default run-080-thai-lex-v6a)
  E_OUT   verdict path under /ckpt
          (default run-080-thai-tone-eval/verdict-tha-phonemic-1.0-ipa-toneless.json)
  E_MODEL optional model id label
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

TONE_LO = 0x02E5
TONE_HI = 0x02E9
TEST_FILE = "tha-phonemic-test.jsonl"
EXPECTED_SPLIT_SHA256 = (
    "dfd748b7ee8940b73368999b7eaedc9b80859fea4ce8444c4952788927cd4f98"
)
METRIC_NAME = "thai_toneless_ipa_per_v1"

CONVENTION = (
    "Tokens = whitespace-split phonemic strings. Pure-tone tokens (all "
    "codepoints in U+02E5..U+02E9) are removed; tone codepoints inside "
    "other tokens are stripped; the remaining tokens (base phonemes and "
    "'.' syllable separators) are the toneless IPA tokens. per = token "
    "Levenshtein / gold toneless tokens (tone marks are NOT tokens in "
    "this metric). string_cer = character-level Levenshtein on the "
    "whitespace-joined toneless strings / gold toneless characters. "
    "Decode: single-row greedy, num_beams=1, max_input_length=256, "
    "max_new_tokens=256 (eval_thai_lex.py protocol)."
)


def is_tone_codepoint(ch: str) -> bool:
    return TONE_LO <= ord(ch) <= TONE_HI


def is_pure_tone_token(token: str) -> bool:
    return bool(token) and all(is_tone_codepoint(c) for c in token)


def toneless_tokens(phonemic: str) -> list[str]:
    """Whitespace tokens after removing pure-tone tokens and stripping
    tone codepoints from any mixed token."""
    out: list[str] = []
    for tok in phonemic.split():
        if is_pure_tone_token(tok):
            continue
        cleaned = "".join(ch for ch in tok if not is_tone_codepoint(ch))
        if cleaned:
            out.append(cleaned)
    return out


def levenshtein(a: list[str], b: list[str]) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def score_pairs(pairs: list[tuple[str, str]], meta: dict | None = None) -> dict:
    """Score (pred, gold) phonemic-string pairs into a counts-only verdict."""
    rows = len(pairs)
    n_gold_tokens = n_token_err = n_gold_chars = n_char_err = 0
    n_pred_tokens = 0
    for pred_text, gold_text in pairs:
        pt = toneless_tokens(pred_text)
        gt = toneless_tokens(gold_text)
        n_pred_tokens += len(pt)
        n_gold_tokens += len(gt)
        n_token_err += levenshtein(pt, gt)
        p_str = " ".join(pt)
        g_str = " ".join(gt)
        n_gold_chars += max(len(g_str), 1)
        n_char_err += levenshtein(list(p_str), list(g_str))
    out: dict = {
        "metric": METRIC_NAME,
        "rows": rows,
        "gold_tokens": n_gold_tokens,
        "pred_tokens": n_pred_tokens,
        "token_errors": n_token_err,
        "per": round(n_token_err / max(n_gold_tokens, 1), 4),
        "string_cer": round(n_char_err / max(n_gold_chars, 1), 4),
        "convention": CONVENTION,
    }
    if meta:
        out = {**meta, **out}
    return out


def load_split(path: Path) -> list[tuple[str, str]]:
    rows = [json.loads(line) for line in
            path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [(r["word"].strip(), r["phonemic"].strip()) for r in rows
            if r.get("word", "").strip() and r.get("phonemic", "").strip()]


def decode_and_score(ckpt_dir: Path, data_dir: Path, out_path: Path,
                     model_label: str) -> dict:
    import torch
    from huggingface_hub import HfApi
    from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

    test_path = data_dir / TEST_FILE
    sha = hashlib.sha256(test_path.read_bytes()).hexdigest()
    if sha != EXPECTED_SPLIT_SHA256:
        raise SystemExit(f"split sha256 {sha} != expected {EXPECTED_SPLIT_SHA256}")
    dev = load_split(test_path)
    eps = sorted(ckpt_dir.glob("oepoch-*"), key=lambda p: int(p.name.split("-")[1]))
    if not eps:
        raise SystemExit(f"no oepoch-* checkpoints in {ckpt_dir}")
    latest = eps[-1]
    model = AutoModelForSeq2SeqLM.from_pretrained(latest).cuda().eval()
    tok = AutoTokenizer.from_pretrained(latest)
    print(f"[eval] {model_label} {ckpt_dir.name}/{latest.name}, {len(dev)} rows",
          flush=True)

    pairs: list[tuple[str, str]] = []
    with torch.no_grad():
        for i, (src, tgt) in enumerate(dev, 1):
            ids = tok(src, return_tensors="pt", truncation=True,
                      max_length=256).input_ids.cuda()
            out = model.generate(ids, max_new_tokens=256, num_beams=1)
            pred = tok.decode(out[0], skip_special_tokens=True)
            pairs.append((pred, tgt))
            if i % 500 == 0:
                print(f"[eval] decoded {i}/{len(dev)}", flush=True)

    meta = {
        "model": model_label,
        "run_dir": ckpt_dir.name,
        "checkpoint": latest.name,
        "split": f"{data_dir.name}/{TEST_FILE}",
        "split_sha256": sha,
        "split_rows": len(dev),
        "decode": ("single-row greedy, num_beams=1, max_input_length=256, "
                   "max_new_tokens=256 (eval_thai_lex.py protocol)"),
    }
    verdict = score_pairs(pairs, meta=meta)
    print(json.dumps(verdict, sort_keys=True), flush=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(verdict, indent=2, sort_keys=True))
    HfApi(token=True)  # mounted-bucket writeback flushes on shutdown
    return verdict


def main() -> None:
    root = Path("/ckpt")
    ckpt = root / os.environ.get("E_CKPT", "run-080-thai-lex-v6a")
    data = root / os.environ.get("E_DATA", "run-080-thai-evalclean")
    out = root / os.environ.get(
        "E_OUT",
        "run-080-thai-tone-eval/verdict-tha-phonemic-1.0-ipa-toneless.json")
    model_label = os.environ.get("E_MODEL", "tha-phonemic-1.0")
    decode_and_score(ckpt, data, out, model_label)


if __name__ == "__main__":
    main()
