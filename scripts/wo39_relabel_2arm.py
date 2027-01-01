#!/usr/bin/env python3
"""WO39 re-launch stage 1 — 2-arm oracle relabel from the recorded
WO39 per-arm predictions (issue #584).

The recorded WO39 stage-1 relabel (run-065-oracle-distill) decoded the
three WO35 arms over run-047's exact stripped-corpus recipe (290,575
rows) and kept each row's per-arm predictions in ``arm-preds.jsonl``
(``src``, ``silver``, ``p047``, ``p040``, ``p029``).  The relabel is
rebuilt here as a **2-arm** relabel without re-decoding: every row's
target is the arm prediction with the minimum character edit distance
to the stripped silver (ties -> the primary arm).

Pre-registered pair rule: evaluate all three two-arm subsets
{p047,p040}, {p047,p029}, {p040,p029}; select the subset with the
lowest oracle CER on the 290,575 rows; ties prefer the pair containing
p047, then the subset whose non-primary arm is picked on fewer rows.

Input  (read-only bucket mount /ckpt):
    run-065-oracle-distill/arm-preds.jsonl
Output (/ckpt/wo39-relaunch/relabel-2arm/):
    oracle-targets.jsonl  {"src", "tgt", "pick"}
    relabel_stats.json    counts only
    MANIFEST.json         sha256s, sizes, paths, script sha
    RELABEL_DONE

Counts only leave the job: no corpus text is printed or persisted in
logs.  CPU job (no GPU needed).

Usage (cpu-upgrade; mount Interscript/isx-training at /ckpt):
    python /ckpt/wo39-relaunch/code/wo39_relabel_2arm.py
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

try:
    from rapidfuzz.distance import Levenshtein as _RF

    def lev(a: str, b: str) -> int:
        return _RF.distance(a, b)
except ImportError:  # pragma: no cover — jobs pip-install rapidfuzz
    def lev(a: str, b: str) -> int:
        prev = list(range(len(b) + 1))
        for i, ca in enumerate(a, 1):
            cur = [i]
            for j, cb in enumerate(b, 1):
                cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                               prev[j - 1] + (ca != cb)))
            prev = cur
        return prev[-1]


SRC = Path(os.environ.get(
    "R_SRC", "/ckpt/run-065-oracle-distill/arm-preds.jsonl"))
OUT = Path(os.environ.get("R_OUT", "/ckpt/wo39-relaunch/relabel-2arm"))
PRIMARY = "p047"
ARM_NAMES = ("p047", "p040", "p029")
PAIRS = (("p047", "p040"), ("p047", "p029"), ("p040", "p029"))
RECORDED_3ARM = {
    "rows": 290575,
    "disagreement": 0.3141,
    "arm_cer": {"p047": 0.0072, "p040": 0.0074, "p029": 0.0082},
    "oracle_cer": 0.0054,
    "picks": {"p047": 252768, "p040": 32589, "p029": 5218},
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def _pick(preds: dict[str, str], silver: str, pair: tuple[str, str]) -> tuple[str, int]:
    primary = PRIMARY if PRIMARY in pair else pair[0]
    best_name = primary
    best_d = lev(preds[primary], silver)
    for name in pair:
        if name == primary:
            continue
        d = lev(preds[name], silver)
        if d < best_d:
            best_name, best_d = name, d
    return best_name, best_d


def keyed_lev(preds: dict[str, str], silver: str):
    """One-edit-distance computation shared across the three pairs."""
    ds = {a: lev(preds[a], silver) for a in ARM_NAMES}

    def pick(pair):
        primary = PRIMARY if PRIMARY in pair else pair[0]
        best = primary
        for name in pair:
            if name == primary:
                continue
            if ds[name] < ds[best]:
                best = name
        return best, ds[best]

    return pick


def main() -> int:
    t0 = time.time()
    OUT.mkdir(parents=True, exist_ok=True)
    src_size = SRC.stat().st_size
    src_sha = sha256_file(SRC)
    print(f"[relabel] source {SRC} size={src_size} sha256={src_sha}",
          flush=True)

    n = 0
    disagree3 = 0
    arm_cer = {a: 0.0 for a in ARM_NAMES}
    oracle3 = 0.0
    picks3 = {a: 0 for a in ARM_NAMES}
    pair_stats = {p: {"oracle_cer": 0.0, "picks": {a: 0 for a in p}}
                  for p in PAIRS}

    with SRC.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            silver = r["silver"]
            preds = {a: r[a] for a in ARM_NAMES}
            n += 1
            if len({preds[a] for a in ARM_NAMES}) > 1:
                disagree3 += 1
            sl = max(1, len(silver))
            for a in ARM_NAMES:
                arm_cer[a] += lev(preds[a], silver) / sl
            pick = keyed_lev(preds, silver)
            name3, d3 = pick(ARM_NAMES)
            oracle3 += d3 / sl
            picks3[name3] += 1
            for pair in PAIRS:
                n2, d2 = pick(pair)
                pair_stats[pair]["oracle_cer"] += d2 / sl
                pair_stats[pair]["picks"][n2] += 1
            if n % 50000 == 0:
                print(f"[relabel] measured {n} rows ({time.time() - t0:.0f}s)",
                      flush=True)

    stats3 = {
        "rows": n,
        "disagreement": round(disagree3 / n, 4),
        "arm_cer": {a: round(v / n, 4) for a, v in arm_cer.items()},
        "oracle_cer": round(oracle3 / n, 4),
        "picks": picks3,
    }
    pair_eval = {
        f"{a}+{b}": {
            "oracle_cer": round(pair_stats[(a, b)]["oracle_cer"] / n, 4),
            "picks": pair_stats[(a, b)]["picks"],
        }
        for a, b in PAIRS
    }

    def rank(pair):
        st = pair_eval[f"{pair[0]}+{pair[1]}"]
        primary_picks = st["picks"].get(PRIMARY, 0)
        return (st["oracle_cer"], 0 if PRIMARY in pair else 1,
                n - primary_picks)

    chosen = min(PAIRS, key=rank)
    chosen_key = f"{chosen[0]}+{chosen[1]}"
    print(f"[relabel] 3-arm rebuilt: {json.dumps(stats3)}", flush=True)
    print(f"[relabel] pair_eval: {json.dumps(pair_eval)}", flush=True)
    print(f"[relabel] chosen 2-arm subset: {chosen_key}", flush=True)

    targets = OUT / "oracle-targets.jsonl"
    picks_chosen = {a: 0 for a in chosen}
    oracle_chosen = 0.0
    with targets.open("w", encoding="utf-8") as g:
        with SRC.open("r", encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                silver = r["silver"]
                preds = {a: r[a] for a in chosen}
                name, d = _pick(preds, silver, chosen)
                picks_chosen[name] += 1
                oracle_chosen += d / max(1, len(silver))
                g.write(json.dumps({"src": r["src"], "tgt": preds[name],
                                    "pick": name},
                                   ensure_ascii=False) + "\n")

    stats = {
        "rows": n,
        "relabel": "2-arm oracle over the recorded WO39 per-arm preds",
        "arms": list(chosen),
        "pair_rule": ("lowest oracle CER over the 290,575 rows; ties -> "
                      "pair with p047, then fewer non-primary picks"),
        "pair_eval": pair_eval,
        "disagreement": stats3["disagreement"],
        "arm_cer": {a: stats3["arm_cer"][a] for a in chosen},
        "oracle_cer": round(oracle_chosen / n, 4),
        "picks": picks_chosen,
        "source_3arm": {
            "recorded": RECORDED_3ARM,
            "rebuilt": stats3,
            "matches": {
                "rows": n == RECORDED_3ARM["rows"],
                "disagreement":
                    stats3["disagreement"] == RECORDED_3ARM["disagreement"],
                "arm_cer":
                    stats3["arm_cer"] == RECORDED_3ARM["arm_cer"],
                "oracle_cer":
                    stats3["oracle_cer"] == RECORDED_3ARM["oracle_cer"],
                "picks": stats3["picks"] == RECORDED_3ARM["picks"],
            },
        },
        "wall_s": round(time.time() - t0, 1),
    }
    (OUT / "relabel_stats.json").write_text(
        json.dumps(stats, indent=1) + "\n", encoding="utf-8")

    manifest = {
        "run": "wo39-relaunch/relabel-2arm",
        "issue": "interscript/interscript-models#584",
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "script": {
            "name": "wo39_relabel_2arm.py",
            "sha256": sha256_file(Path(__file__).resolve()),
        },
        "inputs": [{
            "path": str(SRC),
            "size": src_size,
            "sha256": src_sha,
        }],
        "outputs": {
            "oracle-targets.jsonl": {
                "size": targets.stat().st_size,
                "sha256": sha256_file(targets),
                "rows": n,
                "arms": list(chosen),
            },
            "relabel_stats.json": {
                "sha256": sha256_file(OUT / "relabel_stats.json"),
            },
        },
    }
    (OUT / "MANIFEST.json").write_text(
        json.dumps(manifest, indent=1) + "\n", encoding="utf-8")
    (OUT / "RELABEL_DONE").write_text("ok\n", encoding="utf-8")
    print(f"[relabel] done rows={n} pair={chosen_key} "
          f"oracle_cer={stats['oracle_cer']} picks={picks_chosen} "
          f"wall={stats['wall_s']}s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
