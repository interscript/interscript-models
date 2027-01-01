#!/usr/bin/env python3
"""Hebrew crown eval clean-subset builder (issue #623).

Evaluation-integrity split: the crown-protocol Hebrew eval split
``hebrew-v4/test.jsonl`` (1,864 rows) is not disjoint from
``hebrew-v4/train.jsonl`` (50,433 rows) on the visible skeleton side
(issue #612 portfolio audit, pair ``heb-crown-test-vs-train``). This
script reproduces the counts-only overlap scan and writes the two
overlap-free crown-test subsets:

  hebrew-v4-clean-exact.jsonl  rows with no exact normalized-row hit
                               (expected 1,818 / 1,864)
  hebrew-v4-clean.jsonl        rows with no exact-row AND no 40-char
                               window hit (expected 1,784 / 1,864;
                               the issue #623 primary subset)
  manifest.json                counts-only manifest: input sha256s,
                               hit-row indices, length histograms,
                               subset sha256s — no corpus text
  legacy-eval-overlap.json     counts-only overlap of the legacy
                               Nakdimon-derived eval splits against
                               hebrew-v4 train

Normalization is the portfolio audit's pinned method (verbatim constants
from ``scripts/portfolio_overlap_audit.py``; the same WO92/WO94
conventions):

  * mark set: Hebrew crown marks incl. maqaf U+05BE (the 18-char
    ``HEB_MARKS`` set; U+05C7 / U+034F are kept);
  * row key: NFC + mark strip + internal-whitespace collapse, computed
    on the visible input side (the ``src`` field);
  * letter stream: as the key but every non-letter/non-space run becomes
    a single space;
  * 40-char windows at stride 20 over the letter stream; rows shorter
    than 40 characters have no windows (covered by exact-row matching).

The two legacy eval splits are the eval sets of the pre-crown seq2seq
models — they are NOT the 1,864-row crown split:

  nakdimon-combined-test.txt  Nakdimon + Sefaria + distilled test
                              concatenation filtered to
                              2 <= len(undiacritized) <= 512 = 5,095
                              examples (the der_greedy / der_beam4 rows
                              of heb-vocalized-1.0, -1.1,
                              -int8static-1.1)
  nakdimon-test-imf.jsonl     the 1,864-row "Nakdimon IMF test"
                              (the heb-vocalized-small-1.0 teacher /
                              student rows)

When the legacy inputs (and the s46 per-row greedy progress over the
5,095-example split) are staged under ``--legacy-dir``, the script also
reports whether those splits share rows/windows with hebrew-v4 train and
the observed DER effect on the s46 greedy row.

Counts and sha256 only — no corpus text is printed or written outside
the two subset JSONL files (verbatim source lines of the public
hebrew-v4 test split).

Usage (HF Job; hebrew-v4 dataset mounted at /data-hebrew, bucket at
/ckpt):

  python3 scripts/build_heb_eval_clean_subset.py \\
      --data-dir /data-hebrew --out-dir /ckpt/heb-eval-623 \\
      --legacy-dir /ckpt/heb-eval-623/inputs
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import unicodedata
from collections import defaultdict
from pathlib import Path

WINDOW = 40
STRIDE = 20

# Hebrew crown mark set — identical to scripts/portfolio_overlap_audit.py
# HEB_MARKS (the WO92 decontamination / WO94 holdout-law convention).
HEB_MARKS = frozenset(
    [chr(c) for c in range(0x05B0, 0x05BD)]
    + ["\u05bd", "\u05be", "\u05bf", "\u05c1", "\u05c2"]
)
_HEB_TRANSLATE = str.maketrans("", "", "".join(sorted(HEB_MARKS)))
_NONLETTER_RE = re.compile(r"[\W\d_]+", re.UNICODE)

# Pinned inputs (hf://datasets/Interscript/hebrew-v4, main).
TEST_SHA256 = "77e9b5dc3a3b9e7d70924e670f7361455b714ec8212e046662ea04187b153ccc"
TEST_ROWS = 1864
TRAIN_SHA256 = "3b71166c842d9515412bb1ac2b76cdb874f336f2b02e9cbf648e1921ed696c48"
TRAIN_ROWS = 50433

# Legacy eval splits (staged on the bucket; counts only in outputs).
LEGACY_SPLITS = {
    "legacy-5095": {
        "file": "nakdimon-combined-test.txt",
        "sha256": "63a7a1e1b39b2bd8150816431e7274fff87eb81c0eb0c7911741b9c7fadbe9c5",
        "format": "txt",
        "rows": 5229,
        "filtered_rows": 5095,
        "of": (
            "heb-vocalized-1.0 / -1.1 / -int8static-1.1 der_greedy + "
            "der_beam4 rows (Nakdimon + Sefaria + distilled test "
            "concatenation, 2 <= len(undiacritized) <= 512 filter)"
        ),
    },
    "nakdimon-test-imf": {
        "file": "nakdimon-test-imf.jsonl",
        "sha256": "b6c6ded9f457a1559c3b4f35dcc131a25a3de1d336a92b2a4601582022ae5094",
        "format": "jsonl",
        "rows": 1864,
        "of": (
            "heb-vocalized-small-1.0 der_teacher_greedy + "
            "der_student_greedy rows (Nakdimon IMF test, 1,864 rows)"
        ),
    },
}
S46_PROGRESS = {
    "file": "s46-greedy-progress.jsonl",
    "sha256": "53440c7ea6ee9ab1c908f8b046813d0768f3a654a99500b7f153735e18fc0f04",
    "rows": 5095,
}
# s43 (heb-vocalized-1.0) beam-4 prediction cache over the same 5,095-example
# split (Modal volume rababa-datasets:/hebrew-pred-cache/s43.jsonl; the
# analyze_hebrew_errors.py run). Informational: the reported der_beam4 is
# 17.46 and the cached run's generation config drifts +0.04pp (the v4 and
# s44 caches show the same offset); no greedy predictions were cached, so
# the der_greedy (29.0) clean row is not derivable.
S43_CACHE = {
    "file": "s43-beam4-predcache.jsonl",
    "sha256": "7777d0b0301322e232f40cebef9f52199d0167d5fc31c0b61ca932666139bd12",
    "rows": 5095,
}

# Counts the issue #612 portfolio audit recorded for
# `heb-crown-test-vs-train` (audit.json sha256 463c8f53...); asserted so a
# drift in normalization/mark set fails loudly.
EXPECTED_AUDIT = {
    "eval_rows": 1864,
    "exact_hits": 46,
    "exact_rows_free": 1818,
    "eval_unique_keys": 1863,
    "unique_keys_hit": 45,
    "rows_with_duplicate_key": 1,
    "hit_row_letter_len": {"lt20": 20, "20_39": 22, "40_79": 2, "ge80": 2},
    "hit_row_letter_len_max": 111,
    "eval_windows": 8246,
    "hit_windows": 55,
    "window_rows_hit": 38,
    "rows_by_hit_windows": {"1": 28, "2_3": 8, "4_9": 2, "ge10": 0},
    "max_hit_windows_per_row": 4,
    "overlap_free_rows": 1784,
}


def log(*args: object) -> None:
    print("[heb-eval-623]", *args, flush=True)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------------------------------------------------------------------------
# Normalization (mirrors scripts/portfolio_overlap_audit.py verbatim)
# ---------------------------------------------------------------------------


def normalize_row(text: str) -> tuple[str, str]:
    """Return (row_key, letter_stream) for ``text``."""
    stripped = text.translate(_HEB_TRANSLATE)
    s = unicodedata.normalize("NFC", stripped)
    key = " ".join(s.split())
    letter = " ".join(_NONLETTER_RE.sub(" ", s).split())
    return key, letter


def windows_of(letter: str) -> tuple[str, ...]:
    """Unique 40-char windows at stride 20 over a normalized letter stream.

    Strings shorter than 40 characters have no windows: short rows are
    covered by exact-row matching instead.
    """
    if len(letter) < WINDOW:
        return ()
    return tuple({letter[i : i + WINDOW] for i in range(0, len(letter) - WINDOW + 1, STRIDE)})


def len_hist(lens: list[int]) -> dict:
    bins = {"lt20": 0, "20_39": 0, "40_79": 0, "ge80": 0}
    for length in lens:
        if length < 20:
            bins["lt20"] += 1
        elif length < 40:
            bins["20_39"] += 1
        elif length < 80:
            bins["40_79"] += 1
        else:
            bins["ge80"] += 1
    return bins


def hit_windows_hist(counts: list[int]) -> dict:
    bins = {"1": 0, "2_3": 0, "4_9": 0, "ge10": 0}
    for count in counts:
        if count <= 0:
            continue
        if count == 1:
            bins["1"] += 1
        elif count <= 3:
            bins["2_3"] += 1
        elif count <= 9:
            bins["4_9"] += 1
        else:
            bins["ge10"] += 1
    return bins


# ---------------------------------------------------------------------------
# Overlap scan
# ---------------------------------------------------------------------------


def scan_overlap(eval_texts: list[str], train_texts: list[str]) -> dict:
    """Counts-only overlap of ``eval_texts`` against ``train_texts``.

    Same semantics as the portfolio audit's EvalState: eval rows are
    indexed by normalized row key and 40-char window; train rows are
    streamed; exact and window hit flags are per eval row.
    """
    n = len(eval_texts)
    key_rows: dict[str, list[int]] = defaultdict(list)
    window_rows: dict[str, list[int]] = defaultdict(list)
    eval_windows: set[str] = set()
    letter_lens: list[int] = []
    for row_id, text in enumerate(eval_texts):
        key, letter = normalize_row(text)
        key_rows[key].append(row_id)
        letter_lens.append(len(letter))
        for win in windows_of(letter):
            window_rows[win].append(row_id)
            eval_windows.add(win)

    exact_flags = [False] * n
    window_flags = [False] * n
    row_hit_windows = [0] * n
    hit_keys: set[str] = set()
    hit_windows: set[str] = set()
    for text in train_texts:
        key, letter = normalize_row(text)
        if not key:
            continue
        rows = key_rows.get(key)
        if rows:
            hit_keys.add(key)
            for row_id in rows:
                exact_flags[row_id] = True
        for win in windows_of(letter):
            rows = window_rows.get(win)
            if rows and win not in hit_windows:
                hit_windows.add(win)
                for row_id in rows:
                    window_flags[row_id] = True
                    row_hit_windows[row_id] += 1

    exact_rows = [i for i in range(n) if exact_flags[i]]
    window_rows_hit = [i for i in range(n) if window_flags[i]]
    both = [i for i in range(n) if exact_flags[i] and window_flags[i]]
    free = [i for i in range(n) if not exact_flags[i] and not window_flags[i]]
    exact_free = [i for i in range(n) if not exact_flags[i]]
    free_set = set(free)
    keys = list(key_rows.keys())
    return {
        "eval_rows": n,
        "eval_unique_keys": len(keys),
        "rows_with_duplicate_key": n - len(keys),
        "rows_with_duplicate_key_count": sum(
            1 for ids in key_rows.values() if len(ids) > 1
        ),
        "exact": {
            "hits": len(exact_rows),
            "rows_free": len(exact_free),
            "unique_keys_hit": len(hit_keys),
            "hit_row_letter_len": len_hist([letter_lens[i] for i in exact_rows]),
            "hit_row_letter_len_max": max((letter_lens[i] for i in exact_rows), default=0),
            "row_indices": exact_rows,
            "row_letter_lens": [letter_lens[i] for i in exact_rows],
        },
        "window": {
            "window_chars": WINDOW,
            "stride": STRIDE,
            "eval_windows": len(eval_windows),
            "hit_windows": len(hit_windows),
            "rows_hit": len(window_rows_hit),
            "rows_by_hit_windows": hit_windows_hist(row_hit_windows),
            "max_hit_windows_per_row": max(row_hit_windows, default=0),
            "row_indices": window_rows_hit,
            "row_hit_window_counts": [row_hit_windows[i] for i in window_rows_hit],
        },
        "both_exact_and_window": {"count": len(both), "row_indices": both},
        "overlap_free_rows": len(free),
        "overlap_free_row_indices": free,
        "clean_exact_row_indices": exact_free,
        "excluded_union_row_indices": [i for i in range(n) if i not in free_set],
    }


def read_jsonl_field(path: Path, field: str) -> tuple[list[dict], list[str], list[str]]:
    """Read a JSONL file: (parsed rows, raw lines, field values)."""
    rows: list[dict] = []
    raw_lines: list[str] = []
    values: list[str] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            row = json.loads(line)
            rows.append(row)
            raw_lines.append(line)
            values.append(str(row.get(field, "")))
    return rows, raw_lines, values


def legacy_eval_texts(spec: dict, path: Path) -> list[str]:
    """Eval texts of a legacy split (the visible input side)."""
    if spec["format"] == "txt":
        texts: list[str] = []
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            undiacritized = line.translate(_HEB_TRANSLATE).strip()
            if 2 <= len(undiacritized) <= 512:
                texts.append(line)
        return texts
    _rows, _raw, values = read_jsonl_field(path, "src")
    return values


def s46_subset_effect(
    progress_path: Path, legacy_texts: list[str], scan: dict
) -> dict:
    """Observed DER effect of removing overlap rows from the s46 greedy run.

    The s46 greedy progress file has per-example ``der`` (wrong/positions)
    and ``n`` over the 5,095-example combined split in eval order; the
    scan's row indices are positions in that same list.
    """
    entries = [
        json.loads(line)
        for line in progress_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if len(entries) != len(legacy_texts):
        raise SystemExit(
            f"s46 progress rows {len(entries)} != legacy split rows {len(legacy_texts)}"
        )
    exact = set(scan["exact"]["row_indices"])
    window = set(scan["window"]["row_indices"])
    free = set(scan["overlap_free_row_indices"])
    exact_free = set(scan["clean_exact_row_indices"])

    def agg(indices: set[int]) -> dict:
        wrong = 0.0
        positions = 0
        for i in sorted(indices):
            row = entries[i]
            wrong += float(row["der"]) * int(row["n"])
            positions += int(row["n"])
        return {
            "rows": len(indices),
            "positions": positions,
            "der_pct": round(100.0 * wrong / positions, 4) if positions else None,
        }

    all_rows = set(range(len(entries)))
    return {
        "model": "heb-vocalized-1.1",
        "metric": "der_greedy (greedy decode, seq2seq_der, corpus-level)",
        "full": agg(all_rows),
        "excluded_exact_rows": agg(exact),
        "excluded_window_only_rows": agg(window - exact),
        "clean_exact": agg(exact_free),
        "overlap_free": agg(free),
        "rows_exact_hit": len(exact),
        "rows_window_hit": len(window),
        "rows_both": len(exact & window),
    }


def pred_cache_subset_effect(
    cache_path: Path, legacy_texts: list[str], scan: dict
) -> dict:
    """Informational beam-4 clean-subset row from a saved prediction cache.

    ``cache_path`` is a JSONL of {"pred": ...} in the legacy split's eval
    order; the predictions are scored with the crown ``seq2seq_der``
    against the split's gold lines (``legacy_texts``).
    """
    from eval_heb_clean_subset import seq2seq_der  # sibling script, pinned metric

    entries = [
        json.loads(line)
        for line in cache_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if len(entries) != len(legacy_texts):
        raise SystemExit(
            f"pred cache rows {len(entries)} != legacy split rows {len(legacy_texts)}"
        )
    rows: list[tuple[float, int]] = []
    for entry, gold in zip(entries, legacy_texts, strict=True):
        d, n = seq2seq_der(str(entry["pred"]).strip(), gold)
        rows.append((d * n, n))
    exact = set(scan["exact"]["row_indices"])
    window = set(scan["window"]["row_indices"])
    free = set(scan["overlap_free_row_indices"])
    exact_free = set(scan["clean_exact_row_indices"])

    def agg(indices: set[int]) -> dict:
        wrong = 0.0
        positions = 0
        for i in sorted(indices):
            w, n = rows[i]
            wrong += w
            positions += n
        return {
            "rows": len(indices),
            "positions": positions,
            "der_pct": round(100.0 * wrong / positions, 4) if positions else None,
        }

    all_rows = set(range(len(entries)))
    return {
        "model": "heb-vocalized-1.0",
        "metric": "der_beam4 (beam=4 cached predictions; seq2seq_der, corpus-level; informational)",
        "full": agg(all_rows),
        "excluded_exact_rows": agg(exact),
        "excluded_window_only_rows": agg(window - exact),
        "clean_exact": agg(exact_free),
        "overlap_free": agg(free),
        "rows_exact_hit": len(exact),
        "rows_window_hit": len(window),
        "rows_both": len(exact & window),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=Path("/data-hebrew"))
    parser.add_argument("--out-dir", type=Path, default=Path("/ckpt/heb-eval-623"))
    parser.add_argument("--legacy-dir", type=Path, default=None)
    parser.add_argument(
        "--no-expect",
        action="store_true",
        help="skip the audit-count assertions (for synthetic self-tests)",
    )
    parser.add_argument(
        "--test-file", type=Path, default=None, help="override test.jsonl path (tests)"
    )
    parser.add_argument(
        "--train-file", type=Path, default=None, help="override train.jsonl path (tests)"
    )
    args = parser.parse_args(argv)

    t0 = time.time()
    test_path = args.test_file or (args.data_dir / "test.jsonl")
    train_path = args.train_file or (args.data_dir / "train.jsonl")
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    test_sha = sha256_file(test_path)
    train_sha = sha256_file(train_path)
    test_bytes = test_path.stat().st_size
    train_bytes = train_path.stat().st_size
    _rows, raw_lines, test_src = read_jsonl_field(test_path, "src")
    _trows, _traw, train_src = read_jsonl_field(train_path, "src")
    log(
        f"test rows={len(test_src)} sha={test_sha[:12]} "
        f"train rows={len(train_src)} sha={train_sha[:12]}"
    )

    if not args.no_expect:
        if test_sha != TEST_SHA256:
            raise SystemExit(f"test.jsonl sha256 mismatch: {test_sha}")
        if train_sha != TRAIN_SHA256:
            raise SystemExit(f"train.jsonl sha256 mismatch: {train_sha}")
        if len(test_src) != TEST_ROWS or len(train_src) != TRAIN_ROWS:
            raise SystemExit(
                f"row counts {len(test_src)}/{len(train_src)} != {TEST_ROWS}/{TRAIN_ROWS}"
            )

    scan = scan_overlap(test_src, train_src)

    if not args.no_expect:
        exp = EXPECTED_AUDIT
        got = {
            "eval_rows": scan["eval_rows"],
            "exact_hits": scan["exact"]["hits"],
            "exact_rows_free": scan["exact"]["rows_free"],
            "eval_unique_keys": scan["eval_unique_keys"],
            "unique_keys_hit": scan["exact"]["unique_keys_hit"],
            "rows_with_duplicate_key": scan["rows_with_duplicate_key"],
            "hit_row_letter_len": scan["exact"]["hit_row_letter_len"],
            "hit_row_letter_len_max": scan["exact"]["hit_row_letter_len_max"],
            "eval_windows": scan["window"]["eval_windows"],
            "hit_windows": scan["window"]["hit_windows"],
            "window_rows_hit": scan["window"]["rows_hit"],
            "rows_by_hit_windows": scan["window"]["rows_by_hit_windows"],
            "max_hit_windows_per_row": scan["window"]["max_hit_windows_per_row"],
            "overlap_free_rows": scan["overlap_free_rows"],
        }
        for key, want in exp.items():
            if got[key] != want:
                raise SystemExit(
                    f"audit count mismatch for {key}: got {got[key]!r} want {want!r}"
                )
    log(
        "exact hits",
        scan["exact"]["hits"],
        "| exact-free",
        scan["exact"]["rows_free"],
        "| window hit windows",
        scan["window"]["hit_windows"],
        "| window rows",
        scan["window"]["rows_hit"],
        "| overlap-free",
        scan["overlap_free_rows"],
    )

    # ---- clean subsets -------------------------------------------------
    subsets_meta: dict = {}
    for name, key, definition, filename in (
        (
            "clean_exact",
            "clean_exact_row_indices",
            "rows with no exact normalized-row hit against hebrew-v4/train.jsonl",
            "hebrew-v4-clean-exact.jsonl",
        ),
        (
            "clean",
            "overlap_free_row_indices",
            "rows with no exact normalized-row hit and no 40-char window hit "
            "(stride 20) against hebrew-v4/train.jsonl",
            "hebrew-v4-clean.jsonl",
        ),
    ):
        indices = scan[key]
        dest = out_dir / filename
        with dest.open("w", encoding="utf-8") as fh:
            for i in indices:
                fh.write(raw_lines[i])
        subsets_meta[name] = {
            "file": filename,
            "rows": len(indices),
            "bytes": dest.stat().st_size,
            "sha256": sha256_file(dest),
            "definition": definition,
            "excluded_rows": scan["eval_rows"] - len(indices),
        }
        log("subset", name, "rows", len(indices), "sha", subsets_meta[name]["sha256"][:12])

    manifest: dict = {
        "issue": "623",
        "audit_pair": "heb-crown-test-vs-train",
        "audit_script": "scripts/portfolio_overlap_audit.py",
        "audit_sha256": "5238cbc9381df2e4af06437e1e41c30923a167a0a83fdde7e818c27e75aee9de",
        "audit_output_sha256": "463c8f53148f8f94a692265f8ae0de2548b8612603dbb649643561bda4dfeb89",
        "method": {
            "row_key": "NFC + Hebrew crown mark strip (18 chars incl. maqaf U+05BE) "
            "+ whitespace-normalized exact input equality (visible `src` side)",
            "letter_stream": "as row_key; non-letter/non-space runs -> single space",
            "window_rule": "40-char windows at stride 20 over the letter stream; "
            "strings shorter than 40 chars have no windows",
            "side": "visible input side only (the memorization vector); no target matching",
        },
        "inputs": {
            "test": {
                "path": str(test_path),
                "sha256": test_sha,
                "bytes": test_bytes,
                "rows": len(test_src),
            },
            "train": {
                "path": str(train_path),
                "sha256": train_sha,
                "bytes": train_bytes,
                "rows": len(train_src),
            },
        },
        "overlap": {
            "exact_row": {
                "hits": scan["exact"]["hits"],
                "rate": round(scan["exact"]["hits"] / scan["eval_rows"], 6),
                "rows_free": scan["exact"]["rows_free"],
                "eval_unique_keys": scan["eval_unique_keys"],
                "unique_keys_hit": scan["exact"]["unique_keys_hit"],
                "rows_with_duplicate_key": scan["rows_with_duplicate_key"],
                "hit_row_letter_len": scan["exact"]["hit_row_letter_len"],
                "hit_row_letter_len_max": scan["exact"]["hit_row_letter_len_max"],
            },
            "window_40_stride_20": {
                "eval_windows": scan["window"]["eval_windows"],
                "hit_windows": scan["window"]["hit_windows"],
                "rows_hit": scan["window"]["rows_hit"],
                "rows_by_hit_windows": scan["window"]["rows_by_hit_windows"],
                "max_hit_windows_per_row": scan["window"]["max_hit_windows_per_row"],
            },
            "both_exact_and_window": scan["both_exact_and_window"]["count"],
            "overlap_free_rows": scan["overlap_free_rows"],
        },
        "hit_rows": {
            "exact_row_indices": scan["exact"]["row_indices"],
            "exact_row_letter_lens": scan["exact"]["row_letter_lens"],
            "window_row_indices": scan["window"]["row_indices"],
            "window_row_hit_window_counts": scan["window"]["row_hit_window_counts"],
            "both_row_indices": scan["both_exact_and_window"]["row_indices"],
            "excluded_union_row_indices": scan["excluded_union_row_indices"],
        },
        "subsets": subsets_meta,
        "counts_only": True,
        "note": "row indices are 0-based positions in hebrew-v4/test.jsonl; "
        "no corpus text in this manifest",
    }

    # ---- legacy eval splits (counts only) ------------------------------
    if args.legacy_dir is not None and args.legacy_dir.is_dir():
        legacy_out: dict = {"splits": {}}
        legacy_scans: dict[str, tuple[list[str], dict]] = {}
        crown_exact_keys = {
            normalize_row(test_src[i])[0] for i in scan["exact"]["row_indices"]
        }
        crown_window_keys = {
            normalize_row(test_src[i])[0] for i in scan["window"]["row_indices"]
        }
        for name, spec in LEGACY_SPLITS.items():
            path = args.legacy_dir / spec["file"]
            if not path.exists():
                legacy_out["splits"][name] = {"missing": True}
                continue
            got_sha = sha256_file(path)
            if got_sha != spec["sha256"]:
                raise SystemExit(f"{name} sha256 mismatch: {got_sha}")
            texts = legacy_eval_texts(spec, path)
            if "filtered_rows" in spec:
                if len(texts) != spec["filtered_rows"]:
                    raise SystemExit(f"{name} rows {len(texts)} != {spec['filtered_rows']}")
            elif len(texts) != spec["rows"]:
                raise SystemExit(f"{name} rows {len(texts)} != {spec['rows']}")
            lscan = scan_overlap(texts, train_src)
            legacy_scans[name] = (texts, lscan)
            keys = {normalize_row(t)[0] for t in texts}
            legacy_out["splits"][name] = {
                "file": spec["file"],
                "sha256": got_sha,
                "of": spec["of"],
                "rows": len(texts),
                "overlap_vs_hebrew_v4_train": {
                    "exact_hits": lscan["exact"]["hits"],
                    "exact_rows_free": lscan["exact"]["rows_free"],
                    "exact_unique_keys_hit": lscan["exact"]["unique_keys_hit"],
                    "hit_row_letter_len": lscan["exact"]["hit_row_letter_len"],
                    "eval_windows": lscan["window"]["eval_windows"],
                    "hit_windows": lscan["window"]["hit_windows"],
                    "window_rows_hit": lscan["window"]["rows_hit"],
                    "overlap_free_rows": lscan["overlap_free_rows"],
                },
                "crown_hit_rows_present": {
                    "exact_hit_row_keys": len(crown_exact_keys & keys),
                    "window_hit_row_keys": len(crown_window_keys & keys),
                },
            }
            log(
                "legacy",
                name,
                "rows",
                len(texts),
                "exact hits",
                lscan["exact"]["hits"],
                "window rows",
                lscan["window"]["rows_hit"],
                "overlap-free",
                lscan["overlap_free_rows"],
                "| crown exact rows present",
                len(crown_exact_keys & keys),
            )

        s46_path = args.legacy_dir / S46_PROGRESS["file"]
        if s46_path.exists():
            got_sha = sha256_file(s46_path)
            if got_sha != S46_PROGRESS["sha256"]:
                raise SystemExit(f"s46 progress sha256 mismatch: {got_sha}")
            legacy_texts, lscan = legacy_scans.get(
                "legacy-5095",
                (
                    legacy_eval_texts(
                        LEGACY_SPLITS["legacy-5095"],
                        args.legacy_dir / LEGACY_SPLITS["legacy-5095"]["file"],
                    ),
                    None,
                ),
            )
            if lscan is None:
                lscan = scan_overlap(legacy_texts, train_src)
            legacy_out["s46_greedy_subset_effect"] = s46_subset_effect(
                s46_path, legacy_texts, lscan
            )
            log(
                "s46 greedy",
                "full DER",
                legacy_out["s46_greedy_subset_effect"]["full"]["der_pct"],
                "clean-exact",
                legacy_out["s46_greedy_subset_effect"]["clean_exact"]["der_pct"],
                "overlap-free",
                legacy_out["s46_greedy_subset_effect"]["overlap_free"]["der_pct"],
            )
        s43_path = args.legacy_dir / S43_CACHE["file"]
        if s43_path.exists():
            got_sha = sha256_file(s43_path)
            if got_sha != S43_CACHE["sha256"]:
                raise SystemExit(f"s43 cache sha256 mismatch: {got_sha}")
            legacy_texts, lscan = legacy_scans.get(
                "legacy-5095",
                (
                    legacy_eval_texts(
                        LEGACY_SPLITS["legacy-5095"],
                        args.legacy_dir / LEGACY_SPLITS["legacy-5095"]["file"],
                    ),
                    None,
                ),
            )
            if lscan is None:
                lscan = scan_overlap(legacy_texts, train_src)
            legacy_out["s43_beam4_subset_effect"] = pred_cache_subset_effect(
                s43_path, legacy_texts, lscan
            )
            log(
                "s43 beam-4 (informational)",
                "full DER",
                legacy_out["s43_beam4_subset_effect"]["full"]["der_pct"],
                "clean-exact",
                legacy_out["s43_beam4_subset_effect"]["clean_exact"]["der_pct"],
                "overlap-free",
                legacy_out["s43_beam4_subset_effect"]["overlap_free"]["der_pct"],
            )
        (out_dir / "legacy-eval-overlap.json").write_text(
            json.dumps(legacy_out, indent=2) + "\n", encoding="utf-8"
        )
        manifest["legacy_eval_overlap_file"] = "legacy-eval-overlap.json"
        manifest["legacy_eval_overlap_sha256"] = sha256_file(
            out_dir / "legacy-eval-overlap.json"
        )

    manifest["wall_s"] = round(time.time() - t0, 1)
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    log("manifest sha", sha256_file(out_dir / "manifest.json")[:12], "wall", manifest["wall_s"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
