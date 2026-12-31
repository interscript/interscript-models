#!/usr/bin/env python3
"""Skeleton-aligned tone accuracy for Thai phonemic models (WO82).

`eval_thai_lex.py` (WO67/WO20u) scores phoneme-token PER, where tone
tokens are ordinary tokens: a row that gets every base phoneme right but
the tone wrong pays one token error, and a tone token emitted after the
wrong base phoneme looks the same as a missing one. This script measures
tone accuracy directly, conditioned on the base-token skeleton:

  1. Split gold and predicted phonemic strings on whitespace.
  2. A token is a PURE TONE token iff every codepoint is in
     U+02E5..U+02E9 (Chao tone letters; single- and multi-codepoint
     tone tokens such as U+02E8 U+02E9). Every other token — base
     phoneme, syllable separator ".", or a mixed token — is a SKELETON
     token.
  3. Tone association: each maximal run of pure-tone tokens attaches to
     the immediately preceding skeleton token in the same string (the
     syllable-final rule). A run with no preceding skeleton token is an
     ORPHAN tone token: counted, not scored.
  4. The skeleton sequences of prediction and gold are aligned by
     Levenshtein edit distance (unit insert / delete / substitute
     costs). Exact base-token matches on the alignment are the aligned
     base-token pairs; substituted, inserted and deleted skeleton tokens
     are excluded from tone scoring.
  5. Tone accuracy (primary) = fraction of aligned base-token pairs whose
     attached tone groups are identical (an empty group equals an empty
     group). It therefore also scores the absence of a tone on
     non-tone-bearing skeleton tokens (most skeleton tokens are
     non-syllable-final consonants/vowels or "." separators).
     tone_accuracy_gold_toned = the same comparison restricted to aligned
     pairs whose GOLD group is non-empty: syllable-final tone
     reproduction. Spurious tones on gold-untoned pairs are counted
     separately.

Also reports the WO67/WO20u context metrics unchanged: phoneme-token PER
(phoneme-token Levenshtein / gold tokens) and string CER (character-level
Levenshtein on the phonemic string / gold string character count).

The clean v1 split's token structure was verified by aggregate counts
only: every tone token follows a skeleton token, runs are always length
1, no tone token opens a row, and each toned skeleton token carries
exactly one tone token.

Usage:
  # HF Job (bucket mounted at /ckpt): decode with the checkpoint and score
  python /ckpt/run-080-thai-tone-eval/eval_thai_tone.py

  # Score saved predictions (JSONL with fields phonemic, phonemic_pred)
  python scripts/eval_thai_tone.py --preds preds.jsonl --out verdict.json

Environment (decode mode):
  E_DATA  split dir under /ckpt (default run-080-thai-evalclean)
  E_CKPT  run dir under /ckpt (default run-080-thai-lex-v6a),
          latest oepoch-* is used
  E_OUT   verdict path under /ckpt (default
          run-080-thai-tone-eval/verdict-tha-phonemic-1.0.json)
  E_MODEL optional model id label recorded in the verdict
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import unicodedata
from collections import Counter
from pathlib import Path

TONE_LO = 0x02E5
TONE_HI = 0x02E9
TEST_FILE = "tha-phonemic-test.jsonl"
EXPECTED_SPLIT_SHA256 = (
    "dfd748b7ee8940b73368999b7eaedc9b80859fea4ce8444c4952788927cd4f98"
)
METRIC_NAME = "skeleton_aligned_tone_accuracy_v1"

CONVENTION = (
    "Tokens = whitespace-split phonemic strings. PURE TONE token iff all "
    "codepoints are in U+02E5..U+02E9 (Chao tone letters); every other "
    "token (base phoneme, '.' separator, mixed) is a skeleton token. "
    "Tone group = each maximal run of pure-tone tokens, attached to the "
    "immediately preceding skeleton token (syllable-final rule); a run "
    "with no preceding skeleton token is an orphan and is not scored. "
    "Skeletons are aligned by Levenshtein edit distance (unit costs; "
    "traceback prefers exact matches, then insertions/deletions, then "
    "substitutions); exact base-token matches are the aligned base-token "
    "pairs, and substituted/inserted/deleted skeleton tokens are excluded "
    "from tone scoring. tone_accuracy = aligned pairs with identical tone "
    "groups / all aligned base-token pairs (empty == empty counts as "
    "correct, so it jointly scores tone presence and tone absence on "
    "non-tone-bearing skeleton tokens; it is NOT syllable-level tone "
    "classification accuracy). tone_accuracy_gold_toned = identical tone "
    "groups / aligned base-token pairs whose GOLD tone group is non-empty "
    "(syllable-final tone reproduction). Missing = gold-toned pair with an "
    "empty predicted group; wrong = both non-empty and unequal; spurious = "
    "gold-empty pair with a non-empty predicted group. A tone-accuracy "
    "claim covers exact tone-group match only on base tokens that align "
    "identically; it excludes tones attached to substituted/inserted/"
    "deleted base tokens, orphan predicted tone tokens, and the tone "
    "codepoint embedded in mixed tokens (2 gold tokens; compared as part "
    "of base-token identity). per = phoneme-token Levenshtein / gold "
    "tokens (tone marks are tokens; WO67/WO20u convention). string_cer = "
    "character-level Levenshtein on the whitespace-normalised phonemic "
    "string / gold string character count (WO67/WO20u convention). "
    "Decode: single-row greedy, num_beams=1, max_input_"
    "length=256, max_new_tokens=256."
)


def is_tone_codepoint(ch: str) -> bool:
    return TONE_LO <= ord(ch) <= TONE_HI


def is_pure_tone_token(token: str) -> bool:
    return bool(token) and all(is_tone_codepoint(c) for c in token)


def tokenize(phonemic: str) -> list[str]:
    return phonemic.split()


def split_skeleton(tokens: list[str]) -> tuple[list[tuple[str, tuple[str, ...]]], list[str]]:
    """Split tokens into skeleton units (base token, attached tone group)
    and orphan pure-tone tokens."""
    skeleton: list[list] = []
    orphans: list[str] = []
    for tok in tokens:
        if is_pure_tone_token(tok):
            if skeleton:
                skeleton[-1][1].append(tok)
            else:
                orphans.append(tok)
        else:
            skeleton.append([tok, []])
    units = [(base, tuple(tones)) for base, tones in skeleton]
    return units, orphans


def token_kind(token: str) -> str:
    """Diagnostic subtype of a skeleton token."""
    if any(is_tone_codepoint(c) for c in token):
        return "mixed"
    if all(unicodedata.category(c)[0] in "PZ" for c in token):
        return "separator"
    return "phoneme"


def levenshtein(a: list[str], b: list[str]) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def align_skeletons(pred: list[str], gold: list[str]) -> dict:
    """Levenshtein-align pred and gold skeleton token lists.

    Deterministic traceback from (len(pred), len(gold)):
      1. exact token match on the diagonal, if optimal;
      2. deletion (gold token unmatched), if optimal;
      3. insertion (pred token unmatched), if optimal;
      4. substitution (diagonal mismatch), otherwise.
    """
    m, n = len(pred), len(gold)
    rows = [list(range(n + 1))]
    for i in range(1, m + 1):
        cur = [i] + [0] * n
        x = pred[i - 1]
        for j in range(1, n + 1):
            cur[j] = min(
                rows[i - 1][j] + 1,
                cur[j - 1] + 1,
                rows[i - 1][j - 1] + (x != gold[j - 1]),
            )
        rows.append(cur)
    i, j = m, n
    matches: list[tuple[int, int]] = []
    substitutions = insertions = deletions = 0
    while i > 0 or j > 0:
        if (
            i > 0
            and j > 0
            and pred[i - 1] == gold[j - 1]
            and rows[i][j] == rows[i - 1][j - 1]
        ):
            matches.append((i - 1, j - 1))
            i -= 1
            j -= 1
        elif i > 0 and rows[i][j] == rows[i - 1][j] + 1:
            insertions += 1
            i -= 1
        elif j > 0 and rows[i][j] == rows[i][j - 1] + 1:
            deletions += 1
            j -= 1
        else:
            substitutions += 1
            i -= 1
            j -= 1
    matches.reverse()
    return {
        "matches": matches,
        "substitutions": substitutions,
        "insertions": insertions,
        "deletions": deletions,
        "distance": rows[m][n],
    }


def _tone_key(tones: tuple[str, ...]) -> str:
    return " ".join(f"{ord(ch):04X}" for tok in tones for ch in tok)


def _stats(pred: str, gold: str) -> dict:
    pt, gt = tokenize(pred), tokenize(gold)
    p_units, p_orphans = split_skeleton(pt)
    g_units, g_orphans = split_skeleton(gt)
    p_bases = [b for b, _ in p_units]
    g_bases = [b for b, _ in g_units]
    aln = align_skeletons(p_bases, g_bases)

    exact = missing = wrong = spurious = exact_empty = exact_toned = 0
    gold_toned = 0
    by_gold_tone: Counter = Counter()
    by_gold_tone_ok: Counter = Counter()
    for pi, gi in aln["matches"]:
        g_tones = g_units[gi][1]
        p_tones = p_units[pi][1]
        if g_tones == p_tones:
            exact += 1
            if g_tones:
                exact_toned += 1
                gold_toned += 1
                key = _tone_key(g_tones)
                by_gold_tone[key] += 1
                by_gold_tone_ok[key] += 1
            else:
                exact_empty += 1
        else:
            if not g_tones:
                spurious += 1
            else:
                gold_toned += 1
                key = _tone_key(g_tones)
                by_gold_tone[key] += 1
                if not p_tones:
                    missing += 1
                else:
                    wrong += 1

    def _compose(tokens: list[str], units: list, orphans: list[str]) -> dict:
        kinds = Counter(token_kind(b) for b, _ in units)
        runs = Counter(min(len(t), 4) for _, t in units if t)
        return {
            "tokens": len(tokens),
            "skeleton_tokens": len(units),
            "pure_tone_tokens": sum(1 for t in tokens if is_pure_tone_token(t)),
            "skeleton_with_tone": sum(1 for _, t in units if t),
            "skeleton_without_tone": sum(1 for _, t in units if not t),
            "phoneme_tokens": kinds["phoneme"],
            "separator_tokens": kinds["separator"],
            "mixed_tokens": kinds["mixed"],
            "orphan_tone_tokens": len(orphans),
            "tone_run_lengths": {str(k): v for k, v in sorted(runs.items())},
        }

    aligned = len(aln["matches"])
    return {
        "pred_tokens": pt,
        "gold_tokens": gt,
        "gold": _compose(gt, g_units, g_orphans),
        "pred": _compose(pt, p_units, p_orphans),
        "alignment": {
            "aligned_base_pairs": aligned,
            "base_substitutions": aln["substitutions"],
            "base_insertions": aln["insertions"],
            "base_deletions": aln["deletions"],
        },
        "tone": {
            "aligned_pairs": aligned,
            "exact_matches": exact,
            "exact_toned": exact_toned,
            "exact_untoned": exact_empty,
            "tone_accuracy": exact / aligned if aligned else 0.0,
            "tone_error_count": aligned - exact,
            "gold_toned_pairs": gold_toned,
            "gold_toned_exact_matches": exact_toned,
            "tone_accuracy_gold_toned": exact_toned / gold_toned if gold_toned else 0.0,
            "gold_toned_error_count": gold_toned - exact_toned,
            "missing_tone": missing,
            "wrong_tone": wrong,
            "spurious_tone_on_untoned": spurious,
            "by_gold_tone": {
                k: {"total": by_gold_tone[k], "correct": by_gold_tone_ok[k],
                    "wrong": by_gold_tone[k] - by_gold_tone_ok[k]}
                for k in sorted(by_gold_tone)
            },
        },
    }


def score_pairs(pairs: list[tuple[str, str]], meta: dict | None = None) -> dict:
    """Score (pred, gold) phonemic-string pairs into a counts-only verdict."""
    rows = len(pairs)
    n_gold_tokens = n_token_err = n_str_chars = n_str_edits = 0
    gold = Counter()
    pred = Counter()
    alignment = Counter()
    tone = Counter()
    by_gold_tone: dict[str, dict[str, int]] = {}
    for p_text, g_text in pairs:
        s = _stats(p_text, g_text)
        n_gold_tokens += len(s["gold_tokens"])
        n_token_err += levenshtein(s["pred_tokens"], s["gold_tokens"])
        n_str_chars += max(len(g_text), 1)
        n_str_edits += levenshtein(list(p_text), list(g_text))
        for side, src in (("gold", s["gold"]), ("pred", s["pred"])):
            tgt = gold if side == "gold" else pred
            for k, v in src.items():
                if k == "tone_run_lengths":
                    for rk, rv in v.items():
                        tgt[f"tone_run_length_{rk}"] += rv
                else:
                    tgt[k] += v
        for k, v in s["alignment"].items():
            alignment[k] += v
        for k, v in s["tone"].items():
            if k == "by_gold_tone":
                for tone_key, rec in v.items():
                    acc = by_gold_tone.setdefault(
                        tone_key, {"total": 0, "correct": 0, "wrong": 0})
                    for sk, sv in rec.items():
                        acc[sk] += sv
            else:
                tone[k] += v

    aligned = alignment["aligned_base_pairs"]
    exact = tone["exact_matches"]
    gold_toned = tone["gold_toned_pairs"]
    exact_toned = tone["gold_toned_exact_matches"]
    out: dict = {
        "metric": METRIC_NAME,
        "rows": rows,
        "phoneme_tokens": n_gold_tokens,
        "token_errors": n_token_err,
        "per": round(n_token_err / max(n_gold_tokens, 1), 4),
        "string_cer": round(n_str_edits / max(n_str_chars, 1), 4),
        "gold": {k: gold[k] for k in sorted(gold)},
        "pred": {k: pred[k] for k in sorted(pred)},
        "alignment": {k: alignment[k] for k in sorted(alignment)},
        "tone": {
            "aligned_pairs": aligned,
            "exact_matches": exact,
            "exact_toned": tone["exact_toned"],
            "exact_untoned": tone["exact_untoned"],
            "tone_accuracy": round(exact / aligned, 4) if aligned else 0.0,
            "tone_error_count": aligned - exact,
            "gold_toned_pairs": gold_toned,
            "gold_toned_exact_matches": exact_toned,
            "tone_accuracy_gold_toned": (
                round(exact_toned / gold_toned, 4) if gold_toned else 0.0
            ),
            "gold_toned_error_count": gold_toned - exact_toned,
            "missing_tone": tone["missing_tone"],
            "wrong_tone": tone["wrong_tone"],
            "spurious_tone_on_untoned": tone["spurious_tone_on_untoned"],
            "by_gold_tone": by_gold_tone,
        },
        "convention": CONVENTION,
    }
    if meta:
        out = {**meta, **out}
    return out


def load_split(path: Path) -> list[tuple[str, str]]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]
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
    summary = {
        "model": verdict["model"],
        "checkpoint": verdict["checkpoint"],
        "rows": verdict["rows"],
        "per": verdict["per"],
        "string_cer": verdict["string_cer"],
        "token_errors": verdict["token_errors"],
        "phoneme_tokens": verdict["phoneme_tokens"],
        "aligned_pairs": verdict["tone"]["aligned_pairs"],
        "tone_accuracy": verdict["tone"]["tone_accuracy"],
        "tone_accuracy_gold_toned": verdict["tone"]["tone_accuracy_gold_toned"],
        "tone_error_count": verdict["tone"]["tone_error_count"],
        "gold_toned_pairs": verdict["tone"]["gold_toned_pairs"],
        "gold_toned_error_count": verdict["tone"]["gold_toned_error_count"],
    }
    print(json.dumps(summary), flush=True)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(verdict, indent=2, sort_keys=True))
    HfApi(token=True)  # mounted-bucket writeback flushes on shutdown
    return verdict


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--preds", help="JSONL with phonemic and phonemic_pred fields "
                    "(score only; no model needed)")
    ap.add_argument("--out", help="verdict JSON output path")
    ap.add_argument("--ckpt", help="checkpoint run dir (decode mode)")
    ap.add_argument("--data", help="split dir (decode mode)")
    args = ap.parse_args()

    if args.preds:
        rows = [json.loads(line) for line in
                Path(args.preds).read_text(encoding="utf-8").splitlines()
                if line.strip()]
        pairs = [(r["phonemic_pred"].strip(), r["phonemic"].strip()) for r in rows]
        verdict = score_pairs(pairs)
        text = json.dumps(verdict, indent=2, sort_keys=True)
        if args.out:
            Path(args.out).write_text(text)
        else:
            print(text)
        return

    root = Path("/ckpt")
    ckpt = Path(args.ckpt) if args.ckpt else root / os.environ.get(
        "E_CKPT", "run-080-thai-lex-v6a")
    data = Path(args.data) if args.data else root / os.environ.get(
        "E_DATA", "run-080-thai-evalclean")
    out = Path(args.out) if args.out else root / os.environ.get(
        "E_OUT", "run-080-thai-tone-eval/verdict-tha-phonemic-1.0.json")
    model_label = os.environ.get("E_MODEL", "tha-phonemic-1.0")
    decode_and_score(ckpt, data, out, model_label)


if __name__ == "__main__":
    main()
