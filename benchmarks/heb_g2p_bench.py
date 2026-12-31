"""WO05/WO07: phonikud/heb-g2p-benchmark — chain our plane + nikud_ipa rules.

Chain: undiacritized sentence -> heb plane artifact (nikud) -> nikud_ipa
rules (plus the deterministic stress layer v0 with ``--stress``) ->
convention adapter (their gold uses chi for het, ts for tsadi, e for
sheva) -> WER/CER vs gt.tsv with jiwer-equivalent inline scoring.

Without ``--stress`` no stress mark is produced (structural: every gold
word carries one, so WER is 1.0 and the comparable numbers are CER and
stress-stripped CER).  With ``--stress`` the layer inserts one mark per
Hebrew word and the script also reports the word-level stress
diagnostics.

Usage: PYTHONPATH=<interscript-py>/src
       python3 heb_g2p_bench.py <plane.zip> [--stress]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

GT = Path(__file__).parent / "data/heb-g2p/gt.tsv"
GT_SHA256 = "b7cd3db93cbad54d915f5423ecc1ff504e0e69b82b2493c7918c72b228ea2f3d"
VOWELS = set("aeiou")


def adapt(ipa: str) -> str:
    return ipa.replace("x", "χ").replace("t͡s", "ts").replace("ə", "e")


def lev(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def word_lev(gw: list[str], pw: list[str]) -> int:
    prev = list(range(len(pw) + 1))
    for i, ga in enumerate(gw, 1):
        cur = [i]
        for j, pb in enumerate(pw, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ga != pb)))
        prev = cur
    return prev[-1]


def stress_diag(gt, preds):
    """Aggregate word-level stress diagnostics (no text emitted)."""
    total = phone_exact = both_exact = 0
    pos_total = pos_match = 0
    for (_, gold), pred in zip(gt, preds):
        gw, pw = gold.split(), pred.split()
        if len(gw) != len(pw):
            continue
        for g, p in zip(gw, pw):
            total += 1
            if g.replace("ˈ", "") == p.replace("ˈ", ""):
                phone_exact += 1
                if g == p:
                    both_exact += 1
            if g.count("ˈ") == 1 and p.count("ˈ") == 1:
                gf = sum(1 for ch in g[g.index("ˈ"):] if ch in VOWELS)
                pf = sum(1 for ch in p[p.index("ˈ"):] if ch in VOWELS)
                pos_total += 1
                pos_match += gf == pf
    return {
        "words": total,
        "word_exact": round(both_exact / max(1, total), 4),
        "word_phone_exact_nostress": round(phone_exact / max(1, total), 4),
        "stress_pos_match_all": round(pos_match / max(1, pos_total), 4),
        "stress_acc_phone_exact": round(both_exact / max(1, phone_exact), 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plane_zip")
    parser.add_argument(
        "--stress",
        action="store_true",
        help="apply the deterministic Hebrew lexical-stress layer v0",
    )
    args = parser.parse_args()

    from interscript.ml.nikud_ipa import nikud_to_ipa
    from interscript.ml.plane import PlaneModel

    got = hashlib.sha256(GT.read_bytes()).hexdigest()
    assert got == GT_SHA256, f"gt.tsv sha mismatch: {got}"
    gt = []
    for line in GT.read_text().splitlines():
        s, _, p = line.partition("\t")
        if s and p:
            gt.append((s, p))
    print(f"gt sentences={len(gt)} stress={args.stress}", flush=True)

    data = Path(args.plane_zip).read_bytes()
    print(f"zip sha256={hashlib.sha256(data).hexdigest()}", flush=True)
    model = PlaneModel.from_zip(data)

    preds = []
    t0 = time.time()
    for i, (sent, _) in enumerate(gt, 1):
        nikud_text = model.translate(sent)
        preds.append(adapt(nikud_to_ipa(nikud_text, stress=args.stress)))
        if i % 50 == 0:
            print(f"[gen] {i}/{len(gt)} ({i / (time.time() - t0):.2f} sent/s)", flush=True)

    wers, cers, cers_ns = [], [], []
    for (sent, gold), pred in zip(gt, preds):
        gold_ns = gold.replace("ˈ", "")  # stress-insensitive CER
        pred_ns = pred.replace("ˈ", "")
        gw, pw = gold.split(), pred.split()
        wers.append(word_lev(gw, pw) / max(1, len(gw)))
        cers.append(lev(pred, gold) / max(1, len(gold)))
        cers_ns.append(lev(pred_ns, gold_ns) / max(1, len(gold_ns)))
    out = {
        "wer": round(sum(wers) / len(wers), 4),
        "cer": round(sum(cers) / len(cers), 4),
        "cer_no_stress": round(sum(cers_ns) / len(cers_ns), 4),
        "n": len(gt),
        "stress": args.stress,
        "note": (
            "stress layer v0 on"
            if args.stress
            else "no stress produced; WER=1.0 is structural (every gold word carries stress)"
        ),
    }
    if args.stress:
        out.update(stress_diag(gt, preds))
    print(json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
