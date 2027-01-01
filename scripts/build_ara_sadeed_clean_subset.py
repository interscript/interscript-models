#!/usr/bin/env python3
"""SadeedDiac-25 overlap-free subset builder (issue #622).

Evaluation-integrity split: the in-domain SadeedDiac-25 benchmark (1,200
paragraphs) shares 40-character normalized letter windows (stride 20,
the WO92 decontamination rule) with the shipped Arabic diacritization
training corpora (issue #612 portfolio audit, pairs
`ara-sadeed-vs-r5` / `ara-sadeed-vs-r7`). This script reproduces the
overlap scan with the audit's pinned normalization and writes the two
overlap-free SadeedDiac-25 subsets:

  clean-indices-r5.json     overlap-free rows vs the r5-units train
                            (domain.txt + replay.txt): 1,137 / 1,200
  clean-indices-r7.json     overlap-free rows vs the r7 train
                            (r5-units + news.txt + wikinews2014_gold.txt):
                            1,053 / 1,200
  wikinews2014-gold-overlap.json
                            counts-only diagnostic of the 400-line
                            wikinews2014_gold.txt mix: hit rows by Sadeed
                            source split, exact/window counts, gold vs
                            WikiNews-2024, and the source-file identity
                            check against the public QCRI benchmark
  manifest.json             counts-only manifest: input sha256s, counts,
                            first-hit attribution, subset sha256s — no
                            corpus text

Normalization is the portfolio audit's pinned method (imported from
``scripts/portfolio_overlap_audit.py``; the same WO92/WO94 rules):

  * mark set: Arabic diacritics (the audit's 48-character ara set);
  * row key: NFC + mark strip + internal-whitespace collapse, on the
    visible input side;
  * letter stream: as the key but every non-letter/non-space run becomes
    a single space;
  * 40-char windows at stride 20 over the letter stream; rows shorter
    than 40 characters have no windows (covered by exact-row matching).

Counts and sha256 only — no corpus text is printed, logged or written.
The subset files are row index lists into the pinned public benchmark
parquet (sha256 d727d08f...), so the subset is fully reconstructible
without duplicating any text.

Usage (HF Job; Interscript/arabic-r8 mounted at /data-arabic, bucket at
/ckpt):

  python3 scripts/build_ara_sadeed_clean_subset.py \\
      --data-dir /data-arabic --out-dir /ckpt/wo101-ara-sadeed-622
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
import time
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = Path(__file__).resolve().parent
for extra in (SCRIPTS,):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import portfolio_overlap_audit as audit  # noqa: E402

WINDOW = audit.WINDOW
STRIDE = audit.STRIDE
STRIP = "ara"

EVAL_FILE = "sadeeddiac-25.parquet"
EVAL_SHA256 = "d727d08f1e18ac514526ad572c26d9647bdc08395ef9aceb8673c0f69fdd08a9"
EVAL_BYTES = 678514
EVAL_ROWS = 1200

# The four training files of the r5/r7 mixes, pinned from the portfolio
# audit output (`ara-sadeed-vs-r5`, `ara-sadeed-vs-r7`).
TRAIN_FILES = [
    {
        "name": "domain.txt",
        "sha256": "96db95c0dfbc4fe4c81e18537ec5f4052ffee5d12c0f5fa910a39022e3ebb1e0",
        "bytes": 539929457,
        "rows": 500000,
        "in": ["r5", "r7"],
    },
    {
        "name": "replay.txt",
        "sha256": "9ddcdd0dd4142892fca21305535a4993ca1bdfa0993d80874473e73da23937bc",
        "bytes": 102921084,
        "rows": 100000,
        "in": ["r5", "r7"],
    },
    {
        "name": "wikinews2014_gold.txt",
        "sha256": "0022a7b5eb3d188017e087cb8413bad14ee8ea065359d67d49192010e516455f",
        "bytes": 308329,
        "rows": 400,
        "in": ["r7"],
    },
    {
        "name": "news.txt",
        "sha256": "a122b122e3c18fab73404e092d9b037fda3b8996b83a69f7b7530a85ecf1a5d6",
        "bytes": 35031942,
        "rows": 13986,
        "in": ["r7"],
    },
]

# File order of the portfolio audit's r5 / r7 pairs (first-hit attribution
# follows this order).
SUBSET_FILES = {
    "r5": ["domain.txt", "replay.txt"],
    "r7": ["domain.txt", "replay.txt", "news.txt", "wikinews2014_gold.txt"],
}

AUDIT_JSON_SHA256 = (
    "463c8f53148f8f94a692265f8ae0de2548b8612603dbb649643561bda4dfeb89"
)
AUDIT_PAIR_IDS = {"r5": "ara-sadeed-vs-r5", "r7": "ara-sadeed-vs-r7"}

# Expected counts, pinned from the portfolio audit output.
EXPECTED = {
    "r5": {
        "train_rows": 600000,
        "exact_rows": 0,
        "hit_windows": 236,
        "window_rows": 63,
        "clean_rows": 1137,
        "max_hit_windows_per_row": 13,
        "first_hit": {
            "domain.txt": {"exact_rows": 0, "rows": 32, "windows": 37},
            "replay.txt": {"exact_rows": 0, "rows": 31, "windows": 199},
        },
    },
    "r7": {
        "train_rows": 614386,
        "exact_rows": 1,
        "hit_windows": 937,
        "window_rows": 147,
        "clean_rows": 1053,
        "max_hit_windows_per_row": 20,
        "first_hit": {
            "domain.txt": {"exact_rows": 0, "rows": 32, "windows": 37},
            "replay.txt": {"exact_rows": 0, "rows": 31, "windows": 199},
            "news.txt": {"exact_rows": 0, "rows": 0, "windows": 0},
            "wikinews2014_gold.txt": {"exact_rows": 1, "rows": 84, "windows": 701},
        },
    },
}

# WikiNews-2014 gold provenance: the public QCRI benchmark file
# (`WikiNews_Benchmarks/WikiNews_2014.txt.diac`, Abubakr17/
# advancing-arabic-diacritization). The bucket's wikinews2014_gold.txt is
# its 400 non-empty lines, whitespace-stripped, LF-normalized.
QCRI_GOLD_URL = (
    "https://raw.githubusercontent.com/Abubakr17/advancing-arabic-diacritization/"
    "master/WikiNews_Benchmarks/WikiNews_2014.txt.diac"
)
QCRI_GOLD_RAW_SHA256 = (
    "aa6ac8a6efc2aabef0e41c6616154b531103ad60f0e3d262b698ffb54b14edfa"
)
QCRI_GOLD_RAW_BYTES = 308729
QCRI_GOLD_LINES = 400

SADEED_SPLITS = ("Fadel_test.txt", "Our-Benchmark.csv", "WikiNewsTruth.txt")
EXPECTED_SPLIT_COUNTS = {
    "Fadel_test.txt": 600,
    "Our-Benchmark.csv": 454,
    "WikiNewsTruth.txt": 146,
}


def log(*args: object, **kwargs: object) -> None:
    print("[ara-sadeed]", *args, **kwargs)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_eval(parquet: Path) -> tuple[list[str], list[str]]:
    """Read the visible input side and source-split label of the eval rows."""
    import pyarrow.parquet as pq

    if parquet.stat().st_size != EVAL_BYTES or sha256_file(parquet) != EVAL_SHA256:
        raise SystemExit(f"eval parquet sha256/size mismatch: {parquet}")
    table = pq.read_table(parquet)
    for column in ("input", "filename"):
        if column not in table.column_names:
            raise SystemExit(f"eval parquet lacks column {column!r}")
    inputs = [str(x) for x in table.column("input").to_pylist() if x is not None]
    names = [str(x) for x in table.column("filename").to_pylist() if x is not None]
    if len(inputs) != EVAL_ROWS or len(names) != EVAL_ROWS:
        raise SystemExit(f"eval rows {len(inputs)} / {len(names)} != {EVAL_ROWS}")
    return inputs, names


def build_eval_index(inputs: list[str]) -> tuple[dict, dict, set, list[int]]:
    """Index eval rows by normalized key and by 40-char window."""
    key_rows: dict[str, list[int]] = defaultdict(list)
    window_rows: dict[str, list[int]] = defaultdict(list)
    eval_windows: set[str] = set()
    row_windows: list[int] = []
    for row, text in enumerate(inputs):
        key, letter = audit.normalize_row(text, STRIP)
        if not key:
            raise SystemExit(f"empty eval row {row}")
        key_rows[key].append(row)
        wins = audit.windows_of(letter)
        row_windows.append(len(wins))
        for win in wins:
            window_rows[win].append(row)
            eval_windows.add(win)
    return key_rows, window_rows, eval_windows, row_windows


def scan_train_file(
    path: Path,
    key_rows: dict[str, list[int]],
    window_rows: dict[str, list[int]],
) -> dict:
    """Stream one train file; return hit row/window sets (no text kept)."""
    exact_rows: set[int] = set()
    window_hit_rows: set[int] = set()
    hit_windows: set[str] = set()
    n_rows = 0
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.rstrip("\n").rstrip("\r")
            if not line.strip():
                continue
            n_rows += 1
            key, letter = audit.normalize_row(line, STRIP)
            if not key:
                continue
            hit = key_rows.get(key)
            if hit:
                exact_rows.update(hit)
            for win in audit.windows_of(letter):
                hit_rows = window_rows.get(win)
                if hit_rows:
                    hit_windows.add(win)
                    window_hit_rows.update(hit_rows)
    return {
        "rows": n_rows,
        "exact_rows": exact_rows,
        "window_hit_rows": window_hit_rows,
        "hit_windows": hit_windows,
    }


def subset_summary(
    scan: dict[str, dict],
    files: list[str],
    window_rows: dict[str, list[int]],
    eval_rows: int,
    eval_windows: int,
) -> dict:
    """Combine per-file hit sets for one train mix; first-hit in file order."""
    exact_rows: set[int] = set()
    window_rows_hit: set[int] = set()
    hit_windows: set[str] = set()
    first_hit = {}
    for name in files:
        result = scan[name]
        first_hit[name] = {
            "exact_rows": len(result["exact_rows"] - exact_rows),
            "rows": len(result["window_hit_rows"] - window_rows_hit),
            "windows": len(result["hit_windows"] - hit_windows),
        }
        exact_rows |= result["exact_rows"]
        window_rows_hit |= result["window_hit_rows"]
        hit_windows |= result["hit_windows"]
    rows_hit_windows: dict[int, int] = defaultdict(int)
    for win in hit_windows:
        for row in window_rows[win]:
            rows_hit_windows[row] += 1
    excluded = exact_rows | window_rows_hit
    clean = [row for row in range(eval_rows) if row not in excluded]
    return {
        "exact_rows": len(exact_rows),
        "hit_windows": len(hit_windows),
        "window_rows": len(window_rows_hit),
        "clean_indices": clean,
        "excluded_rows_sorted": sorted(excluded),
        "first_hit": first_hit,
        "rows_hit_windows": dict(rows_hit_windows),
        "eval_windows": eval_windows,
    }



def hit_hist(counts: list[int]) -> dict:
    return {
        "1": sum(1 for c in counts if c == 1),
        "2_3": sum(1 for c in counts if 2 <= c <= 3),
        "4_9": sum(1 for c in counts if 4 <= c <= 9),
        "ge10": sum(1 for c in counts if c >= 10),
    }


def read_alternates_first(path: Path) -> list[str]:
    lines: list[str] = []
    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.rstrip("\n").rstrip("\r")
            if not line.strip():
                continue
            lines.append(" ".join(tok.split("/", 1)[0] for tok in line.split()))
    return lines


def windows_set(texts: list[str]) -> set[str]:
    out: set[str] = set()
    for text in texts:
        _, letter = audit.normalize_row(text, STRIP)
        out.update(audit.windows_of(letter))
    return out


def keys_set(texts: list[str]) -> set[str]:
    return {audit.normalize_row(t, STRIP)[0] for t in texts}


def qcri_source_check(gold_path: Path, gold_lines: int) -> dict:
    """Compare the bucket gold file with the public QCRI WikiNews-2014 file."""
    import urllib.request

    gold_sha = sha256_file(gold_path)
    out: dict = {
        "gold_file": gold_path.name,
        "gold_sha256": gold_sha,
        "gold_bytes": gold_path.stat().st_size,
        "gold_rows": gold_lines,
        "qcri_url": QCRI_GOLD_URL,
        "qcri_raw_sha256_pinned": QCRI_GOLD_RAW_SHA256,
        "qcri_raw_bytes_pinned": QCRI_GOLD_RAW_BYTES,
        "qcri_rows_pinned": QCRI_GOLD_LINES,
        "normalized_equal": None,
    }
    try:
        with urllib.request.urlopen(QCRI_GOLD_URL, timeout=60) as resp:
            raw = resp.read()
    except Exception as exc:  # pragma: no cover - network path
        out["fetch_error"] = type(exc).__name__
        return out
    raw_sha = hashlib.sha256(raw).hexdigest()
    lines = raw.decode("utf-8", errors="replace").splitlines()
    normalized = "\n".join(line.strip() for line in lines if line.strip()) + "\n"
    out.update(
        {
            "qcri_raw_sha256": raw_sha,
            "qcri_raw_bytes": len(raw),
            "qcri_crlf_terminators": raw.count(b"\r\n"),
            "qcri_rows": len([line for line in lines if line.strip()]),
            "qcri_normalized_sha256": sha256_text(normalized),
            "normalized_equal": sha256_text(normalized) == gold_sha,
            "raw_sha_pinned_equal": raw_sha == QCRI_GOLD_RAW_SHA256,
        }
    )
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=Path("/data-arabic"))
    parser.add_argument("--out-dir", type=Path, default=Path("/ckpt/wo101-ara-sadeed-622"))
    parser.add_argument(
        "--audit-json",
        type=Path,
        default=Path("/ckpt/portfolio-overlap/audit.json"),
        help="pinned portfolio audit output (verified + cross-checked when present)",
    )
    parser.add_argument(
        "--wikinews-eval",
        type=Path,
        default=None,
        help="WikiNews-2024 multiref eval file (default: <data-dir>/wikinews/...)",
    )
    parser.add_argument("--skip-qcri-fetch", action="store_true")
    args = parser.parse_args(argv)

    t0 = time.time()
    data_dir: Path = args.data_dir
    out_dir: Path = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    work: dict[str, Path] = {}
    source_records = []
    for spec in TRAIN_FILES:
        path = data_dir / spec["name"]
        if not path.is_file():
            raise SystemExit(f"train file missing: {path}")
        got_sha = sha256_file(path)
        got_bytes = path.stat().st_size
        if got_sha != spec["sha256"] or got_bytes != spec["bytes"]:
            raise SystemExit(
                f"{spec['name']}: sha256 {got_sha} / bytes {got_bytes} != pinned"
            )
        work[spec["name"]] = path
        source_records.append(
            {
                "name": spec["name"],
                "role": "train",
                "in_subsets": spec["in"],
                "sha256": got_sha,
                "bytes": got_bytes,
                "rows_pinned": spec["rows"],
            }
        )

    eval_path = data_dir / EVAL_FILE
    inputs, split_labels = load_eval(eval_path)
    split_counts = dict.fromkeys(SADEED_SPLITS, 0)
    for label in split_labels:
        if label not in split_counts:
            raise SystemExit(f"unexpected Sadeed filename label {label!r}")
        split_counts[label] += 1
    if split_counts != EXPECTED_SPLIT_COUNTS:
        raise SystemExit(f"Sadeed split counts drifted: {split_counts}")
    log("eval rows", len(inputs), "splits", split_counts)

    key_rows, window_rows, eval_windows, _row_windows = build_eval_index(inputs)
    log("eval windows", len(eval_windows))

    scan: dict[str, dict] = {}
    for spec in TRAIN_FILES:
        name = spec["name"]
        t_file = time.time()
        result = scan_train_file(work[name], key_rows, window_rows)
        if result["rows"] != spec["rows"]:
            raise SystemExit(
                f"{name}: rows {result['rows']} != pinned {spec['rows']}"
            )
        scan[name] = result
        log(
            name,
            f"rows={result['rows']}",
            f"exact_rows={len(result['exact_rows'])}",
            f"window_rows={len(result['window_hit_rows'])}",
            f"windows={len(result['hit_windows'])}",
            f"wall={time.time() - t_file:.1f}s",
        )

    # --- subsets -----------------------------------------------------------
    subsets: dict[str, dict] = {}
    for subset in ("r5", "r7"):
        files = SUBSET_FILES[subset]
        summary = subset_summary(
            scan, files, window_rows, EVAL_ROWS, len(eval_windows)
        )
        exact_rows = summary["exact_rows"]
        hit_windows = summary["hit_windows"]
        window_hit_rows = summary["window_rows"]
        excluded = summary["excluded_rows_sorted"]
        clean = summary["clean_indices"]
        expected = EXPECTED[subset]
        expected_first = expected["first_hit"]
        if summary["first_hit"] != expected_first:
            raise SystemExit(
                f"{subset} first-hit attribution drifted: "
                f"{summary['first_hit']} != {expected_first}"
            )
        if (
            summary["exact_rows"] != expected["exact_rows"]
            or summary["hit_windows"] != expected["hit_windows"]
            or summary["window_rows"] != expected["window_rows"]
            or len(clean) != expected["clean_rows"]
        ):
            raise SystemExit(
                f"{subset} counts drifted: exact={exact_rows} windows={hit_windows} "
                f"rows={window_hit_rows} clean={len(clean)}"
            )
        hit_counts = [
            summary["rows_hit_windows"].get(row, 0)
            for row in summary["excluded_rows_sorted"]
            if summary["rows_hit_windows"].get(row, 0) > 0
        ]
        max_hits = max(hit_counts, default=0)
        if max_hits != expected["max_hit_windows_per_row"]:
            raise SystemExit(f"{subset} max hit windows {max_hits} != expected")
        # rows hit by each train file, by Sadeed source split (counts only)
        by_split = {}
        for name in files:
            result = scan[name]
            hit_any = result["exact_rows"] | result["window_hit_rows"]
            counts = dict.fromkeys(SADEED_SPLITS, 0)
            for row in hit_any:
                counts[split_labels[row]] += 1
            by_split[name] = {
                "exact_by_split": {
                    split: sum(
                        1 for row in result["exact_rows"] if split_labels[row] == split
                    )
                    for split in SADEED_SPLITS
                },
                "hit_rows_by_split": counts,
            }
        union_by_split = dict.fromkeys(SADEED_SPLITS, 0)
        for row in excluded:
            union_by_split[split_labels[row]] += 1
        subsets[subset] = {
            "subset": subset,
            "train_files": files,
            "train_rows": sum(scan[name]["rows"] for name in files),
            "eval_rows": EVAL_ROWS,
            "eval_windows": len(eval_windows),
            "exact_rows": exact_rows,
            "hit_windows": hit_windows,
            "window_rows": window_hit_rows,
            "excluded_rows": len(excluded),
            "clean_rows": len(clean),
            "hit_windows_by_row": hit_hist(hit_counts),
            "max_hit_windows_per_row": max_hits,
            "hit_rows_by_sadeed_split": union_by_split,
            "rows_hit_by_train_file": by_split,
            "first_hit_by_file": summary["first_hit"],
            "clean_indices": clean,
            "excluded_indices": excluded,
        }
        log(
            subset,
            f"clean={len(clean)}",
            f"excluded={len(excluded)}",
            f"windows={hit_windows}/{len(eval_windows)}",
            f"max_hits={max_hits}",
        )

    # r7 clean must be a subset of r5 clean; the difference is the gold file's
    clean_r5 = set(subsets["r5"]["clean_indices"])
    clean_r7 = set(subsets["r7"]["clean_indices"])
    if not clean_r7 <= clean_r5:
        raise SystemExit("r7 clean subset is not a subset of r5 clean subset")
    extra_excluded = sorted(clean_r5 - clean_r7)
    if len(extra_excluded) != 84:
        raise SystemExit(f"r7-only excluded rows {len(extra_excluded)} != 84")
    if subsets["r7"]["exact_rows"] != 1:
        raise SystemExit("r7 exact row missing")

    # --- wikinews2014_gold diagnostic -------------------------------------
    gold_path = work["wikinews2014_gold.txt"]
    gold_texts = [
        line
        for line in gold_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    gold_keys = keys_set(gold_texts)
    gold_windows = windows_set(gold_texts)
    gold_exact_rows = sorted(set(scan["wikinews2014_gold.txt"]["exact_rows"]))
    gold_window_rows_set = scan["wikinews2014_gold.txt"]["window_hit_rows"]
    gold_hit_rows = sorted(set(gold_exact_rows) | gold_window_rows_set)
    gold_by_split = dict.fromkeys(SADEED_SPLITS, 0)
    for row in gold_hit_rows:
        gold_by_split[split_labels[row]] += 1
    gold_exact_by_split = dict.fromkeys(SADEED_SPLITS, 0)
    for row in gold_exact_rows:
        gold_exact_by_split[split_labels[row]] += 1

    wikinews_eval = (
        args.wikinews_eval
        if args.wikinews_eval is not None
        else data_dir / "wikinews" / "WikiNews_2024_Multi_Ref.txt.diac"
    )
    wikinews_diag: dict = {"file": str(wikinews_eval.name)}
    if wikinews_eval.is_file():
        wikinews_texts = read_alternates_first(wikinews_eval)
        wn_keys = keys_set(wikinews_texts)
        wn_windows = windows_set(wikinews_texts)
        wikinews_diag.update(
            {
                "rows": len(wikinews_texts),
                "keys_hit_by_gold": len(wn_keys & gold_keys),
                "windows_hit_by_gold": len(wn_windows & gold_windows),
            }
        )
        if wikinews_diag["keys_hit_by_gold"] or wikinews_diag["windows_hit_by_gold"]:
            raise SystemExit("gold overlaps WikiNews-2024; unexpected")
    else:
        wikinews_diag["present"] = False

    gold_diag = {
        "issue": "interscript/interscript-models#622",
        "file": {
            "name": gold_path.name,
            "sha256": sha256_file(gold_path),
            "bytes": gold_path.stat().st_size,
            "rows": len(gold_texts),
            "windows": len(gold_windows),
            "unique_keys": len(gold_keys),
        },
        "sadeed_overlap": {
            "exact_rows": len(gold_exact_rows),
            "exact_rows_by_split": gold_exact_by_split,
            "window_hit_windows": len(scan["wikinews2014_gold.txt"]["hit_windows"]),
            "window_hit_rows": len(gold_window_rows_set),
            "hit_rows_union": len(gold_hit_rows),
            "hit_rows_by_split": gold_by_split,
        },
        "wikinews_2024_overlap": wikinews_diag,
        "source_identity": (
            {}
            if args.skip_qcri_fetch
            else qcri_source_check(gold_path, len(gold_texts))
        ),
        "sadeed_source_splits": split_counts,
    }
    if gold_by_split["WikiNewsTruth.txt"] != 84 or any(
        gold_by_split[split] for split in ("Fadel_test.txt", "Our-Benchmark.csv")
    ):
        raise SystemExit(f"gold hits not confined to WikiNewsTruth: {gold_by_split}")

    # --- audit cross-check -------------------------------------------------
    audit_check: dict = {"present": False}
    audit_path: Path = args.audit_json
    if audit_path.is_file():
        audit_sha = sha256_file(audit_path)
        if audit_sha != AUDIT_JSON_SHA256:
            raise SystemExit(f"audit.json sha256 {audit_sha} != pinned")
        audit_data = json.loads(audit_path.read_text(encoding="utf-8"))
        pairs = {p["id"]: p for p in audit_data["pairs"]}
        audit_check = {"present": True, "sha256": audit_sha}
        for subset, pair_id in AUDIT_PAIR_IDS.items():
            pair = pairs[pair_id]
            ov = pair["overlap"]
            exp = EXPECTED[subset]
            got = {
                "eval_rows": pair["eval_rows"],
                "train_rows": pair["train"]["rows"],
                "exact_rows": ov["exact_row"]["hits"],
                "hit_windows": ov["window_40_stride_20"]["hit_windows"],
                "window_rows": ov["window_40_stride_20"]["rows_hit"],
                "eval_windows": ov["window_40_stride_20"]["eval_windows"],
                "rows_free": ov["window_40_stride_20"]["rows_free"],
                "max_hit_windows_per_row": ov["window_40_stride_20"][
                    "max_hit_windows_per_row"
                ],
                "first_hit_by_file": pair["train_first_hit_by_file"],
            }
            want = {
                "eval_rows": EVAL_ROWS,
                "train_rows": exp["train_rows"],
                "exact_rows": exp["exact_rows"],
                "hit_windows": exp["hit_windows"],
                "window_rows": exp["window_rows"],
                "eval_windows": len(eval_windows),
                "rows_free": exp["clean_rows"],
                "max_hit_windows_per_row": exp["max_hit_windows_per_row"],
                "first_hit_by_file": {
                    name: {
                        "exact_rows_first_hit": v["exact_rows"],
                        "window_rows_first_hit": v["rows"],
                        "hit_windows_first_hit": v["windows"],
                    }
                    for name, v in exp["first_hit"].items()
                },
            }
            if got != want:
                raise SystemExit(
                    f"{subset} computed scan does not reproduce audit.json: {got} != {want}"
                )
            audit_check[pair_id] = "reproduced"
    log("audit cross-check", audit_check)

    # --- write outputs -----------------------------------------------------
    outputs: dict = {}
    for subset in ("r5", "r7"):
        obj = {
            "split_id": "ara-sadeed-clean-vs-r5-r7-v1",
            "issue": "interscript/interscript-models#622",
            "subset": f"ara-sadeed-vs-{subset}",
            "source_eval": {
                "file": EVAL_FILE,
                "sha256": EVAL_SHA256,
                "rows": EVAL_ROWS,
            },
            "train_files": subsets[subset]["train_files"],
            "rows": subsets[subset]["clean_rows"],
            "source_rows": EVAL_ROWS,
            "indices": subsets[subset]["clean_indices"],
        }
        name = f"clean-indices-{subset}.json"
        path = out_dir / name
        path.write_text(json.dumps(obj, indent=1) + "\n", encoding="utf-8")
        outputs[f"clean_indices_{subset}"] = {
            "file": name,
            "rows": subsets[subset]["clean_rows"],
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
            "indices_sha256": sha256_text(
                ",".join(str(i) for i in subsets[subset]["clean_indices"])
            ),
        }

    gold_diag_path = out_dir / "wikinews2014-gold-overlap.json"
    gold_diag_path.write_text(
        json.dumps(gold_diag, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    outputs["wikinews2014_gold_overlap"] = {
        "file": gold_diag_path.name,
        "sha256": sha256_file(gold_diag_path),
    }

    all_in_gold_hits = set(extra_excluded) <= set(gold_hit_rows)
    if not all_in_gold_hits:
        raise SystemExit("r7-only excluded rows outside the gold hit rows")
    manifest: dict = {
        "split_id": "ara-sadeed-clean-vs-r5-r7-v1",
        "issue": "interscript/interscript-models#622",
        "audit": "evaluation-integrity-portfolio-audit-612",
        "definition": (
            "SadeedDiac-25 rows with no exact normalized-row hit and no 40-char "
            "stride-20 window hit against the visible input side of the named "
            "training files (the portfolio audit's overlap-free rows)"
        ),
        "method": {
            "window_chars": WINDOW,
            "window_stride": STRIDE,
            "strip_set": STRIP,
            "row_key": "NFC + marks stripped + whitespace collapsed",
            "letter_stream": "row key with non-letter/non-space runs -> single space",
            "unit": "line (paragraph)",
            "normalization_source": "scripts/portfolio_overlap_audit.py",
        },
        "sources": {
            "eval": {
                "file": EVAL_FILE,
                "sha256": EVAL_SHA256,
                "bytes": EVAL_BYTES,
                "rows": EVAL_ROWS,
                "windows": len(eval_windows),
                "source_splits": split_counts,
            },
            "train": source_records,
        },
        "subsets": {
            subset: {
                "subset": f"ara-sadeed-vs-{subset}",
                "train_files": subsets[subset]["train_files"],
                "train_rows": subsets[subset]["train_rows"],
                "eval_rows": EVAL_ROWS,
                "eval_windows": subsets[subset]["eval_windows"],
                "exact_rows": subsets[subset]["exact_rows"],
                "hit_windows": subsets[subset]["hit_windows"],
                "window_rows": subsets[subset]["window_rows"],
                "excluded_rows": subsets[subset]["excluded_rows"],
                "clean_rows": subsets[subset]["clean_rows"],
                "clean_rate": round(
                    subsets[subset]["clean_rows"] / EVAL_ROWS, 6
                ),
                "hit_windows_by_row": subsets[subset]["hit_windows_by_row"],
                "max_hit_windows_per_row": subsets[subset]["max_hit_windows_per_row"],
                "hit_rows_by_sadeed_split": subsets[subset]["hit_rows_by_sadeed_split"],
                "rows_hit_by_train_file_by_sadeed_split": subsets[subset][
                    "rows_hit_by_train_file"
                ],
                "first_hit_by_file": subsets[subset]["first_hit_by_file"],
            }
            for subset in ("r5", "r7")
        },
        "r7_clean_is_r5_clean_minus_gold_hits": {
            "rows": len(extra_excluded),
            "all_in_wikinews2014_gold_hits": all_in_gold_hits,
        },
        "outputs": outputs,
        "audit_json_cross_check": audit_check,
        "note": (
            "Counts and sha256 only; no corpus text. The clean subsets are "
            "defined by their row index lists over the pinned SadeedDiac-25 "
            "parquet."
        ),
        "library_versions": {
            "python": platform.python_version(),
        },
        "script": {
            "file": "scripts/build_ara_sadeed_clean_subset.py",
            "sha256": sha256_file(Path(__file__).resolve()),
        },
        "wall_s": round(time.time() - t0, 1),
    }
    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    sums = []
    for key in ("clean_indices_r5", "clean_indices_r7", "wikinews2014_gold_overlap"):
        meta = outputs[key]
        sums.append(f"{meta['sha256']}  {meta['file']}\n")
    sums.append(f"{sha256_file(manifest_path)}  manifest.json\n")
    sums_path = out_dir / "SHA256SUMS.txt"
    sums_path.write_text("".join(sums), encoding="utf-8")
    log("manifest sha", sha256_file(manifest_path)[:12], "wall", manifest["wall_s"])
    print(
        "ARA_SADEED_CLEAN_MANIFEST "
        + json.dumps(
            {
                "manifest_sha256": sha256_file(manifest_path),
                "sha256sums_sha256": sha256_file(sums_path),
                "clean_rows": {
                    "r5": subsets["r5"]["clean_rows"],
                    "r7": subsets["r7"]["clean_rows"],
                },
                "gold_overlap": gold_diag["sadeed_overlap"],
                "gold_source_identity": gold_diag.get("source_identity", {}),
                "wall_s": manifest["wall_s"],
            },
            ensure_ascii=False,
        ),
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
