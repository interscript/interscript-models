"""WO70 B9: SentenceBench protocol row on the training-disjoint subset (issue #611).

The full 400-row SentenceBench row for `fas-phonemic-1.0` shares 174 rows
with the model's reproduced seed-42 HomoRich train split (issue #611).
This script reproduces that split from the same pinned HomoRich parquet
with the same recipe as `tools/fas_b9_overlap_audit.py`, selects the rows
whose normalized grapheme is NOT in the train split (val/test overlap
rows are kept — the model never trained on them), and rescores the
existing full-set prediction files under the unchanged SentenceBench
protocol (`src/harness/sentencebench.py`): per-sentence jiwer 4.0.0 CER
x 100 ("PER") and `pronunciation in output` homograph accuracy.

No inference runs here: both full-set prediction files (shipped
`fas-phonemic-1.0` and the reproduced Homo-GE2PE notebook run) are read
from the bucket, sha256-verified, re-scored full-set as an alignment
check, then subset-scored. The subset prediction files carry SentenceBench
text (GPL): write them to the private bucket, never into git.

Usage (HF Jobs, bucket mounted at /ckpt):
  python3 tools/fas_b9_disjoint_subset.py \\
      --preds-dir /ckpt/wo70-b9-persian-sentencebench \\
      --out-dir /ckpt/wo70-b9-persian-sentencebench/disjoint-subset \\
      --work-dir /tmp/fas-b9-disjoint-work
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import platform
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
for extra in (REPO / "src", Path(__file__).resolve().parent):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

import fas_b9_overlap_audit as audit  # noqa: E402

import harness.sentencebench as sb  # noqa: E402

GOLD_SHA256 = sb.SENTENCEBENCH_CSV_SHA256
HOMORICH_PARQUET_SHA256 = audit.HOMORICH_PARQUET_SHA256
OVERLAP_AUDIT_FILE = "overlap-audit.json"
OVERLAP_AUDIT_SHA256 = "39c11d6c156062a4029823666337636e6da292c6e405e2f76deb928a53d0e943"

# Full-set prediction files + their pinned verdicts (RESULTS / verdict.json).
SYSTEMS = {
    "fas-phonemic-1.0": {
        "predictions_file": "fas-phonemic-1.0.preds.jsonl",
        "predictions_sha256": ("fb1e2b932f8ac1a58f4d1bb9c03cf05ac337f7db802eeeb7532f12bd89f1b23b"),
        "full_set_scores": {
            "per_pct": 3.0101,
            "homograph_acc_pct": 83.9623,
            "homograph_correct": 178,
            "homograph_total": 212,
        },
    },
    "homoge2pe-repro": {
        "predictions_file": "homoge2pe-repro.preds.jsonl",
        "predictions_sha256": ("c8dcb6825845158c8c3e5f29ba67af93e54eb496060726c4c95bafc65a56984e"),
        "full_set_scores": {
            "per_pct": 3.9804,
            "homograph_acc_pct": 76.8868,
            "homograph_correct": 163,
            "homograph_total": 212,
        },
    },
}

# 400 - 174 train-overlap rows (audit train by_subset: 96 / 74 / 4).
EXPECTED_SUBSET_ROWS = {"mana-tts": 4, "commonvoice": 14, "homograph": 208}
EXPECTED_EXCLUDED_ROWS = {"mana-tts": 96, "commonvoice": 74, "homograph": 4}

DEFINITION = (
    "SentenceBench rows whose NFC/whitespace-normalized grapheme does not occur "
    "in the reproduced seed-42 HomoRich train split (the training set of "
    "fas-phonemic-1.0); val/test overlap rows are retained (never trained on)"
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def counts_by_subset(rows: list[sb.BenchmarkRow]) -> dict[str, int]:
    out = dict.fromkeys(sb.SENTENCEBENCH_SUBSETS, 0)
    for row in rows:
        out[row.dataset] += 1
    return out


def partition_indices(
    bench: list[sb.BenchmarkRow], train_map: dict[str, list[str]]
) -> tuple[list[int], list[int]]:
    """Split bench indices into (disjoint from train, overlapping train)."""
    disjoint: list[int] = []
    overlap: list[int] = []
    for idx, row in enumerate(bench):
        (overlap if audit.norm(row.grapheme) in train_map else disjoint).append(idx)
    return disjoint, overlap


def read_predictions(
    path: Path, bench: list[sb.BenchmarkRow], expected_sha256: str
) -> tuple[list[str], list[str]]:
    """Read a full-set predictions JSONL, verifying sha256 and bench alignment.

    Returns (raw JSONL lines, predictions). Errors name indices and field
    names only — never corpus text.
    """
    got = sha256_file(path)
    if got != expected_sha256:
        raise SystemExit(f"{path.name} sha256 mismatch: {got}")
    raw_lines = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if len(raw_lines) != len(bench):
        raise SystemExit(f"{path.name} rows {len(raw_lines)} != benchmark {len(bench)}")
    predictions: list[str] = []
    for idx, (line, row) in enumerate(zip(raw_lines, bench, strict=True)):
        rec = json.loads(line)
        if rec.get("i") != idx:
            raise SystemExit(f"{path.name} row {idx}: index field mismatch")
        expected = {
            "dataset": row.dataset,
            "grapheme": row.grapheme,
            "gold_phoneme": row.phoneme,
            "homograph": row.homograph,
            "pronunciation": row.pronunciation,
        }
        for key, value in expected.items():
            if rec.get(key) != value:
                raise SystemExit(f"{path.name} row {idx}: {key} does not match gold")
        predictions.append(rec["prediction"])
    return raw_lines, predictions


def library_versions() -> dict:
    from importlib import metadata

    out: dict[str, str] = {"python": platform.python_version()}
    for pkg in ("pyarrow",):
        with contextlib.suppress(metadata.PackageNotFoundError):
            out[pkg] = metadata.version(pkg)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--preds-dir", type=Path, required=True, help="dir with full-set predictions"
    )
    parser.add_argument("--out-dir", type=Path, required=True, help="disjoint-subset outputs")
    parser.add_argument("--gold", type=Path, default=None, help="local SentenceBench.csv")
    parser.add_argument(
        "--homorich-parquet", type=Path, default=None, help="local HomoRich train-01.parquet"
    )
    parser.add_argument(
        "--overlap-audit", type=Path, default=None, help="pinned overlap-audit.json"
    )
    parser.add_argument("--work-dir", type=Path, default=Path("/tmp/fas-b9-disjoint-work"))
    args = parser.parse_args()

    t0 = time.time()
    work = args.work_dir
    work.mkdir(parents=True, exist_ok=True)

    gold = args.gold or sb.fetch_gold(work / "SentenceBench.csv")
    if sha256_file(gold) != GOLD_SHA256:
        raise SystemExit("SentenceBench.csv sha256 mismatch")
    rows = sb.read_rows(gold)
    sb.verify_rows(rows)
    bench = sb.benchmark_rows(rows)
    if len(bench) != sb.SENTENCEBENCH_ROWS:
        raise SystemExit(f"benchmark rows {len(bench)} != {sb.SENTENCEBENCH_ROWS}")

    parquet = args.homorich_parquet or audit.fetch_parquet(work / "train-01.parquet")
    if sha256_file(parquet) != HOMORICH_PARQUET_SHA256:
        raise SystemExit("HomoRich parquet sha256 mismatch")

    audit_path = args.overlap_audit or args.preds_dir / OVERLAP_AUDIT_FILE
    if sha256_file(audit_path) != OVERLAP_AUDIT_SHA256:
        raise SystemExit("overlap-audit.json sha256 mismatch")
    audit_data = json.loads(audit_path.read_text(encoding="utf-8"))

    _full, pairs = audit.load_homorich(parquet)
    split = audit.reproduce_split(pairs)
    split_sizes = {k: len(v) for k, v in split.items()}
    train_map = audit.split_map(split["train"])

    keep, excluded = partition_indices(bench, train_map)
    sub_bench = [bench[i] for i in keep]
    excluded_bench = [bench[i] for i in excluded]
    subset_counts = counts_by_subset(sub_bench)
    excluded_counts = counts_by_subset(excluded_bench)
    if subset_counts != EXPECTED_SUBSET_ROWS:
        raise SystemExit(f"disjoint subset counts drifted: {subset_counts}")
    if excluded_counts != EXPECTED_EXCLUDED_ROWS:
        raise SystemExit(f"train-overlap counts drifted: {excluded_counts}")
    train_audit = audit_data["overlap"]["train"]
    if train_audit["total"] != len(excluded) or train_audit["by_subset"] != excluded_counts:
        raise SystemExit("split does not reproduce overlap-audit.json train counts")
    if audit_data["homograph_subset_in_train"]["hits"] != excluded_counts["homograph"]:
        raise SystemExit("split does not reproduce overlap-audit.json homograph hits")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    systems: dict[str, dict] = {}
    sums: list[str] = []
    for name, spec in SYSTEMS.items():
        raw_lines, predictions = read_predictions(
            args.preds_dir / spec["predictions_file"], bench, spec["predictions_sha256"]
        )
        full_scores = sb.score(predictions, bench)
        expected_full = spec["full_set_scores"]
        for key, value in expected_full.items():
            if full_scores[key] != value:
                raise SystemExit(
                    f"{name}: full-set rescore {key}={full_scores[key]} != pinned {value}"
                )
        subset_scores = sb.score_subset(predictions, bench, keep)
        out_name = spec["predictions_file"].removesuffix(".preds.jsonl") + ".disjoint.preds.jsonl"
        out_path = args.out_dir / out_name
        with out_path.open("w", encoding="utf-8") as fh:
            for i in keep:
                fh.write(raw_lines[i] + "\n")
        out_sha = sha256_file(out_path)
        sums.append(f"{out_sha}  {out_name}\n")
        systems[name] = {
            "scores": subset_scores,
            "full_set_scores": full_scores,
            "predictions_file": out_name,
            "predictions_sha256": out_sha,
            "source_predictions_file": spec["predictions_file"],
            "source_predictions_sha256": spec["predictions_sha256"],
        }

    fas = systems["fas-phonemic-1.0"]["scores"]
    ge2pe = systems["homoge2pe-repro"]["scores"]
    verdict = {
        "run": "fas-b9-sentencebench-disjoint-subset",
        "issue": "interscript/interscript-models#611",
        "definition": DEFINITION,
        "inputs": {
            "sentencebench_repo": sb.SENTENCEBENCH_REPO,
            "sentencebench_revision": sb.SENTENCEBENCH_REVISION,
            "sentencebench_csv_sha256": sb.SENTENCEBENCH_CSV_SHA256,
            "sentencebench_rows": len(bench),
            "homorich_repo": audit.HOMORICH_REPO,
            "homorich_revision": audit.HOMORICH_REVISION,
            "homorich_parquet_sha256": audit.HOMORICH_PARQUET_SHA256,
            "homorich_parquet_bytes": audit.HOMORICH_PARQUET_BYTES,
            "homorich_rows": audit.HOMORICH_ROWS,
            "split_recipe": audit_data["inputs"]["split_recipe"],
            "split_seed": audit.SPLIT_SEED,
            "split_sizes": split_sizes,
            "overlap_audit_file": audit_path.name,
            "overlap_audit_sha256": OVERLAP_AUDIT_SHA256,
        },
        "subset": {
            "rows": len(sub_bench),
            "rows_by_subset": subset_counts,
            "homograph_rows": subset_counts["homograph"],
            "homograph_rows_total": sb.SENTENCEBENCH_SUBSETS["homograph"],
            "excluded_train_overlap": {
                "total": len(excluded),
                "by_subset": excluded_counts,
            },
        },
        "systems": systems,
        "comparison": {
            "fas_minus_homoge2pe_per_pp": round(fas["per_pct"] - ge2pe["per_pct"], 4),
            "fas_minus_homoge2pe_homograph_pp": round(
                fas["homograph_acc_pct"] - ge2pe["homograph_acc_pct"], 4
            ),
        },
        "note": (
            "Subset of the pinned 400-row SentenceBench gold: rows not in the "
            "reproduced seed-42 HomoRich train split of fas-phonemic-1.0. "
            "Protocol functions unchanged (per-sentence jiwer 4.0.0 CER x100 "
            "with the prediction as reference argument; pronunciation in output). "
            "The published Homo-GE2PE recipe trains on the full HomoRich corpus, "
            "so this subset is only disjoint from fas-phonemic-1.0's train split, "
            "not from HomoRich at large."
        ),
        "library_versions": library_versions(),
        "wall_s": round(time.time() - t0, 1),
    }
    verdict["sha256sums"] = sums
    verdict_path = args.out_dir / "verdict.json"
    verdict_path.write_text(
        json.dumps(verdict, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    sums_path = args.out_dir / "SHA256SUMS.txt"
    sums_path.write_text("".join(sums), encoding="utf-8")
    verdict["verdict_sha256"] = sha256_file(verdict_path)
    verdict["sha256sums_sha256"] = sha256_file(sums_path)
    print("FAS_B9_DISJOINT_VERDICT " + json.dumps(verdict, ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
