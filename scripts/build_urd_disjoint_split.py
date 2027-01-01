#!/usr/bin/env python3
"""Skeleton-disjoint Urdu urd-dia evaluation split builder (issue #620).

Evaluation-integrity split: the pinned WO37 Urdu vocalization eval split
`data-diacrit/test.jsonl` (11,940 rows) is not disjoint from
`data-diacrit/train.jsonl` (573,130 rows) on the visible input side —
4,350/11,940 rows (36.43%) are exact normalized-skeleton hits
(portfolio overlap audit #612: pair `urd-diac-test-vs-train`). This
script keeps only the eval rows whose normalized skeleton is ABSENT from
the full training file (7,590 rows; 63.57%) and pins the subset with a
counts-only manifest.

Normalization is imported UNCHANGED from
`scripts/portfolio_overlap_audit.py` (`normalize_row(text, "urd")`):

  * strip the urd mark set U+064B-U+0652 from `src` (U+0654/U+0670 stay);
  * NFC canonical normalization;
  * row key = whitespace-normalized exact string (internal whitespace
    collapsed, trimmed);
  * letter length = length of the letter stream (non-letter runs ->
    single space), used only for the hit-row length histogram.

Filter: keep eval rows whose row key is not in the set of train row keys
over the full `data-diacrit/train.jsonl`. Retained rows are written
byte-identical to the source JSONL line (no field altered), in source
order; the original eval-row indices are recorded separately so existing
per-row evaluation progress files can be subsetted exactly.

Every expected count is asserted before any output is written; prints
counts and sha256 only — never corpus text.

Usage (HF Job, mounts isx-training at /ckpt and
rhtse/jobs-artifacts/rababa-urdu-cc174b96 at /data-rababa):

  python /repo/scripts/build_urd_disjoint_split.py
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import portfolio_overlap_audit as audit  # noqa: E402

DEFAULT_DATA_ROOT = Path("/data-rababa")
DEFAULT_OUT_DIR = Path("/ckpt/urd-dia-evaldisjoint")
SPLIT_ID = "urd-dia-test-skeleton-disjoint-v1"
ISSUE = "interscript/interscript-models#620"

TEST_REL = "data-diacrit/test.jsonl"
TRAIN_REL = "data-diacrit/train.jsonl"
DISJOINT_REL = "urd-dia-test-disjoint.jsonl"
INDICES_REL = "urd-dia-test-disjoint.indices.json"

TEST_SHA256 = "6d822ae70a383e5547ee82e841a65e83fac81ae47ff320999b8e6b101b1790bb"
TRAIN_SHA256 = "95736b0d19e57ada3ce435f28300b8a72a3fec6c761dfce34770ed9549331ee2"

EXPECTED = {
    "test_sha256": TEST_SHA256,
    "train_sha256": TRAIN_SHA256,
    "test_bytes": 760568,
    "train_bytes": 36589714,
    "train_rows": 573130,
    "train_rows_skipped_empty": 0,
    "eval_rows": 11940,
    "eval_rows_skipped_empty": 0,
    "rows_with_empty_tgt": 0,
    "eval_unique_keys": 11825,
    "unique_keys_hit": 4260,
    "rows_with_duplicate_key": 115,
    "hit_rows": 4350,
    "free_rows": 7590,
    "hit_row_letter_len_lt20": 4346,
    "hit_row_letter_len_20_39": 4,
    "hit_row_letter_len_40_79": 0,
    "hit_row_letter_len_ge80": 0,
    "hit_row_letter_len_max": 22,
}

FILTER_TEXT = (
    "keep eval rows whose normalized skeleton key (NFC, urd mark set "
    "U+064B-U+0652 stripped, whitespace-normalized) is absent from the set "
    "of train row keys over the full data-diacrit/train.jsonl; exclude "
    "skeleton-hit rows"
)
NORMALIZATION_TEXT = (
    "portfolio_overlap_audit.normalize_row(text, 'urd'): strip U+064B-U+0652, "
    "NFC, collapse internal whitespace, trim"
)
LINE_TEXT = (
    "retained rows are the source JSONL lines byte-identical (no field "
    "altered), in source order"
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def iter_jsonl_src(path: Path):
    """Yield (raw_line_without_newline, src_text) mirroring audit.iter_rows.

    The JSONL branch of ``portfolio_overlap_audit.iter_rows`` is mirrored
    verbatim: blank lines are skipped, each remaining line must be valid
    JSON (a dict is required), the source field is detected with
    ``_detect_src_from_row`` and a None value is skipped. The raw line is
    carried alongside so retained eval rows can be written byte-identical.
    """
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(
                    f"invalid JSONL in {path.name} at line {exc.lineno}: {exc.msg}"
                ) from None
            if not isinstance(row, dict):
                continue
            field = audit._detect_src_from_row(row)
            if field is None:
                continue
            value = row.get(field)
            if value is None:
                continue
            raw = line[:-1] if line.endswith("\n") else line
            yield raw, str(value)


def _check(expected: dict, key: str, actual) -> None:
    if key in expected and expected[key] != actual:
        raise SystemExit(
            f"{key}: actual {actual!r} != expected {expected[key]!r} — aborting"
        )


def load_train_keys(train_path: Path) -> tuple[set[str], dict]:
    """Return (train row-key set, counts) for the training file."""
    keys: set[str] = set()
    rows = skipped_empty = 0
    for _raw, text in iter_jsonl_src(train_path):
        key, _letter = audit.normalize_row(text, "urd")
        if not key:
            skipped_empty += 1
            continue
        rows += 1
        keys.add(key)
    return keys, {
        "train_rows": rows,
        "train_rows_skipped_empty": skipped_empty,
        "train_unique_keys": len(keys),
    }


def _len_hist(lens: list[int]) -> dict:
    return {
        "lt20": sum(1 for n in lens if n < 20),
        "20_39": sum(1 for n in lens if 20 <= n < 40),
        "40_79": sum(1 for n in lens if 40 <= n < 80),
        "ge80": sum(1 for n in lens if n >= 80),
    }


def build_disjoint(
    test_path: Path,
    train_path: Path,
    out_dir: Path,
    *,
    expected: dict | None = None,
    script_path: Path | None = None,
) -> dict:
    """Build the skeleton-disjoint eval subset and return the manifest."""
    expected = expected or {}
    test_sha = sha256_file(test_path)
    train_sha = sha256_file(train_path)
    _check(expected, "test_sha256", test_sha)
    _check(expected, "train_sha256", train_sha)
    _check(expected, "test_bytes", test_path.stat().st_size)
    _check(expected, "train_bytes", train_path.stat().st_size)

    train_keys, train_counts = load_train_keys(train_path)
    for key, value in train_counts.items():
        _check(expected, key, value)

    raw_lines = test_path.read_text(encoding="utf-8").splitlines()

    disjoint_lines: list[str] = []
    disjoint_indices: list[int] = []
    key_counts: Counter = Counter()
    hit_keys: set[str] = set()
    hit_letter_lens: list[int] = []
    eval_rows = skipped_empty = 0
    rows_with_empty_tgt = 0

    for raw, text in iter_jsonl_src(test_path):
        key, letter = audit.normalize_row(text, "urd")
        if not key:
            skipped_empty += 1
            continue
        idx = eval_rows
        eval_rows += 1
        key_counts[key] += 1
        if key in train_keys:
            hit_keys.add(key)
            hit_letter_lens.append(len(letter))
        else:
            disjoint_lines.append(raw)
            disjoint_indices.append(idx)
        try:
            row = json.loads(raw)
        except json.JSONDecodeError:  # pragma: no cover - parsed above
            row = {}
        tgt = row.get("tgt") if isinstance(row, dict) else None
        if not str(tgt or "").strip():
            rows_with_empty_tgt += 1

    hit_rows = eval_rows - len(disjoint_lines)
    duplicates = eval_rows - len(key_counts)
    hist = _len_hist(hit_letter_lens)
    counts = {
        "eval_rows": eval_rows,
        "eval_rows_skipped_empty": skipped_empty,
        "eval_rows_scanned": skipped_empty + eval_rows,
        "rows_with_empty_tgt": rows_with_empty_tgt,
        "eval_unique_keys": len(key_counts),
        "unique_keys_hit": len(hit_keys),
        "rows_with_duplicate_key": duplicates,
        "hit_rows": hit_rows,
        "free_rows": len(disjoint_lines),
    }
    for key, value in counts.items():
        _check(expected, key, value)
    _check(expected, "hit_row_letter_len_lt20", hist["lt20"])
    _check(expected, "hit_row_letter_len_20_39", hist["20_39"])
    _check(expected, "hit_row_letter_len_40_79", hist["40_79"])
    _check(expected, "hit_row_letter_len_ge80", hist["ge80"])
    _check(expected, "hit_row_letter_len_max", max(hit_letter_lens, default=0))

    # Every retained row must be absent from train; every hit row present.
    free_key_set = {key for key in key_counts if key not in train_keys}
    if len(free_key_set) == 0 and disjoint_lines:
        raise SystemExit("internal error: free rows but no free keys")
    if disjoint_lines:
        for line in disjoint_lines:
            row = json.loads(line)
            key, _ = audit.normalize_row(str(row.get(audit._detect_src_from_row(row))),
                                         "urd")
            if key in train_keys:
                raise SystemExit("internal error: retained row is a train hit")
    if len(disjoint_indices) != len(set(disjoint_indices)):
        raise SystemExit("internal error: duplicate retained indices")
    if disjoint_indices != sorted(disjoint_indices):
        raise SystemExit("internal error: retained indices not in source order")

    disjoint_text = "".join(line + "\n" for line in disjoint_lines)
    disjoint_sha = sha256_bytes(disjoint_text.encode("utf-8"))
    disjoint_bytes = len(disjoint_text.encode("utf-8"))

    indices_obj = {
        "split_id": SPLIT_ID,
        "source": TEST_REL,
        "source_sha256": test_sha,
        "source_rows": eval_rows,
        "rows": len(disjoint_indices),
        "indices": disjoint_indices,
    }
    indices_text = json.dumps(indices_obj, indent=2, sort_keys=True) + "\n"
    indices_sha = sha256_bytes(indices_text.encode("utf-8"))

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / DISJOINT_REL).write_text(disjoint_text, encoding="utf-8")
    (out_dir / INDICES_REL).write_text(indices_text, encoding="utf-8")

    manifest = {
        "split_id": SPLIT_ID,
        "issue": ISSUE,
        "purpose": (
            "Evaluation-integrity split: urd-dia held-out eval rows whose "
            "normalized skeleton is absent from the full training file "
            "(portfolio overlap audit #612, pair urd-diac-test-vs-train)."
        ),
        "filter": FILTER_TEXT,
        "normalization": NORMALIZATION_TEXT,
        "line_preservation": LINE_TEXT,
        "corpus_text_logged": False,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "sources": {
            "eval": {
                "file": TEST_REL,
                "sha256": test_sha,
                "bytes": test_path.stat().st_size,
                "raw_lines": len(raw_lines),
                "rows": eval_rows,
            },
            "train": {
                "file": TRAIN_REL,
                "sha256": train_sha,
                "bytes": train_path.stat().st_size,
                **train_counts,
            },
        },
        "counts": {
            **counts,
            "hit_row_letter_len": hist,
            "hit_row_letter_len_max": max(hit_letter_lens, default=0),
            "hit_rate": round(hit_rows / max(eval_rows, 1), 6),
            "free_rate": round(len(disjoint_lines) / max(eval_rows, 1), 6),
        },
        "outputs": {
            "disjoint_split": {
                "file": DISJOINT_REL,
                "rows": len(disjoint_lines),
                "bytes": disjoint_bytes,
                "sha256": disjoint_sha,
                "source": TEST_REL,
                "source_sha256": test_sha,
                "line_preservation": "byte-identical source JSONL lines, source order",
            },
            "indices": {
                "file": INDICES_REL,
                "rows": len(disjoint_indices),
                "sha256": indices_sha,
                "fields": ["split_id", "source", "source_sha256", "source_rows",
                           "rows", "indices"],
            },
        },
        "provenance": {
            "generator": "scripts/build_urd_disjoint_split.py",
            "generator_sha256": (
                sha256_file(script_path) if script_path is not None else None
            ),
            "normalization_source": (
                "scripts/portfolio_overlap_audit.py normalize_row(strip='urd')"
            ),
            "normalization_source_sha256": (
                sha256_file(HERE / "portfolio_overlap_audit.py")
                if (HERE / "portfolio_overlap_audit.py").is_file() else None
            ),
        },
    }
    manifest_text = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    (out_dir / "manifest.json").write_text(manifest_text, encoding="utf-8")
    (out_dir / "SHA256SUMS.txt").write_text(
        f"{disjoint_sha}  {DISJOINT_REL}\n{indices_sha}  {INDICES_REL}\n",
        encoding="utf-8",
    )
    return manifest


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-root", default=str(DEFAULT_DATA_ROOT))
    ap.add_argument("--out-dir", default=str(DEFAULT_OUT_DIR))
    ap.add_argument("--test", default=None)
    ap.add_argument("--train", default=None)
    args = ap.parse_args()

    data_root = Path(args.data_root)
    test_path = Path(args.test) if args.test else data_root / TEST_REL
    train_path = Path(args.train) if args.train else data_root / TRAIN_REL
    out_dir = Path(args.out_dir)

    manifest = build_disjoint(
        test_path, train_path, out_dir, expected=EXPECTED,
        script_path=Path(__file__).resolve(),
    )
    out = manifest["outputs"]
    counts = manifest["counts"]
    print(json.dumps({
        "split_id": manifest["split_id"],
        "eval_rows": counts["eval_rows"],
        "hit_rows": counts["hit_rows"],
        "free_rows": counts["free_rows"],
        "hit_rate": counts["hit_rate"],
        "eval_unique_keys": counts["eval_unique_keys"],
        "unique_keys_hit": counts["unique_keys_hit"],
        "disjoint_sha256": out["disjoint_split"]["sha256"],
        "indices_sha256": out["indices"]["sha256"],
    }, sort_keys=True), flush=True)
    try:
        from huggingface_hub import HfApi

        HfApi(token=True)  # mounted-bucket writeback flushes on shutdown
    except ImportError:
        pass


if __name__ == "__main__":
    main()
