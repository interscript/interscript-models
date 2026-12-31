"""WO70 B9: PyThaiNLP thai-g2p-v4 vs our Thai G2P training split overlap audit.

Counts-only contamination and convention audit for the `tha-phonemic-1.0`
rows on `pythainlp/thai-g2p-v4-dataset` (CC0-1.0, revision a85c204f).
Our shipped artifact trained on the v1 lexicon split
`run-080-thai-lexicon/tha-phonemic-train.jsonl` (28,644 rows; ORST
wordlist + pythainlp thaig2p readings, sha256 68a79971...). This script
counts how many dataset words appear in that training split and, among
them, how often our training gold (whitespace tokens joined) equals the
dataset's Wiktionary-derived IPA (slash-stripped) — i.e. how much of the
overlap is memorization of identical targets vs. two pipelines' differing
notations. No corpus text is printed or written.

Usage (HF Job with the isx-training bucket mounted at /ckpt):
  python3 tools/tha_b9_overlap_audit.py \\
      --train-jsonl /ckpt/run-080-thai-lexicon/tha-phonemic-train.jsonl \\
      --out /ckpt/wo70-b9-thai-g2p-v4/overlap-audit.json
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

import harness.thai_g2p_v4 as thai  # noqa: E402

V1_TRAIN_SHA256 = "68a799711aa0d4ca8e3d1796cdcaf1b8599c82f0b7390d7d5ea3f53442c39c7d"
V1_TRAIN_ROWS = 28644
_WS = re.compile(r"\s+")


def norm(text: str | None) -> str:
    if text is None:
        return ""
    return _WS.sub(" ", unicodedata.normalize("NFC", text)).strip()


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
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-jsonl", type=Path, required=True)
    parser.add_argument("--test-parquet", type=Path, default=None)
    parser.add_argument("--validation-parquet", type=Path, default=None)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, default=Path("/tmp/tha-b9-overlap-work"))
    args = parser.parse_args()

    t0 = time.time()
    args.work_dir.mkdir(parents=True, exist_ok=True)
    train_path = args.train_jsonl
    if sha256_file(train_path) != V1_TRAIN_SHA256:
        raise SystemExit("tha v1 train split sha256 mismatch")
    train_rows = [
        json.loads(line) for line in train_path.read_text(encoding="utf-8").splitlines() if line
    ]
    if len(train_rows) != V1_TRAIN_ROWS:
        raise SystemExit(f"v1 train rows {len(train_rows)} != {V1_TRAIN_ROWS}")
    train_map: dict[str, list[str]] = collections.defaultdict(list)
    for r in train_rows:
        train_map[norm(r.get("word"))].append("".join(str(r.get("phonemic", "")).split()))

    splits: dict[str, dict] = {}
    for name, given in (("test", args.test_parquet), ("validation", args.validation_parquet)):
        if given is None and os_env_skip(name):
            continue
        parquet = given or thai.fetch_split(name, args.work_dir / f"thai-g2p-v4-{name}.parquet")
        if sha256_file(parquet) != thai.split_sha256(name):
            raise SystemExit(f"{name} parquet sha256 mismatch")
        rows = thai.read_split(parquet)
        hits = exact_targets = 0
        cers: list[float] = []
        for row in rows:
            key = norm(row.word)
            if key in train_map:
                hits += 1
                gold = row.gold
                variants = train_map[key]
                best = min(lev(p, gold) / max(1, len(gold)) for p in variants)
                cers.append(best)
                exact_targets += int(any(p == gold for p in variants))
        splits[name] = {
            "rows": len(rows),
            "words_in_v1_train": hits,
            "words_in_v1_train_pct": round(hits / max(1, len(rows)) * 100, 2),
            "identical_target_rows": exact_targets,
            "identical_target_pct_of_overlap": round(exact_targets / max(1, hits) * 100, 1),
            "convention_cer_mean_on_overlap": round(sum(cers) / max(1, len(cers)), 4),
        }

    result = {
        "run": "tha-b9-g2p-v4-overlap",
        "inputs": {
            "dataset_repo": thai.DATASET_REPO,
            "dataset_revision": thai.DATASET_REVISION,
            "dataset_license": thai.DATASET_LICENSE,
            "v1_train_sha256": V1_TRAIN_SHA256,
            "v1_train_rows": V1_TRAIN_ROWS,
            "test_sha256": thai.split_sha256("test"),
            "validation_sha256": thai.split_sha256("validation"),
        },
        "overlap": splits,
        "note": (
            "Counts only; no corpus text. The two gold pipelines differ in notation: "
            "v1 gold is pythainlp thaig2p model output over the ORST wordlist; the "
            "thai-g2p-v4 target is Wiktionary th-pron IPA."
        ),
        "wall_s": round(time.time() - t0, 1),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("THA_B9_OVERLAP " + json.dumps(result, ensure_ascii=False), flush=True)
    return 0


def os_env_skip(name: str) -> bool:
    import os

    return os.environ.get("OVERLAP_SKIP_" + name.upper(), "") == "1"


if __name__ == "__main__":
    raise SystemExit(main())
