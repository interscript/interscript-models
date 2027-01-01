"""WO70 B9: SentenceBench vs HomoRich (Persian G2P training set) overlap audit.

Counts-only contamination audit for the `fas-phonemic-1.0` SentenceBench
row. The shipped artifact was trained on a seed-42 random split of
MahtaFetrat/HomoRich-G2P-Persian (`data/train-01.parquet`, revision
21b189a76c15e9a899e9606c6a909d30e9dc4596, CC0-1.0; the split recipe is
rababa-farsi scripts/convert_homorich.py: whitespace-clean, drop
len<2-byte-limit rows, `random.Random(42).shuffle`, 2% val / 2% test).
This script reproduces that split deterministically from the pinned
parquet and counts how many of the 400 pinned SentenceBench sentences
(appeared in the model's train split, val, test), split by benchmark
subset, with the phoneme-level agreement of the overlapping rows.

The published Homo-GE2PE recommendation is to train on the *entire*
HomoRich dataset and evaluate on SentenceBench
(arXiv 2505.12973, Dataset Documentation: "We recommend using the entire
dataset for training while evaluating performance on the dedicated
SentenceBench test set"); the same corpus therefore also overlaps the
published reference model's training data. This audit reports the
counts for the shipped artifact's split only — no corpus text is
printed or written.

Also reports 40-character normalized-grapheme windows (stride 20, the
WO92 decontamination rule) shared between SentenceBench graphemes and
the train split.

Usage (HF Job or local):
  python3 tools/fas_b9_overlap_audit.py --out /ckpt/wo70-b9-persian-sentencebench/overlap-audit.json
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import json
import random
import re
import statistics
import sys
import time
import unicodedata
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

import harness.sentencebench as sb  # noqa: E402

HOMORICH_REPO = "https://huggingface.co/datasets/MahtaFetrat/HomoRich-G2P-Persian"
HOMORICH_REVISION = "21b189a76c15e9a899e9606c6a909d30e9dc4596"
HOMORICH_PARQUET_URL = f"{HOMORICH_REPO}/resolve/{HOMORICH_REVISION}/data/train-01.parquet"
HOMORICH_PARQUET_SHA256 = "6003df3dcd5d325b287d6b95f1cffc0f24cc35f2e35eff02f2e3b5c64ad24e74"
HOMORICH_PARQUET_BYTES = 65974041
HOMORICH_ROWS = 528875
SPLIT_ROW_COUNTS = {"train": 507688, "val": 10576, "test": 10576}
SPLIT_SEED = 42
VAL_FRAC = 0.02
TEST_FRAC = 0.02

_WS = re.compile(r"\s+")


def norm(text: str | None) -> str:
    if text is None:
        return ""
    return _WS.sub(" ", unicodedata.normalize("NFC", text)).strip()


def clean(text: str) -> str:
    """convert_homorich.py `clean`: `" ".join(s.strip().split())`."""
    return " ".join(text.strip().split())


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch_parquet(dest: Path) -> Path:
    if dest.exists() and sha256_file(dest) == HOMORICH_PARQUET_SHA256:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(HOMORICH_PARQUET_URL) as response, dest.open("wb") as fh:
        while chunk := response.read(1 << 20):
            fh.write(chunk)
    got = sha256_file(dest)
    if got != HOMORICH_PARQUET_SHA256:
        raise ValueError(f"homorich parquet sha256 mismatch: {got}")
    return dest


def lev(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def windows(text: str, size: int = 40, stride: int = 20) -> set[str]:
    s = norm(text)
    return {s[i : i + size] for i in range(0, max(0, len(s) - size + 1), stride)}


def load_homorich(parquet: Path) -> tuple[dict[str, list[str]], list[dict[str, str]]]:
    """Read the pinned HomoRich parquet.

    Returns (full grapheme -> phoneme variants, split-eligible src/tgt pairs).
    """
    import pyarrow.parquet as pq

    table = pq.read_table(parquet)
    graphemes = table.column("Grapheme").to_pylist()
    phonemes = table.column("Phoneme").to_pylist()
    if table.num_rows != HOMORICH_ROWS:
        raise SystemExit(f"HomoRich rows {table.num_rows} != {HOMORICH_ROWS}")
    full: dict[str, list[str]] = collections.defaultdict(list)
    pairs: list[dict[str, str]] = []
    for g_raw, p_raw in zip(graphemes, phonemes, strict=True):
        g = clean(g_raw) if g_raw else ""
        p = clean(p_raw) if p_raw else ""
        full[norm(g)].append(norm(p))
        if not g or not p or len(g) < 2 or len(p) < 2:
            continue
        if len(g.encode("utf-8")) > 512 or len(p.encode("utf-8")) > 512:
            continue
        pairs.append({"src": g, "tgt": p})
    return full, pairs


def reproduce_split(
    pairs: list[dict[str, str]],
) -> dict[str, list[dict[str, str]]]:
    """The convert_homorich.py seed-42 split: shuffle, 2% val, 2% test, rest train."""
    rng = random.Random(SPLIT_SEED)
    rng.shuffle(pairs)
    n_val = int(len(pairs) * VAL_FRAC)
    n_test = int(len(pairs) * TEST_FRAC)
    val = pairs[:n_val]
    test = pairs[n_val : n_val + n_test]
    train = pairs[n_val + n_test :]
    split = {"train": train, "val": val, "test": test}
    split_sizes = {k: len(v) for k, v in split.items()}
    if split_sizes != SPLIT_ROW_COUNTS:
        raise SystemExit(f"split reproduce failed: {split_sizes} != {SPLIT_ROW_COUNTS}")
    return split


def split_map(rows: list[dict[str, str]]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = collections.defaultdict(list)
    for r in rows:
        out[norm(r["src"])].append(norm(r["tgt"]))
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--homorich-parquet", type=Path, default=None)
    parser.add_argument("--gold", type=Path, default=None)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, default=Path("/tmp/fas-b9-overlap-work"))
    args = parser.parse_args()

    t0 = time.time()
    work = args.work_dir
    work.mkdir(parents=True, exist_ok=True)
    gold_path = args.gold or sb.fetch_gold(work / "SentenceBench.csv")
    if sha256_file(gold_path) != sb.SENTENCEBENCH_CSV_SHA256:
        raise SystemExit("SentenceBench.csv sha256 mismatch")
    sb_rows = sb.read_rows(gold_path)
    sb.verify_rows(sb_rows)
    parquet = args.homorich_parquet or fetch_parquet(work / "train-01.parquet")
    if sha256_file(parquet) != HOMORICH_PARQUET_SHA256:
        raise SystemExit("HomoRich parquet sha256 mismatch")

    full, pairs = load_homorich(parquet)
    split = reproduce_split(pairs)
    split_sizes = {k: len(v) for k, v in split.items()}
    maps = {name: split_map(rows) for name, rows in split.items()}

    def overlap_stats(source: dict[str, list[str]]):
        counts: dict[str, int] = collections.Counter()
        phon: dict[str, list[float]] = collections.defaultdict(list)
        for row in sb_rows:
            g = norm(row.grapheme)
            if g in source:
                counts[row.dataset] += 1
                ref = norm(row.phoneme)
                phon[row.dataset].append(
                    min(lev(c, ref) / max(1, len(ref)) for c in source[g])
                )
        per_subset = {
            sub: {
                "n": len(v),
                "phoneme_cer_mean": round(sum(v) / len(v), 4) if v else None,
                "phoneme_cer_median": round(statistics.median(v), 4) if v else None,
                "phoneme_exact_frac": round(sum(1 for x in v if x == 0) / len(v), 4)
                if v
                else None,
            }
            for sub, v in phon.items()
        }
        return {
            "total": sum(counts.values()),
            "by_subset": {k: counts.get(k, 0) for k in sb.SENTENCEBENCH_SUBSETS},
            "per_subset_phoneme": per_subset,
        }

    # Window overlap: SentenceBench graphemes vs train-split graphemes.
    train_windows: set[str] = set()
    for r in split["train"]:
        train_windows |= windows(r["src"])
    sb_windows: set[str] = set()
    for row in sb_rows:
        sb_windows |= windows(row.grapheme)

    hg_rows = [r for r in sb_rows if r.dataset == "homograph"]
    result = {
        "run": "fas-b9-sentencebench-overlap",
        "inputs": {
            "homorich_repo": HOMORICH_REPO,
            "homorich_revision": HOMORICH_REVISION,
            "homorich_parquet_sha256": HOMORICH_PARQUET_SHA256,
            "homorich_parquet_bytes": HOMORICH_PARQUET_BYTES,
            "homorich_rows": HOMORICH_ROWS,
            "sentencebench_revision": sb.SENTENCEBENCH_REVISION,
            "sentencebench_sha256": sb.SENTENCEBENCH_CSV_SHA256,
            "sentencebench_rows": len(sb_rows),
            "split_recipe": (
                "rababa-farsi scripts/convert_homorich.py: clean whitespace, "
                "drop len<2 or >512 UTF-8 bytes, random.Random(42).shuffle, "
                "2% val / 2% test then train"
            ),
            "split_seed": SPLIT_SEED,
            "split_sizes": split_sizes,
        },
        "overlap": {
            "full_homorich": overlap_stats(full),
            "train": overlap_stats(maps["train"]),
            "val": overlap_stats(maps["val"]),
            "test": overlap_stats(maps["test"]),
        },
        "homograph_subset_in_train": {
            "total": len(hg_rows),
            "hits": sum(1 for r in hg_rows if norm(r.grapheme) in maps["train"]),
        },
        "window_overlap_40_stride_20": {
            "sentencebench_unique_windows": len(sb_windows),
            "train_unique_windows": len(train_windows),
            "intersection": len(sb_windows & train_windows),
        },
        "note": (
            "Counts only; no corpus text. The shipped fas-phonemic-1.0 was trained "
            "on the reproduced train split; the published Homo-GE2PE recipe trains on "
            "the entire HomoRich dataset (arXiv 2505.12973 dataset documentation), so "
            "the published SentenceBench reference row shares the same corpus overlap."
        ),
        "wall_s": round(time.time() - t0, 1),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("FAS_B9_OVERLAP " + json.dumps(result, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
