"""WO70 B9: PyThaiNLP thai-g2p-v4 vs our Thai G2P training split overlap audit.

Counts-only contamination and convention audit for the `tha-phonemic-1.0`
rows on `pythainlp/thai-g2p-v4-dataset` (CC0-1.0, revision a85c204f).
The shipped artifact (`run-080-thai-lex-v6a`) trained on the v5 lexicon
split `run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl` (92,669
rows; sha256 0083788a...). The original WO70 B9 audit (PR #609) ran
against the v1 split `run-080-thai-lexicon/tha-phonemic-train.jsonl`
(28,644 rows; sha256 68a79971...) under the mistaken assumption that it
was the training corpus; 27,621 of its 28,644 words are contained in v5.
This script accepts either pinned training split (auto-detected by
sha256) and counts how many dataset words appear in it and, among them,
how often our training gold (whitespace tokens joined) equals the
dataset's Wiktionary-derived IPA (slash-stripped) — i.e. how much of
the overlap is memorization of identical targets vs. two pipelines'
differing notations. No corpus text is printed or written.

Usage (HF Job with the isx-training bucket mounted at /ckpt):
  python3 tools/tha_b9_overlap_audit.py \\
      --train-jsonl /ckpt/run-080-thai-lexicon-v5/tha-phonemic-v5-train.jsonl \\
      --out /ckpt/wo70-b9-thai-g2p-v4/disjoint-subset/overlap-audit-v5.json
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

import harness.thai_g2p_v4 as thai  # noqa: E402

V1_TRAIN_SHA256 = "68a799711aa0d4ca8e3d1796cdcaf1b8599c82f0b7390d7d5ea3f53442c39c7d"
V1_TRAIN_ROWS = 28644
V5_TRAIN_SHA256 = "0083788af3a7a934996cf365ed0da6cb0141fb2c41613523f5a756553d3430d8"
V5_TRAIN_ROWS = 92669

# Pinned training corpora, auto-detected by file sha256.
TRAIN_CORPORA = {
    "v1": {"sha256": V1_TRAIN_SHA256, "rows": V1_TRAIN_ROWS},
    "v5": {"sha256": V5_TRAIN_SHA256, "rows": V5_TRAIN_ROWS},
}

NOTE = (
    "Counts only; no corpus text. The two gold pipelines differ in notation: "
    "our lexicon gold is pythainlp thaig2p model output; the thai-g2p-v4 "
    "target is Wiktionary th-pron IPA."
)


def norm(text: str | None) -> str:
    """Row-key normalization (NFC, whitespace-collapsed, trimmed)."""
    return thai.normalize_word(text)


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


def detect_train_corpus(sha256: str) -> dict:
    """Return the pinned corpus metadata for `sha256` (v1 or v5)."""
    for name, spec in TRAIN_CORPORA.items():
        if sha256 == spec["sha256"]:
            return {"name": name, "sha256": sha256, "rows": spec["rows"]}
    raise ValueError("tha training split sha256 is neither pinned v1 nor v5")


def load_train_map(train_path: Path) -> tuple[dict[str, list[str]], dict]:
    """Read a pinned training split into (normalized word -> joined golds, corpus info)."""
    corpus = detect_train_corpus(sha256_file(train_path))
    rows = [
        json.loads(line)
        for line in train_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if len(rows) != corpus["rows"]:
        raise ValueError(f"{corpus['name']} train rows {len(rows)} != {corpus['rows']}")
    train_map: dict[str, list[str]] = collections.defaultdict(list)
    for row in rows:
        key = norm(row.get("word"))
        if key:
            train_map[key].append("".join(str(row.get("phonemic", "")).split()))
    return train_map, corpus


def audit_split(rows: list[thai.ThaiG2PRow], train_map: dict[str, list[str]]) -> dict:
    """Overlap count + convention agreement for one eval split."""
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
    return {
        "rows": len(rows),
        "words_in_train": hits,
        "words_in_train_pct": round(hits / max(1, len(rows)) * 100, 2),
        "identical_target_rows": exact_targets,
        "identical_target_pct_of_overlap": round(exact_targets / max(1, hits) * 100, 1),
        "convention_cer_mean_on_overlap": round(sum(cers) / max(1, len(cers)), 4),
    }


def audit(
    train_path: Path,
    split_parquets: dict[str, Path | None],
    work_dir: Path,
) -> dict:
    """Run the counts-only overlap audit for the given split parquet files."""
    t0 = time.time()
    train_map, corpus = load_train_map(train_path)
    splits: dict[str, dict] = {}
    for name, given in split_parquets.items():
        parquet = given or thai.fetch_split(name, work_dir / f"thai-g2p-v4-{name}.parquet")
        if sha256_file(parquet) != thai.split_sha256(name):
            raise ValueError(f"{name} parquet sha256 mismatch")
        splits[name] = audit_split(thai.read_split(parquet), train_map)
    return {
        "run": "tha-b9-g2p-v4-overlap",
        "inputs": {
            "dataset_repo": thai.DATASET_REPO,
            "dataset_revision": thai.DATASET_REVISION,
            "dataset_license": thai.DATASET_LICENSE,
            "train_corpus": corpus["name"],
            "train_sha256": corpus["sha256"],
            "train_rows": corpus["rows"],
            "test_sha256": thai.split_sha256("test"),
            "validation_sha256": thai.split_sha256("validation"),
        },
        "overlap": splits,
        "note": NOTE,
        "wall_s": round(time.time() - t0, 1),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-jsonl", type=Path, required=True)
    parser.add_argument("--test-parquet", type=Path, default=None)
    parser.add_argument("--validation-parquet", type=Path, default=None)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, default=Path("/tmp/tha-b9-overlap-work"))
    args = parser.parse_args()

    args.work_dir.mkdir(parents=True, exist_ok=True)
    split_parquets: dict[str, Path | None] = {}
    for name, given in (("test", args.test_parquet), ("validation", args.validation_parquet)):
        if given is not None or not os_env_skip(name):
            split_parquets[name] = given
    try:
        result = audit(args.train_jsonl, split_parquets, args.work_dir)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("THA_B9_OVERLAP " + json.dumps(result, ensure_ascii=False), flush=True)
    return 0


def os_env_skip(name: str) -> bool:
    import os

    return os.environ.get("OVERLAP_SKIP_" + name.upper(), "") == "1"


if __name__ == "__main__":
    raise SystemExit(main())
