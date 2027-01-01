#!/usr/bin/env python3
"""HomoRich seed-42 disjoint test-subset builder (issue #621).

Evaluation-integrity follow-up to the portfolio overlap audit (issue #612):
the 10,576-row test split of the seed-42 507,688 / 10,576 / 10,576 split
of MahtaFetrat/HomoRich-G2P-Persian is the own-split test set behind
`fas-phonemic-1.0`'s CER 1.6% row (10,576 rows, full-split CER 0.0148 in
run-057). The portfolio audit found 2,252 / 10,576 test rows (21.29%)
share their normalized grapheme with the reproduced train split, and
8,261 test rows are overlap-free (no exact grapheme hit and no 40-char
stride-20 window hit).

This script reproduces the split deterministically from the pinned
parquet with the same recipe as `tools/fas_b9_overlap_audit.py`
(convert_homorich.py: whitespace-clean, drop rows with <2-byte grapheme
or phoneme, drop >512-byte rows, `random.Random(42).shuffle`, 2% val /
2% test), verifies the reproduced files against the audit's pinned
sha256 values (`homorich-test.jsonl` and the train file), counts the
overlap, and writes:

  homorich-test.jsonl               full 10,576-row test split in the
                                    audit's row shape ({"src","tgt"},
                                    sha256 baa21171...)
  homorich-test-disjoint.jsonl      grapheme-disjoint subset: normalized
                                    grapheme absent from the train split
                                    (8,324 rows; `i` is the test index)
  homorich-test-overlapfree.jsonl   overlap-free subset: grapheme-disjoint
                                    AND no 40-char stride-20 window hit
                                    (8,261 rows = audit overlap_free_rows)
  manifest.json                     counts-only manifest (rows, rates,
                                    sha256; no corpus text)
  SHA256SUMS.txt

The parenthetical in issue #621 expects 8,261 rows for the grapheme-disjoint
subset; 8,261 is the audit's `overlap_free_rows` (exact- and window-free),
while grapheme-disjoint alone is 8,324 rows (2,252 exact hits). Both
subsets are pinned and both are scored by `eval_persian_disjoint.py`.

Prints counts and sha256 only — never corpus text.

Usage (HF Job, bucket mounted at /ckpt):
  python /ckpt/fas-homorich-evaldisjoint/build_persian_disjoint_split.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import time
import unicodedata
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_ROOT = Path("/ckpt")
DEFAULT_DIRNAME = "fas-homorich-evaldisjoint"
DEFAULT_WORK = Path("/tmp/fas-homorich-work")

HOMORICH_REPO = "https://huggingface.co/datasets/MahtaFetrat/HomoRich-G2P-Persian"
HOMORICH_REVISION = "21b189a76c15e9a899e9606c6a909d30e9dc4596"
HOMORICH_PARQUET_URL = (
    f"{HOMORICH_REPO}/resolve/{HOMORICH_REVISION}/data/train-01.parquet"
)
HOMORICH_PARQUET_SHA256 = (
    "6003df3dcd5d325b287d6b95f1cffc0f24cc35f2e35eff02f2e3b5c64ad24e74"
)
HOMORICH_PARQUET_BYTES = 65974041
HOMORICH_ROWS = 528875

SPLIT_SEED = 42
VAL_FRAC = 0.02
TEST_FRAC = 0.02
SPLIT_ROW_COUNTS = {"val": 10576, "test": 10576, "train": 507688}

WINDOW_CHARS = 40
WINDOW_STRIDE = 20

# Pinned by the portfolio overlap audit (audit.json pair
# `fas-homorich-test-vs-train`, sha256 463c8f53...): sha256 and byte sizes
# of the reproduced test/train JSONL files, and the overlap counts.
AUDIT_JSON_SHA256 = (
    "463c8f53148f8f94a692265f8ae0de2548b8612603dbb649643561bda4dfeb89"
)
AUDIT_PAIR = "fas-homorich-test-vs-train"
TEST_SHA256 = "baa211713f3723005a0d003c91b9d5416f47b8bf147512942dfda5e56f621043"
TEST_BYTES = 1618424
TRAIN_SHA256 = "6694b72e15d742e76dbb7b1a12c5f4c3b299d9faed9aae1e7587bc64c3f55043"
TRAIN_BYTES = 77754162

TEST_FILE = "homorich-test.jsonl"
DISJOINT_FILE = "homorich-test-disjoint.jsonl"
OVERLAPFREE_FILE = "homorich-test-overlapfree.jsonl"

EXPECTED = {
    "test_sha256": TEST_SHA256,
    "test_bytes": TEST_BYTES,
    "test_rows": 10576,
    "train_sha256": TRAIN_SHA256,
    "train_bytes": TRAIN_BYTES,
    "train_rows": 507688,
    "pairs_after_filter": 528840,
    "test_unique_graphemes": 10441,
    "test_rows_with_duplicate_grapheme": 135,
    "exact_hit_rows": 2252,
    "exact_hit_unique_graphemes": 2120,
    "window_hit_rows": 699,
    "window_hit_windows": 927,
    "window_only_rows": 63,
    "overlap_union_rows": 2315,
    "grapheme_disjoint_rows": 8324,
    "overlap_free_rows": 8261,
}

_NONLETTER_RE = re.compile(r"[\W\d_]+", re.UNICODE)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def norm(text: str | None) -> str:
    """NFC + whitespace-normalized grapheme (overlap audit row key)."""
    if text is None:
        return ""
    return " ".join(unicodedata.normalize("NFC", text).split())


def letter_stream(text: str | None) -> str:
    """Audit letter stream: NFC, non-letter/non-digit runs -> single space."""
    if text is None:
        return ""
    s = unicodedata.normalize("NFC", text)
    return " ".join(_NONLETTER_RE.sub(" ", s).split())


def clean(text: str | None) -> str:
    """convert_homorich.py `clean`: `" ".join(s.strip().split())`."""
    if text is None:
        return ""
    return " ".join(text.strip().split())


def windows(text: str | None, size: int = WINDOW_CHARS,
            stride: int = WINDOW_STRIDE) -> set[str]:
    """40-char stride-20 windows over the audit's normalized letter stream."""
    s = letter_stream(text)
    return {s[i:i + size] for i in range(0, max(0, len(s) - size + 1), stride)}


def fetch_parquet(dest: Path, url: str = HOMORICH_PARQUET_URL,
                  expected_sha256: str = HOMORICH_PARQUET_SHA256) -> Path:
    if dest.exists() and sha256_file(dest) == expected_sha256:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(url) as response, dest.open("wb") as fh:
        while chunk := response.read(1 << 20):
            fh.write(chunk)
    got = sha256_file(dest)
    if got != expected_sha256:
        raise SystemExit(f"HomoRich parquet sha256 mismatch: {got}")
    return dest


def homorich_pairs(graphemes: list, phonemes: list) -> list[dict[str, str]]:
    """Reproduce the convert_homorich.py row filter (same as the audit)."""
    pairs: list[dict[str, str]] = []
    for g_raw, p_raw in zip(graphemes, phonemes, strict=True):
        g = clean(g_raw)
        p = clean(p_raw)
        if not g or not p or len(g) < 2 or len(p) < 2:
            continue
        if len(g.encode("utf-8")) > 512 or len(p.encode("utf-8")) > 512:
            continue
        pairs.append({"src": g, "tgt": p})
    return pairs


def split_homorich(pairs: list[dict[str, str]], seed: int = SPLIT_SEED,
                   val_frac: float = VAL_FRAC,
                   test_frac: float = TEST_FRAC) -> dict[str, list[dict[str, str]]]:
    """Deterministic seed-42 shuffle then 2% val / 2% test / 96% train."""
    shuffled = list(pairs)
    random.Random(seed).shuffle(shuffled)
    n_val = int(len(shuffled) * val_frac)
    n_test = int(len(shuffled) * test_frac)
    return {
        "val": shuffled[:n_val],
        "test": shuffled[n_val:n_val + n_test],
        "train": shuffled[n_val + n_test:],
    }


def load_homorich_split(parquet: Path) -> tuple[dict[str, list[dict[str, str]]], int]:
    """Read the pinned parquet and reproduce the seed-42 split."""
    if sha256_file(parquet) != HOMORICH_PARQUET_SHA256:
        raise SystemExit("HomoRich parquet sha256 mismatch")
    if parquet.stat().st_size != HOMORICH_PARQUET_BYTES:
        raise SystemExit(
            f"HomoRich parquet size {parquet.stat().st_size} != {HOMORICH_PARQUET_BYTES}"
        )
    import pyarrow.parquet as pq

    table = pq.read_table(parquet)
    if table.num_rows != HOMORICH_ROWS:
        raise SystemExit(f"HomoRich rows {table.num_rows} != {HOMORICH_ROWS}")
    graphemes = table.column("Grapheme").to_pylist()
    phonemes = table.column("Phoneme").to_pylist()
    pairs = homorich_pairs(graphemes, phonemes)
    split = split_homorich(pairs)
    sizes = {name: len(rows) for name, rows in split.items()}
    if sizes != SPLIT_ROW_COUNTS:
        raise SystemExit(
            f"HomoRich split reproduce failed: {sizes} != {SPLIT_ROW_COUNTS}"
        )
    return split, len(pairs)


def _row_line(row: dict) -> bytes:
    return (json.dumps(row, ensure_ascii=False) + "\n").encode("utf-8")


def subset_rows(test_rows: list[dict], indices) -> list[dict]:
    """Test rows in test order, carrying their original test index `i`."""
    return [
        {"i": i, "src": test_rows[i]["src"], "tgt": test_rows[i]["tgt"]}
        for i in sorted(indices)
    ]


def hash_rows(rows: list[dict]) -> dict:
    """sha256/bytes/rows of the JSONL serialization (nothing written)."""
    digest = hashlib.sha256()
    size = 0
    for row in rows:
        line = _row_line(row)
        digest.update(line)
        size += len(line)
    return {"sha256": digest.hexdigest(), "bytes": size, "rows": len(rows)}


def write_rows(path: Path, rows: list[dict]) -> dict:
    path.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    size = 0
    with path.open("wb") as fh:
        for row in rows:
            line = _row_line(row)
            fh.write(line)
            digest.update(line)
            size += len(line)
    return {"file": path.name, "sha256": digest.hexdigest(), "bytes": size,
            "rows": len(rows)}


def classify_overlap(test_rows: list[dict], train_rows: list[dict]) -> dict:
    """Exact-grapheme and 40-char-window overlap of test rows vs train rows.

    Returns counts plus index sets (test-row indices):
      exact_hits          normalized grapheme present in train
      window_hits         >=1 40-char stride-20 window present in train
      window_only         window hit but not exact
      grapheme_disjoint   complement of exact_hits
      overlap_free        complement of (exact_hits | window_hits)
    """
    train_keys = {norm(r["src"]) for r in train_rows}
    train_windows: set[str] = set()
    for row in train_rows:
        train_windows |= windows(row["src"])

    exact: set[int] = set()
    win: set[int] = set()
    eval_windows: set[str] = set()
    for idx, row in enumerate(test_rows):
        key = norm(row["src"])
        if key in train_keys:
            exact.add(idx)
        row_windows = windows(row["src"])
        eval_windows |= row_windows
        if row_windows & train_windows:
            win.add(idx)
    hit_windows = len(eval_windows & train_windows)

    all_idx = set(range(len(test_rows)))
    window_only = win - exact
    union = exact | win
    disjoint = all_idx - exact
    overlap_free = all_idx - union

    keys = [norm(r["src"]) for r in test_rows]
    unique_keys = set(keys)

    counts = {
        "test_rows": len(test_rows),
        "test_unique_graphemes": len(unique_keys),
        "test_rows_with_duplicate_grapheme": len(test_rows) - len(unique_keys),
        "exact_hit_rows": len(exact),
        "exact_hit_rate": round(len(exact) / max(1, len(test_rows)), 6),
        "exact_hit_unique_graphemes": len(unique_keys & train_keys),
        "grapheme_disjoint_rows": len(disjoint),
        "grapheme_disjoint_rate": round(len(disjoint) / max(1, len(test_rows)), 6),
        "window_hit_rows": len(win),
        "window_hit_rate": round(len(win) / max(1, len(test_rows)), 6),
        "window_hit_windows": hit_windows,
        "window_only_rows": len(window_only),
        "overlap_union_rows": len(union),
        "overlap_free_rows": len(overlap_free),
        "overlap_free_rate": round(len(overlap_free) / max(1, len(test_rows)), 6),
    }
    return {
        "counts": counts,
        "sets": {
            "exact_hits": exact,
            "window_hits": win,
            "window_only": window_only,
            "grapheme_disjoint": disjoint,
            "overlap_free": overlap_free,
        },
    }


def check_expected(result: dict, expected: dict) -> None:
    """Abort before writing when any pinned count or sha differs."""
    for key, value in expected.items():
        got = result.get(key)
        if got != value:
            raise SystemExit(f"expected {key}={value}, got {got}")


def build_from_split(split: dict[str, list[dict[str, str]]],
                     out_dir: Path, *, pairs_after_filter: int,
                     expected: dict | None = None,
                     generator: str = "scripts/build_persian_disjoint_split.py",
                     generator_sha256: str | None = None,
                     created_utc: str | None = None,
                     wall_s: float | None = None) -> dict:
    """Verify, classify, and write the split files and counts-only manifest."""
    expected = dict(EXPECTED if expected is None else expected)
    test_rows = split["test"]
    train_rows = split["train"]
    val_rows = split["val"]

    test_hash = hash_rows(test_rows)
    train_hash = hash_rows(train_rows)
    result = {
        "test_sha256": test_hash["sha256"],
        "test_bytes": test_hash["bytes"],
        "test_rows": len(test_rows),
        "train_sha256": train_hash["sha256"],
        "train_bytes": train_hash["bytes"],
        "train_rows": len(train_rows),
        "pairs_after_filter": pairs_after_filter,
    }
    overlap = classify_overlap(test_rows, train_rows)
    result.update(overlap["counts"])
    check_expected(result, expected)

    out_dir.mkdir(parents=True, exist_ok=True)
    test_meta = write_rows(out_dir / TEST_FILE, test_rows)
    if (test_meta["sha256"] != test_hash["sha256"]
            or test_meta["bytes"] != test_hash["bytes"]):
        raise SystemExit("test file write mismatch")
    disjoint_rows = subset_rows(test_rows, overlap["sets"]["grapheme_disjoint"])
    overlapfree_rows = subset_rows(test_rows, overlap["sets"]["overlap_free"])
    disjoint_meta = write_rows(out_dir / DISJOINT_FILE, disjoint_rows)
    overlapfree_meta = write_rows(out_dir / OVERLAPFREE_FILE, overlapfree_rows)
    if disjoint_meta["sha256"] != hash_rows(disjoint_rows)["sha256"]:
        raise SystemExit("disjoint subset write mismatch")
    if overlapfree_meta["sha256"] != hash_rows(overlapfree_rows)["sha256"]:
        raise SystemExit("overlap-free subset write mismatch")

    counts = overlap["counts"]
    audit_rows = {
        "pair": AUDIT_PAIR,
        "audit_json_sha256": AUDIT_JSON_SHA256,
        "exact_row_hits": {"audit": 2252, "reproduced": counts["exact_hit_rows"]},
        "window_rows_hit": {"audit": 699, "reproduced": counts["window_hit_rows"]},
        "overlap_free_rows": {"audit": 8261, "reproduced": counts["overlap_free_rows"]},
        "grapheme_disjoint_rows": counts["grapheme_disjoint_rows"],
        "match": (
            counts["exact_hit_rows"] == 2252
            and counts["window_hit_rows"] == 699
            and counts["overlap_free_rows"] == 8261
        ),
    }
    if expected.get("test_sha256") == TEST_SHA256 and not audit_rows["match"]:
        raise SystemExit("reproduced overlap does not match audit pair counts")

    manifest = {
        "run": DEFAULT_DIRNAME,
        "issue": "interscript/interscript-models#621",
        "split_id": "homorich-seed42-507688-10576-10576",
        "purpose": (
            "Evaluation-integrity split: HomoRich seed-42 test rows outside "
            "the reproduced train split on the visible grapheme side "
            "(portfolio overlap audit #612 follow-up)."
        ),
        "corpus_text_logged": False,
        "definition": {
            "row_key": "NFC + whitespace-normalized exact grapheme equality",
            "grapheme_disjoint": (
                "test rows whose normalized grapheme is absent from the "
                "reproduced seed-42 train split (expected 8,324 = 10,576 - "
                "2,252 exact hits)"
            ),
            "overlap_free": (
                "grapheme-disjoint test rows with no 40-char stride-20 "
                "window hit in the train split (8,261 = audit overlap_free_rows; "
                "the issue #621 expected count)"
            ),
            "window_rule": (
                "40-char windows at stride 20 over the normalized letter stream "
                "(NFC; non-letter/non-digit runs -> single space; whitespace "
                "collapsed); strings shorter than 40 chars have no windows"
            ),
            "side": "visible input side only (grapheme), same rules as the portfolio overlap audit",
        },
        "sources": {
            "homorich": {
                "repo": HOMORICH_REPO,
                "revision": HOMORICH_REVISION,
                "file": "data/train-01.parquet",
                "sha256": HOMORICH_PARQUET_SHA256,
                "bytes": HOMORICH_PARQUET_BYTES,
                "rows": HOMORICH_ROWS,
            },
            "split": {
                "recipe": (
                    "convert_homorich.py: whitespace-clean, drop rows with <2-byte "
                    "grapheme or phoneme, drop >512-byte rows, random.Random(42).shuffle, "
                    "2% val / 2% test / 96% train (same as tools/fas_b9_overlap_audit.py)"
                ),
                "seed": SPLIT_SEED,
                "val_frac": VAL_FRAC,
                "test_frac": TEST_FRAC,
                "pairs_after_filter": pairs_after_filter,
                "sizes": {
                    "val": len(val_rows),
                    "test": len(test_rows),
                    "train": len(train_rows),
                },
            },
        },
        "files": {
            "test": test_meta,
            "train": {
                "row_shape": "{\"src\",\"tgt\"}",
                "rows": len(train_rows),
                "sha256": train_hash["sha256"],
                "bytes": train_hash["bytes"],
                "written_to_bucket": False,
                "pinned_by": "audit.json train record (pair fas-homorich-test-vs-train)",
            },
            "subsets": {
                "grapheme_disjoint": {
                    "file": disjoint_meta["file"],
                    "rows": disjoint_meta["rows"],
                    "sha256": disjoint_meta["sha256"],
                    "bytes": disjoint_meta["bytes"],
                    "row_shape": "{\"i\",\"src\",\"tgt\"} (i = test-row index)",
                },
                "overlap_free": {
                    "file": overlapfree_meta["file"],
                    "rows": overlapfree_meta["rows"],
                    "sha256": overlapfree_meta["sha256"],
                    "bytes": overlapfree_meta["bytes"],
                    "row_shape": "{\"i\",\"src\",\"tgt\"} (i = test-row index)",
                },
            },
        },
        "counts": counts,
        "audit_cross_check": audit_rows,
        "provenance": {
            "generator": generator,
            "generator_sha256": generator_sha256,
            "created_utc": created_utc
            or datetime.now(timezone.utc).isoformat(),
            "wall_s": round(wall_s, 1) if wall_s is not None else None,
        },
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    sums = [
        f"{test_meta['sha256']}  {TEST_FILE}",
        f"{disjoint_meta['sha256']}  {DISJOINT_FILE}",
        f"{overlapfree_meta['sha256']}  {OVERLAPFREE_FILE}",
        f"{sha256_file(out_dir / 'manifest.json')}  manifest.json",
    ]
    (out_dir / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--data-dir", default=DEFAULT_DIRNAME)
    parser.add_argument("--parquet", type=Path, default=None)
    parser.add_argument("--work-dir", type=Path, default=DEFAULT_WORK)
    args = parser.parse_args()

    t0 = time.time()
    out_dir = args.root / args.data_dir
    work = args.work_dir
    work.mkdir(parents=True, exist_ok=True)
    parquet = args.parquet or fetch_parquet(work / "train-01.parquet")
    split, pairs_after_filter = load_homorich_split(parquet)
    manifest = build_from_split(
        split, out_dir,
        pairs_after_filter=pairs_after_filter,
        generator="scripts/build_persian_disjoint_split.py",
        generator_sha256=sha256_file(Path(__file__).resolve()),
        wall_s=time.time() - t0,
    )
    counts = manifest["counts"]
    print(json.dumps({
        "manifest": str(out_dir / "manifest.json"),
        "test_sha256": manifest["files"]["test"]["sha256"],
        "grapheme_disjoint": manifest["files"]["subsets"]["grapheme_disjoint"],
        "overlap_free": manifest["files"]["subsets"]["overlap_free"],
        "counts": counts,
        "audit_match": manifest["audit_cross_check"]["match"],
        "wall_s": manifest["provenance"]["wall_s"],
    }, indent=1), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
